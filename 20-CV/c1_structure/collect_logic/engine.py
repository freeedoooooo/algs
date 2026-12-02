"""抽取引擎：算子管道执行 + 记录切分策略。

引擎是纯函数：不读 DB、不写 I/O；记录使用 1 基序号和完整证据信封。
"""
import copy

from .. import collect
from ..agent.document_map import build_document_map
from ._common import (as_text, cell_anchor, dedupe_anchors, derivation_of,
                      pick_column)
from .registry import OPS, OP_KINDS
from .ops.validate import run_validates
from .selection import (filter_region, row_selection_summary, select_candidates,
                        select_row_indexes)


def _tables_by_ref(doc, spec):
    """tables 选择器 → ref 到候选表的映射。"""
    cands = collect._candidate_tables(doc)
    selectors = spec.get('tables') or []
    if not selectors:
        return {'main': cands[0] if cands else None}
    by_ref = {}
    for sel in selectors:
        ref = sel.get('ref') or 'main'
        picked = select_candidates(doc, sel)
        if sel.get('unique') and len(picked) != 1:
            raise ValueError('tables.{} 须唯一命中表，实际 {} 张'.format(ref, len(picked)))
        by_ref[ref] = picked or None
    return by_ref


def apply_pipeline(pipeline, ctx, value=None, anchors=None):
    """顺序执行算子；返回 (value, anchors, meta)。

    meta.original = 第一个 source 算子的原始值（回流归因的前提）；
    meta.derived = 管道里是否出现过变换算子；issues 供上层诊断，本期不写 review。
    """
    value = value
    anchors = list(anchors or [])
    ctx = dict(ctx)
    if ctx.get('document_map') is None:
        ctx['document_map'] = build_document_map(ctx.get('doc') or {})
    original = None
    issues = []
    steps = pipeline or []
    for step in steps:
        op = step.get('op') if isinstance(step, dict) else None
        fn = OPS.get(op)
        if fn is None:
            raise ValueError('未知抽取算子: {}'.format(op))
        value, new_anchors, meta = fn(ctx, step, value, anchors)
        anchors = list(new_anchors or [])
        if OP_KINDS.get(op) == 'source' and original is None:
            original = value
        issues.extend((meta or {}).get('issues') or [])
    transform_steps = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        if OP_KINDS.get(step.get('op')) == 'source':
            continue
        transform = {'op': step.get('op'),
                     'args': {key: copy.deepcopy(value) for key, value in step.items()
                              if key != 'op'}}
        transform_steps.append(transform)
        for anchor in anchors:
            anchor.setdefault('transforms', []).append(copy.deepcopy(transform))
    derived = bool(transform_steps)
    return value, anchors, {'original': original, 'derived': derived,
                            'transforms': transform_steps, 'issues': issues}


def _record_from_ctx(ctx, fields):
    """在给定上下文上执行所有字段管道，产出一条无 index 的记录。

    校验只写 review.reason，不改值、不改 review.state；存量字段无 validate
    时 reason 为空列表，records 信封多一个空键但不影响任何下游。
    """
    values, original, lineage, derivation, reasons = {}, {}, {}, {}, {}
    for field in fields:
        value, anchors, meta = apply_pipeline(field.get('pipeline') or [], ctx)
        target = field['target']
        issues = run_validates(field, ctx, value)
        if issues:
            reasons[target] = issues
        if isinstance(value, dict) and field.get('expand'):
            # link 算子：把关联表的多列展开进同一条记录
            field_anchors = meta.get('field_anchors') or {}
            field_originals = meta.get('field_originals') or {}
            for key, val in value.items():
                values[key] = val
                original[key] = field_originals.get(key, val)
                lineage[key] = dedupe_anchors(field_anchors.get(key) or anchors)
                derivation[key] = derivation_of(lineage[key])
                ctx['values'][key] = val
                ctx['lineage'][key] = lineage[key]
            continue
        values[target] = value
        original[target] = meta.get('original', value)
        lineage[target] = dedupe_anchors(anchors)
        derivation[target] = derivation_of(lineage[target])
        ctx['values'][target] = value
        ctx['lineage'][target] = lineage[target]
    rec = {'record_kind': ctx.get('record_kind') or 'table_row',
           'values': values, 'original': original, 'lineage': lineage,
           'derivation': derivation,
           'review': {'state': 'pending', 'at': None}}
    if reasons:
        rec['review']['reason'] = reasons
    return rec


def _finalize(records):
    for i, record in enumerate(records):
        record['index'] = i + 1
    return records


