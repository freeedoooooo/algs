"""标准 parse.json 固化文档物理地址：页/区域/表/跨页表统一带 source_id。"""
import unittest

from c1_structure.adapter.base import adapt, _stamp_ids


def _table(headers=None):
    return {'headers': headers or ['项目'], 'rows': [['甲']], 'n_rows': 1, 'n_cols': 1}


class SourceIdStampTests(unittest.TestCase):
    def test_stamps_page_region_and_tables_from_one(self):
        pages = [{'index': 1, 'tables': [_table(), _table()]},
                 {'index': 2, 'tables': [_table()]}]
        stitched = [_table()]
        _stamp_ids(pages, stitched)
        self.assertEqual('p1', pages[0]['source_id'])
        self.assertEqual('p1:g1', pages[0]['region_id'])
        self.assertEqual(['p1:t1', 'p1:t2'],
                         [t['source_id'] for t in pages[0]['tables']])
        self.assertEqual('p2:t1', pages[1]['tables'][0]['source_id'])
        self.assertEqual('s1', stitched[0]['source_id'])

    def test_adapt_is_pure_and_stamps(self):
        rec = {
            'kind': 'csv', 'file': 'x.csv', 'page_count': 1,
            'pages': [{'page': 1, 'structured_tables': [_table()]}],
            'stitched_tables': [_table()],
        }
        doc = adapt(rec)
        self.assertEqual('p1:t1', doc['pages'][0]['tables'][0]['source_id'])
        self.assertEqual('s1', doc['stitched_tables'][0]['source_id'])
        self.assertNotIn('source_id', rec['stitched_tables'][0])

    def test_no_tables_still_stamps_page(self):
        pages = [{'index': 3, 'tables': []}]
        _stamp_ids(pages, [])
        self.assertEqual('p3', pages[0]['source_id'])
        self.assertEqual('p3:g1', pages[0]['region_id'])


if __name__ == '__main__':
    unittest.main()
