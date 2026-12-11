import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(ROOT))
migration = __import__(os.path.basename(ROOT) + '.store.migrations.016_chat_active_doc',
                       fromlist=['run'])


class MigrationCursor:
    def __init__(self, state):
        self.state = state
        self.result = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, args=None):
        state = self.state
        if sql == 'SHOW TABLES':
            self.result = [(name,) for name in sorted(state['tables'])]
        elif sql == 'SHOW COLUMNS FROM c1_chat_thread_doc':
            self.result = [(name,) for name in sorted(state['link_columns'])]
        elif sql == 'SHOW COLUMNS FROM c1_chat_thread':
            self.result = [(name,) for name in sorted(state['thread_columns'])]
        elif sql.startswith('SHOW INDEX FROM'):
            name = args[0]
            indexes = (state['link_indexes'] if 'thread_doc' in sql
                       else state['thread_indexes'])
            self.result = [(name,)] if name in indexes else []
        elif sql.startswith('ALTER TABLE c1_chat_thread_doc ADD COLUMN is_active'):
            state['link_columns'].add('is_active')
            for link in state['links'].values():
                link['is_active'] = False
        elif sql.startswith('ALTER TABLE c1_chat_thread_doc ADD KEY'):
            state['link_indexes'].add('idx_chat_thread_doc_active')
        elif sql == ('SELECT id, doc_id FROM c1_chat_thread'
                     ' WHERE doc_id IS NOT NULL'):
            self.result = [(thread['id'], thread['doc_id'])
                           for thread in state['threads']
                           if thread.get('doc_id') is not None]
        elif sql.startswith('SELECT td.thread_id, MIN(td.doc_id)'):
            grouped = {}
            for (thread_id, doc_id), link in state['links'].items():
                grouped.setdefault(thread_id, []).append((doc_id, link))
            self.result = [(thread_id, min(doc_id for doc_id, _ in links))
                           for thread_id, links in grouped.items()
                           if not any(link['is_active'] for _, link in links)]
        elif sql == ('UPDATE c1_chat_thread_doc SET is_active=0'
                     ' WHERE thread_id=%s'):
            for (thread_id, _), link in state['links'].items():
                if thread_id == args[0]:
                    link['is_active'] = False
        elif sql == ('UPDATE c1_chat_thread_doc SET is_active=1'
                     ' WHERE thread_id=%s AND doc_id=%s'):
            state['links'][tuple(args)]['is_active'] = True
        elif sql == ('ALTER TABLE c1_chat_thread'
                     ' DROP INDEX idx_chat_thread_doc'):
            state['thread_indexes'].discard('idx_chat_thread_doc')
        elif sql == 'ALTER TABLE c1_chat_thread DROP COLUMN doc_id':
            state['thread_columns'].discard('doc_id')
            for thread in state['threads']:
                thread.pop('doc_id', None)
        elif sql == ('ALTER TABLE c1_chat_thread'
                     ' DROP COLUMN selected_result_id'):
            state['thread_columns'].discard('selected_result_id')
            for thread in state['threads']:
                thread.pop('selected_result_id', None)
        elif sql == 'SELECT COUNT(*) FROM c1_chat_thread_doc':
            self.result = [(len(state['links']),)]
        else:
            raise AssertionError('unexpected SQL: ' + sql)

    def fetchone(self):
        return self.result[0] if self.result else None

    def fetchall(self):
        return self.result or []


class MigrationConnection:
    def __init__(self, state):
        self.cur = MigrationCursor(state)
        self.closed = False

    def cursor(self):
        return self.cur

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        self.closed = True


class ChatActiveDocMigrationTests(unittest.TestCase):
    def setUp(self):
        self.state = {
            'tables': {'c1_chat_thread', 'c1_chat_thread_doc', 'c1_doc'},
            'link_columns': {'thread_id', 'doc_id', 'selected_result_id'},
            'thread_columns': {'id', 'project_id', 'doc_id',
                               'selected_result_id', 'title'},
            'link_indexes': set(),
            'thread_indexes': {'idx_chat_thread_doc'},
            'threads': [{'id': 9, 'doc_id': 27, 'selected_result_id': 55},
                        {'id': 10, 'doc_id': None, 'selected_result_id': None}],
            'links': {(9, 27): {'selected_result_id': 55, 'is_active': False},
                      (9, 28): {'selected_result_id': None, 'is_active': False}},
        }
        self.conn = MigrationConnection(self.state)
        self.backups = []

    def dump(self, conn, tables, path):
        self.backups.append((set(tables), path))
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write('-- full backup')
        return 2

    def run_confirmed(self):
        with tempfile.TemporaryDirectory() as root, \
                patch.object(migration.db, 'connect', return_value=self.conn), \
                patch.object(migration.config, 'DATA_ROOT', root), \
                patch.object(migration, '_dump_sql', side_effect=self.dump):
            self.assertEqual(0, migration.run(confirm=True))
            self.assertTrue(os.path.isfile(self.backups[-1][1]))
            self.assertGreater(os.path.getsize(self.backups[-1][1]), 0)

    def test_dry_run_has_no_side_effects(self):
        with tempfile.TemporaryDirectory() as root, \
                patch.object(migration.db, 'connect', return_value=self.conn), \
                patch.object(migration.config, 'DATA_ROOT', root), \
                patch.object(migration, '_dump_sql') as dump:
            self.assertEqual(0, migration.run(confirm=False))
        dump.assert_not_called()
        self.assertNotIn('is_active', self.state['link_columns'])
        self.assertIn('doc_id', self.state['thread_columns'])
        self.assertTrue(self.conn.closed)

    def test_confirm_backs_up_and_moves_active_state_to_links(self):
        self.run_confirmed()
        self.assertIn('is_active', self.state['link_columns'])
        self.assertIn('idx_chat_thread_doc_active', self.state['link_indexes'])
        self.assertTrue(self.state['links'][(9, 27)]['is_active'])
        self.assertFalse(self.state['links'][(9, 28)]['is_active'])
        self.assertEqual(55, self.state['links'][(9, 27)]['selected_result_id'])
        self.assertNotIn('doc_id', self.state['thread_columns'])
        self.assertNotIn('selected_result_id', self.state['thread_columns'])
        self.assertNotIn('idx_chat_thread_doc', self.state['thread_indexes'])
        self.assertIn('c1_doc', self.backups[0][0])

    def test_rerun_repairs_missing_active_without_touching_existing_active(self):
        self.run_confirmed()
        self.state['threads'].append({'id': 10, 'title': '通用会话'})
        self.state['links'][(10, 28)] = {
            'selected_result_id': None, 'is_active': False}
        self.run_confirmed()
        self.assertTrue(self.state['links'][(9, 27)]['is_active'])
        self.assertTrue(self.state['links'][(10, 28)]['is_active'])
        self.assertFalse(self.state['links'][(9, 28)]['is_active'])

    def test_missing_link_table_stops_before_backup(self):
        self.state['tables'].remove('c1_chat_thread_doc')
        with tempfile.TemporaryDirectory() as root, \
                patch.object(migration.db, 'connect', return_value=self.conn), \
                patch.object(migration.config, 'DATA_ROOT', root), \
                patch.object(migration, '_dump_sql') as dump:
            self.assertEqual(1, migration.run(confirm=True))
        dump.assert_not_called()
        self.assertTrue(self.conn.closed)


if __name__ == '__main__':
    unittest.main()
