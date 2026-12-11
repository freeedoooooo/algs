"""升级到 records/2 证据模型；默认预演，旧血缘不转换，执行前全库备份。"""
import argparse
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from .apply_to_dev import _dump_sql

ADDITIONS = {
    'c1_extract_result': {
        'route_snapshot_json': "json DEFAULT NULL COMMENT '本次路由决策快照'",
        'plan_snapshot_json': "json DEFAULT NULL COMMENT '本次单文档执行计划快照'",
        'parse_fingerprint': "varchar(80) DEFAULT NULL COMMENT '计划绑定的解析指纹'",
        'gate_result_json': "json DEFAULT NULL COMMENT '本次结构门禁结果'",
    },
    'c1_extract_record': {
        'derivation_json': "json DEFAULT NULL COMMENT '字段级输入证据与转换链'",
    },
    'c1_extract_record_lineage': {
        'source_kind': "varchar(16) NOT NULL DEFAULT 'cell' COMMENT 'cell/row/block/text_line/region/page/derived'",
        'source_id': "varchar(160) NOT NULL DEFAULT '' COMMENT 'DocumentMap 资源 ID'",
        'anchor_role': "varchar(16) NOT NULL DEFAULT 'value' COMMENT 'value/label/input'",
        'parse_fingerprint': "varchar(80) DEFAULT NULL COMMENT '证据对应的解析指纹'",
        'bbox': "varchar(128) DEFAULT NULL COMMENT '[x0,y0,x1,y1] JSON 字符串'",
        'input_refs_json': "json DEFAULT NULL COMMENT '派生值输入证据 ID'",
        'transforms_json': "json DEFAULT NULL COMMENT '按执行顺序记录的转换链'",
    },
}
DROPS = {
    'c1_extract_record_lineage': ('table_index', 'table_scope', 'cell_bbox'),
}


def _columns(cur, table):
    cur.execute('SHOW COLUMNS FROM `{}`'.format(table))
    return {row[0] for row in cur.fetchall()}


def _statements(cur):
    statements = []
    for table, additions in ADDITIONS.items():
        existing = _columns(cur, table)
        clauses = ['ADD COLUMN `{}` {}'.format(name, definition)
                   for name, definition in additions.items() if name not in existing]
        clauses.extend('DROP COLUMN `{}`'.format(name)
                       for name in DROPS.get(table, ()) if name in existing)
        if clauses:
            statements.append('ALTER TABLE `{}` {}'.format(table, ', '.join(clauses)))
    return statements


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
            missing = [table for table in ADDITIONS if table not in tables]
            if missing:
                raise RuntimeError('缺少基础表: {}'.format('、'.join(missing)))
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            statements = _statements(cur)
            if not statements:
                print('records/2 结构已就绪，无需迁移。')
                return 0
            print('将执行 {} 条 ALTER；旧血缘列不会转换。'.format(len(statements)))
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0
            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_evidence_records_v2_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))
            for statement in statements:
                cur.execute(statement)
                print('已执行:', statement.split(' ADD COLUMN')[0].split(' DROP COLUMN')[0])
            for table, additions in ADDITIONS.items():
                columns = _columns(cur, table)
                absent = [name for name in additions if name not in columns]
                remaining = [name for name in DROPS.get(table, ()) if name in columns]
                if absent or remaining:
                    raise RuntimeError('{} 校验失败: 缺失={} 残留={}'.format(
                        table, absent, remaining))
            print('迁移完成，结构校验通过。备份: {}'.format(backup))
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
