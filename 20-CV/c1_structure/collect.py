"""
collect.py — 字段映射 Mapping：c1-structure → 暂存记录集（只认 c1-structure，不认识引擎字段）。

P0：passthrough（无配置整表透传）——每表每行一条记录，键 = 表头原文
（空表头 col_<n>，重名加下标），lineage 逐格（1:N 锚点数组形态）。
被并入跨页合并表的逐页表跳过（避免重复计数）；合并表 cells 逐格带 page，
血缘页码天然正确。P1b 选择器已实现（build/apply_mapping：单源表
table{index|header_contains} × column{name|index}＋重命名）；简单规则保存时把转换译为 pipeline。
extraction_mode=simple/complex 走 collect_logic.build_logic 结构化引擎。
"""
from .adapter.base import RECORDS_SCHEMA
from .agent.document_map import build_document_map, table_source_id
from .extract_mode import uses_logic_engine


def _keys(headers):
    keys, seen = [], {}
    for c, h in enumerate(headers or []):
        k = str(h or '').strip() or 'col_{}'.format(c + 1)
        if k in seen:
            k = '{}_{}'.format(k, c + 1)
        seen[k] = True
        keys.append(k)
    return keys


def _anchor(scope, t, ti, cells, r, c, value, page_default,
            document_map=None):
    if document_map is None:
        if scope == 'page':
            mini = {'pages': [{'index': page_default, 'tables': [t]}]}
        else:
            mini = {'pages': [], 'stitched_tables': [t]}
        document_map = build_document_map(mini)
    source_id = '{}:r{}:c{}'.format(
        table_source_id(scope, ti, page_default), r + 1, c + 1)
    return document_map.anchor(source_id, raw_text=value)


def _candidate_tables(doc):
    """候选源表有序列表（passthrough 迭代序）：非合并页表在前，stitched 表在后。
    每项 (table, scope, table_index, page_default)。映射选择器与透传共用此序。"""
    stitched = doc.get('stitched_tables') or []
    merged = {(part.get('page'), part.get('tbl'))
              for t in stitched for part in (t.get('parts') or [])}
    out = []
    for pg in doc.get('pages') or []:
        for ti, t in enumerate(pg.get('tables') or []):
            if (pg.get('index'), ti) in merged:
                continue
            out.append((t, 'page', ti, pg.get('index')))
    for si, t in enumerate(stitched):
        out.append((t, 'stitched', si, None))
    return out


def passthrough(doc, document_map=None):
    """c1-structure 信封 → 记录列表（values/original/lineage/review）。"""
    from .collect_logic._common import derivation_of
    document_map = document_map or build_document_map(doc)
    records = []

    def add_table(t, scope, ti, page_default):
        keys = _keys(t.get('headers'))
        cells = t.get('cells') or []
        for r, row in enumerate(t.get('rows') or []):
            values, lineage = {}, {}
            for c, key in enumerate(keys):
                v = row[c] if c < len(row) else ''
                values[key] = v
                lineage[key] = [_anchor(scope, t, ti, cells, r, c, v,
                                        page_default, document_map)]
            records.append({
                'index': len(records) + 1, 'record_kind': 'table_row',
                'values': values, 'original': dict(values),
                'lineage': lineage,
                'derivation': {key: derivation_of(items)
                               for key, items in lineage.items()},
                'review': {'state': 'pending', 'at': None},
            })

    for t, scope, ti, page_default in _candidate_tables(doc):
        add_table(t, scope, ti, page_default)
    return records


def _pick_table(cands, sel):
    """table 选择器：index 优先，否则 header_contains 取第一张命中（确定性）。"""
    sel = sel or {}
    i = sel.get('index')
    if isinstance(i, int):
        return cands[i - 1] if 1 <= i <= len(cands) else None
    kw = sel.get('header_contains')
    if kw:
        for c in cands:
            head = ' '.join(str(h or '') for h in (c[0].get('headers') or []))
            if kw in head:
                return c
    return None


def _pick_column(keys, sel):
    """column 选择器：name 命中 _keys 键，否则 index 原始列下标；未命中 None。"""
    sel = sel or {}
    n = sel.get('name')
    if n is not None:
        return keys.index(n) if n in keys else None
    i = sel.get('index')
    return i - 1 if isinstance(i, int) and not isinstance(i, bool) and 1 <= i <= len(keys) else None


def apply_mapping(doc, mapping, document_map=None):
    """单源表选择＋列选择/重命名 → 记录列表；lineage 复用 _anchor（字段级溯源）。
    缺表→0 条；缺列→空值＋空 lineage。"""
    from .collect_logic._common import derivation_of
    document_map = document_map or build_document_map(doc)
    picked = _pick_table(_candidate_tables(doc), (mapping or {}).get('table'))
    if picked is None:
        return []
    t, scope, ti, page_default = picked
    keys = _keys(t.get('headers'))
    cells = t.get('cells') or []
    cols = []
    for f in (mapping or {}).get('fields') or []:
        target = f.get('target')
        if not target:
            continue
        cols.append((target, _pick_column(keys, f.get('column'))))
    records = []
    for r, row in enumerate(t.get('rows') or []):
        values, lineage = {}, {}
        for target, c in cols:
            if c is None:
                values[target] = ''
                lineage[target] = []
            else:
                v = row[c] if c < len(row) else ''
                values[target] = v
                lineage[target] = [_anchor(scope, t, ti, cells, r, c, v,
                                           page_default, document_map)]
        records.append({
            'index': len(records) + 1, 'record_kind': 'table_row',
            'values': values, 'original': dict(values),
            'lineage': lineage,
            'derivation': {key: derivation_of(items)
                           for key, items in lineage.items()},
            'review': {'state': 'pending', 'at': None},
        })
    return records


def build(doc, tpl=None, *, document_map=None):
    """按抽取规则当前定义或结果快照执行。"""
    spec = (tpl or {}).get('extraction_spec_json') or {}
    if uses_logic_engine(spec):
        from .collect_logic import build_logic
        return build_logic(doc, tpl, document_map=document_map)
    if not spec.get('fields'):
        return passthrough(doc, document_map)
    return apply_mapping(doc, spec, document_map)


def build_records_doc(doc, records, *, extract_result_id=None, rule=None,
                      parse_fingerprint=None, output=None, route_snapshot=None):
    """按抽取结果构造 records 信封。"""
    output = output or {'shape': 'list', 'item_kind': 'table_row',
                        'record_unit': 'table_row'}
    return {
        'schema': RECORDS_SCHEMA,
        'extract_result_id': extract_result_id,
        'parse_fingerprint': parse_fingerprint,
        'output': output,
        'route_snapshot': route_snapshot or {},
        'rule': rule or {'name': '规则结果'},
        'records': records,
        'files': [{
            'file_id': (doc.get('file') or {}).get('file_id'),
            'name': (doc.get('file') or {}).get('name'),
            'records': records,
        }],
    }