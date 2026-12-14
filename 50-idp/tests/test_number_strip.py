"""number 算子 strip 参数：显式字符与布尔开关写法都必须能去千分位。"""
import unittest

from c1_structure.agent.prompts import rule_author_v2
from c1_structure.collect_logic.ops.transform import op_number


class NumberStripTest(unittest.TestCase):

    def test_bool_strip_removes_thousands_separator(self):
        value, _, _ = op_number({}, {'strip': True}, '21,976,575.15', [])
        self.assertEqual(value, 21976575.15)

    def test_bool_strip_removes_currency_symbol(self):
        value, _, _ = op_number({}, {'strip': True}, '¥21,976,575.15', [])
        self.assertEqual(value, 21976575.15)

    def test_bool_strip_keeps_minus_and_decimal(self):
        value, _, _ = op_number({}, {'strip': True}, '-1,409.25', [])
        self.assertEqual(value, -1409.25)

    def test_explicit_chars_still_work(self):
        value, _, _ = op_number({}, {'strip': ','}, '21,976,575.15', [])
        self.assertEqual(value, 21976575.15)
        value, _, _ = op_number({}, {'strip': '¥,'}, '¥21,976,575.15', [])
        self.assertEqual(value, 21976575.15)

    def test_false_strip_is_noop(self):
        value, _, _ = op_number({}, {'strip': False}, '1234.5', [])
        self.assertEqual(value, 1234.5)

    def test_no_strip_handles_comma_thousands(self):
        """线上全空那次 LLM 写的是无 strip 的 number，逗号千分位必须容错。"""
        value, _, _ = op_number({}, {}, '21,586,605.15', [])
        self.assertEqual(value, 21586605.15)
        value, _, _ = op_number({}, {}, '¥21,976,575.15', [])
        self.assertEqual(value, 21976575.15)
        value, _, _ = op_number({}, {}, '-1,409.25', [])
        self.assertEqual(value, -1409.25)

    def test_no_strip_plain_number_unchanged(self):
        value, _, _ = op_number({}, {}, '1234.5', [])
        self.assertEqual(value, 1234.5)

    def test_ambiguous_number_returns_original_text(self):
        """抽取不做标准化：点号千分位有歧义，原样返回而非置空丢数据。"""
        value, _, meta = op_number({}, {}, '389.970.00', [])
        self.assertEqual(value, '389.970.00')
        self.assertIn('number_parse_failed', meta.get('issues', []))

    def test_unparseable_text_returns_original_text(self):
        """非数值文本同样原样保留，诊断标记解析失败。"""
        value, _, meta = op_number({}, {'strip': True}, '不适用', [])
        self.assertEqual(value, '不适用')
        self.assertIn('number_parse_failed', meta.get('issues', []))

    def test_strip_failure_returns_original_not_stripped_text(self):
        """显式 strip 后仍失败时，返回原始串，不返回被删字符的中间态。"""
        value, _, _ = op_number({}, {'strip': ','}, '¥12,3x', [])
        self.assertEqual(value, '¥12,3x')

    def test_prompt_documents_strip_semantics(self):
        text = rule_author_v2._EXTRA_RULES
        self.assertIn('strip:","', text)
        self.assertIn('不要写 strip:true', text)


if __name__ == '__main__':
    unittest.main()
