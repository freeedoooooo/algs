"""增加项目手动排序；默认只读预演，--confirm 先备份全库。"""
import argparse
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from .apply_to_dev import _dump_sql


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
            if 'c1_project' not in tables:
                raise RuntimeError('缺少项目表 c1_project')
            cur.execute('SHOW COLUMNS FROM c1_project')
            columns = {row[0]: row for row in cur.fetchall()}
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('将为项目增加 sort_order，并按当前顺序回填。')
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0
            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_project_order_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))
            if 'sort_order' not in columns:
                cur.execute(
                    'ALTER TABLE c1_project ADD COLUMN sort_order int NOT NULL'
                    " DEFAULT 0 COMMENT '手动排序值' AFTER is_default")
            cur.execute(
                'UPDATE c1_project p JOIN'
                ' (SELECT id, ROW_NUMBER() OVER (ORDER BY is_default DESC, id) - 1 AS pos'
                '  FROM c1_project) ordered ON p.id=ordered.id'
                ' SET p.sort_order=ordered.pos')
            conn.commit()
            print('迁移完成：项目排序已初始化。备份: {}'.format(backup))
            return 0
    except Exception as exc:
        conn.rollback()
        print('迁移失败: {}: {}'.format(type(exc).__name__, exc), file=sys.stderr)
        print('已提交的 DDL 保留，可修复后重跑。备份: {}'.format(
            backup or '尚未生成'), file=sys.stderr)
        return 1
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm', action='store_true')
    return run(parser.parse_args().confirm)


if __name__ == '__main__':
    raise SystemExit(main())
