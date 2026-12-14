"""选表 title_* 命中 0 张时降级为 context_*（doc40 badcase，会话16）。

财报类解析产物的 table.title 常为空、表名落在正文 texts，LLM 按
title_contains 选表会 0 命中并在干跑抛「records.source_ref 未命中表」。
覆盖生成侧归一化：仅当原条件 0 命中且降级后命中表才改写 spec。
"""
import copy
import unittest

from c1_structure.agent import rule_author, rule_plan
from c1_structure.agent.prompts import rule_author_v2
from c1_structure.collect_logic.engine import build_logic
from c1_structure.collect_logic.selection import select_candidates


def _doc(title='', body='期间公司股东权益变动表'):
    """一页一表；title 控制表格标题字段，body 控制表格附近正文。"""
    cells = [[[100, 200, 160, 230], [160, 200, 220, 230]]]
    texts = ([{'text': body, 'box': [100, 120, 400, 150], 'score': 1.0}]
             if body else [])
    return {
        'pages': [{'index': 1, 'space': 'source', 'size': [1000, 1000],
                   'texts': texts,
                   'tables': [{'title': title,
                               'headers': ['项目', '股本'],
                               'rows': [['2025年余额', '389']],
                               'cells': cells, 'page': 1,
                               'coord': {'space': 'source'}}]}],
        'stitched_tables': [],
    }


def _spec(match):
    return {
        'extraction_mode': 'complex',
        'tables': [{'ref': 'main', 'role': 'record_source', 'match': match}],
        'records': {'strategy': 'row', 'source_ref': 'main'},
        'fields': [{'target': '股本', 'pipeline': [
            {'op': 'cell', 'source': 'main', 'column': {'name': '股本'}}]}],
    }


class NormalizeTitleToContextTest(unittest.TestCase):

    def test_empty_title_body_has_name_downgrades_and_hits(self):
        doc = _doc()  # title 空、正文有表名
        spec = _spec({'title_contains': '公司股东权益变动表'})
        self.assertEqual(select_candidates(doc, spec['tables'][0]), [])
        repairs = rule_plan.normalize_title_to_context(spec, doc)
        self.assertEqual(len(repairs), 1)
        self.assertEqual(spec['tables'][0]['match'],
                         {'context_contains': '公司股东权益变动表'})
        self.assertEqual(len(select_candidates(doc, spec['tables'][0])), 1)

    def test_real_title_hits_keeps_original(self):
        doc = _doc(title='公司股东权益变动表', body='')
        spec = _spec({'title_contains': '公司股东权益变动表'})
        self.assertEqual(rule_plan.normalize_title_to_context(spec, doc), [])
        self.assertEqual(spec['tables'][0]['match'],
                         {'title_contains': '公司股东权益变动表'})

    def test_downgrade_still_misses_keeps_original(self):
        doc = _doc(body='资产负债表')
        spec = _spec({'title_contains': '公司股东权益变动表'})
        self.assertEqual(rule_plan.normalize_title_to_context(spec, doc), [])
        self.assertEqual(spec['tables'][0]['match'],
                         {'title_contains': '公司股东权益变动表'})

    def test_nested_conditions(self):
        doc = _doc()
        match = {'all': [
            {'title_regex': '股东权益变动表'},
            {'header_contains': '股本'},
        ]}
        spec = _spec(match)
        repairs = rule_plan.normalize_title_to_context(spec, doc)
        self.assertEqual(len(repairs), 1)
        new_match = spec['tables'][0]['match']
        self.assertEqual(new_match['all'][0], {'context_regex': '股东权益变动表'})
        self.assertEqual(new_match['all'][1], {'header_contains': '股本'})
        self.assertEqual(len(select_candidates(doc, spec['tables'][0])), 1)

    def test_no_title_criterion_untouched(self):
        doc = _doc()
        spec = _spec({'header_contains': '股本'})
        self.assertEqual(rule_plan.normalize_title_to_context(spec, doc), [])
        self.assertEqual(spec['tables'][0]['match'], {'header_contains': '股本'})

    def test_dry_run_no_longer_raises_source_ref_miss(self):
        doc = _doc()
        spec = _spec({'title_contains': '公司股东权益变动表'})
        # 归一化前 build_logic 抛 source_ref 未命中表
        with self.assertRaises(ValueError) as ctx:
            build_logic(doc, {'extraction_spec_json': spec})
        self.assertIn('未命中表', str(ctx.exception))
        rule_plan.normalize_title_to_context(spec, doc)
        recs = build_logic(doc, {'extraction_spec_json': spec})
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]['values']['股本'], '389')

    def test_no_doc_is_noop(self):
        spec = _spec({'title_contains': '公司股东权益变动表'})
        self.assertEqual(rule_plan.normalize_title_to_context(spec, None), [])
        self.assertEqual(spec['tables'][0]['match'],
                         {'title_contains': '公司股东权益变动表'})


class PromptVersionTest(unittest.TestCase):

    def test_prompt_version_and_ban_title_contains(self):
        self.assertEqual(rule_author_v2.PROMPT_VERSION, 'v2.8')
        from c1_structure.agent import context
        text = rule_author_v2.render(
            context.doc_to_context(_doc()), '抽取公司股东权益变动表')
        self.assertIn('严禁使用 title_contains', text)
        self.assertIn('context_contains', text)


if __name__ == '__main__':
    unittest.main()
