"""为抽取规则新增 flow_explanation（执行流程解释）列并回填存量规则。

默认预演；--confirm 才写库。回填文本由 agent.rule_explain 确定性生成，
不调用 LLM、不改 extraction_spec_json、不改历史抽取结果快照。
"""
import argparse
import os
import sys
from datetime import datetime

from ... import config
from ...agent import rule_explain
from .. import db
from .apply_to_dev import _dump_sql

TABLE = 'c1_extract_rule'
COLUMN = 'flow_explanation'
DEFINITION = "text DEFAULT NULL COMMENT '抽取规则执行流程解释（自动生成，可人工修订）'"


def _columns(cur):
    cur.execute('SHOW COLUMNS FROM `{}`'.format(TABLE))
    return {row[0] for row in cur.fetchall()}


def _load_spec(raw):
    if raw is None:
        return {}
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode('utf-8')
    if isinstance(raw, dict):
        return raw
    try:
        import json
        value = json.loads(raw)
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
            if TABLE not in tables:
                raise RuntimeError('缺少基础表: {}'.format(TABLE))
            columns = _columns(cur)
            if COLUMN in columns:
                print('{} 结构已就绪，无需迁移。'.format(TABLE))
                return 0
            cur.execute('SELECT id, name, extraction_spec_json'
                        ' FROM {} ORDER BY id'.format(TABLE))
            fills = [(rule_explain.explain(_load_spec(raw)), rule_id, name)
                     for rule_id, name, raw in cur.fetchall()]
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('将新增列 {}，回填 {} 条规则（空解释 {} 条）。'.format(
                COLUMN, len(fills),
                sum(1 for text, _id, _name in fills if not text)))
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0
            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_rule_flow_explanation_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))
            cur.execute('ALTER TABLE `{}` ADD COLUMN `{}` {}'.format(
                TABLE, COLUMN, DEFINITION))
            for text, rule_id, _name in fills:
                cur.execute('UPDATE `{}` SET `{}`=%s WHERE id=%s'.format(
                    TABLE, COLUMN), (text or None, rule_id))
            conn.commit()
            print('迁移完成：新增列并回填 {} 条规则。'.format(len(fills)))
            return 0
    except Exception as exc:
        conn.rollback()
        print('迁移失败: {}: {}'.format(type(exc).__name__, exc), file=sys.stderr)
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
