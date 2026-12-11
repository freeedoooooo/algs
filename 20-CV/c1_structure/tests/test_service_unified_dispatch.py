"""S2 单测：service.run_extract 统一走规则抽取，按结果快照隔离执行。"""
import copy
import os
import sys
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure import collect, service
from c1_structure.agent.document_map import build_document_map
from c1_structure.store import content, errors

_RULE_SPEC = {
    'task_shape': 'table_records',
    'tables': [{'ref': 'main', 'role': 'record_source', 'index': 1}],
    'records': {'strategy': 'row', 'source_ref': 'main'},
    'fields': [{'target': '客户名称', 'pipeline': [
        {'op': 'cell', 'source': 'main',
         'column': {'name': '客户名称'}, 'row': 'current'}]}],
}


class _Catalog:
    def __init__(self):
        self.files = {1: {'id': 1, 'state': 'to_extract', 'name': 'a.pdf',
                        'sha256': 'a' * 64, 'params_json': {}},
                      2: {'id': 2, 'state': 'to_extract', 'name': 'b.pdf',
                          'sha256': 'b' * 64, 'params_json': {}}}
        # 规则 7 携带旧版 spec_version/extraction_mode 键，验证存量 JSON 仍可读。
        legacy = copy.deepcopy(_RULE_SPEC)
        legacy['spec_version'] = 3
        legacy['extraction_mode'] = 'intelligent'
        self.rules = {
            7: {'id': 7, 'name': '规则A',
                'output_schema_json': {'fields': [{'name': '客户名称'}]},
                'extraction_spec_json': legacy},
            8: {'id': 8, 'name': '规则B',
                'output_schema_json': {'fields': [{'name': '客户名称'}]},
                'extraction_spec_json': copy.deepcopy(_RULE_SPEC)},
        }
        self.results = {}
        self.next_ids = {7: 31, 8: 32}
        self.states = []
        self.finished = []
        self.record_counts = {}

    def get_file(self, doc_id):
        return self.files.get(doc_id)

    def get_rule(self, rule_id):
        return self.rules.get(rule_id)

    def list_extract_results(self, doc_id, rule_id=None):
        return [r for r in self.results.values()
                if r['doc_id'] == doc_id
                and (rule_id is None or r['rule_id'] == rule_id)]

    def get_extract_result(self, result_id):
        return self.results.get(result_id)

    def ensure_extract_result(self, doc_id, rule_id, snapshot, status='running', **kwargs):
        result_id = self.next_ids[rule_id]
        self.results[result_id] = {
            'id': result_id, 'doc_id': doc_id, 'rule_id': rule_id,
            'rule_snapshot_json': copy.deepcopy(snapshot), 'status': status,
            'record_count': 0, **kwargs,
        }
        return result_id

    def save_execution_snapshots(self, result_id, **kwargs):
        self.results[result_id].update(kwargs)

    def finish_extract_result(self, result_id, status='ready', error=None):
        self.finished.append((result_id, status, error))
        self.results[result_id]['status'] = status
        if status == 'ready':
            self.results[result_id]['record_count'] = self.record_counts.get(
                result_id, 0)

    def set_state(self, doc_id, state, error=None):
        self.states.append((doc_id, state, error))
        self.files[doc_id]['state'] = state


class _ContentDB:
    def __init__(self, catalog):
        self.records = {}
        self.saved = []
        self.catalog = catalog

    def gate_counts(self, result_id):
        return {'records_n': len(self.records.get(result_id, []))}

    def save_records(self, result_id, records, **kwargs):
        self.saved.append((result_id, copy.deepcopy(records)))
        self.records[result_id] = copy.deepcopy(records)
        self.catalog.record_counts[result_id] = len(records)
        return len(records)

    def get_records(self, result_id):
        records = self.records.get(result_id, [])
        return {'doc_id': 1, 'extract_result_id': result_id,
                'records': copy.deepcopy(records),
                'files': [{'records': copy.deepcopy(records)}]}


class _Content:
    def get_extract(self, doc_id):
        return {'pages': [{'index': 1, 'space': 'source',
                           'plain_text': '信用代码 91310115MA1K3PQ45X',
                           'texts': [{'text': '信用代码 91310115MA1K3PQ45X',
                                      'box': [[1, 1], [50, 1], [50, 9], [1, 9]]}],
                           'tables': [{'headers': ['客户名称'], 'rows': [['客户甲']],
                                       'cells': [['客户名称'], [[1, 1, 50, 20]]],
                                       'coord': {'space': 'source'}}]}],
                'stitched_tables': []}


