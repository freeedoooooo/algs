"""自然语言选表、期间计划与确定性执行回归。"""
import copy
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure.agent import rule_author, rule_reuse, semantic, validate
from c1_structure.collect_logic.engine import build_logic


def _table(headers, rows, top):
    cells = [[[ci * 100, top, ci * 100 + 90, top + 20]
              for ci in range(len(headers))]]
    for ri, _row in enumerate(rows, 1):
        cells.append([[ci * 100, top + ri * 30, ci * 100 + 90,
                       top + ri * 30 + 20] for ci in range(len(headers))])
    return {'headers': headers, 'rows': rows, 'cells': cells,
            'coord': {'space': 'source'}, 'page': None}


def _equity_doc():
    headers = ['项目', '股本', '资本公积', '股东权益合计']
    rows = [
        ['2024年1月1日余额', '100', '200', '300'],
        ['2024年1月1日至6月30日止期间增减变动额', '1', '2', '3'],
        ['2024年6月30日余额', '101', '202', '303'],
        ['2025年1月1日余额', '101', '202', '303'],
        ['2025年1月1日至6月30日止期间增减变动额', '2', '3', '5'],
        ['净利润', '1', '1', '2'],
        ['其他综合收益', '1', '2', '3'],
        ['2025年6月30日余额', '103', '206', '309'],
    ]
    pages = []
    for index, title, top in ((2, '合并股东权益变动表', 300),
                              (3, '公司股东权益变动表', 300)):
        table = _table(headers, rows, top)
        table['page'] = index
        pages.append({'index': index, 'size': [1000, 1400], 'space': 'source',
                      'texts': [{'text': title, 'score': 1.0,
                                 'box': [0, top - 60, 500, top - 30]}],
                      'tables': [table]})
    return {'file': {'name': 'equity.pdf', 'kind': 'pdf'},
            'pages': [{'index': 1, 'size': [1000, 1400], 'space': 'source',
                       'texts': [], 'tables': []}] + pages,
            'stitched_tables': []}


def _model_spec():
    return {'extraction_mode': 'complex',
            'tables': [{'ref': 't0', 'role': 'record_source', 'index': 1}],
            'records': {'strategy': 'row', 'source_ref': 't0'},
            'fields': [{'target': '项目', 'pipeline': [
                {'op': 'cell', 'source': 't0', 'column': {'index': 1}}]}]}


