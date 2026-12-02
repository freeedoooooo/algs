"""生成结果的确定性校验：静态 spec 校验 + 内存干跑 + 中间层对拍。

只读、不写 DB；干跑调 collect_logic.build_logic（纯函数），绝不调 service.run_extract
（后者 _purge 先删后插会抹掉中间层人工成果）。
"""
import datetime as dt
import json
import re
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
        issues.append('{}.op 不支持: {}（仅支持 {}）'.format(
            where, cond.get('op'), '/'.join(sorted(_ROW_OPS))))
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


# LLM 常见写法 → 引擎白名单算子。只做等价映射，不猜测语义。
_ROW_OP_ALIASES = {
    '=': 'eq', '==': 'eq', 'equals': 'eq', 'equal': 'eq', '等于': 'eq',
    '!=': 'neq', '<>': 'neq', 'not_equals': 'neq', 'not_equal': 'neq', '不等于': 'neq',
    'include': 'contains', 'includes': 'contains', 'match': 'contains',
    '包含': 'contains',
    'not_include': 'not_contains', 'not_includes': 'not_contains', '不包含': 'not_contains',
    'regexp': 'regex', 'matches': 'regex', '正则': 'regex',
    'between': 'date_between', 'date_range': 'date_between', 'range': 'date_between',
    '期间': 'date_between',
    'overlap': 'date_overlaps', 'overlaps': 'date_overlaps',
    '>': 'gt', 'greater_than': 'gt', '大于': 'gt',
    '>=': 'gte', 'greater_equal': 'gte', '大于等于': 'gte',
    '<': 'lt', 'less_than': 'lt', '小于': 'lt',
    '<=': 'lte', 'less_equal': 'lte', '小于等于': 'lte',
    'is_empty': 'empty', '为空': 'empty',
    'is_not_empty': 'not_empty', '不为空': 'not_empty',
}
_DATE_TEXT = re.compile(r'^\s*(\d{4})\s*[-/年.]\s*(\d{1,2})\s*[-/月.]\s*(\d{1,2})')
_BOUND_OPS = {'gt', 'gte', 'lt', 'lte'}


def _date_iso(value):
    """把 YYYY-MM-DD / YYYY年M月D日 等写法归一为 ISO 日期，失败返回 None。"""
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    text = str(value or '').strip()
    match = _DATE_TEXT.match(text)
    if match:
        try:
            return dt.date(*(int(part) for part in match.groups())).isoformat()
        except ValueError:
            return None
    try:
        return dt.date.fromisoformat(text).isoformat()
    except (TypeError, ValueError):
        return None


def _normalize_condition(cond, repairs, where):
    """修正单个行筛选条件；返回是否应丢弃该条件。"""
    if not isinstance(cond, dict) or not cond:
        return False
    op = cond.get('op')
    if isinstance(op, str):
        alias = _ROW_OP_ALIASES.get(op.strip().lower())
        if alias and alias != op:
            cond['op'] = alias
            repairs.append('{}.op {}→{}'.format(where, op, alias))
    if cond.get('op') in ('date_between', 'date_overlaps'):
        for key in ('start', 'end'):
            iso = _date_iso(cond.get(key))
            if iso and iso != cond.get(key):
                cond[key] = iso
                repairs.append('{}.{} 归一为 {}'.format(where, key, iso))
        if not _date_iso(cond.get('start')) and cond.get('value'):
            # 例如 value="2025年上半年"，从文本解析出完整起止日期。
            from ..collect_logic.temporal import extract_temporal_markers
            markers = extract_temporal_markers(cond['value'])
            if markers:
                cond['start'] = markers[0]['start']
                cond['end'] = markers[0]['end']
                repairs.append('{}.value 解析为期间 {}-{}'.format(
                    where, cond['start'], cond['end']))
    column = cond.get('column')
    if isinstance(column, int) and not isinstance(column, bool):
        cond['column'] = {'index': max(1, column)}
        repairs.append('{}.column 改为 {{index: {}}}'.format(where, max(1, column)))
    return False


