"""将存量抽取规则规范化为显式 extraction_mode；默认预演，历史结果快照不改。"""
import argparse
import json
import os
import sys
from datetime import datetime

from ... import config

# 历史迁移：自包含旧模式推断逻辑，产品代码已移除该契约。
_EXTRACTION_MODES = ('simple', 'complex', 'intelligent')


def _legacy_mode(spec):
    if not isinstance(spec, dict):
        return 'simple'
    mode = spec.get('extraction_mode')
    if mode in _EXTRACTION_MODES:
        return mode
    if spec.get('spec_version') == 3:
        return 'intelligent'
    if spec.get('spec_version') == 2:
        return 'simple' if spec.get('origin') == 'simple' else 'complex'
    return 'simple'
from .. import db
from .apply_to_dev import _dump_sql


def _load_spec(raw):
    if raw is None:
        return {}
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode('utf-8')
    spec = json.loads(raw)
    if not isinstance(spec, dict):
        raise ValueError('extraction_spec_json 须为 JSON 对象')
    return spec


def _normalized_spec(raw):
    spec = _load_spec(raw)
    mode = spec.get('extraction_mode')
    version = spec.get('spec_version')
    if mode is not None:
        if mode not in _EXTRACTION_MODES:
            raise ValueError('非法 extraction_mode: {}'.format(mode))
    elif version in (2, 3):
        mode = _legacy_mode(spec)
    elif not spec:
        mode = 'simple'
    else:
        return None
    normalized = dict(spec)
    normalized['extraction_mode'] = mode
    normalized.pop('spec_version', None)
    normalized.pop('origin', None)
    return normalized


def run(confirm=False):
    conn = db.connect()
    backup = None
    try:
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
            if 'c1_extract_rule' not in tables:
                raise RuntimeError('缺少 c1_extract_rule 表')
            cur.execute('SELECT id, name, extraction_spec_json'
                        ' FROM c1_extract_rule ORDER BY id')
            changes, skipped = [], []
            for rule_id, name, raw in cur.fetchall():
                normalized = _normalized_spec(raw)
                if normalized is None:
                    skipped.append((rule_id, name))
                    continue
                payload = json.dumps(normalized, ensure_ascii=False)
                if payload != raw:
                    changes.append((rule_id, payload))
            print('目标库:', db.safe_detail(config.PLATFORM_DB))
            print('活跃规则: {}；待规范化: {}；保留旧版: {}'.format(
                len(changes) + len(skipped), len(changes), len(skipped)))
            for rule_id, _payload in changes:
                print('  规则 #{} → extraction_mode'.format(rule_id))
            for rule_id, name in skipped:
                print('  保留规则 #{} {}：V1 或未知旧格式，继续走兼容分支'.format(
                    rule_id, name))
            print('历史 c1_extract_result.rule_snapshot_json 保持不变。')
            if not confirm:
                print('[预演] 未写库、未生成备份。确认请加 --confirm。')
                return 0
            if not changes:
                print('无需迁移。')
                return 0
            backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            backup = os.path.join(
                backup_dir, 'c1_structure_pre_extraction_mode_{}.sql'.format(stamp))
            row_count = _dump_sql(conn, sorted(tables), backup)
            if not os.path.getsize(backup):
                raise RuntimeError('备份文件为空，拒绝执行迁移')
            print('全库备份完成: {}（{} 行）'.format(backup, row_count))
            for rule_id, payload in changes:
                cur.execute('UPDATE c1_extract_rule'
                            ' SET extraction_spec_json=%s WHERE id=%s',
                            (payload, rule_id))
            conn.commit()
            print('迁移完成：{} 条活跃规则已规范化。备份: {}'.format(
                len(changes), backup))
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
