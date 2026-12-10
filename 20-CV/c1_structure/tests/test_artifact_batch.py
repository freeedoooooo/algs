"""artifact_db.save_many 批量入库契约：单连接、小产物拼批、大 BLOB 单发、一次 commit。"""
import unittest
from unittest.mock import MagicMock, patch

from c1_structure.store import artifact_db


class SaveManyTests(unittest.TestCase):
    def test_small_items_are_executemany_and_one_commit(self):
        cur = MagicMock()
        cur.__enter__ = MagicMock(return_value=cur)
        cur.__exit__ = MagicMock(return_value=False)
        conn = MagicMock()
        conn.cursor.return_value = cur
        items = [('a.json%d' % i, 'json', 'application/json', b'{}')
                 for i in range(20)]

        with patch.object(artifact_db.db, 'connect', return_value=conn):
            artifact_db.save_many(7, items)

        self.assertGreaterEqual(cur.executemany.call_count, 1)
        cur.execute.assert_not_called()       # 全是小产物，无单独 execute
        conn.commit.assert_called_once()      # 一次 commit
        conn.close.assert_called_once()
        # 每条参数含 doc_id 与字节长度
        batch = cur.executemany.call_args_list[0].args[1]
        self.assertEqual(7, batch[0][0])
        self.assertEqual(2, batch[0][4])

    def test_large_blob_is_execute_not_batched(self):
        cur = MagicMock()
        cur.__enter__ = MagicMock(return_value=cur)
        cur.__exit__ = MagicMock(return_value=False)
        conn = MagicMock()
        conn.cursor.return_value = cur
        big = b'x' * (artifact_db._LARGE_BLOB + 1)
        items = [('report.html', 'html', 'text/html', big),
                 ('small.json', 'json', 'application/json', b'{}')]

        with patch.object(artifact_db.db, 'connect', return_value=conn):
            artifact_db.save_many(9, items)

        self.assertEqual(1, cur.execute.call_count)   # 大 BLOB 单独发
        self.assertEqual('report.html', cur.execute.call_args.args[1][1])
        self.assertGreaterEqual(cur.executemany.call_count, 1)  # 小文件拼批
        conn.commit.assert_called_once()

    def test_empty_items_still_closes_connection(self):
        conn = MagicMock()
        with patch.object(artifact_db.db, 'connect', return_value=conn):
            artifact_db.save_many(1, [])
        conn.commit.assert_called_once()
        conn.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
