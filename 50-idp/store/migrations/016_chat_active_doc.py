"""活动资料状态收敛到会话资料关联，移除会话表冗余字段；默认预演。"""
import argparse
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from .apply_to_dev import _dump_sql


def _columns(cur, table):
    cur.execute('SHOW COLUMNS FROM ' + table)
    return {row[0]: row for row in cur.fetchall()}


def _has_index(cur, table, name):
    cur.execute('SHOW INDEX FROM ' + table + " WHERE Key_name=%s", (name,))
    return cur.fetchone() is not None


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
            required = {'c1_chat_thread', 'c1_chat_thread_doc', 'c1_doc'}
            if not required.issubset(tables):
                raise RuntimeError('缺少会话资料关联基础表，请先执行 015 迁移')
            link_columns = _columns(cur, 'c1_chat_thread_doc')
            thread_columns = _columns(cur, 'c1_chat_thread')
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('活动资料与每资料结果选择将只保存在 c1_chat_thread_doc。')
            print('将移除 c1_chat_thread.doc_id 与 selected_result_id。')
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0
            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_chat_active_doc_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))
            if 'is_active' not in link_columns:
                cur.execute(
                    'ALTER TABLE c1_chat_thread_doc'
                    " ADD COLUMN is_active tinyint(1) NOT NULL DEFAULT 0"
                    " COMMENT '是否为会话当前资料' AFTER selected_result_id")
            if not _has_index(cur, 'c1_chat_thread_doc',
                              'idx_chat_thread_doc_active'):
                cur.execute(
                    'ALTER TABLE c1_chat_thread_doc'
                    ' ADD KEY idx_chat_thread_doc_active (thread_id, is_active)')
            active_by_thread = {}
            if 'doc_id' in thread_columns:
                cur.execute('SELECT id, doc_id FROM c1_chat_thread'
                            ' WHERE doc_id IS NOT NULL')
                active_by_thread = {row[0]: row[1] for row in cur.fetchall()}
            cur.execute(
                'SELECT td.thread_id, MIN(td.doc_id) FROM c1_chat_thread_doc td'
                ' LEFT JOIN c1_chat_thread_doc a'
                ' ON a.thread_id=td.thread_id AND a.is_active=1'
                ' WHERE a.doc_id IS NULL GROUP BY td.thread_id')
            for thread_id, first_doc_id in cur.fetchall():
                doc_id = active_by_thread.get(thread_id, first_doc_id)
                cur.execute(
                    'UPDATE c1_chat_thread_doc SET is_active=0'
                    ' WHERE thread_id=%s', (thread_id,))
                cur.execute(
                    'UPDATE c1_chat_thread_doc SET is_active=1'
                    ' WHERE thread_id=%s AND doc_id=%s', (thread_id, doc_id))
            if _has_index(cur, 'c1_chat_thread', 'idx_chat_thread_doc'):
                cur.execute('ALTER TABLE c1_chat_thread'
                            ' DROP INDEX idx_chat_thread_doc')
            if 'doc_id' in thread_columns:
                cur.execute('ALTER TABLE c1_chat_thread DROP COLUMN doc_id')
            if 'selected_result_id' in thread_columns:
                cur.execute(
                    'ALTER TABLE c1_chat_thread DROP COLUMN selected_result_id')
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
