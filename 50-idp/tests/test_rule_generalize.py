"""人工泛化入口：物理地址 source_id/source_ids → 语义 match，纯函数。"""
import unittest

from c1_structure.agent.rule_plan import generalize_source_ids


def _doc():
    return {
        'pages': [{
            'index': 1,
            'texts': [{'text': '2023年度合并所有者权益变动表'}],
            'tables': [{'source_id': 'p1:t1', 'title': '',
                        'headers': ['项目', '实收资本'], 'rows': [['甲', '1']]}],
        }, {
            'index': 2,
            'texts': [{'text': '合并所有者权益变动表(续）'}],
            'tables': [{'source_id': 'p2:t1', 'title': '',
                        'headers': ['项目', '实收资本'], 'rows': [['乙', '2']]}],
        }],
        'stitched_tables': [],
    }


class GeneralizeSourceIdsTests(unittest.TestCase):
    def test_converts_ids_to_context_match(self):
        spec = {'tables': [{'ref': 'main', 'role': 'record_source',
                            'source_ids': ['p1:t1', 'p2:t1'], 'region': {'page': 1}}]}
        repairs = generalize_source_ids(spec, _doc())
        table = spec['tables'][0]
        self.assertNotIn('source_ids', table)
        self.assertNotIn('source_id', table)
        self.assertNotIn('region', table)
        self.assertIn('match', table)
        self.assertTrue(any('合并所有者权益变动表' in str(r) for r in repairs))

    def test_keeps_existing_match_as_constraint(self):
        spec = {'tables': [{'ref': 'main', 'source_id': 'p1:t1',
                            'match': {'header_contains': '项目'}}]}
        generalize_source_ids(spec, _doc())
        match = spec['tables'][0]['match']
        self.assertIn('all', match)
        conds = match['all']
        self.assertTrue(any('context_contains' in c for c in conds))
        self.assertIn({'header_contains': '项目'}, conds)

    def test_no_address_leaves_spec_untouched(self):
        spec = {'tables': [{'ref': 'main', 'match': {'header_contains': '项目'}}]}
        self.assertEqual([], generalize_source_ids(spec, _doc()))
        self.assertEqual({'header_contains': '项目'}, spec['tables'][0]['match'])

    def test_unresolvable_address_kept_with_note(self):
        spec = {'tables': [{'ref': 'main', 'source_id': 'p9:t9'}]}
        repairs = generalize_source_ids(spec, _doc())
        self.assertEqual('p9:t9', spec['tables'][0]['source_id'])
        self.assertTrue(any('保留原样' in r for r in repairs))


if __name__ == '__main__':
    unittest.main()
