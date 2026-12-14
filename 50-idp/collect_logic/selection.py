"""通用选表与行筛选：规则只描述语义条件，不保存样本行号。"""
import re

from .. import collect
from ..agent.document_map import table_id_of
from ._common import as_text, box_to_bbox, pick_column
from .spatial import table_in_region
from .temporal import extract_temporal_markers


def _page_for(doc, cand):
    pages = doc.get('pages') or []
    page_default = cand[3]
    return next((p for p in pages if p.get('index') == page_default), None)


def _table_bbox(table):
    boxes = []
    for row in table.get('cells') or []:
        for box in row:
            bbox = box_to_bbox(box)
            if bbox:
                boxes.append(bbox)
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def table_context_texts(doc, cand, *, max_gap=0.18, limit=8):
    """取表附近文字；按垂直距离排序，标题和脚注都可作为选表证据。"""
    page = _page_for(doc, cand)
    table = cand[0] or {}
    bbox = _table_bbox(table)
    if not page or not bbox:
        return []
    space = (table.get('coord') or {}).get('space') or page.get('space') or 'source'
    size = page.get('rectified_size') if space == 'rectified' else page.get('size')
    size = size or []
    if len(size) < 2 or not all(isinstance(v, (int, float)) and v > 0 for v in size[:2]):
        return []
    gap = float(size[1]) * max_gap
    x0, y0, x1, y1 = bbox
    found = []
    for item in page.get('texts') or []:
        box = box_to_bbox(item.get('box'))
        if not box:
            continue
        ix0, iy0, ix1, iy1 = box
        if ix0 >= x0 - 1 and ix1 <= x1 + 1 and iy0 >= y0 - 1 and iy1 <= y1 + 1:
            continue
        overlap = min(x1, ix1) - max(x0, ix0)
        if overlap <= 0 and not (x0 <= (ix0 + ix1) / 2 <= x1):
            continue
        if iy1 <= y0:
            distance = y0 - iy1
        elif iy0 >= y1:
            distance = iy0 - y1
        else:
            distance = 0
        if distance > gap:
            continue
        found.append((distance, 0 if iy1 <= y0 else 1, -iy1,
                      as_text(item.get('text'))))
    found.sort()
    return [item[3] for item in found if item[3]][:limit]


def _criterion_texts(doc, cand, key):
    table = cand[0] or {}
    # *_contains 与 *_regex 共用同一文本源，_match_rule 再按 key 后缀决定
    # 子串还是正则匹配（提示词已承诺 match 支持 *_regex）。
    base = key[:-6] + '_contains' if key.endswith('_regex') else key
    if base == 'header_contains':
        return [as_text(h) for h in table.get('headers') or []]
    if base == 'title_contains':
        return [as_text(table.get('title'))]
    if base == 'context_contains':
        return table_context_texts(doc, cand)
    if base == 'first_column_contains':
        return [as_text((row or [''])[0]) for row in table.get('rows') or []]
    if base == 'row_contains':
        return [as_text(cell) for row in table.get('rows') or [] for cell in row]
    return []


def _match_rule(doc, cand, rule):
    if not isinstance(rule, dict):
        return False
    for key in ('all', 'any'):
        if key not in rule:
            continue
        children = rule.get(key) or []
        if not isinstance(children, list) or not children:
            return False
        results = [_match_rule(doc, cand, child) for child in children]
        if key == 'all' and not all(results):
            return False
        if key == 'any' and not any(results):
            return False
    for key, value in rule.items():
        if key in ('all', 'any'):
            continue
        texts = _criterion_texts(doc, cand, key)
        if not texts:
            return False
        wanted = as_text(value)
        if key.endswith('_regex'):
            try:
                if not any(re.search(wanted, text, re.I) for text in texts):
                    return False
            except re.error:
                return False
        elif not any(wanted.casefold() in text.casefold() for text in texts):
            return False
    return bool(rule)


def filter_region(cands, doc, region):
    if not region:
        return cands
    pages = doc.get('pages') or []
    out = []
    for cand in cands:
        page = _page_for(doc, cand)
        if page is None and region.get('page') is not None:
            page = next((p for p in pages if p.get('index') == region['page']), None)
        if page is not None and table_in_region(cand[0], page, cand[3], region):
            out.append(cand)
    return out


def select_candidates(doc, selector):
    """与历史 index/header_contains/scope/region 语义兼容，并支持 match 条件。

    match 既可写在表选择器顶层，也可嵌在 selector.match（历史提示词写法）；
    两者都生效，顶层优先。生成侧 normalize_table_selectors 会先提升，这里再
    兼容一次，确保存量/手改规则也能正确选表。
    """
    selector = selector or {}
    nested = selector.get('selector')
    if isinstance(nested, dict) and nested.get('match') and not selector.get('match'):
        selector = dict(selector, match=nested['match'])
    cands = collect._candidate_tables(doc)
    idx = selector.get('index')
    source_id = selector.get('source_id') or (selector.get('selector') or {}).get('value')
    source_ids = selector.get('source_ids')
    if isinstance(source_ids, list) and source_ids:
        wanted = {str(s) for s in source_ids}
        picked = [c for c in cands
                  if table_id_of(c[0], c[1], c[2], c[3]) in wanted]
    elif source_id:
        picked = [c for c in cands
                  if table_id_of(c[0], c[1], c[2], c[3]) == source_id]
    elif isinstance(idx, int) and not isinstance(idx, bool):
        picked = [cands[idx - 1]] if 1 <= idx <= len(cands) else []
    elif selector.get('header_contains'):
        wanted = as_text(selector['header_contains']).casefold()
        picked = [c for c in cands if any(
            wanted in as_text(h).casefold() for h in (c[0].get('headers') or []))]
    elif selector.get('scope') == 'all':
        picked = list(cands)
    else:
        picked = list(cands)
    if selector.get('header_contains') and isinstance(idx, int) and not isinstance(idx, bool):
        wanted = as_text(selector['header_contains']).casefold()
        picked = [c for c in picked if any(
            wanted in as_text(h).casefold() for h in (c[0].get('headers') or []))]
    if selector.get('match'):
        picked = [c for c in picked if _match_rule(doc, c, selector['match'])]
    return filter_region(picked, doc, selector.get('region'))


