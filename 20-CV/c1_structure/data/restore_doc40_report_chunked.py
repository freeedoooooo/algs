"""一次性回填（分块版）：把已重建的解析报告.html 分块写入资料40的 BLOB。

避免单条 INSERT 携带 22MB 参数被环境拦截：先 INSERT 占位空 content，
再按 1MB 分块 UPDATE ... SET content=CONCAT(content,%s) 累积。
报告来源：data/restore_doc40_report.py 的 _rebuild（从 parse.json 确定性重建）。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from c1_structure import config
from c1_structure.store import db

DOC_ID = 40
REPORT_NAME = '解析报告.html'
CHUNK = 1024 * 1024  # 1MB per SQL parameter


def _find_report():
    """取最近一次 _rebuild 生成的报告文件（tmp/work/doc40_report_*/解析报告.html）。"""
    import glob
    hits = glob.glob(os.path.join(config.TMP_WORK, 'doc40_report_*', REPORT_NAME))
    if not hits:
        raise RuntimeError('未找到重建报告，请先跑 restore_doc40_report.py 预演生成')
    return max(hits, key=os.path.getmtime)


def main():
    path = _find_report()
    size = os.path.getsize(path)
    print('report file:', path, 'bytes:', size)

    conn = db.connect(autocommit=True)
    try:
        with conn.cursor() as cur:
            # 1) 占位：清空旧内容（ON DUPLICATE KEY 覆盖）
            cur.execute(
                'INSERT INTO c1_parse_artifact (doc_id, name, kind, mime, size_bytes, content)'
                ' VALUES (%s,%s,%s,%s,%s,%s)'
                ' ON DUPLICATE KEY UPDATE kind=VALUES(kind), mime=VALUES(mime),'
                ' size_bytes=VALUES(size_bytes), content=VALUES(content)',
                (DOC_ID, REPORT_NAME, 'html', 'text/html', size, b''))
            # 2) 分块追加
            with open(path, 'rb') as fh:
                n = 0
                while True:
                    buf = fh.read(CHUNK)
                    if not buf:
                        break
                    cur.execute(
                        'UPDATE c1_parse_artifact SET content=CONCAT(content,%s)'
                        ' WHERE doc_id=%s AND name=%s',
                        (buf, DOC_ID, REPORT_NAME))
                    n += 1
                    if n % 5 == 0:
                        print('  chunks:', n)
            cur.execute('SELECT LENGTH(content) FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (DOC_ID, REPORT_NAME))
            written = cur.fetchone()[0]
    finally:
        conn.close()
    print('written bytes in db:', written, 'expected:', size)
    if written != size:
        raise SystemExit('SIZE MISMATCH')
    print('[OK] report written')


if __name__ == '__main__':
    main()
