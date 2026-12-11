"""store/artifact_db.py — 当前解析产物 repo（MySQL BLOB）。

产物按 doc_id + name 覆盖；不保留解析运行历史，也不保存 sha256。
同一文档重解析直接覆盖 parse.json 等当前产物。

文本类产物（.json/.html/.md/.csv）以 gzip 落库，图片/原件按原字节。
接缝对外始终返回明文：get/list 解压后算 size 与 sha，上层零改动；
历史明文产物靠 gzip 魔数识别（非魔数原样返回），无需迁移或加列。
"""
import gzip
import hashlib
import os

from . import db

_GZIP_MAGIC = b'\x1f\x8b'
_COMPRESS_EXT = frozenset(('.json', '.html', '.md', '.csv'))
_COMPRESS_LEVEL = 6


def _pack(name, data):
    """写入编码：文本类 gzip（mtime=0 保证同内容同字节），其余原样。"""
    if os.path.splitext(name)[1].lower() in _COMPRESS_EXT:
        return gzip.compress(data, compresslevel=_COMPRESS_LEVEL, mtime=0)
    return data


def _unpack(data):
    """读取解码：gzip 魔数则解压，其余（含历史明文与图片）原样。"""
    if data[:2] == _GZIP_MAGIC:
        return gzip.decompress(data)
    return data

_SAVE_SQL = (
    'INSERT INTO c1_parse_artifact (doc_id, name, kind, mime,'
    ' size_bytes, content) VALUES (%s,%s,%s,%s,%s,%s)'
    ' ON DUPLICATE KEY UPDATE kind=VALUES(kind), mime=VALUES(mime),'
    ' size_bytes=VALUES(size_bytes), content=VALUES(content)')
# executemany 拼接批上限（PyMySQL 默认 max_stmt_length=1MB）。小产物按此拼批
# 一次网络发送；大 BLOB 单独 execute，避免拼批超 max_allowed_packet。
_BATCH_BYTES = 512 * 1024
_LARGE_BLOB = 1024 * 1024


def save(doc_id, name, data, mime, kind):
    sha = hashlib.sha256(data).hexdigest()      # 明文 sha，对外语义不变
    stored = _pack(name, data)
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(_SAVE_SQL,
                        (doc_id, name, kind, mime, len(stored), stored))
        conn.commit()
        return sha
    finally:
        conn.close()


def save_many(doc_id, items):
    """批量入库：单连接、小产物 executemany 拼批、大 BLOB 单独发、一次 commit。

    与逐条 save() 语义完全一致（同 upsert、同字段），但把 N 次 commit 的
    远端往返降为 1 次，且数百个小产物合并成少量网络发送。多页 PDF 的产物
    入库由分钟级降到秒级。items: [(name, kind, mime, data), ...]
    """
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            batch, batch_bytes = [], 0
            for name, kind, mime, data in items:
                stored = _pack(name, data)
                row = (doc_id, name, kind, mime, len(stored), stored)
                if len(stored) >= _LARGE_BLOB:
                    if batch:
                        cur.executemany(_SAVE_SQL, batch)
                        batch, batch_bytes = [], 0
                    cur.execute(_SAVE_SQL, row)   # 大 BLOB 单独发，不拼批
                else:
                    batch.append(row)
                    batch_bytes += len(stored)
                    if batch_bytes >= _BATCH_BYTES:
                        cur.executemany(_SAVE_SQL, batch)
                        batch, batch_bytes = [], 0
            if batch:
                cur.executemany(_SAVE_SQL, batch)
        conn.commit()
    finally:
        conn.close()


def get(doc_id, name):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT kind, mime, size_bytes, content'
                        ' FROM c1_parse_artifact WHERE doc_id=%s AND name=%s',
                        (doc_id, name))
            row = cur.fetchone()
        if not row:
            return None
        data = _unpack(row[3])                 # 明文；历史产物非魔数原样返回
        return {'kind': row[0], 'mime': row[1], 'size': len(data),
                'data': data,
                'sha': hashlib.sha256(data).hexdigest()}
    finally:
        conn.close()


def exists(doc_id, name):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT 1 FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (doc_id, name))
            return cur.fetchone() is not None
    finally:
        conn.close()


def list(doc_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT name, kind, mime, content'
                        ' FROM c1_parse_artifact WHERE doc_id=%s ORDER BY name',
                        (doc_id,))
            out = []
            for row in cur.fetchall():
                data = _unpack(row[3])
                out.append({'name': row[0], 'kind': row[1], 'mime': row[2],
                            'size': len(data),
                            'sha': hashlib.sha256(data).hexdigest()})
            return out
    finally:
        conn.close()


def delete_all(doc_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            n = cur.execute('DELETE FROM c1_parse_artifact WHERE doc_id=%s',
                            (doc_id,))
            conn.commit()
            return n
    finally:
        conn.close()


def latest_doc_with(name):
    """最新一份包含指定产物的 doc_id。"""
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT doc_id FROM c1_parse_artifact'
                        ' WHERE name=%s ORDER BY id DESC LIMIT 1', (name,))
            row = cur.fetchone()
            return row[0] if row else None
    finally:
        conn.close()


# artifact.py 门面尚未改名前保留别名；新调用方使用 latest_doc_with。
latest_file_with = latest_doc_with