def _column(table, selector):
    return pick_column(collect._keys(table.get('headers')), selector or {'index': 1})


def _value(row, index):
    return row[index] if isinstance(index, int) and 0 <= index < len(row) else ''


def _condition(row, table, cond):
    cond = cond or {}
    index = _column(table, cond.get('column'))
    if index is None:
        return False
    value = _value(row, index)
    op = cond.get('op') or 'eq'
    wanted = cond.get('value')
    if op == 'empty':
        return not as_text(value).strip()
    if op == 'not_empty':
        return bool(as_text(value).strip())
    if op == 'eq':
        return as_text(value).strip() == as_text(wanted).strip()
    if op == 'neq':
        return as_text(value).strip() != as_text(wanted).strip()
    if op == 'contains':
        return as_text(wanted) in as_text(value)
    if op == 'not_contains':
        return as_text(wanted) not in as_text(value)
    if op == 'regex':
        try:
            return re.search(as_text(wanted), as_text(value)) is not None
        except re.error:
            return False
    if op in ('date_between', 'date_overlaps'):
        markers = extract_temporal_markers(value)
        if not markers:
            return False
        start = as_text(cond.get('start'))
        end = as_text(cond.get('end') or start)
        for marker in markers:
            if op == 'date_between' and start <= marker['start'] and marker['end'] <= end:
                return True
            if op == 'date_overlaps' and marker['start'] <= end and marker['end'] >= start:
                return True
        return False
    try:
        left, right = float(value), float(wanted)
    except (TypeError, ValueError):
        return False
    return {'gt': left > right, 'gte': left >= right,
            'lt': left < right, 'lte': left <= right}.get(op, False)


def _range_indexes(rows, table, config):
    start = config.get('start') or {}
    end = config.get('end') or {}
    start_index = next((i for i, row in enumerate(rows)
                        if _condition(row, table, start)), None)
    if start_index is None:
        end_index = next((i for i, row in enumerate(rows)
                          if _condition(row, table, end)), None)
    else:
        end_index = next((i for i, row in enumerate(rows)
                          if i >= start_index and _condition(row, table, end)), None)
    if start_index is None and end_index is None:
        return []
    if start_index is None:
        start_index = 0
    if end_index is None:
        end_index = len(rows) - 1
    if end_index < start_index:
        return []
    return list(range(start_index, end_index + 1))


def _period_indexes(rows, table, config):
    period = config.get('period') or {}
    start = as_text(period.get('start'))
    end = as_text(period.get('end') or start)
    if not start:
        return []
    column = _column(table, config.get('label_column') or {'index': 1})
    if column is None:
        return []
    markers = []
    for i, row in enumerate(rows):
        for marker in extract_temporal_markers(_value(row, column)):
            markers.append((i, marker))
    starts = [i for i, marker in markers if marker['start'] == start
              and marker.get('kind') != 'range']
    ends = [i for i, marker in markers if marker['end'] == end
            and marker.get('kind') == 'date']
    overlaps = [i for i, marker in markers
                if marker['start'] <= end and marker['end'] >= start]
    if not starts and not overlaps:
        return []
    start_index = min(starts or overlaps)
    following = [i for i, marker in markers
                 if i > start_index and marker['start'] > end]
    if ends:
        end_index = max(i for i in ends if i >= start_index)
    elif following:
        end_index = min(following) - 1
    else:
        end_index = len(rows) - 1
    end_index = min(end_index, len(rows) - 1)
    if end_index < start_index:
        return []
    return list(range(start_index, end_index + 1))


def select_row_indexes(table, config):
    """返回保留的行下标；config 为空表示全部保留。"""
    rows = table.get('rows') or []
    config = config or {}
    indexes = _range_indexes(rows, table, config) if config.get('start') or config.get('end') else None
    if config.get('kind') == 'period_block':
        indexes = _period_indexes(rows, table, config)
    if indexes is None:
        indexes = list(range(len(rows)))
    for cond in config.get('where') or []:
        indexes = [i for i in indexes if _condition(rows[i], table, cond)]
    return indexes


def row_selection_summary(table, config, indexes, *, ref='main', scope=None,
                          table_index=None, page=None):
    rows = table.get('rows') or []
    kept = set(indexes)
    excluded = [i for i in range(len(rows)) if i not in kept]
    return {'ref': ref, 'table_scope': scope,
            'table_index': table_index + 1 if isinstance(table_index, int) else None,
            'page': page, 'original_rows': len(rows),
            'selected_rows': len(indexes), 'excluded_rows': len(excluded),
            'first': rows[indexes[0]] if indexes else None,
            'last': rows[indexes[-1]] if indexes else None,
            'excluded_samples': [rows[i] for i in excluded[:3]],
            'filter': config or {}}
