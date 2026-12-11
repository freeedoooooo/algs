import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(ROOT))
migration = __import__(os.path.basename(ROOT) + '.store.migrations.015_chat_multi_doc',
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
        elif sql == 'SHOW COLUMNS FROM c1_chat_message':
            self.result = [(name,) for name in sorted(state['message_columns'])]
        elif sql.startswith('SHOW INDEX FROM c1_chat_message'):
            self.result = [('idx_chat_message_doc',)] if state['message_index'] else []
        elif sql.startswith('CREATE TABLE IF NOT EXISTS c1_chat_thread_doc'):
            state['tables'].add('c1_chat_thread_doc')
        elif sql.startswith('ALTER TABLE c1_chat_message ADD COLUMN doc_id'):
            state['message_columns'].add('doc_id')
        elif sql.startswith('ALTER TABLE c1_chat_message ADD KEY'):
            state['message_index'] = True
        elif sql.startswith('INSERT IGNORE INTO c1_chat_thread_doc'):
            for thread in state['threads']:
                if thread['doc_id'] is not None:
                    state['links'].setdefault((thread['id'], thread['doc_id']),
                                              thread['selected_result_id'])
        elif sql.startswith('UPDATE c1_chat_message m JOIN c1_chat_thread t'):
            docs = {thread['id']: thread['doc_id'] for thread in state['threads']}
            for message in state['messages']:
                if message['doc_id'] is None and docs.get(message['thread_id']) is not None:
                    message['doc_id'] = docs[message['thread_id']]
            state['message_backfills'] += 1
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


class ChatMultiDocMigrationTests(unittest.TestCase):
    def setUp(self):
        self.state = {
            'tables': {'c1_chat_thread', 'c1_chat_message', 'c1_doc'},
            'message_columns': {'id', 'thread_id'},
            'message_index': False,
            'threads': [{'id': 9, 'doc_id': 27, 'selected_result_id': 55},
                        {'id': 10, 'doc_id': None, 'selected_result_id': None}],
            'messages': [{'thread_id': 9, 'doc_id': None},
                         {'thread_id': 10, 'doc_id': None}],
            'links': {},
            'message_backfills': 0,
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
        self.assertNotIn('c1_chat_thread_doc', self.state['tables'])
        self.assertTrue(self.conn.closed)

    def test_confirm_backs_up_and_backfills_existing_ownership(self):
        self.run_confirmed()
        self.assertIn('c1_chat_thread_doc', self.state['tables'])
        self.assertIn('doc_id', self.state['message_columns'])
        self.assertTrue(self.state['message_index'])
        self.assertEqual({(9, 27): 55}, self.state['links'])
        self.assertEqual([27, None], [row['doc_id'] for row in self.state['messages']])
        self.assertEqual(1, self.state['message_backfills'])
        self.assertIn('c1_doc', self.backups[0][0])

    def test_rerun_does_not_reassign_new_general_messages(self):
        self.run_confirmed()
        self.state['messages'].append({'thread_id': 9, 'doc_id': None})
        self.run_confirmed()
        self.assertIsNone(self.state['messages'][-1]['doc_id'])
        self.assertEqual(1, self.state['message_backfills'])
        self.assertEqual({(9, 27): 55}, self.state['links'])

    def test_missing_base_tables_stops_before_backup(self):
        self.state['tables'].remove('c1_doc')
        with tempfile.TemporaryDirectory() as root, \
                patch.object(migration.db, 'connect', return_value=self.conn), \
                patch.object(migration.config, 'DATA_ROOT', root), \
                patch.object(migration, '_dump_sql') as dump:
            self.assertEqual(1, migration.run(confirm=True))
        dump.assert_not_called()
        self.assertTrue(self.conn.closed)


if __name__ == '__main__':
    unittest.main()
