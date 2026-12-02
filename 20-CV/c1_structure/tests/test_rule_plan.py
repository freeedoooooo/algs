"""规则直驱测试：plan/route 完全由规则 JSON 决定，不经过 Python 启发式。"""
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
from c1_structure.agent.rule_plan import plan_from_rule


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


def _equity_rule():
    """规则显式声明表选择器/期间/列路径；无任何资料号/页码/样本值。"""
    return {
        'extraction_mode': 'complex', 'task_shape': 'table_records',
        'tables': [{'ref': 'main', 'role': 'record_source', 'unique': True,
                    'selector': {'header_contains': '股本'}}],
        'records': {'strategy': 'row', 'source_ref': 'main',
                    'row_filter': {'kind': 'period_block',
                                   'period': {'start': '2024-01-01', 'end': '2024-06-30'},
                                   'label_column': {'index': 1}}},
        'fields': [
            {'target': '项目', 'type': 'text',
             'pipeline': [{'op': 'cell', 'source': 'main', 'column': {'index': 1}}]},
            {'target': '股本', 'type': 'text',
             'pipeline': [{'op': 'cell', 'source': 'main', 'column': {'index': 2}}]},
            {'target': '资本公积', 'type': 'text',
             'pipeline': [{'op': 'cell', 'source': 'main', 'column': {'index': 3}}]},
        ],
    }


def _license_doc():
    pages = []
    for page in range(1, 6):
        lines = ['企业名称：示例企业{}'.format(page)]
        if page == 1:
            lines.append('统一社会信用代码')
            lines.append('91310000EXAMPLE1')
        boxes = [[0, 100 + i * 30, 500, 125 + i * 30] for i in range(len(lines))]
        pages.append({'index': page, 'size': [1000, 1400], 'space': 'source',
                      'plain_text': '\n'.join(lines),
                      'texts': [{'text': text, 'box': box}
                                for text, box in zip(lines, boxes)],
                      'tables': []})
    return {'pages': pages, 'stitched_tables': []}


def _license_rule():
    """规则显式声明 kv 标签与方向；不写样本公司名/信用代码/页码。"""
    return {
        'extraction_mode': 'complex', 'task_shape': 'field_form',
        'records': {'strategy': 'form_instances',
                    'instance_selector': {'scope': 'document', 'source_ids': ['p1:g1']}},
        'fields': [
            {'target': '企业名称', 'type': 'text',
             'pipeline': [{'op': 'kv', 'source': 'texts', 'page': 1,
                           'label': {'text': '企业名称', 'match': 'contains'},
                           'value': {'direction': 'inline'}}]},
            {'target': '统一社会信用代码', 'type': 'text',
             'pipeline': [{'op': 'kv', 'source': 'texts', 'page': 1,
                           'label': {'text': '统一社会信用代码', 'match': 'contains'},
                           'value': {'direction': 'below'}}]},
        ],
    }


class RulePlanTest(unittest.TestCase):
    def test_equity_rule_direct_extracts_only_2024(self):
        doc = _equity_doc()
        dm = build_document_map(doc)
        plan, route = plan_from_rule(doc, _equity_rule(), dm)
        self.assertFalse(route['needs_clarification'])
        self.assertEqual(route['task_shape'], 'table_records')
        self.assertEqual(route['decision_source'], ['rule_json'])
        records, gate, diag = execute_plan(doc, plan, route, dm)
        self.assertEqual(gate['status'], 'passed')
        self.assertEqual(len(records), 3)
        self.assertTrue(all('2024' in r['values']['项目'] for r in records))
        self.assertTrue(all('2025' not in r['values']['项目'] for r in records))

    def test_equity_rule_missing_period_blocks(self):
        doc = _equity_doc()
        doc['pages'][1]['tables'][0]['rows'] = [
            ['2025年1月1日余额', '101', '202'],
            ['2025年6月30日余额', '104', '206'],
        ]
        dm = build_document_map(doc)
        plan, route = plan_from_rule(doc, _equity_rule(), dm)
        records, gate, _ = execute_plan(doc, plan, route, dm)
        self.assertEqual(gate['status'], 'blocked')
        self.assertEqual(records, [])

    def test_license_rule_direct_extracts_credit_code(self):
        doc = _license_doc()
        dm = build_document_map(doc)
        plan, route = plan_from_rule(doc, _license_rule(), dm)
        self.assertFalse(route['needs_clarification'])
        self.assertEqual(route['task_shape'], 'field_form')
        records, gate, _ = execute_plan(doc, plan, route, dm)
        values = {}
        for rec in records:
            values.update(rec.get('values') or {})
        self.assertEqual(gate['status'], 'passed')
        self.assertIn('91310000EXAMPLE1', values.get('统一社会信用代码', ''))
        self.assertIn('示例企业', values.get('企业名称', ''))

    def test_rule_without_shape_requires_clarification(self):
        doc = _equity_doc()
        dm = build_document_map(doc)
        spec = _equity_rule()
        spec.pop('task_shape')
        spec['records'].pop('strategy')
        plan, route = plan_from_rule(doc, spec, dm)
        self.assertTrue(route['needs_clarification'])
        self.assertIn('task_shape', route['question'])

    def test_rule_without_fields_requires_clarification(self):
        doc = _equity_doc()
        dm = build_document_map(doc)
        spec = _equity_rule()
        spec['fields'] = []
        plan, route = plan_from_rule(doc, spec, dm)
        self.assertTrue(route['needs_clarification'])
        self.assertIn('fields', route['question'])


if __name__ == '__main__':
    unittest.main()
