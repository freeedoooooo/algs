"""C1 golden：表格透传与结构化引擎输出一致性。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure import collect, collect_logic
from c1_structure.agent.document_map import build_document_map


def _doc():
    """一页一表两行；cells 是 headers 行 + 两条数据行（_anchor 取 r+1）。"""
    return {
        'pages': [{
            'index': 1,
            'tables': [{
                'headers': ['名称', '金额'],
                'rows': [['甲', '10'], ['乙', '20']],
                'cells': [
                    ['名称', '金额'],
                    [[1, 1, 2, 2], [3, 1, 4, 2]],
                    [[1, 3, 2, 4], [3, 3, 4, 4]],
                ],
                'coord': {'space': 'A'},
            }],
        }],
        'stitched_tables': [],
    }


def _expected(values, lineage):
    """测试脚手架：包装预期信封；values/lineage 全部在下方逐字写死。"""
    return {
        'index': 1,
        'values': values,
        'original': dict(values),
        'lineage': lineage, 'record_kind': 'table_row',
        'derivation': {key: {'inputs': [items[0]['source_id']], 'transforms': []}
                       for key, items in lineage.items()},
        'review': {'state': 'pending', 'at': None},
    }


def _anchor(bbox, raw, row, col):
    return {'source_kind': 'cell',
            'source_id': 'p1:t1:r{}:c{}'.format(row, col),
            'anchor_role': 'value',
            'parse_fingerprint': build_document_map(_doc()).fingerprint,
            'page': 1, 'space': 'A', 'bbox': [float(v) for v in bbox], 'raw_text': raw,
            'input_refs': [], 'transforms': []}


GOLDEN_PASSTHROUGH = [
    _expected(
        {'名称': '甲', '金额': '10'},
        {'名称': [_anchor([1, 1, 2, 2], '甲', 1, 1)],
         '金额': [_anchor([3, 1, 4, 2], '10', 1, 2)]}),
    _expected(
        {'名称': '乙', '金额': '20'},
        {'名称': [_anchor([1, 3, 2, 4], '乙', 2, 1)],
         '金额': [_anchor([3, 3, 4, 4], '20', 2, 2)]}),
]
GOLDEN_PASSTHROUGH[1]['index'] = 2

class CollectDispatchTest(unittest.TestCase):

    def setUp(self):
        self.doc = _doc()

    def test_passthrough_golden(self):
        self.assertEqual(collect.passthrough(self.doc), GOLDEN_PASSTHROUGH)

    def test_page_lineage_uses_container_page(self):
        doc = {'pages': [
            {'index': page, 'tables': [{
                'page': 1, 'headers': ['名称'],
                'rows': [['第{}页'.format(page)]],
                'cells': [['名称'], [[page, 10, page + 10, 30]]],
                'coord': {'space': 'source'},
            }]} for page in (2, 3)
        ], 'stitched_tables': []}
        records = collect.passthrough(doc)
        self.assertEqual([2, 3], [r['lineage']['名称'][0]['page']
                                  for r in records])

    def test_empty_logic_spec_matches_passthrough(self):
        records = collect_logic.build_logic(
            self.doc, {'extraction_spec_json': {'spec_version': 2}})
        self.assertEqual(records, GOLDEN_PASSTHROUGH)


if __name__ == '__main__':
    unittest.main()
