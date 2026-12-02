"""抽取结果的结构门禁：只检查可执行、可回溯，不判断业务事实。"""
from . import validate
from .planners import materialize_spec

_ALLOWED_KINDS = {'cell', 'row', 'block', 'text_line', 'region', 'page', 'derived'}
_ALLOWED_ROLES = {'value', 'label', 'input'}


def _check(checks, code, ok, message='', *, blocking=True, warning=False):
    status = 'passed' if ok else ('warning' if warning else 'failed')
    checks.append({'code': code, 'status': status, 'message': message})
    return bool(ok) or warning


def _valid_bbox(bbox):
    return (isinstance(bbox, list) and len(bbox) == 4
            and all(isinstance(value, (int, float)) for value in bbox)
            and bbox[0] <= bbox[2] and bbox[1] <= bbox[3])


def evaluate_gate(plan, route, document_map, records):
    checks, errors, warnings = [], [], []
    route_ok = bool(route and not route.get('needs_clarification')
                    and route.get('targets'))
    _check(checks, 'route_resolved', route_ok,
           '路由未确认或目标为空' if not route_ok else '')
    if not route_ok:
        errors.append('route_unresolved')

    source_ok = True
    source_ids = [source.get('source_id') for source in plan.get('sources') or []]
    if len(source_ids) != len(set(source_ids)):
        source_ok = False
        errors.append('duplicate_source')
    for source in plan.get('sources') or []:
        source_id = source.get('source_id')
        if not source_id or document_map.resolve(source_id) is None:
            source_ok = False
            errors.append('source_not_found:{}'.format(source_id))
    _check(checks, 'selector_unique', source_ok,
           '计划包含不存在或重复的来源' if not source_ok else '')

    spec = materialize_spec(plan)
    static_issues = validate.validate_spec(spec)
    _check(checks, 'field_contract_valid', not static_issues,
           '；'.join(static_issues))
    if static_issues:
        errors.extend(static_issues)

    output = plan.get('output') or {}
    shape = output.get('shape')
    expected_shape = ('list' if plan.get('task_shape') in
                      ('table_records', 'repeated_forms') else 'form')
    shape_ok = shape == expected_shape
    if shape == 'form':
        shape_ok = shape_ok and len(records) == 1
    else:
        shape_ok = shape_ok and len(records) >= 1
    _check(checks, 'output_shape_valid', shape_ok,
           '输出形状或记录数量与计划不一致' if not shape_ok else '')
    if not shape_ok:
        errors.append('output_shape_invalid')

    period_ok = True
    if plan.get('period') and plan.get('task_shape') == 'table_records':
        boundary = plan.get('period_boundary') or {}
        period_ok = (boundary.get('status') == 'resolved' if boundary
                     else bool(plan.get('row_filter') and records))
    _check(checks, 'period_boundary_valid', period_ok,
           '目标期间不存在或无法定位' if not period_ok else '')
    if not period_ok:
        errors.append('period_not_found')

    fingerprint_ok = True
    evidence_ok = True
    derivation_ok = True
    nonempty = anchored = 0
    populated_fields = set()
    for record in records:
        values = record.get('values') or {}
        lineage = record.get('lineage') or {}
        derivation = record.get('derivation') or {}
        for field, value in values.items():
            if value is None or not str(value).strip():
                continue
            nonempty += 1
            populated_fields.add(field)
            anchors = lineage.get(field) or []
            value_anchors = [anchor for anchor in anchors
                             if anchor.get('anchor_role') in ('value', 'input')]
            if not value_anchors:
                evidence_ok = False
                continue
            anchored += 1
            field_derivation = derivation.get(field) or {}
            if not field_derivation.get('inputs'):
                derivation_ok = False
            for anchor in anchors:
                if anchor.get('parse_fingerprint') != document_map.fingerprint:
                    fingerprint_ok = False
                if anchor.get('source_kind') not in _ALLOWED_KINDS:
                    evidence_ok = False
                if anchor.get('anchor_role') not in _ALLOWED_ROLES:
                    evidence_ok = False
                if (not isinstance(anchor.get('page'), int)
                        or anchor.get('page') < 1
                        or anchor.get('space') not in ('source', 'rectified')
                        or not _valid_bbox(anchor.get('bbox'))):
                    evidence_ok = False
                if (anchor.get('source_kind') != 'derived'
                        and document_map.resolve(anchor.get('source_id')) is None):
                    evidence_ok = False
            if any(anchor.get('transforms') for anchor in anchors) \
                    and not field_derivation.get('transforms'):
                derivation_ok = False
    _check(checks, 'evidence_complete', evidence_ok,
           '存在没有证据的非空字段或无效证据' if not evidence_ok else '')
    _check(checks, 'fingerprint_match', fingerprint_ok,
           '证据与当前解析指纹不一致' if not fingerprint_ok else '')
    _check(checks, 'derivation_complete', derivation_ok,
           '派生字段缺少输入或转换链' if not derivation_ok else '')
    if not evidence_ok:
        errors.append('evidence_incomplete')
    if not fingerprint_ok:
        errors.append('parse_fingerprint_mismatch')
    if not derivation_ok:
        errors.append('derivation_incomplete')

    coverage = anchored / float(nonempty) if nonempty else 1.0
    missing_fields = [field.get('target') for field in plan.get('fields') or []
                      if field.get('target') not in populated_fields]
    if missing_fields:
        warnings.append('字段未抽取到值：{}'.format('、'.join(missing_fields)))
    if plan.get('fields') and nonempty == 0:
        errors.append('no_values_extracted')
        _check(checks, 'values_extracted', False,
               '所有请求字段均未抽取到值', blocking=True)
    else:
        _check(checks, 'values_extracted', True)
    if coverage < 1.0:
        warnings.append('部分字段为空或缺少证据')
    status = 'passed'
    if route and route.get('needs_clarification'):
        status = 'clarification_required'
    elif errors:
        status = 'blocked'
    elif warnings:
        status = 'warning'
    return {
        'schema': 'c1-extraction-gate/1', 'status': status,
        'checks': checks, 'blocking_errors': list(dict.fromkeys(errors)),
        'warnings': warnings,
        'metrics': {
            'record_count': len(records),
            'field_count': len(plan.get('fields') or []),
            'nonempty_value_count': nonempty, 'anchored_value_count': anchored,
            'anchor_coverage': round(coverage, 4),
        },
    }


