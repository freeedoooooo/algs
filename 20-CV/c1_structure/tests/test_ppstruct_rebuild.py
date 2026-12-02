"""PPStructure 表格 OCR 几何重建与显式表头行回归。"""
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure.pipeline import ppstruct, runner, structure


def _box(cx, y, width=80, height=16):
    return [cx - width / 2, y, cx + width / 2, y + height]


def _ocr(text, cx, y, width=80, height=16):
    box = _box(cx, y, width, height)
    return {'text': text, 'box': box, 'cx': cx, 'cy': y + height / 2}


class OCRRebuildTest(unittest.TestCase):
    def test_rebuild_uses_visual_column_order_and_restores_row_labels(self):
        rows = [['', '', ''], ['', '10', '甲'], ['', '20', '乙']]
        boxes = []
        for y in (0, 30, 60):
            for cx in (50, 150, 250):
                boxes.append(_box(cx, y))
        brows = [[0, 1, 2], [3, 4, 5], [6, 7, 8]]
        ocr_items = [
            _ocr('项目', 50, 0), _ocr('金额', 150, 0), _ocr('名称', 250, 0),
            _ocr('甲', 50, 30, width=70), _ocr('10', 150, 30), _ocr('甲', 250, 30),
            _ocr('乙', 50, 60, width=70), _ocr('20', 150, 60), _ocr('乙', 250, 60),
        ]
        rebuilt = ppstruct._rebuild_from_ocr(rows, brows, boxes, ocr_items)
        self.assertIsNotNone(rebuilt)
        rebuilt_rows, grid = rebuilt
        self.assertEqual(rebuilt_rows[0], ['项目', '金额', '名称'])
        self.assertEqual(rebuilt_rows[1], ['甲', '10', '甲'])
        self.assertEqual(rebuilt_rows[2], ['乙', '20', '乙'])
        self.assertEqual(len(grid), len(rebuilt_rows))

    def test_rebuild_rejects_insufficient_ocr_evidence(self):
        self.assertIsNone(ppstruct._rebuild_from_ocr(
            [['项目', '金额'], ['甲', '10']], [[0, 1], [2, 3]],
            [_box(50, 0), _box(150, 0), _box(50, 30), _box(150, 30)],
            [_ocr('项目', 50, 0)]))

    def test_explicit_header_count_keeps_first_data_row(self):
        raw = {'rows': [['项目', '金额'], ['2025年1月1日余额', '100'],
                        ['2025年6月30日余额', '120']],
               'cell_grid': [], 'header_count': 1}
        table = structure.structure_table(raw, 1)
        self.assertEqual(table['headers'], ['项目', '金额'])
        self.assertEqual(table['rows'][0], ['2025年1月1日余额', '100'])
        self.assertEqual(table['n_rows'], 2)

    def test_refine_from_texts_ignores_plain_string_entries(self):
        tables = [{'headers': ['项目', '金额'], 'rows': [['甲', '10']],
                   'cells': []}]
        self.assertEqual(structure.refine_from_texts(tables, ['不是字典']), tables)

    def test_pp_route_uses_document_page_for_raw_tables(self):
        page = runner._blank_page(3)
        response = {'parsing': {}, 'text_space': 'source', 'elapsed': 0,
                    'rect_size': None, 'raw': [{'rows': [['第三页', '100']]}],
                    'notes': []}
        with mock.patch('c1_structure.pipeline.runner.pp_mod.extract',
                        return_value=response):
            raw = runner._pp_route_page(
                page, 'page.png', 'case', {}, False, mock.Mock(),
                mock.Mock(), 'rectified.png')
        self.assertEqual([3], [table['page'] for table in raw])
        self.assertEqual('ppstruct', page['table_route'])


class BoxesBaseImageTests(unittest.TestCase):
    def test_rectified_space_uses_rectified_image_as_boxes_base(self):
        with tempfile.TemporaryDirectory() as case_abs:
            pages = os.path.join(case_abs, 'pages')
            os.makedirs(pages)
            src = os.path.join(pages, 'p1.png')
            rect = os.path.join(pages, 'p1_rectified.png')
            with open(src, 'wb') as fh:
                fh.write(b'source')
            with open(rect, 'wb') as fh:
                fh.write(b'rectified')
            page = {'source': 'pages/p1.png',
                    'rectified': 'pages/p1_rectified.png',
                    'text_space': 'rectified'}
            self.assertEqual(os.path.normpath(rect),
                             runner._boxes_base_image(page, case_abs))
            page['text_space'] = 'source'
            self.assertEqual(os.path.normpath(src),
                             runner._boxes_base_image(page, case_abs))
            page['text_space'] = 'rectified'
            page['rectified'] = 'pages/missing.png'
            self.assertEqual(os.path.normpath(src),
                             runner._boxes_base_image(page, case_abs))


class RectifiedImageTests(unittest.TestCase):
    def test_extract_saves_rectified_image_without_any_table(self):
        # 无表格页面（如营业执照）开启矫正时也必须落盘矫正图，
        # 否则 text_space=rectified 但 rectified_image 为空，前端无法正确显示。
        res = {
            'doc_preprocessor_res': {
                'output_img': np.zeros((20, 30, 3), dtype=np.uint8),
            },
            'parsing_res_list': [
                {'block_label': 'text', 'block_content': '经营范围'},
            ],
            'overall_ocr_res': {'rec_texts': [], 'dt_polys': []},
        }
        engine = mock.Mock()
        engine.predict.return_value = [res]
        with tempfile.TemporaryDirectory() as case_abs, mock.patch(
                'c1_structure.pipeline.ppstruct.engines.structure',
                return_value=engine):
            out = ppstruct.extract(
                'page.png', case_abs, use_unwarp=True, params={},
                rect_name='p1_rectified.png')
            rect_path = os.path.join(case_abs, 'pages', 'p1_rectified.png')
            self.assertTrue(os.path.isfile(rect_path))
            self.assertTrue(os.path.getsize(rect_path) > 0)
        self.assertEqual([30, 20], out['rect_size'])
        self.assertEqual('rectified', out['text_space'])
        self.assertEqual([], out['raw'])
        self.assertTrue(any('已保存矫正图' in note for note in out['notes']))


if __name__ == '__main__':
    unittest.main()
