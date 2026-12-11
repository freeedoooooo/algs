"""一次性回填：全库 c1_extract_rule.flow_explanation 用新解释器确定性重生成。

背景：旧解释里写了内部物理地址（p1:t1）与 ref=main 等标识，用户看不懂。
新 rule_explain 改为自然语言（页1表1、作为记录来源）。本脚本从库中
extraction_spec_json 确定性重算 explanation，覆盖全部规则（含无内部标识的，
保证全库格式统一），不修改 spec / 规则内容 / 抽取结果。

用法（以 c1_structure 为顶层包加载，见工作日志 12-03 018 脚本注意）：
    run(dry_run=True)   # 默认预演：只比对，不写库
    run(dry_run=False)  # --confirm 才写库，写前全库备份
"""
import copy
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PARENT = os.path.dirname(ROOT)
if PARENT not in sys.path:
    sys.path.insert(0, PARENT)

from c1_structure import config  # noqa: E402
from c1_structure.agent import rule_explain  # noqa: E402
from c1_structure.store import db  # noqa: E402

import pymysql  # noqa: E402

BACKUP_DIR = os.path.join(config.DATA_DIR, 'backup')


def _jload(raw):
    if raw is None:
        return None
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


def _fetch_all():
    p = db._parts(config.PLATFORM_DB)
    conn = pymysql.connect(
        host=p['host'], port=p['port'], user=p['user'], password=p['password'],
        database=p['database'], charset='utf8mb4', autocommit=False,
        connect_timeout=config.DB_CONNECT_TIMEOUT,
        read_timeout=config.DB_READ_TIMEOUT,
        write_timeout=config.DB_WRITE_TIMEOUT)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT id, name, extraction_spec_json, flow_explanation'
                        ' FROM c1_extract_rule ORDER BY id')
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        conn.close()


def _backup(rows):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    path = os.path.join(BACKUP_DIR,
                        'c1_structure_pre_rule_explanation_human_{}.json'.format(stamp))
    payload = [{'id': r['id'], 'name': r['name'],
                'flow_explanation': r['flow_explanation']} for r in rows]
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    return path


def run(dry_run=True):
    rows = _fetch_all()
    plan = []
    for r in rows:
        spec = _jload(r['extraction_spec_json'])
        if not isinstance(spec, dict) or not spec:
            plan.append({'id': r['id'], 'action': 'skip_no_spec'})
            continue
        new = rule_explain.explain(spec)
        old = r['flow_explanation'] or ''
        plan.append({'id': r['id'], 'action': 'update' if new != old else 'same',
                     'old': old, 'new': new})
    preview = {'total': len(rows),
               'to_update': sum(1 for p in plan if p['action'] == 'update'),
               'same': sum(1 for p in plan if p['action'] == 'same'),
               'skip_no_spec': sum(1 for p in plan
                                   if p['action'] == 'skip_no_spec')}
    if dry_run:
        changed = [p for p in plan if p['action'] == 'update']
        preview['samples'] = [
            {'id': p['id'], 'old_head': p['old'][:200],
             'new_head': p['new'][:200]} for p in changed[:3]]
        print(json.dumps(preview, ensure_ascii=False, indent=1))
        return preview

    backup_path = _backup(rows)
    p = db._parts(config.PLATFORM_DB)
    conn = pymysql.connect(
        host=p['host'], port=p['port'], user=p['user'], password=p['password'],
        database=p['database'], charset='utf8mb4', autocommit=False,
        connect_timeout=config.DB_CONNECT_TIMEOUT,
        read_timeout=config.DB_READ_TIMEOUT,
        write_timeout=config.DB_WRITE_TIMEOUT)
    updated = 0
    try:
        with conn.cursor() as cur:
            for item in plan:
                if item['action'] != 'update':
                    continue
                cur.execute('UPDATE c1_extract_rule SET flow_explanation=%s'
                            ' WHERE id=%s', (item['new'], item['id']))
                updated += 1
        conn.commit()
        # 读回逐条比对
        mismatches = []
        with conn.cursor() as cur:
            cur.execute('SELECT id, flow_explanation FROM c1_extract_rule'
                        ' ORDER BY id')
            now = {r[0]: r[1] for r in cur.fetchall()}
        for item in plan:
            if item['action'] == 'update' and now.get(item['id']) != item['new']:
                mismatches.append(item['id'])
    finally:
        conn.close()
    print(json.dumps({'preview': preview, 'backup': backup_path,
                      'updated': updated, 'mismatches': mismatches},
                     ensure_ascii=False, indent=1))
    return {'preview': preview, 'backup': backup_path,
            'updated': updated, 'mismatches': mismatches}


if __name__ == '__main__':
    run(dry_run='--confirm' not in sys.argv)
