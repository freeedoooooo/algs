"""回填存量 parse.json 的文档物理地址（默认预演，--confirm 才写库）。

与 adapter.base._stamp_ids 的固化规则一致：
  p{n} / p{n}:g1 / p{n}:t{i} / s{n}
幂等：已有 source_id 的表/页跳过；不修改 rows/headers 等解析数据，
不改抽取结果/规则/业务表。
"""
import argparse
import json
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from .apply_to_dev import _dump_sql


def _stamp(doc):
    """返回 (是否改动, 说明列表)；原地修改 doc。"""
    if not isinstance(doc, dict):
        return False, []
    changes = []
    for pg in doc.get('pages') or []:
        if not isinstance(pg, dict):
            continue
        page_no = pg.get('index') or 1
        if not pg.get('source_id'):
            pg['source_id'] = 'p{}'.format(page_no)
            changes.append('page p{}'.format(page_no))
        if not pg.get('region_id'):
            pg['region_id'] = 'p{}:g1'.format(page_no)
            changes.append('region p{}:g1'.format(page_no))
        for ti, table in enumerate(pg.get('tables') or [], 1):
            if isinstance(table, dict) and not table.get('source_id'):
                table['source_id'] = 'p{}:t{}'.format(page_no, ti)
                changes.append('table p{}:t{}'.format(page_no, ti))
    for si, table in enumerate(doc.get('stitched_tables') or [], 1):
        if isinstance(table, dict) and not table.get('source_id'):
            table['source_id'] = 's{}'.format(si)
            changes.append('stitched s{}'.format(si))
    return bool(changes), changes


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
            if 'c1_parse_artifact' not in tables:
                raise RuntimeError('缺少 c1_parse_artifact 表')
            cur.execute('SELECT doc_id, content FROM c1_parse_artifact'
                        ' WHERE name=%s ORDER BY doc_id', (config.PARSE_JSON,))
            pending = []
            total = 0
            for doc_id, content in cur.fetchall():
                total += 1
                try:
                    doc = json.loads(content.decode('utf-8')
                                     if isinstance(content, bytes) else content)
                except Exception:
                    continue
                changed, notes = _stamp(doc)
                if changed:
                    payload = json.dumps(doc, ensure_ascii=False,
                                         separators=(',', ':')).encode('utf-8')
                    pending.append((doc_id, payload, notes))
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('parse.json 总数: {}；待回填: {}；已固化: {}'.format(
                total, len(pending), total - len(pending)))
            for doc_id, _payload, notes in pending:
                print('  doc {}：{}'.format(doc_id, ', '.join(notes[:6])
                                            + ('…' if len(notes) > 6 else '')))
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0
            if not pending:
                print('无需迁移。')
                return 0
            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_parse_ids_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))
            for doc_id, payload, _notes in pending:
                cur.execute('UPDATE c1_parse_artifact SET content=%s, size_bytes=%s'
                            ' WHERE doc_id=%s AND name=%s',
                            (payload, len(payload), doc_id, config.PARSE_JSON))
            conn.commit()
            print('回填完成：{} 份 parse.json 已固化地址。备份: {}'.format(
                len(pending), backup))
            return 0
    except Exception as exc:
        conn.rollback()
        print('回填失败: {}: {}'.format(type(exc).__name__, exc), file=sys.stderr)
        print('备份: {}'.format(backup or '尚未生成'), file=sys.stderr)
        return 1
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm', action='store_true')
    return run(parser.parse_args().confirm)


if __name__ == '__main__':
    raise SystemExit(main())
