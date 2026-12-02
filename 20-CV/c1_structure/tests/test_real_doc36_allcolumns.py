"""真实 doc_36 回归：会话11「股东投入资本这一行所有列」全空 spec 不得再全空。

使用真实解析产物（不是模拟表格），固化线上抓到的全空 spec：数值列写
column.name + 无 strip 的 number。修复后资本公积、股东权益合计须命中。
"""
import json
import unittest

from c1_structure.agent import validate
from c1_structure.store import content

DOC_ID = 36
USER_PROMPT = ('抽取【公司股东权益变动表】 【2025年上半年】的【股东投入资本】 '
               '这一行数据的所有列，注意不是 【合并股东权益变动表】')


def _real_spec():
    """线上抓到的全空 spec：name 列选择器 + 无 strip 的 number。"""
    def nf(target, col, transform):
        pipe = [{'op': 'cell', 'source': 'main', 'column': col}]
        if transform:
            pipe.append({'op': 'number'})
        else:
            pipe.append({'op': 'trim'})
        return {'target': target, 'pipeline': pipe}

    return {
        'extraction_mode': 'complex',
        'tables': [{'ref': 'main', 'role': 'record_source', 'unique': True,
                    'match': {'all': [
                        {'context_contains': '公司股东权益变动表'},
                        {'header_contains': '股东权益合计'}]},
                    'region': {'page': 3,
                               'rect': [0.0466, 0.1974, 0.9635, 0.8266],
                               'space': 'source'}}],
        'task_shape': 'table_records',
        'records': {'strategy': 'row', 'source_ref': 'main',
                    'row_filter': {'kind': 'period_block',
                        'period': {'start': '2025-01-01', 'end': '2025-06-30'},
                        'label_column': {'index': 1},
                        'where': [{'op': 'contains', 'column': {'index': 1},
                                   'value': '股东投入资本'}]}},
        'fields': [
            nf('项目', {'index': 1}, False),
            nf('附注', {'index': 2}, False),
            nf('股本', {'name': '股本'}, True),
            nf('资本公积', {'name': '资本公积'}, True),
            nf('减：库存股', {'name': '减：库存股'}, True),
            nf('其他综合收益', {'name': '其他综合收益'}, True),
            nf('盈余公积', {'name': '盈余公积'}, True),
            nf('未分配利润', {'name': '未分配利润'}, True),
            nf('股东权益合计', {'name': '股东权益合计'}, True),
        ],
    }


class RealDoc36AllColumnsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = content.get_extract(DOC_ID)
        if cls.doc is None:
            raise unittest.SkipTest('doc_36 解析产物不可用')

    def test_all_empty_guard_would_have_failed_before(self):
        """真实数据确认：这一行仅 4 个单元格有值，其余源表本就为空。"""
        diag = validate.dry_run(_real_spec(), self.doc)
        self.assertIsNone(diag.get('error'))
        self.assertEqual(diag.get('records_n'), 1)
        original = (diag['records'][0].get('original') or {})
        self.assertEqual(original.get('项目'), '股东投入资本')
        self.assertEqual(original.get('资本公积'), '21,586,605.15')
        self.assertEqual(original.get('股东权益合计'), '21,976,575.15')
        self.assertEqual(original.get('附注'), '')

    def test_no_strip_number_no_longer_wipes_values(self):
        """核心价值：修复后不再全空，资本公积/股东权益合计必须命中。"""
        diag = validate.dry_run(_real_spec(), self.doc)
        hits = diag.get('field_hits') or {}
        self.assertGreater(hits.get('资本公积', 0), 0)
        self.assertGreater(hits.get('股东权益合计', 0), 0)
        values = (diag['records'][0].get('values') or {})
        self.assertEqual(values.get('资本公积'), 21586605.15)
        self.assertEqual(values.get('股东权益合计'), 21976575.15)
        # 这批字段不再满足「全部为空」的门禁条件
        self.assertFalse(all(not hits.get(f['target'])
                             for f in _real_spec()['fields']))

    def test_dot_thousands_column_stays_empty(self):
        """点号千分位按约定不处理：股本取到原值但最终为空，不影响其他字段。"""
        diag = validate.dry_run(_real_spec(), self.doc)
        values = (diag['records'][0].get('values') or {})
        self.assertEqual(values.get('股本'), '')


if __name__ == '__main__':
    unittest.main()
