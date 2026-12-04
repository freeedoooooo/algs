"""历史结果可见性：规则被删后，抽取结果不得从列表/详情/绑定/台账中消失。

回归背景：6+ 处历史 result 查询以 INNER JOIN c1_extract_rule 关联规则，
规则被删除后 result 被过滤掉，导致资料预览拿不到 resultId、原图舞台空白。
本测试以 SQL 文本断言锁死"必须 LEFT JOIN + rule_name 兜底"契约。
"""
import unittest
from unittest.mock import patch

from c1_structure.store import db
from c1_structure.store.catalog import files, load, results
from c1_structure.store import content_db


class _SqlCursor:
    """捕获 execute 的 SQL 文本；返回空结果集，不触碰真实数据库。"""

    def __init__(self, log):
        self.log = log
        self.description = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def execute(self, sql, args=None):
        self.log.append(' '.join(sql.split()))

    def fetchall(self):
        return []

    def fetchone(self):
        return None


class _SqlConn:
    def __init__(self, log):
        self._log = log

    def cursor(self):
        return _SqlCursor(self._log)

    def close(self):
        pass


class HistoricalResultVisibilityTest(unittest.TestCase):
    def setUp(self):
        self.log = []
        self.conn = _SqlConn(self.log)
        self.patcher = patch.object(db, 'connect', return_value=self.conn)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def _statements(self):
        return self.log

    def test_attach_results_uses_left_join_with_fallback(self):
        files._attach_results(_SqlCursor(self.log), 1)
        sql = self._statements()[0]
        self.assertIn('LEFT JOIN c1_extract_rule', sql)
        self.assertIn('COALESCE(t.name,', sql)
        self.assertNotIn('JOIN c1_extract_rule t ON t.id=r.rule_id', sql.replace(
            'LEFT JOIN c1_extract_rule t ON t.id=r.rule_id', ''))

    def test_list_extract_results_uses_left_join_with_fallback(self):
        results.list_extract_results(doc_id=1)
        sql = self._statements()[0]
        self.assertIn('LEFT JOIN c1_extract_rule', sql)
        self.assertIn('COALESCE(t.name,', sql)

    def test_get_extract_result_uses_left_join_with_fallback(self):
        results.get_extract_result(33)
        sql = self._statements()[0]
        self.assertIn('LEFT JOIN c1_extract_rule', sql)
        self.assertIn('COALESCE(t.name,', sql)

    def test_binding_row_uses_left_join_with_fallback(self):
        load._binding_row(_SqlCursor(self.log), 1)
        sql = self._statements()[0]
        self.assertIn('LEFT JOIN c1_extract_rule', sql)
        self.assertIn('COALESCE(t.name,', sql)

    def test_list_bindings_uses_left_join_with_fallback(self):
        load.list_bindings(doc_id=1)
        sql = self._statements()[0]
        self.assertIn('LEFT JOIN c1_extract_rule', sql)
        self.assertIn('COALESCE(t.name,', sql)

    def test_get_records_uses_left_join_with_fallback(self):
        content_db.get_records(33)
        sql = self._statements()[0]
        self.assertIn('LEFT JOIN c1_extract_rule', sql)
        self.assertIn('COALESCE(t.name,', sql)

    def test_ledger_uses_left_join_with_fallback(self):
        content_db.ledger()
        sql = self._statements()[0]
        self.assertIn('LEFT JOIN c1_extract_rule', sql)
        self.assertIn('COALESCE(t.name,', sql)

    def test_no_runtime_inner_join_remains(self):
        """运行时代码不得再有 INNER JOIN c1_extract_rule（迁移脚本除外）。"""
        import os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        targets = [
            'store/catalog/files.py', 'store/catalog/load.py',
            'store/catalog/results.py', 'store/content_db.py',
        ]
        for rel in targets:
            path = os.path.join(root, rel)
            with open(path, encoding='utf-8') as fh:
                text = fh.read()
            for line in text.splitlines():
                stripped = line.strip().lstrip("'").strip()
                if 'JOIN c1_extract_rule' in stripped:
                    self.assertTrue(
                        stripped.startswith('LEFT JOIN'),
                        '%s 仍存在非 LEFT JOIN: %s' % (rel, line))


if __name__ == '__main__':
    unittest.main()
