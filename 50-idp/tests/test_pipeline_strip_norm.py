"""生成侧规范化：LLM 把 strip 写成独立算子时合并入 number / 降级为 trim。"""
import copy
import unittest

from c1_structure.agent.validate import (normalize_pipeline_ops,
                                         validate_spec, dry_run)
from c1_structure.store import content


def _spec_with_pipelines(pipelines):
    """pipelines: [(target, [step, ...]), ...]"""
    return {
        'extraction_mode': 'complex',
        'fields': [{'target': name, 'pipeline': copy.deepcopy(p)}
                   for name, p in pipelines],
    }


class PipelineStripNormTest(unittest.TestCase):

    def test_strip_after_number_merged(self):
        """cell → number → strip：strip 字符并入 number，strip 步骤删除。"""
        spec = _spec_with_pipelines([('股本', [
            {'op': 'cell', 'source': 't0', 'column': {'index': 3}},
            {'op': 'number'},
            {'op': 'strip', 'chars': ','},
        ])])
        repairs = normalize_pipeline_ops(spec)
        pipeline = spec['fields'][0]['pipeline']
        self.assertEqual([s['op'] for s in pipeline], ['cell', 'number'])
        self.assertEqual(pipeline[1].get('strip'), ',')
        self.assertTrue(repairs)

    def test_strip_before_number_merged(self):
        """cell → strip → number：向前找 number 时向后也能合并。"""
        spec = _spec_with_pipelines([('资本公积', [
            {'op': 'cell', 'source': 't0', 'column': {'index': 4}},
            {'op': 'strip', 'value': '¥,'},
            {'op': 'number'},
        ])])
        normalize_pipeline_ops(spec)
        pipeline = spec['fields'][0]['pipeline']
        self.assertEqual([s['op'] for s in pipeline], ['cell', 'number'])
        self.assertEqual(pipeline[1].get('strip'), '¥,')

    def test_strip_without_number_downgraded_to_trim(self):
        """字符串字段（cell → strip）：无 number 时降级为 trim。"""
        spec = _spec_with_pipelines([('项目', [
            {'op': 'cell', 'source': 't0', 'column': {'index': 1}},
            {'op': 'strip'},
        ])])
        repairs = normalize_pipeline_ops(spec)
        pipeline = spec['fields'][0]['pipeline']
        self.assertEqual([s['op'] for s in pipeline], ['cell', 'trim'])
        self.assertNotIn('chars', pipeline[1])
        self.assertTrue(any('降级为 trim' in r for r in repairs))

    def test_multiple_strip_steps_all_handled(self):
        spec = _spec_with_pipelines([
            ('股本', [{'op': 'number'}, {'op': 'strip', 'chars': ','}]),
            ('项目', [{'op': 'cell'}, {'op': 'strip'}]),
        ])
        repairs = normalize_pipeline_ops(spec)
        self.assertEqual(len(repairs), 2)
        self.assertEqual(validate_spec(spec), [])

    def test_other_unknown_ops_untouched(self):
        """只有 strip 被规范化，其他未知算子仍交给静态校验报错。"""
        spec = _spec_with_pipelines([('金额', [{'op': 'bogus'}])])
        self.assertEqual(normalize_pipeline_ops(spec), [])
        self.assertTrue(any('未知算子: bogus' in x for x in validate_spec(spec)))

    def test_idempotent(self):
        spec = _spec_with_pipelines([('股本', [
            {'op': 'number'}, {'op': 'strip', 'chars': ','}])])
        normalize_pipeline_ops(spec)
        once = copy.deepcopy(spec)
        self.assertEqual(normalize_pipeline_ops(spec), [])
        self.assertEqual(spec, once)


class RealDoc36StripTest(unittest.TestCase):
    """用真实 doc_36 验证：带独立 strip 的规则不再整单失败、且能取到值。"""

    USER = ('抽取【公司股东权益变动表】【2025年上半年】的【股东投入资本】这一行数据的所有列，'
            '注意不是【合并股东权益变动表】')

    @classmethod
    def setUpClass(cls):
        cls.doc = content.get_extract(36)

    def _spec(self):
        """复刻线上报错形态：7 个数值列 + 2 个字符串列，pipeline 末尾挂独立 strip。"""
        fields = []
        # 索引 1..9：项目/附注为字符串，其余 7 列为数值
        for idx, name in enumerate(['项目', '附注', '股本', '资本公积', '减：库存股',
                                    '其他综合收益', '盈余公积', '未分配利润',
                                    '股东权益合计'], start=1):
            pipeline = [
                {'op': 'cell', 'source': 'main', 'column': {'index': idx}},
                {'op': 'number'} if idx >= 3 else {'op': 'trim'},
                {'op': 'strip'},
            ]
            fields.append({'target': name, 'pipeline': pipeline})
        return {
            'extraction_mode': 'complex',
            'task_shape': 'table_records',
            'tables': [{'ref': 'main', 'role': 'record_source', 'unique': True,
                        'match': {'all': [{'header_contains': '股本'},
                                          {'header_contains': '股东权益合计'}]},
                        'region': {'page': 3,
                                   'rect': [0.0466, 0.1974, 0.9635, 0.8266],
                                   'space': 'source'}}],
            'records': {'strategy': 'row', 'source_ref': 'main',
                        'row_filter': {'kind': 'period_block',
                                       'period': {'start': '2025-01-01',
                                                  'end': '2025-06-30'},
                                       'label_column': {'index': 1},
                                       'where': [{'op': 'contains',
                                                  'column': {'index': 1},
                                                  'value': '股东投入资本'}]}},
            'fields': fields,
        }

    def test_real_doc36_strip_spec_passes_validation_and_has_hits(self):
        from c1_structure.agent.rule_plan import normalize_refs
        spec = self._spec()
        repairs = normalize_pipeline_ops(spec)
        self.assertTrue(any('strip' in r for r in repairs))
        self.assertEqual(validate_spec(spec), [])   # 静态校验不再报未知算子
        normalize_refs(spec)                         # main ref 归一（模拟线上规范化链）
        diag = dry_run(spec, self.doc)
        self.assertIsNone(diag.get('error'), diag.get('error'))
        hits = diag.get('field_hits') or {}
        # 真实表里该行有值的是股本/资本公积/股东权益合计（项目为行标签）
        self.assertTrue(any(hits.get(k) for k in ('资本公积', '股东权益合计')),
                        hits)


if __name__ == '__main__':
    unittest.main()
