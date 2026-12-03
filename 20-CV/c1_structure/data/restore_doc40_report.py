"""一次性回填：资料 40 仅缺「解析报告.html」，从入库 parse.json 确定性重建写回 BLOB。

不重新解析、不重跑 244s 管线。默认预演（--confirm 才写库）。
用法（以 c1_structure 为顶层包，从 20-CV 目录 importlib 加载后调 main）：
    python data/restore_doc40_report.py           # 预演
    python data/restore_doc40_report.py --confirm  # 写库
写库走独立长超时连接（write_timeout=120），避免再次触发 30s sendall 超时。
"""
import json
import os
import sys

# 脚本在 <包根>/data/ 下；包的父目录（20-CV）才在 sys.path 上
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from c1_structure import config
from c1_structure.store import db

DOC_ID = 40
REPORT_NAME = '解析报告.html'


def _load_parse(doc_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT content FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (doc_id, 'parse.json'))
            row = cur.fetchone()
        if not row:
            raise RuntimeError('资料 {} 缺 parse.json，无法重建报告'.format(doc_id))
        raw = row[0]
        if isinstance(raw, str):
            raw = raw.encode('utf-8')
        return json.loads(raw)
    finally:
        conn.close()


def _load_params(doc_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT params_json FROM c1_doc WHERE id=%s', (doc_id,))
            row = cur.fetchone()
        return json.loads(row[0]) if row and row[0] else {}
    finally:
        conn.close()


def _rebuild(doc, params):
    import tempfile
    from c1_structure.parse_report import builder
    tmp = tempfile.mkdtemp(prefix='doc40_report_', dir=config.TMP_WORK)
    out = os.path.join(tmp, REPORT_NAME)
    builder.build([doc], out, params=params)
    with open(out, 'rb') as fh:
        data = fh.read()
    return data, out


def _exists(doc_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT size_bytes FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (doc_id, REPORT_NAME))
            row = cur.fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def _write_report(doc_id, data):
    import pymysql
    p = db._parts(db.resolve_conn(config.PLATFORM_DB))
    conn = pymysql.connect(
        host=p['host'], port=p['port'], user=p['user'],
        password=p['password'], database=p['database'],
        charset='utf8mb4', autocommit=False, connect_timeout=5,
        read_timeout=60, write_timeout=300)
    try:
        with conn.cursor() as cur:
            cur.execute(
                'INSERT INTO c1_parse_artifact (doc_id, name, kind, mime,'
                ' size_bytes, content) VALUES (%s,%s,%s,%s,%s,%s)'
                ' ON DUPLICATE KEY UPDATE kind=VALUES(kind), mime=VALUES(mime),'
                ' size_bytes=VALUES(size_bytes), content=VALUES(content)',
                (doc_id, REPORT_NAME, 'html', 'text/html', len(data), data))
        conn.commit()
    finally:
        conn.close()


def _clear_error(doc_id):
    from c1_structure.store import catalog
    catalog.set_state(doc_id, 'to_extract', '')


def main(confirm=False):
    print('doc={} report={!r}'.format(DOC_ID, REPORT_NAME))
    print('report already in db:', _exists(DOC_ID))
    doc = _load_parse(DOC_ID)
    print('parse.json pages:', len(doc.get('pages') or []))
    params = _load_params(DOC_ID)
    data, out = _rebuild(doc, params)
    print('rebuilt report bytes:', len(data))
    print('rebuilt report head:', data[:80].decode('utf-8', 'replace').replace('\n', ' '))
    if not confirm:
        print('[DRY-RUN] no write. pass --confirm to write.')
        return
    _write_report(DOC_ID, data)
    print('[WRITE] report saved, size in db:', _exists(DOC_ID))
    _clear_error(DOC_ID)
    print('[WRITE] doc state=to_extract, error cleared')


if __name__ == '__main__':
    main('--confirm' in sys.argv)