def _iter_table_ctxs(doc, by_ref, cands=None, row_filter=None,
                     diagnostics=None, ref='main', document_map=None):
    """按 passthrough 的候选表顺序逐行产出上下文；cands 可限定表集合。"""
    cands = cands if cands is not None else collect._candidate_tables(doc)
    pages = doc.get('pages') or []
    page0 = pages[0] if pages else {}
    for t, scope, ti, page_default in cands:
        pg = page0
        if page_default is not None:
            pg = next((p for p in pages if p.get('index') == page_default), page0)
        indexes = select_row_indexes(t, row_filter)
        if diagnostics is not None:
            diagnostics.setdefault('row_selection', []).append(
                row_selection_summary(t, row_filter, indexes, ref=ref,
                                      scope=scope, table_index=ti,
                                      page=page_default))
        for r in indexes:
            row = (t.get('rows') or [])[r]
            yield {'doc': doc, 'page': pg, 'page_index': pg.get('index'),
                   'table': t, 'table_scope': scope, 'table_index': ti,
                   'page_default': page_default, 'row': row, 'row_index': r,
                   'tables_by_ref': by_ref, 'document_map': document_map,
                   'record_kind': 'table_row', 'values': {}, 'lineage': {}}


def _restricted_cands(doc, spec):
    """简单规则译为 v2 时限定仅所选表产出记录；旧 spec 无 restrict 不受影响。"""
    for sel in spec.get('tables') or []:
        if isinstance(sel, dict) and sel.get('restrict'):
            return select_candidates(doc, sel)
    return None


def _record_cands(doc, spec, by_ref):
    """解析记录驱动表；显式 source_ref/record_source 不允许静默回退到全表。"""
    cfg = spec.get('records') or {}
    ref = cfg.get('source_ref')
    if ref:
        picked = by_ref.get(ref)
        if not picked:
            raise ValueError('records.source_ref 未命中表: {}'.format(ref))
        return list(picked) if isinstance(picked, list) else [picked]
    role_refs = [s.get('ref') or 'main' for s in spec.get('tables') or []
                 if isinstance(s, dict) and s.get('role') == 'record_source']
    if len(role_refs) > 1:
        raise ValueError('多条 record_source 必须通过 records.source_ref 指定')
    if role_refs:
        picked = by_ref.get(role_refs[0])
        if not picked:
            raise ValueError('record_source 未命中表: {}'.format(role_refs[0]))
        return list(picked) if isinstance(picked, list) else [picked]
    return None


def _records_row(doc, spec, fields, by_ref, diagnostics=None,
                 document_map=None):
    """默认策略：无 fields 时直接复用老 passthrough，逐字段完全相等。"""
    cfg = spec.get('records') or {}
    if not fields:
        if _record_cands(doc, spec, by_ref) is not None:
            raise ValueError('无 fields 的 row 规则不能指定记录来源')
        return collect.passthrough(doc, document_map)
    picked = _record_cands(doc, spec, by_ref)
    if picked is None:
        picked = _restricted_cands(doc, spec)
    return _finalize([_record_from_ctx(ctx, fields)
                      for ctx in _iter_table_ctxs(
                          doc, by_ref, picked, cfg.get('row_filter'),
                          diagnostics, cfg.get('source_ref') or 'main',
                          document_map)])


def _records_key_value(doc, spec, fields, by_ref, document_map=None):
    """左列键、右列值 → 每张表一条记录（审计附表常见）。"""
    cfg = spec.get('records') or {}
    key_sel = cfg.get('key_column') or {'index': 1}
    value_sel = cfg.get('value_column') or {'index': 2}
    records = []
    cands = _record_cands(doc, spec, by_ref)
    if cands is None:
        cands = collect._candidate_tables(doc)
    for t, scope, ti, page_default in cands:
        keys = collect._keys(t.get('headers'))
        kc, vc = pick_column(keys, key_sel), pick_column(keys, value_sel)
        if kc is None or vc is None:
            continue
        values, original, lineage = {}, {}, {}
        for r, row in enumerate(t.get('rows') or []):
            name = as_text(row[kc] if kc < len(row) else '')
            val = row[vc] if vc < len(row) else ''
            lineage.setdefault(name, []).append(
                cell_anchor(t, scope, ti, r, vc, val, page_default,
                            document_map))
            values[name], original[name] = val, val
        if not values:
            continue
        lineage = {k: dedupe_anchors(v) for k, v in lineage.items()}
        records.append({
            'record_kind': 'form', 'values': values, 'original': original,
            'lineage': lineage,
            'derivation': {k: derivation_of(v) for k, v in lineage.items()},
            'review': {'state': 'pending', 'at': None}})
    return _finalize(records)


def _records_group_by(doc, spec, fields, by_ref, diagnostics=None,
                      document_map=None):
    """按字段分组：组内多行 → 一条记录，其他字段成数组；锚点合并去重。"""
    names = (spec.get('records') or {}).get('group_by') or []
    if not names:
        raise ValueError('group_by 策略需要至少 1 个字段')
    groups = {}
    for rec in _records_row(doc, spec, fields, by_ref, diagnostics,
                            document_map):
        key = tuple(as_text(rec['values'].get(n)) for n in names)
        groups.setdefault(key, []).append(rec)
    records = []
    for group in groups.values():
        first = group[0]
        values, original, lineage = {}, {}, {}
        for name in first['values']:
            seq = [r['values'].get(name) for r in group]
            if name in names:
                values[name] = seq[0]
                original[name] = group[0]['original'].get(name)
            else:
                values[name] = seq
                original[name] = [r['original'].get(name) for r in group]
            lineage[name] = dedupe_anchors(
                [a for r in group for a in (r['lineage'].get(name) or [])])
        records.append({'record_kind': first.get('record_kind') or 'table_row',
                        'values': values, 'original': original,
                        'lineage': lineage,
                        'derivation': {k: derivation_of(v)
                                       for k, v in lineage.items()},
                        'review': {'state': 'pending', 'at': None}})
    return _finalize(records)


