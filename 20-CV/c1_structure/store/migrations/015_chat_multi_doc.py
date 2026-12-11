"""会话支持多文档：资料关联、每资料结果选择、消息资料归属；默认预演。"""
import argparse
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from .apply_to_dev import _dump_sql


DDL = [
    """CREATE TABLE IF NOT EXISTS c1_chat_thread_doc (
      thread_id bigint NOT NULL,
      doc_id bigint NOT NULL,
      selected_result_id bigint DEFAULT NULL,
      created_at datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (thread_id, doc_id),
      KEY idx_chat_thread_doc_doc (doc_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]


def _columns(cur, table):
    cur.execute('SHOW COLUMNS FROM ' + table)
    return {row[0]: row for row in cur.fetchall()}


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
            if not {'c1_chat_thread', 'c1_chat_message', 'c1_doc'}.issubset(tables):
                raise RuntimeError('缺少聊天或资料基础表，请先执行 014 迁移')
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('将新增会话资料关联表和消息资料归属；历史单文档会话会自动回填。')
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0
            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_chat_multi_doc_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))
            for sql in DDL:
                cur.execute(sql)
            needs_message_backfill = 'c1_chat_thread_doc' not in tables
            columns = _columns(cur, 'c1_chat_message')
            if 'doc_id' not in columns:
                needs_message_backfill = True
                cur.execute(
                    'ALTER TABLE c1_chat_message ADD COLUMN doc_id bigint DEFAULT NULL'
                    " COMMENT '消息所属资料；空为通用交流' AFTER thread_id")
            cur.execute('SHOW INDEX FROM c1_chat_message'
                        " WHERE Key_name='idx_chat_message_doc'")
            if not cur.fetchone():
                cur.execute('ALTER TABLE c1_chat_message'
                            ' ADD KEY idx_chat_message_doc (doc_id, id)')
            cur.execute(
                'INSERT IGNORE INTO c1_chat_thread_doc'
                ' (thread_id, doc_id, selected_result_id)'
                ' SELECT id, doc_id, selected_result_id FROM c1_chat_thread'
                ' WHERE doc_id IS NOT NULL')
            if needs_message_backfill:
                cur.execute(
                    'UPDATE c1_chat_message m JOIN c1_chat_thread t'
                    ' ON t.id=m.thread_id SET m.doc_id=t.doc_id'
                    ' WHERE m.doc_id IS NULL AND t.doc_id IS NOT NULL')
            conn.commit()
            cur.execute('SELECT COUNT(*) FROM c1_chat_thread_doc')
            print('迁移完成：{} 条会话资料关联。备份: {}'.format(
                cur.fetchone()[0], backup))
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
