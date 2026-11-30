"""PDF 页码与渲染 DPI 回归。"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARENT = os.path.dirname(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from c1_structure import config
from c1_structure.pipeline import pdf


class PDFRenderTest(unittest.TestCase):
    def test_requested_page_is_one_based_and_honors_dpi(self):
        pages = [mock.Mock(cropbox=[0, 0, 612, 792],
                           mediabox=[0, 0, 612, 792])
                 for _ in range(3)]
        pixmap = mock.Mock()
        pages[2].get_pixmap.return_value = pixmap
        doc = mock.MagicMock()
        doc.__len__.return_value = len(pages)
        doc.__getitem__.side_effect = lambda idx: pages[idx]
        with mock.patch.object(pdf.pymupdf, 'open', return_value=doc), \
                mock.patch.object(pdf.pymupdf, 'Matrix') as matrix, \
                mock.patch.object(pdf.os, 'makedirs'):
            out, count, limited = pdf.render_first_page(
                'input.pdf', 'tmp/page.png', page_no=3, dpi=180)
        self.assertEqual('tmp/page.png', out)
        self.assertEqual(3, count)
        self.assertFalse(limited)
        doc.__getitem__.assert_called_once_with(2)
        matrix.assert_called_once_with(180 / 72, 180 / 72)
        pages[2].get_pixmap.assert_called_once_with(
            matrix=matrix.return_value, alpha=False)
        pixmap.save.assert_called_once_with('tmp/page.png')
        self.assertEqual(110, config.PDF_DPI)


if __name__ == '__main__':
    unittest.main()
