"""解析报告命名与存量产物文案迁移单测。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(ROOT))
package = os.path.basename(ROOT)
migration = __import__(package + '.store.migrations.011_rename_parse_report',
                       fromlist=['_replace_content'])
config = __import__(package + '.config', fromlist=['PARSE_REPORT_NAME'])


class ParseReportNameTest(unittest.TestCase):
    def test_report_filename(self):
        self.assertEqual(config.PARSE_REPORT_NAME, '解析报告.html')

    def test_content_replacement_without_duplicate_prefix(self):
        cases = {
            '解析 · 对照报告': '解析报告',
            '解析对照报告': '解析报告',
            '打开对照报告': '打开解析报告',
            '对照报告.html': '解析报告.html',
        }
        for old, new in cases.items():
            with self.subTest(old=old):
                self.assertEqual(
                    migration._replace_content(old.encode('utf-8')),
                    new.encode('utf-8'))

    def test_content_must_be_bytes(self):
        with self.assertRaises(TypeError):
            migration._replace_content('对照报告')


if __name__ == '__main__':
    unittest.main()