def _records_one_per_page(doc, spec, fields, by_ref, document_map=None):
    """每页一条记录；无 fields 时填 page_text，非表格 kv 规则走这里。"""
    pages = doc.get('pages') or []
    cands = collect._candidate_tables(doc)
    driver = _record_cands(doc, spec, by_ref) if fields else None
    records = []
    for pg in pages:
        page_cands = [c for c in (driver or cands)
                      if c[3] in (None, pg.get('index'))]
        picked = page_cands[0] if page_cands else None
        ctx = {'doc': doc, 'page': pg, 'page_index': pg.get('index'),
               'table': picked[0] if picked else None,
               'table_scope': picked[1] if picked else None,
               'table_index': picked[2] if picked else None,
               'page_default': pg.get('index'), 'row': None, 'row_index': 0,
               'page_only': True, 'tables_by_ref': by_ref,
               'document_map': document_map, 'record_kind': 'form',
               'values': {}, 'lineage': {}}
        if fields:
            rec = _record_from_ctx(ctx, fields)
        else:
            value, anchors, _meta = apply_pipeline([{'op': 'page_text'}], ctx)
            lineage = {'text': dedupe_anchors(anchors)}
            rec = {'record_kind': 'form', 'values': {'text': value},
                   'original': {'text': value}, 'lineage': lineage,
                   'derivation': {'text': derivation_of(lineage['text'])},
                   'review': {'state': 'pending', 'at': None}}
        records.append(rec)
    return _finalize(records)


def _records_form_instances(doc, spec, fields, by_ref, document_map):
    cfg = spec.get('records') or {}
    selector = cfg.get('instance_selector') or {}
    source_ids = selector.get('source_ids') or []
    if not source_ids:
        source_ids = ['p{}:g1'.format(page.get('index'))
                      for page in doc.get('pages') or []]
    pages = doc.get('pages') or []
    shape = spec.get('task_shape')
    candidates = []
    for source_id in source_ids:
        region = document_map.resolve(source_id)
        if region is None:
            raise ValueError('表单实例不存在: {}'.format(source_id))
        page_no = region.get('page')
        pg = next((page for page in pages if page.get('index') == page_no), None)
        if pg is None:
            raise ValueError('表单实例页码无效: {}'.format(source_id))
        ctx = {'doc': doc, 'page': pg, 'page_index': page_no,
               'table': None, 'table_scope': None, 'table_index': None,
               'page_default': page_no, 'row': None, 'row_index': 0,
               'page_only': True, 'tables_by_ref': by_ref,
               'document_map': document_map, 'record_kind': 'form',
               'instance_source_id': source_id, 'values': {}, 'lineage': {}}
        candidates.append(_record_from_ctx(ctx, fields))

    def _has_value(record):
        return any(str(value).strip() for value in (record.get('values') or {}).values()
                   if value is not None)

    nonempty = [rec for rec in candidates if _has_value(rec)]
    if nonempty:
        # 有值时：全空实例不产生记录；单份表单只取第一个有值实例。
        records = nonempty[:1] if shape == 'field_form' else nonempty
    else:
        # 全部为空时保留记录，让门禁以 no_values_extracted 明确阻断而非静默通过。
        records = candidates[:1] if shape == 'field_form' else candidates
    return _finalize(records)


def build_logic(doc, tpl=None, *, diagnostics=None, document_map=None):
    """结构化抽取入口：c1-structure 信封 → records。"""
    doc = doc or {}
    document_map = document_map or build_document_map(doc)
    spec = ((tpl or {}).get('extraction_spec_json') or {})
    fields = [f for f in (spec.get('fields') or [])
              if isinstance(f, dict) and f.get('target')]
    by_ref = _tables_by_ref(doc, spec)
    strategy = (spec.get('records') or {}).get('strategy') or 'row'
    handlers = {'row': _records_row, 'key_value': _records_key_value,
                'group_by': _records_group_by,
                'one_per_page': _records_one_per_page,
                'form_instances': _records_form_instances}
    handler = handlers.get(strategy)
    if handler is None:
        raise ValueError('未知记录切分策略: {}'.format(strategy))
    if strategy in ('row', 'group_by'):
        return handler(doc, spec, fields, by_ref, diagnostics, document_map)
    return handler(doc, spec, fields, by_ref, document_map)
