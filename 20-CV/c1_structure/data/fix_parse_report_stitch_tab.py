"""一次性回填：修复存量「解析报告.html」中跨页合并 tab 不克隆内容的问题。

历史报告把旧版 report.js 内联进 HTML：activateTab() 调用了 ensureStitch()，
但用户直接点击 .ctab 时没有调用，导致「跨页合并」面板空白。
本脚本不重新解析、不改 parse.json / 抽取结果 / 规则，只从已有 parse.json
确定性重建「解析报告.html」，写回前备份旧报告 BLOB。

默认预演；--confirm 才写库。可用 --doc-id 只处理指定资料。
用法（从 20-CV 目录以 c1_structure 为顶层包运行）：
    python data/fix_parse_report_stitch_tab.py
    python data/fix_parse_report_stitch_tab.py --doc-id 41 --confirm
"""
import argparse
import json
import os
import sys
import tempfile
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from c1_structure import config
from c1_structure.store import db

REPORT_NAME = '解析报告.html'
NEEDLE = b"if(t==='stitch') ensureStitch(card);"


def _connect_long():
    import pymysql
    p = db._parts(db.resolve_conn(config.PLATFORM_DB))
    return pymysql.connect(
        host=p['host'], port=p['port'], user=p['user'],
        password=p['password'], database=p['database'],
        charset='utf8mb4', autocommit=False, connect_timeout=5,
        read_timeout=120, write_timeout=300)


def _reports(doc_id=None):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            sql = ('SELECT doc_id, content FROM c1_parse_artifact'
                   ' WHERE name=%s')
            params = [REPORT_NAME]
            if doc_id is not None:
                sql += ' AND doc_id=%s'
                params.append(doc_id)
            sql += ' ORDER BY doc_id'
            cur.execute(sql, params)
            return [(row[0], row[1]) for row in cur.fetchall()]
    finally:
        conn.close()


def _parse_content(doc_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT content FROM c1_parse_artifact'
                        ' WHERE doc_id=%s AND name=%s', (doc_id, config.PARSE_JSON))
            row = cur.fetchone()
        if not row:
            return None
        raw = row[0]
        return json.loads(raw.decode('utf-8') if isinstance(raw, bytes) else raw)
    finally:
        conn.close()


def _rebuild(doc):
    from c1_structure.parse_report import builder
    tmp = tempfile.mkdtemp(prefix='fix_report_', dir=config.TMP_WORK)
    out = os.path.join(tmp, REPORT_NAME)
    builder.build([doc], out, params=doc.get('params') or {})
    with open(out, 'rb') as fh:
        data = fh.read()
    if data.count(NEEDLE) < 2:
        raise RuntimeError('重建报告仍缺 .ctab 点击克隆钩子，拒绝写库')
    return data


def run(doc_id=None, confirm=False):
    reports = _reports(doc_id)
    print('目标库:', db.safe_detail(config.PLATFORM_DB))
    print('报告总数:', len(reports))
    pending = []
    skipped = []
    missing_parse = []
    for did, raw in reports:
        if isinstance(raw, str):
            raw = raw.encode('utf-8')
        if raw.count(NEEDLE) >= 2:
            skipped.append(did)
            continue
        doc = _parse_content(did)
        if doc is None:
            missing_parse.append(did)
            continue
        try:
            data = _rebuild(doc)
        except Exception as exc:
            print('  doc {} 重建失败: {}: {}'.format(did, type(exc).__name__, exc),
                  file=sys.stderr)
            continue
        pending.append((did, raw, data))
    print('已有修复:', len(skipped), skipped)
    print('缺 parse.json:', len(missing_parse), missing_parse)
    print('待回填:', len(pending), [item[0] for item in pending])
    if not confirm:
        print('[预演] 未写库。确认请加 --confirm。')
        return 0
    if not pending:
        print('无需回填。')
        return 0
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    backup_dir = os.path.join(
        config.DATA_ROOT, 'data', 'backup', 'parse_report_stitch_' + stamp)
    os.makedirs(backup_dir, exist_ok=True)
    for did, old, _new in pending:
        path = os.path.join(backup_dir, 'doc_{}_report.html'.format(did))
        with open(path, 'wb') as fh:
            fh.write(old)
    print('旧报告备份:', backup_dir)

    conn = _connect_long()
    try:
        with conn.cursor() as cur:
            for did, _old, data in pending:
                cur.execute(
                    'UPDATE c1_parse_artifact SET content=%s, size_bytes=%s'
                    ' WHERE doc_id=%s AND name=%s',
                    (data, len(data), did, REPORT_NAME))
        conn.commit()
    finally:
        conn.close()
    print('回填完成: {} 份报告。'.format(len(pending)))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--doc-id', type=int)
    parser.add_argument('--confirm', action='store_true')
    args = parser.parse_args()
    return run(args.doc_id, args.confirm)


if __name__ == '__main__':
    raise SystemExit(main())