class SemanticPlanTest(unittest.TestCase):
    def test_requirement_extracts_scope_period_and_explicit_fields(self):
        requirement = semantic.parse_requirement(
            '合并股东权益变动表，只需要 2025 年上半年的股本、资本公积。')
        self.assertEqual(requirement['scope'], 'consolidated')
        self.assertEqual(requirement['period']['start'], '2025-01-01')
        self.assertEqual(requirement['period']['end'], '2025-06-30')
        self.assertEqual(requirement['explicit_fields'], ['股本', '资本公积'])

    def test_requirement_extracts_fields_after_table_name(self):
        requirement = semantic.parse_requirement('提取股东权益变动表中的股本和资本公积')
        self.assertEqual(requirement['target'], '股东权益变动表')
        self.assertEqual(requirement['explicit_fields'], ['股本', '资本公积'])

    def test_exact_all_data_prompt_with_two_digit_year(self):
        prompt = '抽取 合并股东权益变动表 25年上半年的所有数据'
        requirement = semantic.parse_requirement(prompt)
        self.assertEqual(requirement['target'], '合并股东权益变动表')
        self.assertEqual(requirement['period']['start'], '2025-01-01')
        self.assertEqual(requirement['period']['end'], '2025-06-30')
        self.assertEqual(requirement['explicit_fields'], [])
        doc = _equity_doc()
        plan = semantic.build_plan(doc, prompt)
        self.assertFalse(plan['needs_clarification'])
        self.assertEqual(plan['selected']['page'], 2)
        records = build_logic(doc, {'extraction_spec_json': semantic.plan_to_spec(plan)})
        self.assertEqual(len(records), 5)
        self.assertEqual(records[0]['values']['项目'], '2025年1月1日余额')
        self.assertEqual(records[-1]['values']['项目'], '2025年6月30日余额')
        self.assertEqual(set(records[0]['values']), {'项目', '股本', '资本公积', '股东权益合计'})

    def test_ambiguous_scope_asks_for_clarification(self):
        matched = semantic.match_tables(
            _equity_doc(), semantic.parse_requirement(
                '股东权益变动表，只需要 2025 年上半年的数据。'))
        self.assertTrue(matched['needs_clarification'])
        self.assertIsNone(matched['selected'])
        labels = {item['scope_label'] for item in matched['candidates'][:2]}
        self.assertEqual(labels, {'合并报表', '公司单体报表'})

    def test_ocr_scope_variant_uses_raw_context_for_execution(self):
        doc = _equity_doc()
        doc['pages'][1]['texts'][0]['text'] = '合井股东权益变动表'
        plan = semantic.build_plan(
            doc, '合并股东权益变动表，只需要 2025 年上半年的数据。')
        self.assertFalse(plan['needs_clarification'])
        self.assertEqual(plan['selected']['page'], 2)
        self.assertIn('合井股东权益变动表', [
            rule.get('context_contains')
            for rule in plan['table_selector']['match']['all']
        ])
        records = build_logic(doc, {
            'extraction_spec_json': semantic.plan_to_spec(plan)})
        self.assertEqual(len(records), 5)

    def test_scoped_plans_execute_only_the_requested_period(self):
        doc = _equity_doc()
        cases = [
            ('合并股东权益变动表，只需要 2025 年上半年的数据。', 2, 5),
            ('母公司股东权益变动表，只需要 2025 年上半年的数据。', 3, 5),
        ]
        for prompt, page, count in cases:
            with self.subTest(prompt=prompt):
                plan = semantic.build_plan(doc, prompt)
                self.assertFalse(plan['needs_clarification'])
                self.assertEqual(plan['selected']['page'], page)
                spec = semantic.plan_to_spec(plan)
                diagnostics = {}
                records = build_logic(doc, {'extraction_spec_json': spec},
                                      diagnostics=diagnostics)
                self.assertEqual(len(records), count)
                self.assertEqual(records[0]['values']['项目'], '2025年1月1日余额')
                self.assertEqual(records[-1]['values']['项目'], '2025年6月30日余额')
                self.assertFalse(any('2024' in str(rec['values'].get('项目'))
                                     for rec in records))
                self.assertEqual(diagnostics['row_selection'][0]['page'], page)
                self.assertEqual(diagnostics['row_selection'][0]['selected_rows'],
                                 count)

    def test_selected_ref_disambiguates_without_changing_prompt(self):
        plan = semantic.build_plan(
            _equity_doc(), '股东权益变动表，只需要 2025 年上半年的数据。',
            selected_ref='t2')
        self.assertFalse(plan['needs_clarification'])
        self.assertEqual(plan['selected']['page'], 3)
        self.assertTrue(plan['table_selector']['unique'])
        records = build_logic(_equity_doc(), {
            'extraction_spec_json': semantic.plan_to_spec(plan)})
        self.assertEqual(len(records), 5)
        self.assertEqual(records[0]['lineage']['项目'][0]['page'], 3)

    def test_apply_plan_remaps_model_record_source_and_keeps_extra_tables(self):
        spec = _model_spec()
        spec['tables'].append({'ref': 'detail', 'index': 1})
        spec['fields'].append({'target': '金额', 'pipeline': [
            {'op': 'cell', 'source': 'detail', 'column': {'index': 1}}]})
        original = copy.deepcopy(spec)
        plan = semantic.build_plan(
            _equity_doc(), '合并股东权益变动表，只需要 2025 年上半年的数据。')
        applied = semantic.apply_plan_to_spec(spec, plan)
        self.assertEqual(spec, original)
        self.assertEqual(applied['tables'][0]['ref'], 'main')
        self.assertEqual(applied['tables'][1]['ref'], 'detail')
        fields = {field['target']: field for field in applied['fields']}
        self.assertEqual(fields['项目']['pipeline'][0]['source'], 'main')
        self.assertEqual(fields['金额']['pipeline'][0]['source'], 'detail')

    def test_business_date_table_compiles_to_where_filter(self):
        table = _table(['日期', '金额'], [
            ['2024-12-31', '1'], ['2025-02-01', '2'],
            ['2025-06-30', '3'], ['2026-01-01', '4'],
        ], 100)
        doc = {'pages': [{'index': 1, 'size': [1000, 1000], 'space': 'source',
                          'texts': [{'text': '业务明细表',
                                     'box': [0, 20, 300, 40]}],
                          'tables': [table]}], 'stitched_tables': []}
        plan = semantic.build_plan(doc, '业务明细表，只需要 2025 年上半年的数据。')
        self.assertFalse(plan['needs_clarification'])
        self.assertEqual(plan['row_filter']['where'][0]['op'], 'date_between')
        records = build_logic(doc, {
            'extraction_spec_json': semantic.plan_to_spec(plan)})
        self.assertEqual([rec['values']['金额'] for rec in records], ['2', '3'])

    def test_period_columns_are_selected_without_row_filter(self):
        table = _table(['项目', '2024年1月1日至6月30日止期间',
                        '2025年1月1日至6月30日止期间'], [
                            ['收入', '100', '120'], ['成本', '60', '70']], 100)
        doc = {'pages': [{'index': 1, 'size': [1000, 1000], 'space': 'source',
                          'texts': [{'text': '利润表', 'box': [0, 20, 300, 40]}],
                          'tables': [table]}], 'stitched_tables': []}
        plan = semantic.build_plan(doc, '利润表，只需要 2025 年上半年的数据。')
        self.assertFalse(plan['needs_clarification'])
        self.assertIsNone(plan['row_filter'])
        self.assertEqual(len(plan['fields']), 2)
        records = build_logic(doc, {
            'extraction_spec_json': semantic.plan_to_spec(plan)})
        self.assertEqual(records[0]['values']['项目'], '收入')
        self.assertEqual(records[0]['values']['2025年1月1日至6月30日止期间'], '120')
        self.assertNotIn('2024年1月1日至6月30日止期间', records[0]['values'])

    def test_model_fields_cannot_add_an_unrequested_period_column(self):
        table = _table(['项目', '2024年1月1日至6月30日止期间',
                        '2025年1月1日至6月30日止期间'], [
                            ['收入', '100', '120']], 100)
        doc = {'pages': [{'index': 1, 'size': [1000, 1000], 'space': 'source',
                          'texts': [{'text': '利润表', 'box': [0, 20, 300, 40]}],
                          'tables': [table]}], 'stitched_tables': []}
        plan = semantic.build_plan(doc, '利润表，只需要 2025 年上半年的数据。')
        spec = {'extraction_mode': 'complex',
                'tables': [{'ref': 'main', 'index': 1}],
                'records': {'strategy': 'row', 'source_ref': 'main'},
                'fields': [{'target': header, 'pipeline': [
                    {'op': 'cell', 'source': 'main', 'column': {'index': index}}]}
                    for index, header in enumerate(table['headers'])]}
        applied = semantic.apply_plan_to_spec(spec, plan)
        records = build_logic(doc, {'extraction_spec_json': applied})
        self.assertNotIn('2024年1月1日至6月30日止期间', records[0]['values'])
        self.assertEqual(records[0]['values']['2025年1月1日至6月30日止期间'], '120')

    def test_missing_period_evidence_does_not_extract_everything(self):
        table = _table(['项目', '金额'], [['收入', '100']], 100)
        doc = {'pages': [{'index': 1, 'size': [1000, 1000], 'space': 'source',
                          'texts': [{'text': '收入表', 'box': [0, 20, 300, 40]}],
                          'tables': [table]}], 'stitched_tables': []}
        plan = semantic.build_plan(doc, '收入表，只需要 2025 年上半年的数据。')
        self.assertTrue(plan['needs_clarification'])
        self.assertIsNone(semantic.plan_to_spec(plan))

    def test_unmatched_explicit_field_requires_clarification(self):
        plan = semantic.build_plan(
            _equity_doc(), '合并股东权益变动表，只需要 2025 年上半年的净利润。')
        self.assertTrue(plan['needs_clarification'])
        self.assertIn('净利润', plan['question'])


