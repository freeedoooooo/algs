"""通用期间解析与语义行筛选回归。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure.collect_logic.selection import (select_candidates,
                                                  select_row_indexes)
from c1_structure.collect_logic.temporal import (extract_temporal_markers,
                                                 parse_period)


def _table(headers, rows):
    return {'headers': headers, 'rows': rows, 'cells': [],
            'coord': {'space': 'source'}}


class TemporalTest(unittest.TestCase):
    def test_parse_explicit_periods(self):
        cases = {
            '2025年上半年': ('2025-01-01', '2025-06-30', 'half_year'),
            '2025 H2': ('2025-07-01', '2025-12-31', 'half_year'),
            '2025年第三季度': ('2025-07-01', '2025-09-30', 'quarter'),
            '2025年': ('2025-01-01', '2025-12-31', 'year'),
            '2025-01-01至2025-06-30': ('2025-01-01', '2025-06-30', 'range'),
            '2025年6月30日': ('2025-06-30', '2025-06-30', 'date'),
            '25年上半年': ('2025-01-01', '2025-06-30', 'half_year'),
            '25 H2': ('2025-07-01', '2025-12-31', 'half_year'),
            '25年第三季度': ('2025-07-01', '2025-09-30', 'quarter'),
            '25年': ('2025-01-01', '2025-12-31', 'year'),
            '25-01-01至25-06-30': ('2025-01-01', '2025-06-30', 'range'),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                period = parse_period(text)
                self.assertEqual((period['start'], period['end'], period['kind']),
                                 expected)

    def test_relative_or_invalid_period_is_not_guessed(self):
        for text in ('上半年', '2025年13月1日', '2025-06-30至2025-01-01'):
            with self.subTest(text=text):
                self.assertIsNone(parse_period(text))

    def test_range_marker_is_not_duplicated_as_point_dates(self):
        markers = extract_temporal_markers('2025年1月1日至6月30日止期间')
        self.assertEqual(len(markers), 1)
        self.assertEqual(markers[0]['kind'], 'range')
        self.assertEqual(markers[0]['start'], '2025-01-01')
        self.assertEqual(markers[0]['end'], '2025-06-30')


class RowSelectionTest(unittest.TestCase):
    def test_period_block_keeps_details_and_excludes_other_year(self):
        rows = [
            ['2024年1月1日余额', '100'],
            ['2024年1月1日至6月30日止期间增减变动额', '20'],
            ['2024年6月30日余额', '120'],
            ['2025年1月1日余额', '120'],
            ['2025年1月1日至6月30日止期间增减变动额', '30'],
            ['净利润', '10'],
            ['其他综合收益', '5'],
            ['2025年6月30日余额', '150'],
        ]
        indexes = select_row_indexes(_table(['项目', '金额'], rows), {
            'kind': 'period_block',
            'period': {'start': '2025-01-01', 'end': '2025-06-30'},
            'label_column': {'index': 1},
        })
        self.assertEqual(indexes, [3, 4, 5, 6, 7])

    def test_period_block_stops_before_next_period_without_closing_label(self):
        rows = [
            ['2024年1月1日余额', '100'],
            ['2024年6月30日余额', '120'],
            ['2025年1月1日余额', '120'],
            ['净利润', '10'],
            ['2026年1月1日余额', '130'],
        ]
        indexes = select_row_indexes(_table(['项目', '金额'], rows), {
            'kind': 'period_block',
            'period': {'start': '2025-01-01', 'end': '2025-12-31'},
            'label_column': {'index': 1},
        })
        self.assertEqual(indexes, [2, 3])

    def test_business_dates_use_condition_semantics(self):
        rows = [
            ['2025-02-01', '甲'],
            ['2024-12-31', '乙'],
            ['2025-06-30', '丙'],
            ['2026-01-01', '丁'],
        ]
        indexes = select_row_indexes(_table(['日期', '名称'], rows), {
            'where': [{'column': {'index': 1}, 'op': 'date_between',
                       'start': '2025-01-01', 'end': '2025-06-30'}],
        })
        self.assertEqual(indexes, [0, 2])

    def test_range_end_is_searched_after_start(self):
        rows = [['结束', '0'], ['开始', '1'], ['中间', '2'], ['结束', '3']]
        indexes = select_row_indexes(_table(['标记', '值'], rows), {
            'start': {'column': {'index': 1}, 'op': 'eq', 'value': '开始'},
            'end': {'column': {'index': 1}, 'op': 'eq', 'value': '结束'},
        })
        self.assertEqual(indexes, [1, 2, 3])


class TableSelectionTest(unittest.TestCase):
    def test_semantic_match_combines_header_and_context(self):
        def table(title, rows):
            return _table(['项目', '金额'], rows)

        doc = {'pages': [{'index': 1, 'size': [1000, 1000],
                          'space': 'source', 'texts': [
                              {'text': '合并股东权益变动表',
                               'box': [0, 0, 300, 20]},
                              {'text': '公司股东权益变动表',
                               'box': [0, 500, 300, 520]},
                          ], 'tables': []}], 'stitched_tables': []}
        first = table('', [['股本', '100']])
        second = table('', [['股本', '200']])
        first['cells'] = [[None, None],
                          [[0, 100, 300, 150], [400, 100, 700, 150]]]
        second['cells'] = [[None, None],
                           [[0, 600, 300, 650], [400, 600, 700, 650]]]
        doc['pages'][0]['tables'] = [first, second]
        picked = select_candidates(doc, {'match': {'all': [
            {'header_contains': '金额'},
            {'context_contains': '合并'},
        ]}})
        self.assertEqual(len(picked), 1)
        self.assertEqual(picked[0][0]['rows'][0][1], '100')


if __name__ == '__main__':
    unittest.main()
