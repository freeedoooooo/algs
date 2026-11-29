"""引入项目归属：默认项目、历史资料回填、c1_doc.project_id 非空约束。

默认只读预演；--confirm 先备份全库。DDL 会隐式提交，脚本按步骤幂等恢复。
"""
import argparse
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from .apply_to_dev import _dump_sql


def _tables(cur):
    cur.execute('SHOW TABLES')
    return {row[0] for row in cur.fetchall()}


def _columns(cur, table):
    cur.execute('SHOW COLUMNS FROM ' + table)
    return {row[0]: row for row in cur.fetchall()}


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            tables = _tables(cur)
            if 'c1_doc' not in tables:
                raise RuntimeError('缺少文档表 c1_doc')
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('将创建 c1_project，并确保每份资料归属一个项目。')
            print('历史资料统一归入“默认项目”。')
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0

            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_project_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))

            cur.execute(
                'CREATE TABLE IF NOT EXISTS c1_project ('
                ' id bigint NOT NULL AUTO_INCREMENT,'
                " name varchar(100) NOT NULL COMMENT '项目名称',"
                " description varchar(512) DEFAULT NULL COMMENT '项目说明',"
                " code varchar(100) NOT NULL DEFAULT 'default' COMMENT '项目编码',"
                ' is_default tinyint NOT NULL DEFAULT 0,'
                ' created_at datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,'
                ' PRIMARY KEY (id), UNIQUE KEY uk_project_name (name),'
                ' UNIQUE KEY uk_project_code (code)'
                ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                " COLLATE=utf8mb4_0900_ai_ci COMMENT='项目：资料的业务归属'")
            cur.execute(
                "INSERT INTO c1_project (name, description, code, is_default)"
                " SELECT '默认项目', '历史资料自动迁移的默认归属', 'default', 1"
                " WHERE NOT EXISTS (SELECT 1 FROM c1_project"
                " WHERE code='default' OR name='默认项目')")
            cur.execute(
                "UPDATE c1_project SET is_default=1, code='default'"
                " WHERE id=(SELECT id FROM (SELECT MIN(id) id FROM c1_project"
                " WHERE code='default' OR name='默认项目') t)")
            cur.execute(
                'UPDATE c1_project p JOIN'
                ' (SELECT id FROM c1_project WHERE code=\'default\' LIMIT 1) d'
                ' ON p.id=d.id SET p.is_default=1'
                ' WHERE p.is_default=0')
            cur.execute('SELECT id FROM c1_project WHERE code=\'default\' LIMIT 1')
            project_id = cur.fetchone()[0]

            columns = _columns(cur, 'c1_doc')
            if 'project_id' not in columns:
                cur.execute(
                    'ALTER TABLE c1_doc ADD COLUMN project_id bigint NULL'
                    " COMMENT '所属项目 ID' AFTER id")
            cur.execute('UPDATE c1_doc SET project_id=%s WHERE project_id IS NULL',
                        (project_id,))
            columns = _columns(cur, 'c1_doc')
            if columns['project_id'][2] == 'YES':
                cur.execute('ALTER TABLE c1_doc MODIFY COLUMN project_id bigint'
                            " NOT NULL COMMENT '所属项目 ID'")
            cur.execute('SHOW INDEX FROM c1_doc WHERE Key_name=\'idx_doc_project\'')
            if not cur.fetchone():
                cur.execute('ALTER TABLE c1_doc ADD KEY idx_doc_project (project_id)')
            conn.commit()

            cur.execute('SELECT COUNT(*) FROM c1_doc WHERE project_id=%s',
                        (project_id,))
            print('迁移完成：默认项目 #{}，归属资料 {} 份。备份: {}'.format(
                project_id, cur.fetchone()[0], backup))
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
