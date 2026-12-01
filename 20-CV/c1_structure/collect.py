"""c1-structure 表格透传与证据锚点工具。

passthrough 每表每行一条记录，键为表头原文，lineage 逐格保留 1:N 锚点。
被并入跨页合并表的逐页表跳过，避免重复计数。
"""
from .agent.document_map import build_document_map, table_source_id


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
