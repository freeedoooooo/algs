"""新增持久化聊天会话与消息；默认预演，--confirm 先备份全库。"""
import argparse
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from .apply_to_dev import _dump_sql


DDL = [
    """CREATE TABLE IF NOT EXISTS c1_chat_thread (
      id bigint NOT NULL AUTO_INCREMENT,
      project_id bigint NOT NULL,
      doc_id bigint DEFAULT NULL,
      title varchar(200) NOT NULL,
      selected_result_id bigint DEFAULT NULL,
      created_at datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
      updated_at datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (id), KEY idx_chat_thread_project (project_id, updated_at),
      KEY idx_chat_thread_doc (doc_id, updated_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS c1_chat_message (
      id bigint NOT NULL AUTO_INCREMENT,
      thread_id bigint NOT NULL,
      role varchar(16) NOT NULL,
      content_text mediumtext NOT NULL,
      kind varchar(32) NOT NULL DEFAULT 'text',
      payload_json json DEFAULT NULL,
      created_at datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (id), KEY idx_chat_message_thread (thread_id, id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
            if not {'c1_project', 'c1_doc', 'c1_extract_result'}.issubset(tables):
                raise RuntimeError('缺少项目或资料基础表')
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('将新增 c1_chat_thread 与 c1_chat_message；不会修改资料与抽取记录。')
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0
            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(backup_dir, 'c1_structure_pre_chat_threads_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))
            for sql in DDL:
                cur.execute(sql)
            conn.commit()
            print('迁移完成：聊天会话表已就绪。备份: {}'.format(backup))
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
