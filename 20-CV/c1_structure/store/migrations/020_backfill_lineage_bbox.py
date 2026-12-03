"""一次性回填 records/2 血缘坐标；默认预演，确认后才写库。

018_evidence_records_v2 把 c1_extract_record_lineage.cell_bbox 换成 bbox，
但明确不转换旧数据，导致历史抽取结果的「数据→原图」定位失效。

本迁移不猜测坐标：对每个缺 bbox 的历史结果，读取该结果冻结的
rule_snapshot_json.extraction_spec 与解析产物，用确定性抽取引擎重放，
按 record_index + field_name + 锚点顺序精确回填新血缘列。

只更新 c1_extract_record_lineage 的证据列；
不改 values/review/业务表/规则/抽取结果状态。
"""
import argparse
import json
import os
import sys
from datetime import datetime

from ... import config
from .. import db
from ..catalog._common import _j, rule_snapshot_parts
from ..content import get_extract
from .apply_to_dev import _dump_sql

_EVIDENCE_COLUMNS = (
    'source_kind', 'source_id', 'anchor_role', 'parse_fingerprint',
    'bbox', 'input_refs_json', 'transforms_json',
)


def _row_dicts(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _legacy_spec(spec):
    """018 之前的规则用 0 基表序号；当前引擎统一 1 基，回填时只做这一处翻译。"""
    tables = []
    for sel in spec.get('tables') or []:
        if isinstance(sel, dict) and sel.get('index') == 0:
            sel = dict(sel, index=1)
        tables.append(sel)
    out = dict(spec)
    if tables:
        out['tables'] = tables
    return out


def _generated_anchors(doc, snapshot):
    """用结果冻结的规则快照重放解析产物，返回按 (index, field) 分组的锚点。"""
    from ...collect_logic.engine import build_logic

    _schema, spec, _meta = rule_snapshot_parts(snapshot)
    if not spec:
        return None
    records = build_logic(doc, {'extraction_spec_json': _legacy_spec(spec)})
    out = {}
    for rec in records or []:
        # records/2 重放产物 index 从 1 开始；018 之前的历史 record_index 从 0 开始。
        index = rec.get('index')
        if isinstance(index, int) and index > 0:
            index -= 1
        for field, anchors in (rec.get('lineage') or {}).items():
            out[(index, field)] = list(anchors or [])
    return out


def plan_backfill(doc, snapshot, rows):
    """生成精确回填计划；不写库。返回 (updates, issues)。

    rows 每项需含：id, record_index, field_name, region_seq, raw_text,
    page, space, bbox。只处理 bbox 为空的行；任何不确定项跳过并记 issue。
    """
    if not doc:
        return [], [{'reason': 'missing_parse_artifact'}]
    generated = _generated_anchors(doc, snapshot)
    if generated is None:
        return [], [{'reason': 'missing_rule_spec'}]

    grouped = {}
    for row in rows:
        if row.get('bbox') not in (None, ''):
            continue
        key = (row['record_index'], row['field_name'])
        grouped.setdefault(key, []).append(row)

    updates, issues = [], []
    for key in sorted(grouped, key=lambda item: (str(item[0]), str(item[1]))):
        targets = sorted(grouped[key], key=lambda row: row.get('region_seq') or 0)
        anchors = generated.get(key) or []
        if len(targets) != len(anchors):
            issues.append({'record_index': key[0], 'field': key[1],
                           'reason': 'anchor_count_mismatch',
                           'stored': len(targets), 'generated': len(anchors)})
            continue
        for row, anchor in zip(targets, anchors):
            bbox = anchor.get('bbox')
            issue = {'record_id': row['id'], 'record_index': key[0],
                     'field': key[1]}
            if not isinstance(bbox, list) or len(bbox) < 4:
                issue['reason'] = 'generated_bbox_missing'
                issues.append(issue)
                continue
            if str(anchor.get('raw_text') or '') != str(row.get('raw_text') or ''):
                issue['reason'] = 'raw_text_mismatch'
                issues.append(issue)
                continue
            if anchor.get('page') != row.get('page'):
                issue['reason'] = 'page_mismatch'
                issues.append(issue)
                continue
            if (anchor.get('space') or 'source') != (row.get('space') or 'source'):
                issue['reason'] = 'space_mismatch'
                issues.append(issue)
                continue
            updates.append({
                'id': row['id'],
                'source_kind': anchor.get('source_kind') or 'cell',
                'source_id': anchor.get('source_id') or '',
                'anchor_role': anchor.get('anchor_role') or 'value',
                'parse_fingerprint': anchor.get('parse_fingerprint'),
                'bbox': json.dumps(bbox, ensure_ascii=False),
                'input_refs_json': json.dumps(
                    anchor.get('input_refs') or [], ensure_ascii=False),
                'transforms_json': json.dumps(
                    anchor.get('transforms') or [], ensure_ascii=False),
            })
    return updates, issues


def _collect(conn, result_id=None):
    with conn.cursor() as cur:
        sql = (
            'SELECT sl.id, sl.record_id, sl.field_name, sl.region_seq,'
            ' sl.page, sl.space, sl.raw_text, sl.bbox,'
            ' sr.extract_result_id, sr.record_index'
            ' FROM c1_extract_record_lineage sl'
            ' JOIN c1_extract_record sr ON sr.id=sl.record_id'
            " WHERE (sl.bbox IS NULL OR sl.bbox='')"
        )
        args = []
        if result_id is not None:
            sql += ' AND sr.extract_result_id=%s'
            args.append(result_id)
        sql += ' ORDER BY sr.extract_result_id, sr.record_index, sl.field_name,' \
               ' sl.region_seq'
        cur.execute(sql, args)
        rows = _row_dicts(cur)
        result_ids = sorted({row['extract_result_id'] for row in rows})
        snapshots = {}
        if result_ids:
            ph = ','.join(['%s'] * len(result_ids))
            cur.execute(
                'SELECT id, doc_id, rule_snapshot_json FROM c1_extract_result'
                ' WHERE id IN ({})'.format(ph), result_ids)
            snapshots = {row['id']: row for row in _row_dicts(cur)}
    return rows, snapshots


def _print_plan(result_id, updates, issues):
    print('目标结果: {}'.format(result_id if result_id is not None else '全部'))
    print('可精确回填: {} 条血缘锚点'.format(len(updates)))
    if issues:
        print('无法精确回填: {} 条'.format(len(issues)))
        counts = {}
        for issue in issues:
            key = issue.get('reason', 'unknown')
            counts[key] = counts.get(key, 0) + 1
        print('  原因分布: ' + '、'.join(
            '{}×{}'.format(key, counts[key]) for key in sorted(counts)))
        for issue in issues[:10]:
            print('  样例: ' + json.dumps(issue, ensure_ascii=False, default=str))
        if len(issues) > 10:
            print('  ... 其余 {} 条已省略'.format(len(issues) - 10))


def run(confirm=False, result_id=None):
    conn = db.connect()
    backup = None
    try:
        print('目标库: ' + db.safe_detail(config.PLATFORM_DB))
        rows, snapshots = _collect(conn, result_id)
        if not rows:
            print('没有缺少 bbox 的历史血缘锚点，无需回填。')
            return 0
        all_updates, all_issues = [], []
        for rid in sorted(snapshots):
            head = snapshots[rid]
            doc = get_extract(head['doc_id'])
            try:
                updates, issues = plan_backfill(
                    doc, _j(head['rule_snapshot_json']),
                    [row for row in rows if row['extract_result_id'] == rid])
            except Exception as exc:
                updates, issues = [], [{'reason': 'replay_failed',
                                        'error': '{}: {}'.format(type(exc).__name__, exc)}]
            all_updates.extend(updates)
            all_issues.extend(issues)
            _print_plan(rid, updates, issues)
        missing = [rid for rid in {row['extract_result_id'] for row in rows}
                   if rid not in snapshots]
        if missing:
            print('缺少结果头，未处理: ' + '、'.join(str(rid) for rid in sorted(missing)))
        print('合计: 可精确回填 {} 条 / 无法精确回填 {} 条'.format(
            len(all_updates), len(all_issues)))
        if not confirm:
            print('[预演] 未写库、未生成备份。确认请加 --confirm。')
            return 0
        if not all_updates:
            print('没有可安全回填的数据，拒绝写库。')
            return 1
        backup_dir = os.path.join(config.DATA_ROOT, 'data', 'backup')
        os.makedirs(backup_dir, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        backup = os.path.join(
            backup_dir, 'c1_structure_pre_lineage_bbox_{}.sql'.format(stamp))
        with conn.cursor() as cur:
            cur.execute('SHOW TABLES')
            tables = {row[0] for row in cur.fetchall()}
        row_count = _dump_sql(conn, sorted(tables), backup)
        if not os.path.getsize(backup):
            raise RuntimeError('备份文件为空，拒绝执行回填')
        print('全库备份完成: {}（{} 行）'.format(backup, row_count))
        sql = ('UPDATE c1_extract_record_lineage SET '
               + ', '.join('{}=%s'.format(col) for col in _EVIDENCE_COLUMNS)
               + ' WHERE id=%s')
        with conn.cursor() as cur:
            for item in all_updates:
                cur.execute(sql, [item[col] for col in _EVIDENCE_COLUMNS]
                            + [item['id']])
        conn.commit()
        with conn.cursor() as cur:
            cur.execute(
                'SELECT COUNT(*) FROM c1_extract_record_lineage'
                " WHERE bbox IS NULL OR bbox=''")
            remaining = cur.fetchone()[0]
        print('回填完成: {} 条；剩余缺坐标 {} 条；备份: {}'.format(
            len(all_updates), remaining, backup))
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
    parser.add_argument('--result-id', type=int, default=None)
    args = parser.parse_args()
    return run(confirm=args.confirm, result_id=args.result_id)


if __name__ == '__main__':
    raise SystemExit(main())
