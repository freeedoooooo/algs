"""生成结果的确定性校验：静态 spec 校验 + 内存干跑 + 中间层对拍。

只读、不写 DB；干跑调 collect_logic.build_logic（纯函数），绝不调 service.run_extract
（后者 _purge 先删后插会抹掉中间层人工成果）。
"""
import datetime as dt
import json
from decimal import Decimal, InvalidOperation

from .. import collect
from ..collect_logic import build_logic
from ..collect_logic.registry import OPS
from ..collect_logic.spatial import normalize_rect

REQUIRED_TOP = ('extraction_mode', 'fields')
_RECORD_STRATEGIES = {'row', 'form_instances', 'key_value', 'group_by'}
_ROW_OPS = {'eq', 'neq', 'contains', 'not_contains', 'empty', 'not_empty',
            'regex', 'date_between', 'date_overlaps', 'gt', 'gte', 'lt', 'lte'}


def _iso_date(value):
    try:
        return dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _condition_issues(cond, where):
    if not isinstance(cond, dict) or not cond:
        return ['{} 须为非空对象'.format(where)]
    issues = []
    if cond.get('op') not in _ROW_OPS:
        issues.append('{}.op 不支持'.format(where))
    if cond.get('column') is not None and not isinstance(cond.get('column'), dict):
        issues.append('{}.column 须为对象'.format(where))
    if cond.get('op') in ('date_between', 'date_overlaps'):
        start = _iso_date(cond.get('start'))
        end = _iso_date(cond.get('end') or cond.get('start'))
        if start is None or end is None:
            issues.append('{}.start/end 须为 YYYY-MM-DD'.format(where))
        elif start > end:
            issues.append('{}.start 不能晚于 end'.format(where))
    return issues


def _row_filter_issues(row_filter):
    if not isinstance(row_filter, dict):
        return ['records.row_filter 须为对象']
    issues = []
    if row_filter.get('kind') not in (None, 'period_block', 'range', 'where'):
        issues.append('records.row_filter.kind 不支持')
    period = row_filter.get('period')
    if period is not None:
        if not isinstance(period, dict) or not period.get('start'):
            issues.append('records.row_filter.period 须包含 start')
        else:
            start = _iso_date(period.get('start'))
            end = _iso_date(period.get('end') or period.get('start'))
            if start is None or end is None:
                issues.append('records.row_filter.period 须为 YYYY-MM-DD')
            elif start > end:
                issues.append('records.row_filter.period.start 不能晚于 end')
    for key in ('start', 'end'):
        if row_filter.get(key) is not None:
            issues.extend(_condition_issues(row_filter[key],
                                            'records.row_filter.{}'.format(key)))
    where = row_filter.get('where')
    if where is not None:
        if not isinstance(where, list):
            issues.append('records.row_filter.where 须为数组')
        else:
            for i, cond in enumerate(where):
                issues.extend(_condition_issues(
                    cond, 'records.row_filter.where[{}]'.format(i)))
    return issues


def _region_issues(region, where):
    if region is None:
        return []
    if not isinstance(region, dict):
        return ['{} 须为对象'.format(where)]
    issues = []
    try:
        normalize_rect(region.get('rect'))
    except ValueError as exc:
        issues.append('{}: {}'.format(where, exc))
    page = region.get('page')
    if page is not None and (isinstance(page, bool)
                             or not isinstance(page, int) or page < 1):
        issues.append('{}.page 须为正整数'.format(where))
    if region.get('space') not in (None, 'source', 'rectified'):
        issues.append('{}.space 仅支持 source/rectified'.format(where))
    return issues


