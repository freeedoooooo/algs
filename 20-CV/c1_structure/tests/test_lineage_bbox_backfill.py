"""血缘坐标回填的确定性规划测试：只接受精确匹配，不猜测坐标。"""
import importlib
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_migration = importlib.import_module(
    'c1_structure.store.migrations.020_backfill_lineage_bbox')
plan_backfill = _migration.plan_backfill


def _doc():
    def cells(row_idx):
        return [[1, 10 + row_idx * 20, 60, 25 + row_idx * 20],
                [70, 10 + row_idx * 20, 180, 25 + row_idx * 20]]
    return {
        'pages': [{'index': 1, 'space': 'source',
                   'tables': [{
                       'headers': ['名称', '金额'],
                       'rows': [['甲', '1,234.50']],
                       'cells': [['名称', '金额'], cells(0)],
                       'coord': {'space': 'source'},
                   }]}],
        'stitched_tables': [],
    }


def _row(**kwargs):
    row = {'id': 7, 'record_index': 0, 'field_name': '金额', 'region_seq': 1,
           'raw_text': '1,234.50', 'page': 1, 'space': 'source', 'bbox': None}
    row.update(kwargs)
    return row


class LineageBboxBackfillTest(unittest.TestCase):

    def test_exact_match_is_replayed_from_frozen_rule_and_parse(self):
        snapshot = {'extraction_spec': {'fields': [
            {'target': '金额', 'pipeline': [
                {'op': 'cell', 'column': {'name': '金额'}}]}]}}
        updates, issues = plan_backfill(_doc(), snapshot, [_row()])
        self.assertEqual([], issues)
        self.assertEqual(1, len(updates))
        update = updates[0]
        self.assertEqual(7, update['id'])
        self.assertEqual('[70.0, 10.0, 180.0, 25.0]', update['bbox'])
        self.assertEqual('p1:t1:r1:c2', update['source_id'])
        self.assertEqual('cell', update['source_kind'])
        self.assertEqual('value', update['anchor_role'])
        self.assertEqual('[]', update['input_refs_json'])
        self.assertEqual('[]', update['transforms_json'])

    def test_raw_text_mismatch_is_reported_and_skipped(self):
        snapshot = {'extraction_spec': {'fields': [
            {'target': '金额', 'pipeline': [
                {'op': 'cell', 'column': {'name': '金额'}}]}]}}
        updates, issues = plan_backfill(
            _doc(), snapshot, [_row(raw_text='9.99')])
        self.assertEqual([], updates)
        self.assertEqual('raw_text_mismatch', issues[0]['reason'])

    def test_anchor_count_mismatch_is_reported_and_skipped(self):
        snapshot = {'extraction_spec': {'fields': [
            {'target': '金额', 'pipeline': [
                {'op': 'cell', 'column': {'name': '金额'}}]}]}}
        updates, issues = plan_backfill(
            _doc(), snapshot, [_row(), _row(id=8, region_seq=2)])
        self.assertEqual([], updates)
        self.assertEqual('anchor_count_mismatch', issues[0]['reason'])

    def test_legacy_zero_based_table_index_is_translated(self):
        doc = _doc()
        snapshot = {'extraction_spec': {
            'tables': [{'ref': 'main', 'index': 0, 'restrict': True}],
            'fields': [{'target': '金额', 'pipeline': [
                {'op': 'cell', 'column': {'name': '金额'}}]}]}}
        updates, issues = plan_backfill(doc, snapshot, [_row()])
        self.assertEqual([], issues)
        self.assertEqual(1, len(updates))
        self.assertEqual('[70.0, 10.0, 180.0, 25.0]', updates[0]['bbox'])

    def test_missing_rule_or_parse_is_reported(self):
        updates, issues = plan_backfill(_doc(), {}, [_row()])
        self.assertEqual([], updates)
        self.assertEqual('missing_rule_spec', issues[0]['reason'])
        updates, issues = plan_backfill(None, {'extraction_spec': {}}, [_row()])
        self.assertEqual([], updates)
        self.assertEqual('missing_parse_artifact', issues[0]['reason'])


if __name__ == '__main__':
    unittest.main()
