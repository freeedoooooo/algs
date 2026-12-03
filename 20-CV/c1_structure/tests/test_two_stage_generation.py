"""P1：两阶段生成（plan → build）——规划先行、注入阶段2、失败可降级。"""
import unittest

from c1_structure.agent import context, rule_author
from c1_structure.agent.prompts import rule_plan_author


def _doc():
    return {'file': {'name': 't.csv', 'kind': 'csv'},
            'pages': [{'index': 1, 'space': 'source',
                       'texts': [{'text': '公司股东权益变动表',
                                  'box': [[0, 0], [200, 10]]}],
                       'tables': [{'headers': ['项目', '股本', '资本公积'],
                                   'rows': [['本年', '100', '200']],
                                   'cells': [[[0, 100, 100, 110],
                                              [100, 100, 200, 110],
                                              [200, 100, 300, 110]]],
                                   'page': 1,
                                   'coord': {'space': 'source'}}]}],
            'stitched_tables': []}


def _plan(source='p1:t1'):
    return {'source_table': source, 'task_shape': 'table_records',
            'strategy': 'row', 'row_filter': None,
            'fields': [{'target': '股本', 'description': '本年股本'},
                       {'target': '资本公积', 'description': '本年资本公积'}]}


def _spec():
    items = []
    for name in ('股本', '资本公积'):
        items.append({'target': name, 'type': 'number',
                      'pipeline': [{'op': 'cell', 'source': 't0',
                                    'column': {'name': name}}]})
    return {'extraction_mode': 'complex',
            'tables': [{'ref': 't0', 'role': 'record_source', 'index': 1}],
            'records': {'strategy': 'row', 'source_ref': 't0'},
            'fields': items}


class PlanStageTest(unittest.TestCase):
    def test_render_has_tables_and_query_without_pipeline(self):
        ctx = context.doc_to_context(_doc(), query='公司股东权益变动表')
        text = rule_plan_author.render(ctx, '抽取公司股东权益变动表股本')
        self.assertIn('公司股东权益变动表股本', text)
        self.assertIn('p1:t1', text)
        self.assertIn('source_table', text)
        self.assertIn('不要 pipeline', text)
        self.assertIn('JSON 契约', text)

    def test_parse_plan_valid_and_invalid(self):
        self.assertIsNotNone(rule_plan_author.parse_plan(_plan()))
        self.assertIsNone(rule_plan_author.parse_plan({'fields': []}))
        self.assertIsNone(rule_plan_author.parse_plan(
            dict(_plan(), task_shape='unknown')))
        self.assertIsNone(rule_plan_author.parse_plan('not a dict'))

    def test_plan_fields_keep_target_only(self):
        plan = rule_plan_author.parse_plan(
            dict(_plan(), fields=[{'target': '股本', 'pipeline': []}, '资本公积']))
        self.assertEqual([f['target'] for f in plan['fields']],
                         ['股本', '资本公积'])


class TwoStageFlowTest(unittest.TestCase):
    def test_two_llm_calls_and_plan_injected_into_stage2(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            if isinstance(spec, dict) and spec.get('schema') == rule_plan_author.PLAN_SCHEMA:
                return _plan()
            return _spec()

        result = rule_author.generate_rule(
            _doc(), user_prompt='抽取公司股东权益变动表股本', llm_fn=llm_fn)
        self.assertEqual(len(calls), 2)
        self.assertIn('p1:t1', calls[1][0])
        self.assertIn('已完成的规划', calls[1][0])
        self.assertTrue(result.meta.get('two_stage'))
        self.assertEqual(result.meta['plan']['source_table'], 'p1:t1')

    def test_invalid_plan_falls_back_to_single_stage(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            if isinstance(spec, dict) and spec.get('schema') == rule_plan_author.PLAN_SCHEMA:
                return {'fields': []}  # 非法 plan
            return _spec()

        result = rule_author.generate_rule(
            _doc(), user_prompt='抽取股本', llm_fn=llm_fn)
        self.assertEqual(len(calls), 2)  # 仍旧两次（规划调用失败后退回）
        self.assertFalse(result.meta.get('two_stage'))

    def test_multiple_rules_skips_plan(self):
        payload = {'rules': [{'name': 'r1', 'spec': _spec()}]}
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            return payload

        rule_author.generate_rule(
            _doc(), user_prompt='抽取股本', llm_fn=llm_fn, multiple_rules=True)
        self.assertEqual(len(calls), 1, '多规则模式不应触发阶段1')
        for _prompt, spec in calls:
            self.assertNotEqual(
                (spec or {}).get('schema'), rule_plan_author.PLAN_SCHEMA)

    def test_precise_mode_skips_plan(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            return _spec()

        rule_author.generate_rule(
            _doc(), fields=[{'target': '股本'}], llm_fn=llm_fn)
        self.assertEqual(len(calls), 1)


if __name__ == '__main__':
    unittest.main()
