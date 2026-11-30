import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(ROOT))
migration = __import__(os.path.basename(ROOT) + '.store.migrations.017_extraction_mode',
                       fromlist=['run'])


class MigrationCursor:
    def __init__(self, state):
        self.state = state
        self.result = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, args=None):
        if sql == 'SHOW TABLES':
            self.result = [(name,) for name in sorted(self.state['tables'])]
        elif sql.startswith('SELECT id, name, extraction_spec_json'):
            self.result = [(rule_id, name, spec)
                           for rule_id, (name, spec) in
                           sorted(self.state['rules'].items())]
        elif sql.startswith('UPDATE c1_extract_rule SET extraction_spec_json='):
            rule_id = args[1]
            self.state['rules'][rule_id] = (self.state['rules'][rule_id][0], args[0])
            self.state['updates'] += 1
        else:
            raise AssertionError('unexpected SQL: ' + sql)

    def fetchall(self):
        return self.result

    def fetchone(self):
        return self.result[0] if self.result else None


class MigrationConnection:
    def __init__(self, state):
        self.state = state
        self.cur = MigrationCursor(state)
        self.closed = False

    def cursor(self):
        return self.cur

    def commit(self):
        self.state['commits'] += 1

    def rollback(self):
        self.state['rollbacks'] += 1

    def close(self):
        self.closed = True


class ExtractionModeMigrationTests(unittest.TestCase):
    def setUp(self):
        self.state = {
            'tables': {'c1_extract_rule', 'c1_extract_result'},
            'rules': {
                1: ('simple', json.dumps({'spec_version': 2, 'origin': 'simple'})),
                2: ('complex', json.dumps({'spec_version': 2, 'fields': []})),
                3: ('smart', json.dumps({'spec_version': 3, 'fields': []})),
                4: ('empty', '{}'),
                5: ('v1', json.dumps({'spec_version': 1, 'fields': []})),
                6: ('explicit', json.dumps({'extraction_mode': 'complex',
                                            'spec_version': 2, 'fields': []})),
            },
            'snapshots': {'result-1': {'spec_version': 2}},
            'updates': 0,
            'commits': 0,
            'rollbacks': 0,
        }
        self.conn = MigrationConnection(self.state)
        self.backups = []

    def dump(self, conn, tables, path):
        self.backups.append((set(tables), path))
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write('-- full backup')
        return 2

    def run_migration(self, confirm):
        with tempfile.TemporaryDirectory() as root, \
                patch.object(migration.db, 'connect', return_value=self.conn), \
                patch.object(migration.config, 'DATA_ROOT', root), \
                patch.object(migration, '_dump_sql', side_effect=self.dump):
            return migration.run(confirm=confirm)

    def test_normalization_preserves_legacy_v1_and_unknown_formats(self):
        self.assertEqual({'extraction_mode': 'simple', 'fields': []},
                         migration._normalized_spec(
                             json.dumps({'spec_version': 2, 'origin': 'simple',
                                         'fields': []})))
        self.assertEqual({'extraction_mode': 'intelligent', 'fields': []},
                         migration._normalized_spec(
                             json.dumps({'spec_version': 3, 'fields': []})))
        self.assertIsNone(migration._normalized_spec(
            json.dumps({'spec_version': 1, 'fields': []})))
        self.assertIsNone(migration._normalized_spec(
            json.dumps({'fields': []})))
        with self.assertRaises(ValueError):
            migration._normalized_spec(json.dumps({'extraction_mode': 'smart'}))

    def test_dry_run_has_no_side_effects(self):
        self.assertEqual(0, self.run_migration(False))
        self.assertEqual([], self.backups)
        self.assertEqual(0, self.state['updates'])
        self.assertTrue(self.conn.closed)

    def test_confirm_backs_up_and_only_normalizes_active_rules(self):
        self.assertEqual(0, self.run_migration(True))
        self.assertEqual(1, len(self.backups))
        self.assertEqual(5, self.state['updates'])
        self.assertEqual(1, self.state['commits'])
        self.assertEqual({'extraction_mode': 'simple'},
                         json.loads(self.state['rules'][1][1]))
        self.assertEqual({'extraction_mode': 'complex', 'fields': []},
                         json.loads(self.state['rules'][2][1]))
        self.assertEqual({'extraction_mode': 'intelligent', 'fields': []},
                         json.loads(self.state['rules'][3][1]))
        self.assertEqual({'extraction_mode': 'simple'},
                         json.loads(self.state['rules'][4][1]))
        self.assertEqual({'spec_version': 1, 'fields': []},
                         json.loads(self.state['rules'][5][1]))
        self.assertEqual({'spec_version': 2}, self.state['snapshots']['result-1'])
        self.assertEqual(0, self.run_migration(True))
        self.assertEqual(1, len(self.backups))
        self.assertEqual(5, self.state['updates'])


if __name__ == '__main__':
    unittest.main()