def _bound_period(row_filter, key, repairs):
    """start/end 若写成 gte/lte 的日期边界，合并为 period。"""
    start_cond, end_cond = row_filter.get('start'), row_filter.get('end')
    if not isinstance(start_cond, dict) or not isinstance(end_cond, dict):
        return False
    if ((start_cond.get('op') or '') in _BOUND_OPS
            and (end_cond.get('op') or '') in _BOUND_OPS):
        start = _date_iso(start_cond.get('value'))
        end = _date_iso(end_cond.get('value'))
        if start and end:
            row_filter.pop('start')
            row_filter.pop('end')
            row_filter.setdefault('period', {})['start'] = start
            row_filter['period']['end'] = end
            column = start_cond.get('column') or end_cond.get('column')
            if column is not None and 'label_column' not in row_filter:
                row_filter['label_column'] = column
            repairs.append('日期边界条件合并为 period {}-{}'.format(start, end))
            return True
    return False


def normalize_row_filter(spec):
    """生成路径确定性修正 LLM 常见的 row_filter 写法；返回修正说明列表。

    只处理等价改写：期间日期字符串→period、常见 op 别名→白名单算子、
    column 整数→{index}、丢弃空占位条件。无法识别的写法仍交给静态校验报错。
    """
    if not isinstance(spec, dict) or not isinstance(spec.get('records'), dict):
        return []
    row_filter = spec['records'].get('row_filter')
    if not isinstance(row_filter, dict):
        return []
    repairs = []
    if not isinstance(row_filter.get('period'), dict) and not _bound_period(
            row_filter, 'row_filter', repairs):
        start_iso = _date_iso(row_filter.get('start'))
        end_iso = _date_iso(row_filter.get('end'))
        if start_iso or end_iso:
            period = {}
            if start_iso:
                period['start'] = start_iso
            if end_iso:
                period['end'] = end_iso
            row_filter['period'] = period
            row_filter['kind'] = 'period_block'
            for key in ('start', 'end'):
                row_filter.pop(key, None)
            repairs.append('起止日期字符串改为 period_block')
    for key in ('start', 'end'):
        value = row_filter.get(key)
        if isinstance(value, dict) and not value:
            row_filter.pop(key)
            repairs.append('移除空占位 {}'.format(key))
        elif isinstance(value, dict):
            _normalize_condition(value, repairs,
                                 'records.row_filter.{}'.format(key))
    where = row_filter.get('where')
    if isinstance(where, list):
        kept = []
        for index, cond in enumerate(where):
            if isinstance(cond, dict) and not cond:
                repairs.append('移除空占位 where[{}]'.format(index))
                continue
            _normalize_condition(cond, repairs,
                                 'records.row_filter.where[{}]'.format(index))
            kept.append(cond)
        row_filter['where'] = kept
    return repairs


def normalize_pipeline_ops(spec):
    """生成路径确定性修正 LLM 把 strip 写成独立算子的写法；返回修正说明列表。

    strip 不是独立算子（不在 registry.OPS），只是 number/trim 的参数。LLM 偶发把
    去千分位写成 pipeline 里的一个 {"op":"strip"} 步骤，静态校验会整单拒绝。
    这里在静态校验前做等价改写：
      - strip 紧邻 number（前一个或后一个 step）：把 strip 携带的字符并入 number
        的 strip 参数，删除 strip 步骤（number 本身已容错逗号千分位）；
      - 否则降级为 trim（去空白），保证 pipeline 可执行、不丢值。
    原地修改 spec 并返回修正说明。其他未知算子不动，仍交给静态校验报错。
    """
    if not isinstance(spec, dict):
        return []
    repairs = []
    for field in spec.get('fields') or []:
        if not isinstance(field, dict):
            continue
        pipeline = field.get('pipeline')
        if not isinstance(pipeline, list):
            continue
        target = str(field.get('target') or '字段')
        kept = []
        for index, step in enumerate(pipeline):
            if not isinstance(step, dict) or step.get('op') != 'strip':
                kept.append(step)
                continue
            chars = step.get('chars') or step.get('strip') or step.get('value') or ''
            # 向前/向后找相邻的 number 步骤（遍历已保留的部分 + 后续原始 pipeline）。
            prev_num = next((s for s in reversed(kept)
                             if isinstance(s, dict) and s.get('op') == 'number'), None)
            next_num = next((s for s in pipeline[index + 1:]
                             if isinstance(s, dict) and s.get('op') == 'number'), None)
            num_step = prev_num or next_num
            if num_step is not None:
                old = num_step.get('strip')
                if chars and not old:
                    num_step['strip'] = chars
                repairs.append('{}.pipeline strip 合并入相邻 number'.format(target))
            else:
                step['op'] = 'trim'
                step.pop('chars', None)
                step.pop('value', None)
                repairs.append('{}.pipeline 独立 strip 降级为 trim'.format(target))
                kept.append(step)
        field['pipeline'] = kept
    return repairs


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
