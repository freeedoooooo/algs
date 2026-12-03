"""一次性数据修正：给规则 60 加 2025 年行过滤（period_block）。

会话15 需求：抽取「公司股东权益变动表」本年(2025)所有行+列，非合并表、
不要 2024 对比期。原规则无 row_filter，两年 28 行全抽了；目标表 p60:t1
行 0-13 为 2024、行 14-27 为 2025，period_block 可精确切出后 14 行。

用法（在 workspace 根执行）：
    # 只读预演：
    D:/miniforge3/envs/paddle/python.exe data/fix_rule60_year_filter.py
    # 确认后写库：
    D:/miniforge3/envs/paddle/python.exe data/fix_rule60_year_filter.py --confirm

不写产品代码运行时兜底；只改这一条规则数据。执行前建议备份该行。
"""
import sys
import json

ROOT = 'D:/PROJECT_HU/github/freeedoooooo/algs/20-CV'
sys.path.insert(0, ROOT)

RULE_ID = 60
ROW_FILTER = {
    'kind': 'period_block',
    'period': {'start': '2025-01-01', 'end': '2025-06-30'},
    'label_column': {'index': 1},
}


def _load_spec():
    from c1_structure.store import db
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT name, extraction_spec_json FROM c1_extract_rule WHERE id=%s',
                        (RULE_ID,))
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        raise SystemExit('规则 {} 不存在'.format(RULE_ID))
    spec = json.loads(row[1]) if isinstance(row[1], str) else (row[1] or {})
    return row[0], spec


def _preview(name, spec):
    from c1_structure import service
    from c1_structure.agent.gate import execute_plan
    from c1_structure.store import catalog, content
    from c1_structure.extract_mode import extraction_mode
    # 注入改后的 spec 只读预演（不改库），核对行数与年份边界
    patched = json.loads(json.dumps(spec))
    patched.setdefault('records', {})['row_filter'] = ROW_FILTER
    print('rule:', name)
    print('patch row_filter:', json.dumps(ROW_FILTER, ensure_ascii=False))
    print('--- dry-run with patched spec (no DB write) ---')
    doc = content.get_extract(40)
    f = catalog.get_file(40)
    document_map = service._execution_context(doc, f)
    tpl = {'extraction_spec_json': patched, 'rule_id': RULE_ID}
    route, plan = service._plan_and_route(doc, tpl, document_map)
    if plan is None:
        raise SystemExit('预演失败：规则直驱未生成 plan，route={}'.format(
            route.get('question') if route else None))
    plan['extraction_mode'] = extraction_mode(patched)
    recs, gate, _diag = execute_plan(doc, plan, route, document_map)
    print('gate:', gate.get('status'), gate.get('blocking_errors'))
    print('records:', len(recs))
    if recs:
        first = str(recs[0]['values'].get('行项目', ''))
        last = str(recs[-1]['values'].get('行项目', ''))
        print('first:', first)
        print('last :', last)
        bad = [r for r in recs if '2024' in str(r['values'].get('行项目', ''))]
        print('2024 rows leaked:', len(bad))
    return len(recs), gate.get('status')


def main(confirm=False):
    name, spec = _load_spec()
    n, status = _preview(name, spec)
    if not confirm:
        print('\n[DRY-RUN] 未写库。确认无误后加 --confirm 执行。')
        return
    if n != 14 or status != 'passed':
        raise SystemExit('预演未达预期（需 14 行且门禁 passed），拒绝写库')

    from c1_structure.store import catalog
    patched = json.loads(json.dumps(spec))
    patched.setdefault('records', {})['row_filter'] = ROW_FILTER
    catalog.update_rule(RULE_ID, extraction_spec_json=patched)
    print('\n[COMMITTED] 规则 {} 已写入 row_filter'.format(RULE_ID))


if __name__ == '__main__':
    main(confirm='--confirm' in sys.argv)
