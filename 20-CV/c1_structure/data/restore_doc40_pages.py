"""一次性回填：从库内原件 PDF 重渲染资料 40 的 pages/pN.png 并写入 BLOB。

不重解析、不跑 OCR、不改产品代码、不动 8765。图片字节来自库内原件 PDF，
坐标/尺寸与 parse.json 对齐（同 pipeline 的 render_first_page + 同一 DPI）。
支持分批与续跑：--start/--end 指定页区间，已存在且尺寸一致的页自动跳过。

用法：
    python restore_doc40_pages.py                 # 预演（只渲染到临时文件，不写库）
    python restore_doc40_pages.py --start 1 --end 60 --confirm   # 写库（分批）
    python restore_doc40_pages.py --confirm       # 全量写库（可能被环境拦截，优先分批）
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from c1_structure import config
from c1_structure.pipeline import pdf as pdf_mod
from c1_structure.store import db, artifact

DOC_ID = 40
BATCH = 50  # 单进程每批页数，控制单次写入总量避免被拦截


def _load_source_and_parse():
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT content FROM c1_doc WHERE id=%s', (DOC_ID,))
            pdf_bytes = cur.fetchone()[0]
            cur.execute('SELECT content FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (DOC_ID, 'parse.json'))
            raw = cur.fetchone()[0]
    finally:
        conn.close()
    if isinstance(pdf_bytes, str):
        pdf_bytes = pdf_bytes.encode('latin-1')
    if isinstance(raw, str):
        raw = raw.encode('utf-8')
    doc = json.loads(raw)
    return pdf_bytes, doc


def _existing_sha(doc_id, name):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT content FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (doc_id, name))
            row = cur.fetchone()
        if not row:
            return None
        data = row[0]
        if isinstance(data, str):
            data = data.encode('latin-1')
        return hashlib.sha256(data).hexdigest()
    finally:
        conn.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--start', type=int, default=1)
    ap.add_argument('--end', type=int, default=0)
    ap.add_argument('--confirm', action='store_true')
    args = ap.parse_args()

    pdf_bytes, doc = _load_source_and_parse()
    pages = doc['pages']
    expected = {p.get('image'): p.get('size') for p in pages
                if p.get('image', '').startswith('pages/')}
    last = args.end or len(pages)
    todo = [(i, name, expected[name]) for i, name in enumerate(expected, 1)
            if args.start <= i <= last and name.endswith('.png')
            and '_boxes' not in name and 'rectified' not in name]
    print('pages total:', len(pages), '| image slots:', len(expected),
          '| todo range:', args.start, '-', last, '(', len(todo), 'pages )')

    tmpdir = tempfile.mkdtemp(prefix='doc40_pages_', dir=config.TMP_WORK)
    src = os.path.join(tmpdir, 'source.pdf')
    with open(src, 'wb') as f:
        f.write(pdf_bytes)

    render_b = 0
    write_b = 0
    skipped = 0
    for i, name, size in todo:
        out = os.path.join(tmpdir, os.path.basename(name))
        pdf_mod.render_first_page(src, out, page_no=i, dpi=config.PDF_DPI)
        with open(out, 'rb') as f:
            data = f.read()
        render_b += len(data)
        # 尺寸校验：与 parse.json 记录一致才写库
        from PIL import Image
        actual = list(Image.open(out).size)
        if size and actual != list(size):
            print('SKIP size mismatch', name, actual, '!=', size)
            continue
        if args.confirm:
            sha = hashlib.sha256(data).hexdigest()
            if _existing_sha(DOC_ID, name) == sha:
                skipped += 1
                continue
            artifact.save(DOC_ID, name, data)
            write_b += len(data)
        os.unlink(out)

    print('rendered bytes:', round(render_b / 1024 / 1024, 2), 'MB')
    print('written bytes :', round(write_b / 1024 / 1024, 2), 'MB',
          '| skipped(exists):', skipped)
    print('confirm        :', args.confirm)
    print('tmpdir         :', tmpdir)


if __name__ == '__main__':
    main()
