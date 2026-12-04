"""P0：query-aware 表召回——按需求相关性把目标表从文档后段召回进上下文。"""
import unittest

from c1_structure import logging_config, tasklog
from c1_structure.agent import context, rule_author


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

    def test_recall_top_carries_rank_id_page_score(self):
        doc = _doc_with_tables()
        ctx = context.doc_to_context(doc, budget=2500, query='公司股东权益变动表')
        top = ctx['table_recall']['top']
        self.assertEqual([1, 2], [r['rank'] for r in top])
        for r in top:
            self.assertTrue(r['id'])
            self.assertIn('page', r)
            self.assertGreater(r['score'], 0)
        self.assertEqual(ctx['table_recall']['scored'], len(top))

    def test_ranking_is_emitted_to_task_log(self):
        doc = _doc_with_tables()
        ctx = context.doc_to_context(doc, budget=2500, query='公司股东权益变动表')
        log = tasklog.TaskLog('recall')
        with logging_config.task_log_context(log):
            rule_author._emit_table_recall_ranking(ctx)
        rows = [r for r in log.rows() if r.get('event') == 'table_recall_ranking']
        self.assertEqual(1, len(rows))
        msg = rows[0]['msg']
        self.assertIn('\n', msg, '排名清单应逐行输出')
        self.assertIn('1. 页9表1', msg)
        self.assertIn('分', msg)
        self.assertIn('【入选', msg)
        self.assertEqual(ctx['table_recall']['scored'], rows[0]['scored'])
        self.assertNotIn('\n', str(rows[0].get('ranking', '')), '字段不再重复长串')

    def test_ranking_truncates_excluded_and_zero_score(self):
        """大文档（数百张表）：入选全列，未入选 Top20，0 分只计数。"""
        # 模拟 doc40 规模：30 张候选，3 张入选（含 0 分），20 张有分未入选，7 张 0 分。
        rows = []
        for i in range(1, 31):
            rows.append({'rank': i, 'id': 'p{}:t1'.format(i), 'page': i,
                         'score': (100 - i) if i <= 23 else 0})
        ctx = {'table_recall': {'scored': 30, 'top': rows},
               'tables': [{'id': 'p1:t1'}, {'id': 'p2:t1'}, {'id': 'p30:t1'}]}
        log = tasklog.TaskLog('trunc')
        with logging_config.task_log_context(log):
            rule_author._emit_table_recall_ranking(ctx)
        msg = [r for r in log.rows() if r.get('event') == 'table_recall_ranking'][0]['msg']
        lines = msg.splitlines()
        # 标题 + 入选标题3 + 入选3 + 未入选标题 + Top20 + 省略1 + 0分汇总 ≈ 30 行
        self.assertLess(len(lines), 40, '大文档日志不应逐行列出全部候选')
        self.assertIn('【入选 3 张】', msg)
        self.assertIn('【未入选 27 张，按分数降序最多列 20 张】', msg)
        self.assertIn('21. 页21表1', msg, 'Top20 末张应出现')
        self.assertNotIn('\n  24.', msg, 'Top20 之后的未入选表不应逐行出现')
        self.assertIn('张 0 分表未逐行列出', msg)
        self.assertIn('【高分漏召】', msg, '高于入选最低分的未入选表应标记')

    def test_ranking_no_high_score_tag_when_all_included(self):
        """入选表分数的最大值即上限：未入选若低于入选最低分则不标漏召。"""
        rows = [
            {'rank': 1, 'id': 'p1:t1', 'page': 1, 'score': 100},
            {'rank': 2, 'id': 'p2:t1', 'page': 2, 'score': 10},
        ]
        ctx = {'table_recall': {'scored': 2, 'top': rows},
               'tables': [{'id': 'p1:t1'}]}
        log = tasklog.TaskLog('no-tag')
        with logging_config.task_log_context(log):
            rule_author._emit_table_recall_ranking(ctx)
        msg = [r for r in log.rows() if r.get('event') == 'table_recall_ranking'][0]['msg']
        self.assertNotIn('【高分漏召】', msg, '低于入选最低分不应标漏召')
        self.assertIn('2. 页2表1', msg)

    def test_no_query_emits_nothing(self):
        doc = _doc_with_tables()
        ctx = context.doc_to_context(doc, budget=2500)
        log = tasklog.TaskLog('recall')
        with logging_config.task_log_context(log):
            rule_author._emit_table_recall_ranking(ctx)
        self.assertEqual([], log.rows())

    def test_short_query_terms_still_score(self):
        terms = context._query_terms('2025')
        self.assertIn('2025', terms)


if __name__ == '__main__':
    unittest.main()
