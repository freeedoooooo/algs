import unittest

from c1_structure import smart_extract


class SmartFallbackRemovalTest(unittest.TestCase):
    def test_unconfirmed_row_fallback_is_not_exposed(self):
        self.assertFalse(hasattr(smart_extract, 'build_row_fallback'))


if __name__ == '__main__':
    unittest.main()
