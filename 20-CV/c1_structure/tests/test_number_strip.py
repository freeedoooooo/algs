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

    def test_prompt_documents_strip_semantics(self):
        text = rule_author_v2._EXTRA_RULES
        self.assertIn('strip:","', text)
        self.assertIn('不要写 strip:true', text)


if __name__ == '__main__':
    unittest.main()
