"""LLM 规则复用判定与 generate_rule 接入测试。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure.agent import rule_reuse_llm, rule_author
from c1_structure.agent.rule_plan import plan_from_rule
from c1_structure.agent.document_map import build_document_map
from tests.test_rule_plan import _equity_doc, _equity_rule, _license_doc


def _rule_row(rule_id=12, description='合并股东权益变动表期间数据抽取'):
    spec = _equity_rule()
    return {'id': rule_id, 'name': '权益变动表期间抽取',
            'description': description, 'extraction_spec_json': spec,
            'output_schema_json': {'fields': [
                {'name': '项目'}, {'name': '股本'}, {'name': '资本公积'}]}}


class RuleReuseLLMTest(unittest.TestCase):
    def test_recall_finds_similar_rule(self):
        rules = [_rule_row(),
                 {'id': 99, 'name': '营业执照', 'description': '抽取信用代码',
                  'extraction_spec_json': {}, 'output_schema_json': {}}]
        found = rule_reuse_llm.recall('合并股东权益变动表期间数据', rules)
        self.assertEqual([r['rule_id'] for r in found], [12])

    def test_decide_reuse_hit(self):
        rows = [_rule_row()]
        cands = rule_reuse_llm.recall('合并股东权益变动表期间数据', rows)
        def fake(prompt):
            return {'reuse': True, 'rule_id': 12, 'reason': '同表不同期间',
                    'parameter_overrides': {
                        'records.row_filter.period': {
                            'start': '2024-01-01', 'end': '2024-06-30'}}}
        dec = rule_reuse_llm.decide_reuse('x', {}, cands, llm_fn=fake)
        self.assertTrue(dec['reuse'])
        self.assertEqual(dec['rule_id'], 12)
        self.assertIn('records.row_filter.period', dec['parameter_overrides'])

    def test_decide_reuse_miss(self):
        def fake(prompt):
            return {'reuse': False, 'rule_id': None, 'reason': '口径不同'}
        dec = rule_reuse_llm.decide_reuse('x', {}, [{'rule_id': 1}], llm_fn=fake)
        self.assertFalse(dec['reuse'])
        self.assertEqual(dec['parameter_overrides'], {})

    def test_stub_is_conservative(self):
        dec = rule_reuse_llm.decide_reuse('x', {}, [{'rule_id': 1}])
        self.assertFalse(dec['reuse'])

    def test_generate_rule_reuses_existing_rule(self):
        doc = _equity_doc()
        rows = [_rule_row()]
        def fake_reuse(prompt):
            return {'reuse': True, 'rule_id': 12, 'reason': '同表不同期间',
                    'parameter_overrides': {}}
        result = rule_author.generate_rule(
            doc, user_prompt='抽取合并股东权益变动表2024上半年数据',
            rules=rows, reuse_llm_fn=fake_reuse)
        self.assertTrue(result.as_dict()['_agent_meta']['reuse'])
        self.assertEqual(result.as_dict()['_agent_meta']['reused_rule_id'], 12)
        self.assertTrue(result.spec['fields'])

    def test_generate_rule_without_rules_falls_back_to_new(self):
        doc = _license_doc()
        result = rule_author.generate_rule(
            doc, user_prompt='抽取统一社会信用代码')
        self.assertFalse(result.as_dict()['_agent_meta'].get('reuse', False))

    def test_apply_overrides(self):
        spec = _equity_rule()
        rule_author._apply_overrides(spec, {
            'records.row_filter.period': {'start': '2023-01-01', 'end': '2023-06-30'}})
        self.assertEqual(spec['records']['row_filter']['period']['start'], '2023-01-01')


if __name__ == '__main__':
    unittest.main()
