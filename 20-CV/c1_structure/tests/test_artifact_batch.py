"""artifact_db.save_many 批量入库契约：单连接、小产物拼批、大 BLOB 单发、一次 commit。"""
import os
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
        # 每条参数含 doc_id；size_bytes 与实际落库字节长度一致
        batch = cur.executemany.call_args_list[0].args[1]
        self.assertEqual(7, batch[0][0])
        self.assertEqual(len(batch[0][5]), batch[0][4])

    def test_large_blob_is_execute_not_batched(self):
        cur = MagicMock()
        cur.__enter__ = MagicMock(return_value=cur)
        cur.__exit__ = MagicMock(return_value=False)
        conn = MagicMock()
        conn.cursor.return_value = cur
        big = os.urandom(artifact_db._LARGE_BLOB + 1)  # 不可压缩，压缩后仍是大 BLOB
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


class GzipEnvelopeTests(unittest.TestCase):
    """接缝压缩：文本 gzip、图片原样、读取解压、历史明文兼容。"""

    def test_text_is_compressed_with_magic(self):
        packed = artifact_db._pack('parse.json', b'{"a":1}' * 1000)
        self.assertEqual(b'\x1f\x8b', packed[:2])
        self.assertLess(len(packed), 7 * 1000)

    def test_image_is_not_compressed(self):
        raw = os.urandom(2048)
        self.assertEqual(raw, artifact_db._pack('pages/p1.webp', raw))

    def test_unpack_roundtrip_for_text(self):
        raw = '{"文本":"值"}'.encode('utf-8') * 100
        self.assertEqual(raw, artifact_db._unpack(artifact_db._pack('a.json', raw)))

    def test_unpack_leaves_legacy_plaintext(self):
        legacy = b'plain html without gzip magic'
        self.assertEqual(legacy, artifact_db._unpack(legacy))

    def test_unpack_leaves_image_bytes(self):
        raw = os.urandom(1024)
        self.assertEqual(raw, artifact_db._unpack(raw))

    def test_get_returns_plaintext_size_and_sha(self):
        raw = b'{"k":"v"}'
        cur = MagicMock()
        cur.__enter__ = MagicMock(return_value=cur)
        cur.__exit__ = MagicMock(return_value=False)
        cur.fetchone.return_value = ('json', 'application/json', 999,
                                     artifact_db._pack('a.json', raw))
        conn = MagicMock()
        conn.cursor.return_value = cur
        import hashlib
        with patch.object(artifact_db.db, 'connect', return_value=conn):
            a = artifact_db.get(1, 'a.json')
        self.assertEqual(raw, a['data'])
        self.assertEqual(len(raw), a['size'])
        self.assertEqual(hashlib.sha256(raw).hexdigest(), a['sha'])


if __name__ == '__main__':
    unittest.main()
