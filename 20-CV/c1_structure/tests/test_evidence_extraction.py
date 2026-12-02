"""records/2 路由、计划、门禁与生成证据契约回归。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure.agent.document_map import build_document_map
from c1_structure.agent.gate import execute_plan
from c1_structure.agent.generated import build_generated_result
from c1_structure.agent.planners import build_extraction_plan
from c1_structure.agent.router import route_document


def _table(headers, rows, top=100):
    cells = [[[ci * 100, top + ri * 30, ci * 100 + 90, top + ri * 30 + 20]
              for ci in range(len(headers))] for ri in range(len(rows) + 1)]
    return {'headers': headers, 'rows': rows, 'cells': cells,
            'coord': {'space': 'source'}, 'page': 2}


def _equity_doc():
    rows = [
        ['2024年1月1日余额', '100', '200'],
        ['2024年1月1日至6月30日止期间增减变动额', '1', '2'],
        ['2024年6月30日余额', '101', '202'],
        ['2025年1月1日余额', '101', '202'],
        ['2025年1月1日至6月30日止期间增减变动额', '3', '4'],
        ['2025年6月30日余额', '104', '206'],
    ]
    return {'pages': [
        {'index': 1, 'size': [1000, 1400], 'space': 'source',
         'texts': [], 'tables': []},
        {'index': 2, 'size': [1000, 1400], 'space': 'source',
         'plain_text': '合并股东权益变动表',
         'texts': [{'text': '合并股东权益变动表', 'box': [0, 40, 500, 70]}],
         'tables': [_table(['项目', '股本', '资本公积'], rows)]},
    ], 'stitched_tables': []}


def _license_doc():
    pages = []
    for page in range(1, 6):
        lines = ['企业名称：示例企业{}'.format(page)]
        if page == 1:
            lines.append('统一社会信用代码')
            lines.append('91310000EXAMPLE{}'.format(page))
        boxes = [[0, 100 + i * 30, 500, 125 + i * 30] for i in range(len(lines))]
        pages.append({'index': page, 'size': [1000, 1400], 'space': 'source',
                      'plain_text': '\n'.join(lines),
                      'texts': [{'text': text, 'box': box}
                                for text, box in zip(lines, boxes)],
                      'tables': []})
    return {'pages': pages, 'stitched_tables': []}


class EvidenceExtractionTest(unittest.TestCase):
    def test_catalog_exports_execution_snapshot_writer(self):
        from c1_structure.store import catalog
        from c1_structure.store.catalog.results import save_execution_snapshots
        self.assertIs(save_execution_snapshots, catalog.save_execution_snapshots)

    def test_document_map_ids_and_fingerprint_are_stable(self):
        doc = _equity_doc()
        first = build_document_map(doc, source_sha256='a' * 64)
        second = build_document_map(dict(doc, elapsed=99), source_sha256='a' * 64)
        self.assertEqual(first.fingerprint, second.fingerprint)
        anchor = first.anchor('p2:t1:r2:c2')
        self.assertEqual(anchor['source_id'], 'p2:t1:r2:c2')
        self.assertEqual(anchor['page'], 2)
        self.assertEqual(anchor['bbox'], [100, 160, 190, 180])
        with self.assertRaises(ValueError):
            first.anchor('p2:t0:r2:c2')

    def test_equity_period_plan_extracts_only_requested_year(self):
        doc = _equity_doc()
        document_map = build_document_map(doc)
        prompt = '抽取 合并股东权益变动表 2024年上半年的所有数据'
        route = route_document(doc, prompt, document_map)
        plan = build_extraction_plan(doc, prompt, route, document_map)
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual(gate['status'], 'passed')
        self.assertEqual(len(records), 3)
        self.assertEqual([record['index'] for record in records], [1, 2, 3])
        self.assertTrue(all('2024' in record['values']['项目'] for record in records))
        self.assertTrue(all(record['record_kind'] == 'table_row' for record in records))
        self.assertEqual(records[0]['lineage']['股本'][0]['source_id'], 'p2:t1:r1:c2')

    def test_missing_period_blocks_instead_of_returning_other_year(self):
        doc = _equity_doc()
        document_map = build_document_map(doc)
        prompt = '抽取 合并股东权益变动表 2023年上半年的所有数据'
        route = route_document(doc, prompt, document_map)
        plan = build_extraction_plan(doc, prompt, route, document_map)
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual(gate['status'], 'blocked')
        self.assertIn('period_not_found', gate['blocking_errors'])
        self.assertEqual(records, [])

    def test_scanned_page_context_uses_ocr_lines_for_routing(self):
        doc = _equity_doc()
        doc['pages'][1]['plain_text'] = ''
        document_map = build_document_map(doc)
        route = route_document(
            doc, '抽取合并股东权益变动表2024年上半年的所有数据', document_map)
        self.assertEqual('p2:t1', route['targets'][0]['source_id'])
        self.assertIn('合并股东权益变动表', document_map.regions[1]['text'])

    def test_complete_multi_page_forms_route_to_repeated_forms_with_dual_anchors(self):
        doc = _license_doc()
        for page in doc['pages'][1:]:
            page['texts'].extend([
                {'text': '统一社会信用代码',
                 'box': [0, 190, 500, 215]},
                {'text': '91310000EXAMPLE{}'.format(page['index']),
                 'box': [0, 220, 500, 245]},
            ])
            page['plain_text'] = '\n'.join(item['text'] for item in page['texts'])
        document_map = build_document_map(doc)
        prompt = '抽取其中的 社会信用代码 、 企业名称'
        route = route_document(doc, prompt, document_map)
        self.assertEqual(route['task_shape'], 'repeated_forms')
        plan = build_extraction_plan(doc, prompt, route, document_map)
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual(gate['status'], 'passed')
        self.assertEqual(len(records), 5)
        self.assertEqual(records[0]['values']['社会信用代码'], '91310000EXAMPLE1')
        anchors = records[0]['lineage']['社会信用代码']
        self.assertEqual([anchor['anchor_role'] for anchor in anchors], ['value', 'label'])
        self.assertEqual(anchors[0]['source_id'], 'p1:l3')
        self.assertEqual(records[1]['values']['企业名称'], '示例企业2')

    def test_credit_code_wording_uses_fuzzy_label_matching(self):
        doc = _license_doc()
        document_map = build_document_map(doc)
        prompt = '抽取其中的社会信用编码'
        route = route_document(doc, prompt, document_map)
        self.assertEqual(route['task_shape'], 'field_form')
        self.assertEqual(route['field_labels'], ['社会信用代码'])
        plan = build_extraction_plan(doc, prompt, route, document_map)
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual(gate['status'], 'passed')
        self.assertEqual(records[0]['values']['社会信用代码'], '91310000EXAMPLE1')

    def test_unlisted_field_label_uses_generic_ocr_matching(self):
        doc = {'pages': [{'index': 1, 'size': [1000, 1400], 'space': 'source',
                          'plain_text': '注册资本：1000万元',
                          'texts': [{'text': '注册资本：1000万元',
                                     'box': [0, 100, 500, 130]}],
                          'tables': []}], 'stitched_tables': []}
        document_map = build_document_map(doc)
        prompt = '抽取其中的注册资本'
        route = route_document(doc, prompt, document_map)
        self.assertEqual(route['task_shape'], 'field_form')
        self.assertEqual(route['field_labels'], ['注册资本'])
        plan = build_extraction_plan(doc, prompt, route, document_map)
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual(gate['status'], 'passed')
        self.assertEqual(records[0]['values']['注册资本'], '1000万元')

    def test_multi_page_split_form_fields_require_instance_clarification(self):
        doc = _license_doc()
        document_map = build_document_map(doc)
        prompt = '抽取其中的社会信用代码、企业名称'
        route = route_document(doc, prompt, document_map)
        self.assertTrue(route['needs_clarification'])
        plan = build_extraction_plan(doc, prompt, route, document_map)
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual([], records)
        self.assertEqual('clarification_required', gate['status'])
        self.assertEqual(['field_form', 'repeated_forms'],
                         [item['task_shape'] for item in route['candidates']])

    def test_smart_evidence_uses_execution_fingerprint(self):
        from c1_structure import config, smart_extract
        doc = _license_doc()
        document_map = build_document_map(doc, source_sha256='a' * 64)
        old = config.SMART_STUB
        config.SMART_STUB = False
        try:
            records = smart_extract.build_smart(
                doc, {'extraction_spec_json': {'fields': [
                    {'target': '企业名称'}]}},
                llm=lambda *_: {'fields': [{'target': '企业名称', 'value': '示例企业1',
                                           'evidence': '企业名称：示例企业1'}]},
                document_map=document_map)
        finally:
            config.SMART_STUB = old
        self.assertEqual(document_map.fingerprint,
                         records[0]['lineage']['企业名称'][0]['parse_fingerprint'])

    def test_table_header_does_not_pose_as_form_field(self):
        doc = _license_doc()
        doc['pages'][0]['tables'] = [_table(['统一社会信用代码'], [['x']])]
        doc['pages'][0]['texts'][1]['box'] = [0, 100, 90, 125]
        document_map = build_document_map(doc)
        route = route_document(doc, '抽取社会信用代码', document_map)
        self.assertEqual('table_records', route['task_shape'])
        self.assertEqual(['p1:t1'], [target['source_id'] for target in route['targets']])

    def test_kv_planner_uses_right_neighbor_for_rotated_scan(self):
        doc = {'pages': [{'index': 1, 'size': [1000, 1400], 'space': 'source',
                          'tables': [], 'texts': [
                              {'text': '统一社会信用代码',
                               'box': [[0, 100], [200, 100], [200, 130], [0, 130]]},
                              {'text': '91310000EXAMPLE1',
                               'box': [[220, 100], [400, 100], [400, 130], [220, 130]]},
                          ]}], 'stitched_tables': []}
        document_map = build_document_map(doc)
        route = route_document(doc, '抽取社会信用代码', document_map)
        plan = build_extraction_plan(doc, '抽取社会信用代码', route, document_map)
        self.assertEqual('right', plan['fields'][0]['pipeline'][0]['value']['direction'])
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual('passed', gate['status'])
        self.assertEqual('91310000EXAMPLE1', records[0]['values']['社会信用代码'])

    def test_missing_requested_field_warns_instead_of_silent_success(self):
        doc = {'pages': [{'index': 1, 'size': [1000, 1400], 'space': 'source',
                          'tables': [], 'texts': [
                              {'text': '社会信用代码：91310000EXAMPLE1',
                               'box': [[0, 100], [500, 100], [500, 130], [0, 130]]},
                          ]}], 'stitched_tables': []}
        document_map = build_document_map(doc)
        route = route_document(doc, '抽取社会信用代码、企业名称', document_map)
        plan = build_extraction_plan(doc, '抽取社会信用代码、企业名称',
                                     route, document_map)
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertEqual('warning', gate['status'])
        self.assertIn('企业名称', gate['warnings'][0])
        self.assertEqual('91310000EXAMPLE1', records[0]['values']['社会信用代码'])

    def test_mixed_form_and_table_matches_require_clarification(self):
        doc = _license_doc()
        doc['pages'][0]['tables'] = [_table(['统一社会信用代码'], [['表格值']])]
        document_map = build_document_map(doc)
        route = route_document(doc, '抽取其中的统一社会信用代码', document_map)
        self.assertTrue(route['needs_clarification'])
        self.assertEqual(['field_form', 'table_records'],
                         [item['task_shape'] for item in route['candidates']])
        selected = route_document(doc, '抽取其中的统一社会信用代码', document_map,
                                  selected_source_id='p1:t1')
        self.assertEqual('table_records', selected['task_shape'])
        self.assertFalse(selected['needs_clarification'])

    def test_form_route_rejects_table_only_pipeline(self):
        doc = _license_doc()
        document_map = build_document_map(doc)
        route = route_document(doc, '抽取社会信用代码', document_map)
        spec = {'fields': [{'target': '社会信用代码', 'pipeline': [
            {'op': 'cell', 'source': 'main', 'column': {'name': '社会信用代码'},
             'row': 'current'}]}]}
        with self.assertRaisesRegex(ValueError, '表单规则不能使用表格算子'):
            build_extraction_plan(doc, '抽取社会信用代码', route, document_map, spec)

    def test_all_empty_output_is_blocked(self):
        doc = _license_doc()
        document_map = build_document_map(doc)
        prompt = '抽取社会信用代码'
        route = route_document(doc, prompt, document_map)
        spec = {'fields': [{'target': '社会信用代码', 'pipeline': [
            {'op': 'kv', 'source': 'texts', 'label': {'text': '不存在的标签'},
             'value': {'direction': 'right'}}]}]}
        plan = build_extraction_plan(doc, prompt, route, document_map, spec)
        records, gate, _ = execute_plan(doc, plan, route, document_map)
        self.assertTrue(records)
        self.assertEqual('blocked', gate['status'])
        self.assertIn('no_values_extracted', gate['blocking_errors'])

    def test_generated_result_requires_resolvable_evidence(self):
        document_map = build_document_map(_license_doc())
        result = build_generated_result(
            document_map, 'risk_summary', '示例结论',
            [{'text': '企业名称存在', 'evidence_refs': ['p1:l1']}])
        self.assertEqual(result['claims'][0]['status'], 'supported')
        self.assertEqual(result['basis']['p1:l1']['anchor_role'], 'input')
        with self.assertRaises(ValueError):
            build_generated_result(document_map, 'risk_summary', '无依据',
                                   [{'text': '猜测', 'evidence_refs': ['p9:l1']}])


if __name__ == '__main__':
    unittest.main()
