"""P0：query-aware 表召回——按需求相关性把目标表从文档后段召回进上下文。"""
import unittest

from c1_structure.agent import context


def _table(headers, rows, page, y=100):
    cells = [[[0, y, 100, y + 10] for _ in headers]] * len(rows)
    return {'headers': headers, 'rows': rows, 'cells': cells, 'page': page,
            'coord': {'space': 'source'},
            'bbox': [0, y, 100, y + 10]}


def _doc_with_tables():
    """3 张表：p1 干扰表(表头含短词'公司')、p9 目标表(邻域正文含长表名)。"""
    def page(index, table, texts):
        return {'index': index, 'size': [1000, 1000], 'space': 'source',
                'texts': texts, 'tables': [table] if table else []}

    noise = _table(['公司', '项目', '金额'], [['A', 'x', '1']], 1, y=100)
    target = _table(['股本', '资本公积', '盈余公积'],
                    [['100', '200', '300']], 9, y=500)
    pages = [
        page(1, noise, [{'text': '公司概况', 'box': [0, 50, 200, 60]}]),
    ]
    pages.extend(
        page(i, None, [{'text': '无关说明', 'box': [0, 50, 200, 60]}])
        for i in range(2, 9))
    pages.append(page(
        9, target,
        [{'text': '期间公司股东权益变动表', 'box': [0, 400, 300, 410]},
         {'text': '单位：元', 'box': [0, 420, 100, 430]}]))
    return {'file': {'name': 'x.pdf', 'kind': 'pdf'},
            'pages': pages, 'stitched_tables': []}


class QueryTableRecallTest(unittest.TestCase):
    def test_query_recalls_target_table_from_last_page(self):
        doc = _doc_with_tables()
        ctx = context.doc_to_context(
            doc, budget=2500, query='抽取公司股东权益变动表本年的数据')
        pages = [t.get('page') for t in ctx['tables']]
        self.assertIn(9, pages, '目标表(p9)应被 query 召回进上下文')
        self.assertEqual(pages[0], 9, '目标表应排在干扰表之前')
        self.assertGreater(ctx['table_recall']['scored'], 0)

    def test_no_query_keeps_document_order(self):
        doc = _doc_with_tables()
        ctx = context.doc_to_context(doc, budget=2500)
        pages = [t.get('page') for t in ctx['tables']]
        self.assertEqual(pages[0], 1, '无 query 时保持原文档顺序')
        self.assertEqual(ctx['table_recall']['scored'], 0)

    def test_long_term_outweighs_short_noise(self):
        doc = _doc_with_tables()
        terms = context._query_terms('公司股东权益变动表')
        noise_score = context._table_relevance(doc, (doc['pages'][0]['tables'][0], 'page', 0, 1), terms)
        target_score = context._table_relevance(doc, (doc['pages'][8]['tables'][0], 'page', 0, 9), terms)
        self.assertGreater(target_score, noise_score,
                           '长表名片段得分应压过表头短词"公司"')

    def test_recall_diag_not_in_prompt_text(self):
        doc = _doc_with_tables()
        ctx = context.doc_to_context(
            doc, budget=2500, query='公司股东权益变动表')
        rendered = context.render_context(ctx)
        self.assertNotIn('table_recall', rendered)
        self.assertNotIn('召回诊断', rendered)

    def test_short_query_terms_still_score(self):
        terms = context._query_terms('2025')
        self.assertIn('2025', terms)


if __name__ == '__main__':
    unittest.main()
