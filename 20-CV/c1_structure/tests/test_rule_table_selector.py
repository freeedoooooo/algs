"""选表条件写法兼容：嵌套 selector.match 提升 + 引擎兼容 + 严格唯一命中。"""
import copy
import unittest

from c1_structure.agent import rule_plan
from c1_structure.agent.prompts import _schema, rule_author_v2
from c1_structure.collect_logic.selection import select_candidates


def _four_table_doc():
    """模拟 doc_36：4 张表，第2/3页同构（合并/公司股东权益变动表）。"""
    def table(headers, page):
        # cells 给出真实 bbox，region 过滤依赖表包围盒。
        cells = [[[100, 200 + c * 60, 150, 230 + c * 60]
                  for c in range(len(headers))]]
        return {'headers': headers, 'rows': [['x'] * len(headers)],
                'cells': cells, 'page': page,
                'coord': {'space': 'source'}}
    eq_headers = ['项目', '股本', '资本公积', '盈余公积', '股东权益合计']
    def page(index, headers):
        return {'index': index, 'space': 'source', 'size': [1000, 1000],
                'texts': [], 'tables': [table(headers, index)]}
    return {
        'pages': [
            page(1, ['目', '附注', '2025年1月1日']),
            page(2, eq_headers),
            page(3, eq_headers),
            page(4, ['公司基本情况']),
        ],
        'stitched_tables': [],
    }


_MATCH = {'all': [{'header_contains': '股东权益合计'},
                  {'header_contains': '盈余公积'}]}


class NormalizeTableSelectorsTest(unittest.TestCase):

    def test_nested_match_promoted(self):
        spec = {'tables': [{'ref': 'main', 'unique': True,
                            'selector': {'match': copy.deepcopy(_MATCH)}}]}
        repairs = rule_plan.normalize_table_selectors(spec)
        sel = spec['tables'][0]
        self.assertEqual(sel['match'], _MATCH)
        self.assertTrue(any('selector.match' in r for r in repairs))

    def test_nested_region_and_index_promoted(self):
        spec = {'tables': [{'ref': 'main', 'selector': {
            'region': {'page': 3, 'rect': [0, 0, 1, 1], 'space': 'source'},
            'index': 2}}]}
        rule_plan.normalize_table_selectors(spec)
        sel = spec['tables'][0]
        self.assertEqual(sel['region']['page'], 3)
        self.assertEqual(sel['index'], 2)

    def test_top_level_value_wins(self):
        own = {'all': [{'header_contains': '盈余公积'}]}
        spec = {'tables': [{'ref': 'main', 'match': own,
                            'selector': {'match': copy.deepcopy(_MATCH)}}]}
        rule_plan.normalize_table_selectors(spec)
        self.assertEqual(spec['tables'][0]['match'], own)

    def test_value_alias_promoted_to_source_id(self):
        spec = {'tables': [{'ref': 'main',
                            'selector': {'value': 'p2:t0'}}]}
        rule_plan.normalize_table_selectors(spec)
        self.assertEqual(spec['tables'][0]['source_id'], 'p2:t0')

    def test_no_selector_is_noop(self):
        spec = {'tables': [{'ref': 'main', 'match': copy.deepcopy(_MATCH)}]}
        self.assertEqual(rule_plan.normalize_table_selectors(spec), [])


class EngineCompatibilityTest(unittest.TestCase):

    def setUp(self):
        self.doc = _four_table_doc()

    def test_nested_match_without_region_hits_two(self):
        sel = {'ref': 'main', 'unique': True,
               'selector': {'match': copy.deepcopy(_MATCH)}}
        self.assertEqual(len(select_candidates(self.doc, sel)), 2)

    def test_nested_match_with_region_hits_one(self):
        sel = {'ref': 'main', 'unique': True,
               'selector': {'match': copy.deepcopy(_MATCH)},
               'region': {'page': 3, 'rect': [0, 0, 1, 1], 'space': 'source'}}
        self.assertEqual(len(select_candidates(self.doc, sel)), 1)

    def test_normalized_same_as_top_level(self):
        sel = {'ref': 'main', 'unique': True,
               'selector': {'match': copy.deepcopy(_MATCH),
                            'region': {'page': 2, 'rect': [0, 0, 1, 1],
                                       'space': 'source'}}}
        rule_plan.normalize_table_selectors({'tables': [sel]})
        self.assertEqual(len(select_candidates(self.doc, sel)), 1)

    def test_unique_strict_error_preserved(self):
        from c1_structure.collect_logic.engine import build_logic
        spec = {'spec_version': 2,
                'tables': [{'ref': 'main', 'unique': True,
                            'header_contains': '股东权益合计'}],
                'fields': [{'target': 'x', 'pipeline': [
                    {'op': 'cell', 'column': {'name': '股本'}}]}]}
        with self.assertRaisesRegex(ValueError, '实际 2 张'):
            build_logic(self.doc, {'extraction_spec_json': spec})


class PromptContractTest(unittest.TestCase):

    def test_prompt_version_bumped(self):
        self.assertTrue(rule_author_v2.PROMPT_VERSION.startswith('v2.'))

    def test_prompt_forbids_nested_selector(self):
        self.assertIn('禁止写成', rule_author_v2._EXTRA_RULES)
        self.assertIn('region.page', rule_author_v2._EXTRA_RULES)

    def test_schema_uses_top_level_match(self):
        self.assertIn('match', _schema.generation_schema()['tables'][0])
        self.assertNotIn('selector', _schema.generation_schema()['tables'][0])


if __name__ == '__main__':
    unittest.main()
