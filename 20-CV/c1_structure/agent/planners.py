"""把路由候选编译成绑定当前解析快照的单文档执行计划。"""
import copy

from .. import collect
from ..collect_logic._common import box_to_bbox
from . import semantic
from .document_map import table_id_of


def find_table(doc, source_id):
    for cand in collect._candidate_tables(doc or {}):
        table, scope, index, page = cand
        if table_id_of(table, scope, index, page) == source_id:
            return cand
    return None


def _table_fields(doc, source_id, prompt, spec):
    """字段与行范围只取规则 JSON；不再从需求文本现场推断。"""
    fields = copy.deepcopy(spec.get('fields') or [])
    records = spec.get('records') or {}
    row_filter = copy.deepcopy(records.get('row_filter'))
    return fields, row_filter


def _kv_fields(labels, spec, doc):
    fields = copy.deepcopy(spec.get('fields') or [])
    for field in fields:
        for step in field.get('pipeline') or []:
            if isinstance(step, dict) and step.get('op') in (
                    'cell', 'join', 'link', 'sum', 'count'):
                raise ValueError('表单规则不能使用表格算子：{}'.format(
                    step.get('op')))
    if fields:
        return fields
    fields = []
    items = [{'text': str(item.get('text') or ''), 'bbox': box_to_bbox(item.get('box'))}
             for page in (doc or {}).get('pages') or []
             for item in page.get('texts') or []]
    for label in labels:
        hit = next((item for item in items if label in item['text']), None)
        line = hit['text'] if hit else ''
        tail = line.split(label, 1)[1] if label in line else ''
        tail = tail.lstrip(' ：:')
        direction = 'inline' if tail else 'below'
        if not tail and hit and hit['bbox']:
            lb = hit['bbox']
            right = [item for item in items if item is not hit and item['bbox']
                     and item['bbox'][0] >= lb[2]
                     and min(item['bbox'][3], lb[3]) > max(item['bbox'][1], lb[1])
                     and item['bbox'][0] - lb[2] <= max(40, (lb[3] - lb[1]) / 2)]
            if right:
                direction = 'right'
        fields.append({
            'target': label, 'type': 'text',
            'pipeline': [{'op': 'kv', 'source': 'texts',
                          'label': {'text': label, 'match': 'contains'},
                          'value': {'direction': direction}}],
        })
    return fields


def build_extraction_plan(doc, prompt, route, document_map, rule_spec=None,
                          *, rule_id=None, rule_snapshot=None):
    rule_spec = rule_spec or {}
    task_shape = route.get('task_shape')
    targets = [item.get('source_id') for item in route.get('targets') or []
               if item.get('source_id')]
    output = copy.deepcopy(route.get('output') or {})
    plan = {
        'schema': 'c1-extraction-plan/1',
        'parse_fingerprint': document_map.fingerprint,
        'rule_id': rule_id, 'rule_snapshot': rule_snapshot or {},
        'task_shape': task_shape, 'output': output,
        'route': {'task_shape': task_shape, 'target_source_ids': targets},
        'sources': [], 'fields': [], 'records': {},
    }
    if task_shape == 'table_records':
        if len(targets) != 1:
            raise ValueError('table_records 必须唯一命中一张目标表')
        source_id = targets[0]
        fields, row_filter = _table_fields(doc, source_id, prompt, rule_spec)
        plan['sources'] = [{
            'ref': 'main', 'source_kind': 'table', 'source_id': source_id,
            'selector': {'kind': 'source_id', 'value': source_id},
        }]
        plan['fields'] = fields
        plan['records'] = {'strategy': 'row', 'source_ref': 'main'}
        if row_filter:
            plan['row_filter'] = row_filter
            plan['records']['row_filter'] = row_filter
        # 期间来自规则 JSON 的 row_filter；不再从 prompt 现场解析判定。
        period = None
        if isinstance(row_filter, dict):
            p = row_filter.get('period')
            if isinstance(p, dict) and p.get('start'):
                period = {'start': p['start'], 'end': p.get('end') or p['start']}
            else:
                for cond in row_filter.get('where') or []:
                    if isinstance(cond, dict) and cond.get('op') in (
                            'date_between', 'date_overlaps') and cond.get('start'):
                        period = {'start': cond['start'],
                                  'end': cond.get('end') or cond['start']}
                        break
        if period:
            plan['period'] = period
            plan['period_boundary'] = {
                'status': 'resolved' if row_filter else 'missing',
                'row_filter': row_filter,
                'selected_rows': None, 'question': None,
            }
    else:
        fields = _kv_fields(route.get('field_labels') or [], rule_spec, doc)
        plan['fields'] = fields
        if task_shape == 'repeated_forms':
            plan['sources'] = [{
                'ref': 'forms', 'source_kind': 'region', 'source_id': source_id,
                'selector': {'kind': 'source_id', 'value': source_id},
            } for source_id in targets]
            plan['records'] = {
                'strategy': 'form_instances',
                'instance_selector': {'scope': 'page', 'source_ids': targets},
            }
        else:
            source_id = targets[0] if targets else None
            plan['sources'] = [{
                'ref': 'form', 'source_kind': 'region', 'source_id': source_id,
                'selector': {'kind': 'source_id', 'value': source_id},
            }] if source_id else []
            plan['records'] = {
                'strategy': 'form_instances',
                'instance_selector': {'scope': 'document',
                                      'source_ids': targets},
            }
            page_no = (document_map.resolve(source_id) or {}).get('page')
            if page_no:
                for field in fields:
                    for op in field.get('pipeline') or []:
                        if op.get('op') == 'kv':
                            op['page'] = page_no
    if not plan['fields']:
        raise ValueError('未能从规则或需求确定输出字段')
    plan['gate'] = {'status': 'pending', 'blocking_errors': []}
    return plan


def materialize_spec(plan):
    """计划 → 当前确定性执行器可消费的 spec；只用于本次执行快照。"""
    spec = {
        'extraction_mode': 'complex', 'task_shape': plan.get('task_shape'),
        'records': copy.deepcopy(plan.get('records') or {}),
        'fields': copy.deepcopy(plan.get('fields') or []),
    }
    # 同一 ref 命中多张表（跨页主表 + 续表）合并为单条目 + source_ids：
    # 避免展开成多个同 ref 条目触发 ref 重复校验，也让引擎按多表逐行遍历。
    grouped = {}
    order = []
    for source in plan.get('sources') or []:
        if source.get('source_kind') != 'table':
            continue
        ref = str(source.get('ref') or 'main')
        if ref not in grouped:
            grouped[ref] = []
            order.append(ref)
        grouped[ref].append(source)
    tables = []
    for ref in order:
        members = grouped[ref]
        if len(members) == 1:
            one = members[0]
            tables.append({
                'ref': ref, 'role': 'record_source',
                'unique': True, 'source_id': one.get('source_id'),
                'selector': one.get('selector') or {},
            })
        else:
            tables.append({
                'ref': ref, 'role': 'record_source',
                'source_ids': [m.get('source_id') for m in members],
            })
    if tables:
        spec['tables'] = tables
    return spec