def validate_spec(spec):
    """静态校验生成 spec：返回 issues 列表（空=合法）。"""
    issues = []
    if not isinstance(spec, dict):
        return ['spec 须为 JSON 对象']
    if spec.get('extraction_mode') != 'complex':
        issues.append('extraction_mode 须为 complex')
    if 'spec_version' in spec:
        issues.append('不再使用 spec_version')
    for key in REQUIRED_TOP:
        if key not in spec:
            issues.append('缺少顶层字段: {}'.format(key))
    fields = spec.get('fields')
    if not isinstance(fields, list) or not fields:
        issues.append('fields 须为非空数组')
        return issues
    table_refs = set()
    record_sources = []
    table_selectors = spec.get('tables') or []
    if not table_selectors:
        table_refs.add('main')
    for i, sel in enumerate(table_selectors):
        if isinstance(sel, dict):
            ref = str(sel.get('ref') or 'main')
            if ref in table_refs:
                issues.append('tables[{}].ref 重复: {}'.format(i, ref))
            table_refs.add(ref)
            if sel.get('role') == 'record_source':
                record_sources.append(ref)
            if sel.get('match') is not None and not isinstance(sel.get('match'), dict):
                issues.append('tables[{}].match 须为对象'.format(i))
            if sel.get('unique') is not None and not isinstance(sel.get('unique'), bool):
                issues.append('tables[{}].unique 须为布尔值'.format(i))
            issues.extend(_region_issues(
                sel.get('region'), 'tables[{}].region'.format(i)))
    records = spec.get('records') or {}
    if not isinstance(records, dict):
        issues.append('records 须为对象')
        records = {}
    strategy = records.get('strategy')
    if strategy is not None and strategy not in _RECORD_STRATEGIES:
        issues.append('records.strategy 非法: {}（须为 {} 之一）'.format(
            strategy, '/'.join(sorted(_RECORD_STRATEGIES))))
    source_ref = records.get('source_ref')
    if source_ref and source_ref not in table_refs:
        issues.append('records.source_ref 未在 tables 中声明: {}'.format(source_ref))
    row_filter = records.get('row_filter')
    if row_filter is not None:
        issues.extend(_row_filter_issues(row_filter))
    if record_sources and not source_ref:
        issues.append('record_source 必须通过 records.source_ref 指定')
    if len(record_sources) > 1:
        issues.append('只能声明一个 record_source')
    seen = set()
    for i, f in enumerate(fields):
        if not isinstance(f, dict):
            issues.append('fields[{}] 须为对象'.format(i))
            continue
        target = str(f.get('target') or '')
        if not target:
            issues.append('fields[{}].target 不能为空'.format(i))
        elif target in seen:
            issues.append('target 重复: {}'.format(target))
        seen.add(target)
        pipeline = f.get('pipeline') or []
        if not isinstance(pipeline, list):
            issues.append('{} .pipeline 须为数组'.format(target))
            continue
        for step in pipeline:
            op = (step or {}).get('op') if isinstance(step, dict) else None
            if op not in OPS:
                issues.append('{} 未知算子: {}'.format(target, op))
            if isinstance(step, dict):
                source = step.get('source')
                if (source and op in ('cell', 'join', 'link', 'sum', 'count')
                        and source not in table_refs):
                    issues.append('{} 未知表 ref: {}'.format(target, source))
                issues.extend(_region_issues(
                    step.get('region'), '{}.pipeline.region'.format(target)))
        for v in f.get('validate') or []:
            from ..collect_logic.ops.validate import VALIDATORS
            op = (v or {}).get('op') if isinstance(v, dict) else None
            if op not in VALIDATORS:
                issues.append('{} 未知校验算子: {}'.format(target, op))
    return issues


def dry_run(spec, doc, document_map=None):
    """在内存里用生成规则跑 doc，返回字段命中/锚点/行筛选诊断（不写库）。"""
    tpl = {'extraction_spec_json': spec}
    execution = {}
    try:
        recs = build_logic(doc, tpl, diagnostics=execution,
                           document_map=document_map)
    except Exception as exc:
        return {'error': '{}: {}'.format(type(exc).__name__, exc),
                'records': [], 'field_hits': {}, 'anchor_coverage': 0.0,
                'row_selection': execution.get('row_selection') or []}
    fields = [str(f.get('target')) for f in spec.get('fields') or []
              if isinstance(f, dict) and f.get('target')]
    hits = {k: 0 for k in fields}
    anchored = {k: 0 for k in fields}
    for rec in recs:
        for k in fields:
            v = (rec.get('values') or {}).get(k)
            if v is not None and str(v).strip():
                hits[k] += 1
                if (rec.get('lineage') or {}).get(k):
                    anchored[k] += 1
    n = len(recs)
    coverage = (sum(anchored.values()) / float(n * len(fields))
                if n and fields else 0.0)
    return {'records': recs, 'records_n': n, 'field_hits': hits,
            'anchor_coverage': round(coverage, 4),
            'empty_fields': [k for k, c in hits.items() if c == 0],
            'row_selection': execution.get('row_selection') or []}


def _values_equal(actual, expect):
    if str(actual or '') == str(expect or ''):
        return True
    if isinstance(actual, bool) or isinstance(expect, bool):
        return False
    if not isinstance(actual, (int, float)) and not isinstance(expect, (int, float)):
        return False
    try:
        return Decimal(str(actual).strip()) == Decimal(str(expect).strip())
    except (InvalidOperation, ValueError):
        return False


def compare_targets(recs, targets):
    """与中间层 confirmed/edited 记录逐字段对拍（纯函数）。"""
    if not targets:
        return {'targets_n': 0, 'field_accuracy': None,
                'count_match': None, 'diffs': []}
    count_match = len(recs) == len(targets)
    diffs = []
    total = same = 0
    for i, target in enumerate(targets):
        got = (recs[i].get('values') if i < len(recs) else None) or {}
        for k, expect in (target.get('values') or {}).items():
            total += 1
            actual = got.get(k)
            if _values_equal(actual, expect):
                same += 1
            else:
                if len(diffs) < 20:
                    diffs.append({'index': i, 'field': k,
                                  'expected': expect, 'actual': actual})
    return {'targets_n': len(targets), 'count_match': count_match,
            'field_accuracy': round(same / float(total), 4) if total else None,
            'compared_fields': total, 'diffs': diffs}


def to_json(value):
    """诊断序列化兜底（records 含 bbox list，可直接 json）。"""
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))
