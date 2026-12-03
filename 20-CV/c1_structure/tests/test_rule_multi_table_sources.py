"""跨页同构表：多个同 ref 的 record_source 条目归一化为单选择器。

覆盖 doc_39 badcase 的触发条件与边界：按物理地址合并、同名表聚类排除
母公司表、字段按列名精确对齐、不误伤真正的多表规则，以及引擎逐表遍历。
"""
import copy
import unittest

from c1_structure.agent import rule_plan
from c1_structure.collect_logic.engine import build_logic


def _spec(tables, fields=None):
    return {
        'extraction_mode': 'complex',
        'tables': tables,
        'records': {'strategy': 'row', 'source_ref': 't0'},
        'fields': fields or [
            {'target': '项目', 'pipeline': [
                {'op': 'cell', 'source': 't0', 'column': {'index': 1}}]},
        ],
    }


def _page_tables(titles=None):
    """三页各一张表；titles 缺省时 p1/p2 同名合并表、p3 母公司表。"""
    titles = titles or ['2023年度合并所有者权益变动表',
                        '合并所有者权益变动表(续)',
                        '2023年度公司所有者权益变动表']

    def tbl(page, title, ncol):
        cells = [[[100, 200 + c * 60, 150, 230 + c * 60]
                  for c in range(ncol)]]
        return {'title': title,
                'headers': ['项目', '附注', '实收资本', '资本公积',
                            '专项储备', '盈余公积', '未分配利润'][:ncol],
                'rows': [['项目{}'.format(page)] * ncol],
                'cells': cells, 'page': page, 'coord': {'space': 'source'}}

    # p1/p2 是同名合并表（p2 列最多），p3 母公司表列数更少。
    widths = [7, 8, 5]
    return {
        'pages': [
            {'index': p, 'space': 'source', 'size': [1000, 1000],
             'texts': [], 'tables': [tbl(p, titles[p - 1], widths[p - 1])]}
            for p in (1, 2, 3)
        ],
        'stitched_tables': [],
    }


class NormalizeMultiTableSourcesTest(unittest.TestCase):

    def _three(self):
        return _spec([
            {'ref': 't0', 'role': 'record_source', 'unique': True,
             'match': {'header_contains': '项目'},
             'region': {'page': p, 'rect': [0, 0, 1, 1], 'space': 'source'}}
            for p in (1, 2, 3)
        ])

    def test_physical_ids_and_exclude_other_table(self):
        spec = self._three()
        repairs = rule_plan.normalize_multi_table_sources(
            spec, _page_tables())
        self.assertEqual(len(spec['tables']), 1)
        sel = spec['tables'][0]
        self.assertEqual(sel['ref'], 't0')
        self.assertEqual(sel['role'], 'record_source')
        self.assertEqual(sel['source_ids'], ['p1:t1', 'p2:t1'])
        self.assertNotIn('match', sel)
        self.assertNotIn('region', sel)
        self.assertNotIn('unique', sel)
        self.assertTrue(any('p3:t1' not in r for r in repairs))

    def test_no_doc_falls_back_to_match(self):
        spec = self._three()
        repairs = rule_plan.normalize_multi_table_sources(spec)
        self.assertEqual(len(spec['tables']), 1)
        self.assertEqual(spec['tables'][0]['match'],
                         {'header_contains': '项目'})
        self.assertNotIn('source_ids', spec['tables'][0])
        self.assertTrue(any('合并' in r for r in repairs))

    def test_field_index_to_name_and_source_removed(self):
        spec = self._three()
        rule_plan.normalize_multi_table_sources(spec, _page_tables())
        step = spec['fields'][0]['pipeline'][0]
        self.assertEqual(step['column'], {'name': '项目'})
        self.assertNotIn('source', step)

    def test_all_same_title_keeps_all(self):
        titles = ['合并所有者权益变动表'] * 3
        spec = self._three()
        rule_plan.normalize_multi_table_sources(spec, _page_tables(titles))
        self.assertEqual(spec['tables'][0]['source_ids'],
                         ['p1:t1', 'p2:t1', 'p3:t1'])

    def test_single_table_noop(self):
        spec = _spec([{'ref': 't0', 'role': 'record_source'}])
        self.assertEqual(
            rule_plan.normalize_multi_table_sources(spec, _page_tables()), [])

    def test_multi_ref_noop(self):
        spec = _spec([
            {'ref': 't0', 'role': 'record_source'},
            {'ref': 't1', 'role': 'record_source'},
        ])
        self.assertEqual(
            rule_plan.normalize_multi_table_sources(spec, _page_tables()), [])

    def test_one_record_source_noop(self):
        spec = _spec([
            {'ref': 't0', 'role': 'record_source'},
            {'ref': 't0', 'role': 'lookup'},
        ])
        self.assertEqual(
            rule_plan.normalize_multi_table_sources(spec, _page_tables()), [])

    def test_source_ref_other_ref_noop(self):
        spec = self._three()
        spec['records']['source_ref'] = 't1'
        self.assertEqual(
            rule_plan.normalize_multi_table_sources(spec, _page_tables()), [])

    def test_engine_iterates_selected_tables_after_merge(self):
        spec = self._three()
        rule_plan.normalize_multi_table_sources(spec, _page_tables())
        rule_plan.normalize_refs(spec)
        from c1_structure.agent.rule_author import _generated_spec_issues
        self.assertEqual(_generated_spec_issues(spec), [])
        recs = build_logic(_page_tables(), {'extraction_spec_json': spec})
        self.assertEqual(len(recs), 2)
        self.assertEqual([r['values']['项目'] for r in recs],
                         ['项目1', '项目2'])


if __name__ == '__main__':
    unittest.main()
