"""将解析报告产物统一改名为 解析报告.html，并更新报告内旧文案。

用法（从 20-CV 目录）：
    python -m c1_structure.store.migrations.009_rename_parse_report
    python -m c1_structure.store.migrations.009_rename_parse_report --confirm

默认只读预演。确认模式先备份全库，再在事务中更新产物名和 HTML 内容；
同一资料已存在新文件名时拒绝迁移，避免覆盖。可重复执行。
"""
import argparse
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from .apply_to_dev import _dump_sql


OLD_NAME = '对照报告.html'
NEW_NAME = '解析报告.html'
RENAMES = (
    (OLD_NAME, NEW_NAME),
    ('test/' + OLD_NAME, 'test/' + NEW_NAME),
)


def _replace_content(data):
    if not isinstance(data, bytes):
        raise TypeError('报告内容须为 bytes')
    text = data.decode('utf-8')
    text = text.replace('解析 · 对照报告', '解析报告')
    text = text.replace('解析对照报告', '解析报告')
    text = text.replace('对照报告', '解析报告')
    return text.encode('utf-8')


def _tables(cur):
    cur.execute('SHOW TABLES')
    return {row[0] for row in cur.fetchall()}


def _rows(cur):
    names = [old for old, _ in RENAMES]
    marks = ','.join(['%s'] * len(names))
    cur.execute(
        'SELECT id,doc_id,name,size_bytes,content FROM c1_parse_artifact'
        ' WHERE name IN (' + marks + ') ORDER BY id', names)
    return cur.fetchall()


def _count(cur, name):
    cur.execute('SELECT COUNT(*) FROM c1_parse_artifact WHERE name=%s', (name,))
    return cur.fetchone()[0]


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            tables = _tables(cur)
            if 'c1_parse_artifact' not in tables:
                raise RuntimeError('缺少产物表 c1_parse_artifact')
            rows = _rows(cur)
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('待迁移报告: {} 份'.format(len(rows)))
            for old, new in RENAMES:
                old_count = _count(cur, old)
                new_count = _count(cur, new)
                print('  {}: {} 份；{} 已存在 {} 份'.format(
                    old, old_count, new, new_count))
            if not rows:
                print('无需迁移。')
                return 0

            targets = {new for _, new in RENAMES}
            for row in rows:
                new_name = row[2].replace(OLD_NAME, NEW_NAME)
                if new_name not in targets:
                    raise RuntimeError('无法识别报告产物名: ' + row[2])
                cur.execute(
                    'SELECT COUNT(*) FROM c1_parse_artifact'
                    ' WHERE doc_id=%s AND name=%s', (row[1], new_name))
                if cur.fetchone()[0]:
                    raise RuntimeError('资料 #{} 同时存在 {} 和 {}，拒绝覆盖'.format(
                        row[1], row[2], new_name))

            content_hits = sum(row[4].count('对照报告'.encode('utf-8'))
                               for row in rows)
            print('报告内旧文案命中: {} 处'.format(content_hits))
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0

            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_report_rename_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))

            for artifact_id, doc_id, old_name, _, content in rows:
                new_name = old_name.replace(OLD_NAME, NEW_NAME)
                new_content = _replace_content(content)
                cur.execute(
                    'UPDATE c1_parse_artifact SET name=%s,content=%s,size_bytes=%s'
                    ' WHERE id=%s',
                    (new_name, new_content, len(new_content), artifact_id))
                print('  已更新: 资料 #{} {} -> {}'.format(
                    doc_id, old_name, new_name))
            conn.commit()

            for old, new in RENAMES:
                if _count(cur, old):
                    raise RuntimeError('迁移后仍存在旧报告产物: ' + old)
            print('迁移完成，{} 份报告已统一为“解析报告”。备份: {}'.format(
                len(rows), backup))
            return 0
    except Exception as exc:
        conn.rollback()
        print('迁移失败: {}: {}'.format(type(exc).__name__, exc), file=sys.stderr)
        print('未提交事务已回滚。备份: {}'.format(
            backup or '尚未生成'), file=sys.stderr)
        return 1
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm', action='store_true',
                        help='确认执行；默认只读预演，确认模式先备份全库。')
    args = parser.parse_args()
    return run(args.confirm)


if __name__ == '__main__':
    raise SystemExit(main())
