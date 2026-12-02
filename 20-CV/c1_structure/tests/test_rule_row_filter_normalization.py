"""LLM 常见 row_filter 写法的确定性规范化：修写法，不改语义。"""
import copy
import unittest

from c1_structure.agent.validate import normalize_row_filter, validate_spec


def _spec(row_filter):
    return {
        'extraction_mode': 'complex',
        'tables': [{'ref': 't0', 'role': 'record_source',
                    'selector': {'index': 1}}],
        'task_shape': 'table_records',
        'records': {'strategy': 'row', 'source_ref': 't0',
                    'row_filter': row_filter},
        'fields': [{'target': '股东投入资本', 'type': 'number',
                    'pipeline': [{'op': 'cell', 'source': 't0',
                                  'column': {'index': 2}}]}],
    }


class RowFilterNormalizationTest(unittest.TestCase):
    def test_date_strings_become_period_block(self):
        spec = _spec({'kind': 'range', 'start': '2025-01-01',
                      'end': '2025年6月30日',
                      'where': [{'op': 'between', 'column': {'index': 1},
                                 'value': '2025年上半年'}]})
        repairs = normalize_row_filter(spec)
        rf = spec['records']['row_filter']
        self.assertTrue(any('period_block' in item for item in repairs))
        self.assertEqual(rf['kind'], 'period_block')
        self.assertEqual(rf['period'], {'start': '2025-01-01',
                                        'end': '2025-06-30'})
        self.assertEqual(rf['where'][0]['op'], 'date_between')
        self.assertEqual(validate_spec(spec), [])

    def test_boundary_conditions_merge_to_period(self):
        spec = _spec({'start': {'op': 'gte', 'value': '2025-01-01',
                                'column': {'index': 1}},
                      'end': {'op': 'lte', 'value': '2025-06-30',
                              'column': {'index': 1}}})
        repairs = normalize_row_filter(spec)
        rf = spec['records']['row_filter']
        self.assertTrue(any('合并为 period' in item for item in repairs))
        self.assertEqual(rf['period'], {'start': '2025-01-01',
                                        'end': '2025-06-30'})
        self.assertEqual(rf['label_column'], {'index': 1})
        self.assertNotIn('start', rf)
        self.assertNotIn('end', rf)
        self.assertEqual(validate_spec(spec), [])

    def test_empty_placeholders_removed(self):
        spec = _spec({'start': {}, 'end': {}, 'where': [{}]})
        repairs = normalize_row_filter(spec)
        self.assertTrue(any('空占位' in item for item in repairs))
        self.assertEqual(spec['records']['row_filter'], {'where': []})
        self.assertEqual(validate_spec(spec), [])

    def test_op_aliases_and_int_column(self):
        spec = _spec({'kind': 'where', 'where': [
            {'op': 'equals', 'column': 2, 'value': '股本'},
            {'op': 'not_include', 'column': {'index': 3}, 'value': '合计'}]})
        normalize_row_filter(spec)
        where = spec['records']['row_filter']['where']
        self.assertEqual(where[0]['op'], 'eq')
        self.assertEqual(where[0]['column'], {'index': 2})
        self.assertEqual(where[1]['op'], 'not_contains')
        self.assertEqual(validate_spec(spec), [])

    def test_canonical_spec_untouched(self):
        rf = {'kind': 'period_block',
              'period': {'start': '2025-01-01', 'end': '2025-06-30'},
              'label_column': {'index': 1}}
        spec = _spec(copy.deepcopy(rf))
        self.assertEqual(normalize_row_filter(spec), [])
        self.assertEqual(spec['records']['row_filter'], rf)

    def test_unknown_op_still_fails_validation(self):
        spec = _spec({'where': [{'op': 'fuzzy_match', 'value': '股本'}]})
        self.assertEqual(normalize_row_filter(spec), [])
        self.assertTrue(any('records.row_filter.where[0].op 不支持' in issue
                            for issue in validate_spec(spec)))


if __name__ == '__main__':
    unittest.main()