def execute_plan(doc, plan, route, document_map):
    if not route or route.get('needs_clarification') or not route.get('targets'):
        gate = evaluate_gate(plan, route, document_map, [])
        gate['status'] = ('clarification_required' if route
                          and route.get('needs_clarification') else 'blocked')
        message = (route or {}).get('question') or '抽取目标尚未确定'
        gate['warnings'].append(message)
        return [], gate, {'records_n': 0, 'records': [], 'error': message}
    if (plan.get('period_boundary') or {}).get('status') == 'missing':
        gate = evaluate_gate(plan, route, document_map, [])
        gate['status'] = 'blocked'
        gate['warnings'].append((plan.get('period_boundary') or {}).get('question')
                                or '目标期间不存在')
        return [], gate, {'records_n': 0, 'records': [], 'error': gate['warnings'][-1]}
    spec = materialize_spec(plan)
    if plan.get('extraction_mode') == 'intelligent':
        from .. import smart_extract
        tpl = {'extraction_spec_json': dict(
            spec, extraction_mode='intelligent',
            smart=plan.get('rule_snapshot', {}).get('extraction_spec', {})
            .get('smart') or {})}
        try:
            records = smart_extract.build_smart(doc, tpl, document_map=document_map)
            diagnostic = {'records_n': len(records), 'records': records}
        except Exception as exc:
            records = []
            diagnostic = {'error': str(exc)}
    else:
        diagnostic = validate.dry_run(spec, doc, document_map)
        records = [] if diagnostic.get('error') else diagnostic.get('records') or []
    gate = evaluate_gate(plan, route, document_map, records)
    if diagnostic.get('error'):
        gate['status'] = 'blocked'
        gate['blocking_errors'].append('execution_error')
        gate['warnings'].append(diagnostic['error'])
    return records, gate, diagnostic