class ValidationTest(unittest.TestCase):
    def _spec(self, row_filter):
        return {'extraction_mode': 'complex',
                'tables': [{'ref': 'main', 'unique': True}],
                'records': {'strategy': 'row', 'source_ref': 'main',
                            'row_filter': row_filter},
                'fields': [{'target': '项目', 'pipeline': [
                    {'op': 'cell', 'source': 'main', 'column': {'index': 1}}]}]}

    def test_invalid_row_filters_are_rejected(self):
        cases = [
            'bad',
            {'kind': 'unknown'},
            {'period': {'start': '2025-02-30'}},
            {'period': {'start': '2025-07-01', 'end': '2025-06-30'}},
            {'where': {}},
            {'where': [{'column': {'index': 1}, 'op': 'unknown'}]},
            {'where': [{'column': [0], 'op': 'eq', 'value': 'x'}]},
            {'where': [{'column': {'index': 1}, 'op': 'date_between',
                        'start': '2025-07-01', 'end': '2025-06-30'}]},
        ]
        for row_filter in cases:
            with self.subTest(row_filter=row_filter):
                self.assertTrue(validate.validate_spec(self._spec(row_filter)))

    def test_valid_row_filter_and_unique_selector_pass(self):
        spec = self._spec({'where': [
            {'column': {'index': 1}, 'op': 'date_between',
             'start': '2025-01-01', 'end': '2025-06-30'}]})
        self.assertEqual(validate.validate_spec(spec), [])


