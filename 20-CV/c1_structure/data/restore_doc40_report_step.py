"""一次性回填（分步续写）：每次调用从当前 DB content 长度续写最多 N 个 1MB 块。

环境对单进程写库总量有限制，故拆成多次调用；占位 INSERT 由本脚本首次完成。
报告来源：tmp/work/doc40_report_*/解析报告.html（_rebuild 从 parse.json 生成）。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from c1_structure import config
from c1_structure.store import db

DOC_ID = 40
REPORT_NAME = '解析报告.html'
CHUNK = 1024 * 1024
MAX_CHUNKS = 5  # 每次调用最多写 5MB


def _find_report():
    import glob
    hits = glob.glob(os.path.join(config.TMP_WORK, 'doc40_report_*', REPORT_NAME))
    if not hits:
        raise RuntimeError('未找到重建报告')
    return max(hits, key=os.path.getmtime)


def main():
    path = _find_report()
    size = os.path.getsize(path)
    conn = db.connect(autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT LENGTH(content) FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (DOC_ID, REPORT_NAME))
            row = cur.fetchone()
            current = row[0] if row else None
            if current is None:
                cur.execute(
                    'INSERT INTO c1_parse_artifact (doc_id,name,kind,mime,size_bytes,content)'
                    ' VALUES (%s,%s,%s,%s,%s,%s)',
                    (DOC_ID, REPORT_NAME, 'html', 'text/html', size, b''))
                current = 0
            print('file size:', size, 'db current:', current)
            if current >= size:
                print('[DONE] already complete')
                return
            with open(path, 'rb') as fh:
                fh.seek(current)
                written = 0
                for _ in range(MAX_CHUNKS):
                    buf = fh.read(CHUNK)
                    if not buf:
                        break
                    cur.execute('UPDATE c1_parse_artifact SET content=CONCAT(content,%s)'
                                ' WHERE doc_id=%s AND name=%s',
                                (buf, DOC_ID, REPORT_NAME))
                    written += len(buf)
            cur.execute('SELECT LENGTH(content) FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (DOC_ID, REPORT_NAME))
            now = cur.fetchone()[0]
    finally:
        conn.close()
    print('wrote this call:', written, 'db now:', now, '/', size)
    if now == size:
        print('[COMPLETE] report fully written')


if __name__ == '__main__':
    main()
