"""adapter.paddle 配框回归：文字与框一一对应、缺失回退与长度保护。"""
import unittest

from c1_structure.adapter import paddle, base

P1 = [[1, 2], [3, 2], [3, 4], [1, 4]]
P2 = [[5, 6], [7, 6], [7, 8], [5, 8]]
P3 = [[9, 10], [11, 10], [11, 12], [9, 12]]
P4 = [[13, 14], [15, 14], [15, 16], [13, 16]]


def _page(**ocr):
    return {'parsing': {'overall_ocr_res': ocr}}


class OcrBoxAlignmentTests(unittest.TestCase):
    def test_prefers_rec_polys_when_dt_polys_is_short(self):
        page = _page(rec_texts=['t1', 't2', 't3', '经营范围'],
                     rec_scores=[0.9] * 4,
                     rec_polys=[P1, P2, P3, P4],
                     dt_polys=[P1, P2])  # 检测框只有 2 个
        out = paddle.derive(page)
        self.assertEqual([P1, P2, P3, P4], out['boxes'])
        texts = base._texts(out)
        self.assertEqual('经营范围', texts[3]['text'])
        self.assertEqual(P4, texts[3]['box'])

    def test_falls_back_to_rec_boxes_when_rec_polys_absent(self):
        page = _page(rec_texts=['t1', 't2'], rec_scores=[0.9] * 2,
                     rec_boxes=[[1, 2, 3, 4], [5, 6, 7, 8]], dt_polys=[])
        out = paddle.derive(page)
        self.assertEqual([[[1, 2], [3, 2], [3, 4], [1, 4]],
                          [[5, 6], [7, 6], [7, 8], [5, 8]]], out['boxes'])

    def test_length_guard_pads_and_truncates(self):
        page = _page(rec_texts=['t1', 't2', 't3'], rec_scores=[0.9] * 3,
                     rec_polys=[P1], dt_polys=[P1, P2])
        out = paddle.derive(page)
        self.assertEqual(3, len(out['boxes']))
        self.assertEqual([P1, P2, []], out['boxes'])

    def test_no_boxes_at_all_gives_empty_boxes_per_text(self):
        page = _page(rec_texts=['t1', 't2'], rec_scores=[0.9] * 2)
        out = paddle.derive(page)
        self.assertEqual([[], []], out['boxes'])

    def test_slim_parsing_keeps_rec_fields(self):
        from c1_structure.pipeline import ppstruct
        parsing = {'overall_ocr_res': {
            'rec_texts': ['t1'], 'rec_scores': [0.9],
            'rec_polys': [P1], 'rec_boxes': [[1, 2, 3, 4]], 'dt_polys': [P1],
            'input_path': 'x', 'text_type': 'general'}}
        slim = ppstruct._slim_parsing(parsing)
        self.assertIn('rec_polys', slim['overall_ocr_res'])
        self.assertIn('rec_boxes', slim['overall_ocr_res'])
        self.assertNotIn('input_path', slim['overall_ocr_res'])
        self.assertNotIn('text_type', slim['overall_ocr_res'])


if __name__ == '__main__':
    unittest.main()
