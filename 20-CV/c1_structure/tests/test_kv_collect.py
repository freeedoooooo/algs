"""kv 算子同列多行取值（collect）回归测试。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure.collect_logic import apply_pipeline


def _texts_doc(lines):
    items = []
    for text, rect in lines:
        x0, y0, x1, y1 = rect
        items.append({'text': text, 'score': 1.0,
                      'box': [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]})
    return {'pages': [{'index': 1, 'space': 'source', 'texts': items}],
            'stitched_tables': []}


def _ctx(doc):
    page = doc['pages'][0]
    return {'doc': doc, 'page': page, 'page_index': 1, 'page_default': 1,
            'tables_by_ref': {}, 'row': [], 'row_index': 0, 'values': {}}


def _kv(doc, **value):
    step = {'op': 'kv', 'source': 'texts',
            'label': {'text': '经营范围', 'match': 'contains'},
            'value': dict(value)}
    return apply_pipeline([step], _ctx(doc))


class KvCollectTest(unittest.TestCase):

    def test_collect_right_joins_same_column_lines(self):
        doc = _texts_doc([
            ('经营范围', [100, 100, 200, 120]),
            ('第一行', [220, 102, 400, 118]),
            ('第二行', [224, 118, 400, 134]),
            ('第三行', [221, 134, 400, 150]),
            ('其他板块', [220, 400, 400, 416]),
        ])
        value, anchors, meta = _kv(doc, direction='right', collect=True,
                                   max_lines=6)
        self.assertEqual(value, '第一行\n第二行\n第三行')
        self.assertEqual([a['raw_text'] for a in anchors],
                         ['第一行', '第二行', '第三行', '经营范围'])
        self.assertEqual([a['anchor_role'] for a in anchors],
                         ['value', 'value', 'value', 'label'])
        self.assertFalse(meta.get('issues'))

    def test_collect_respects_max_lines(self):
        doc = _texts_doc([
            ('经营范围', [100, 100, 200, 120]),
            ('一', [220, 102, 400, 118]), ('二', [220, 118, 400, 134]),
            ('三', [220, 134, 400, 150]), ('四', [220, 150, 400, 166]),
        ])
        value, anchors, _ = _kv(doc, direction='right', collect=True,
                                max_lines=2)
        self.assertEqual(value, '一\n二')
        self.assertEqual(len(anchors), 3)

    def test_collect_stops_at_large_vertical_gap(self):
        doc = _texts_doc([
            ('经营范围', [100, 100, 200, 120]),
            ('同行', [220, 102, 400, 118]),
            ('远处另一块', [220, 300, 400, 316]),
        ])
        value, anchors, _ = _kv(doc, direction='right', collect=True)
        self.assertEqual(value, '同行')
        self.assertEqual(len(anchors), 2)

    def test_collect_skips_other_columns(self):
        doc = _texts_doc([
            ('经营范围', [100, 100, 200, 120]),
            ('首行', [220, 102, 400, 118]),
            ('另一列', [700, 118, 900, 134]),
            ('续行', [222, 119, 400, 135]),
        ])
        value, anchors, _ = _kv(doc, direction='right', collect=True)
        self.assertEqual(value, '首行\n续行')
        self.assertEqual(len(anchors), 3)

    def test_collect_below(self):
        doc = _texts_doc([
            ('经营范围', [100, 100, 200, 120]),
            ('下行1', [110, 130, 300, 146]),
            ('下行2', [112, 146, 300, 162]),
        ])
        value, anchors, _ = _kv(doc, direction='below', collect=True,
                                max_lines=4)
        self.assertEqual(value, '下行1\n下行2')
        self.assertEqual(len(anchors), 3)

    def test_collect_uses_custom_sep(self):
        doc = _texts_doc([
            ('经营范围', [100, 100, 200, 120]),
            ('甲', [220, 102, 400, 118]), ('乙', [220, 118, 400, 134]),
        ])
        value, _anchors, _ = _kv(doc, direction='right', collect=True,
                                 sep=' | ')
        self.assertEqual(value, '甲 | 乙')

    def test_without_collect_keeps_single_line(self):
        doc = _texts_doc([
            ('经营范围', [100, 100, 200, 120]),
            ('第一行', [220, 102, 400, 118]),
            ('第二行', [224, 118, 400, 134]),
        ])
        value, anchors, _ = _kv(doc, direction='right')
        self.assertEqual(value, '第一行')
        self.assertEqual(len(anchors), 2)

    def test_collect_no_candidate_returns_label_only(self):
        doc = _texts_doc([('经营范围', [100, 100, 200, 120])])
        value, anchors, meta = _kv(doc, direction='right', collect=True)
        self.assertEqual(value, '')
        self.assertEqual([a['raw_text'] for a in anchors], ['经营范围'])
        self.assertIn('kv_value_not_found', meta['issues'])


if __name__ == '__main__':
    unittest.main()