class RuleIntegrationTest(unittest.TestCase):
    def test_clarification_returns_before_calling_llm(self):
        llm_fn = mock.Mock()
        result = rule_author.generate_rule(
            _equity_doc(), user_prompt='股东权益变动表，只需要 2025 年上半年的数据。',
            llm_fn=llm_fn)
        self.assertTrue(result.diagnostics['needs_clarification'])
        self.assertIsNone(result.spec)
        llm_fn.assert_not_called()

    def test_selected_ref_generation_cannot_bypass_plan(self):
        result = rule_author.generate_rule(
            _equity_doc(), user_prompt='股东权益变动表，只需要 2025 年上半年的数据。',
            selected_ref='t2', llm_fn=lambda _prompt, _conf: _model_spec())
        self.assertFalse(result.diagnostics['needs_clarification'])
        self.assertEqual(result.spec['tables'][0]['ref'], 'main')
        self.assertTrue(result.spec['tables'][0]['unique'])
        self.assertEqual(result.spec['fields'][0]['pipeline'][0]['source'], 'main')
        self.assertEqual(result.diagnostics['records_n'], 5)
        self.assertEqual(result.diagnostics['row_selection'][0]['page'], 3)

    def test_rule_reuse_does_not_silently_choose_an_ambiguous_scope(self):
        doc = _equity_doc()
        plan = semantic.build_plan(
            doc, '合并股东权益变动表，只需要 2025 年上半年的数据。')
        spec = semantic.plan_to_spec(plan)
        spec['fields'] = [{'target': '项目', 'pipeline': [
            {'op': 'cell', 'column': {'index': 1}}]}]
        rule = {'id': 1, 'description': '股东权益变动表项目，只需要 2025 年上半年数据',
                'output_schema_json': {'fields': [{'name': '项目'}]},
                'extraction_spec_json': spec}
        candidate = rule_reuse.best_candidate(
            '股东权益变动表项目，只需要 2025 年上半年数据', [rule], doc,
            output_fields=['项目'])
        self.assertIsNone(candidate)


if __name__ == '__main__':
    unittest.main()