class ServiceUnifiedDispatchTest(unittest.TestCase):
    def setUp(self):
        self.catalog = _Catalog()
        self.content_db = _ContentDB(self.catalog)
        self.mods = {'store.catalog': self.catalog,
                     'store.content_db': self.content_db,
                     'store.content': _Content(),
                     'collect': collect, 'store.errors': errors}
        self.load = patch.object(service, '_load', side_effect=lambda n: self.mods[n])
        self.load.start()
        self.addCleanup(self.load.stop)
        self.state = patch.dict(service.STATE, {'running': False})
        self.state.start()
        self.addCleanup(self.state.stop)

    def test_legacy_keys_in_saved_spec_do_not_change_execution_path(self):
        doc = _Content().get_extract(1)
        document_map = build_document_map(doc)
        route = service.route_for_execution(
            doc, self.catalog.rules[7], document_map)
        self.assertFalse(route.get('needs_clarification'))
        result = service.run_extract(1, rule_id=7)
        self.assertEqual(31, result['extract_result_id'])
        self.assertEqual({'客户名称': '客户甲'},
                         self.content_db.records[31][0]['values'])

    def test_saved_table_selector_routes_without_natural_language_prompt(self):
        self.catalog.rules[8]['extraction_spec_json']['tables'] = [{
            'ref': 'main', 'role': 'record_source', 'unique': True,
            'match': {'all': [{'header_contains': '客户名称'}]},
        }]
        from c1_structure.agent.gate import execute_plan
        from c1_structure.agent.planners import build_extraction_plan
        doc = _Content().get_extract(1)
        document_map = build_document_map(doc)
        route = service.route_for_execution(
            doc, self.catalog.rules[8], document_map)
        plan = build_extraction_plan(
            doc, '', route, document_map,
            self.catalog.rules[8]['extraction_spec_json'])
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual([{'source_id': 'p1:t1', 'kind': 'table',
                           'role': 'record_source'}], route['targets'])
        self.assertEqual('passed', gate['status'])
        self.assertEqual({'客户名称': '客户甲'}, records[0]['values'])

    def test_run_extract_saves_records_and_marks_to_review(self):
        result = service.run_extract(1, rule_id=7)
        self.assertEqual({'ok': True, 'doc_id': 1, 'rule_id': 7,
                          'extract_result_id': 31, 'records_n': 1}, result)
        self.assertEqual((1, 'to_review', None), self.catalog.states[-1])
        self.assertEqual('ready', self.catalog.results[31]['status'])

    def test_rerun_uses_result_snapshot_after_rule_changes(self):
        service.run_extract(1, rule_id=7)
        self.catalog.rules[7]['extraction_spec_json']['fields'] = [
            {'target': '已变更字段'}]
        with patch.object(service, 'resolve_rule',
                          wraps=service.resolve_rule) as resolve:
            result = service.run_extract(1, force=True, extract_result_id=31)
        resolve.assert_not_called()
        self.assertEqual(31, result['extract_result_id'])
        snapshot_fields = self.catalog.results[31][
            'rule_snapshot_json']['extraction_spec']['fields']
        self.assertEqual('客户名称', snapshot_fields[0]['target'])
        self.assertEqual({'客户名称': '客户甲'},
                         self.content_db.records[31][0]['values'])

    def test_rerun_rejects_changed_parse_fingerprint(self):
        service.run_extract(1, rule_id=7)
        self.catalog.files[1]['sha256'] = 'c' * 64
        with self.assertRaises(errors.Conflict):
            service.run_extract(1, force=True, extract_result_id=31)
        self.assertEqual(1, len(self.content_db.saved))
        self.assertEqual('ready', self.catalog.results[31]['status'])

    def test_force_rerun_one_result_does_not_touch_other_result(self):
        service.run_extract(1, rule_id=7)
        service.run_extract(1, rule_id=8)
        other = copy.deepcopy(self.content_db.records[32])
        service.run_extract(1, force=True, extract_result_id=31)
        self.assertEqual(other, self.content_db.records[32])
        self.assertEqual([31, 32, 31],
                         [result_id for result_id, _ in self.content_db.saved])
        self.assertEqual(2, len(self.catalog.results))

    def test_existing_result_requires_force(self):
        service.run_extract(1, rule_id=7)
        with self.assertRaises(errors.Conflict):
            service.run_extract(1, rule_id=7)
        self.assertEqual(1, len(self.content_db.saved))

    def test_loaded_document_cannot_be_reextracted(self):
        service.run_extract(1, rule_id=7)
        self.catalog.files[1]['state'] = 'loaded'
        with self.assertRaises(errors.BadRequest):
            service.run_extract(1, force=True, extract_result_id=31)
        self.assertEqual(1, len(self.content_db.saved))

    def test_result_id_cannot_cross_document_or_rule(self):
        service.run_extract(1, rule_id=7)
        cases = [(2, {'extract_result_id': 31}, errors.NotFound),
                 (1, {'rule_id': 8, 'extract_result_id': 31}, errors.BadRequest)]
        for doc_id, kwargs, expected in cases:
            with self.subTest(doc_id=doc_id, kwargs=kwargs):
                with self.assertRaises(expected):
                    service.run_extract(doc_id, **kwargs)
        self.assertEqual(1, len(self.content_db.saved))

    def test_failed_rerun_preserves_previous_records(self):
        service.run_extract(1, rule_id=7)
        before = copy.deepcopy(self.content_db.records[31])
        with patch('c1_structure.agent.validate.dry_run', return_value={
                'error': '抽取失败', 'records': [], 'field_hits': {},
                'anchor_coverage': 0.0}):
            with self.assertRaises(errors.BadRequest):
                service.run_extract(1, force=True, extract_result_id=31)
        self.assertEqual(before, self.content_db.records[31])
        self.assertEqual('failed', self.catalog.finished[-1][1])
        self.assertIn('抽取失败', self.catalog.finished[-1][2])

    def test_content_module_only_owns_parse_artifact_boundary(self):
        self.assertTrue(callable(content.get_extract))
        self.assertTrue(callable(content.save_extract))
        self.assertFalse(hasattr(content, 'get_records'))
        self.assertFalse(hasattr(content, 'save_records'))


if __name__ == '__main__':
    unittest.main()
