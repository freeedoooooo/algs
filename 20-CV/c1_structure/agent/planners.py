"""把路由候选编译成绑定当前解析快照的单文档执行计划。"""
import copy

from .. import collect
from ..collect_logic._common import box_to_bbox
from . import semantic
from .document_map import table_source_id


def find_table(doc, source_id):
    for cand in collect._candidate_tables(doc or {}):
        table, scope, index, page = cand
        if table_source_id(scope, index, page) == source_id:
            return cand
    return None


def _table_fields(doc, source_id, prompt, spec):
    fields = copy.deepcopy(spec.get('fields') or [])
    records = spec.get('records') or {}
    row_filter = copy.deepcopy(records.get('row_filter'))
    if fields and (row_filter is not None or not prompt):
        return fields, row_filter
    semantic_plan = semantic.build_plan(doc, prompt)
    selected = semantic_plan.get('selected') or {}
    if selected.get('id') == source_id:
        if not fields:
            fields = copy.deepcopy(semantic_plan.get('fields') or [])
        if row_filter is None:
            row_filter = copy.deepcopy(semantic_plan.get('row_filter'))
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
        period = semantic.parse_requirement(prompt).get('period')
        if period:
            plan['period'] = {'start': period['start'],
                              'end': period.get('end') or period['start']}
            matched_plan = semantic.build_plan(doc, prompt)
            selected = matched_plan.get('selected') or {}
            period_ok = selected.get('id') == source_id and not (
                matched_plan.get('question') and '期间' in matched_plan['question'])
            plan['period_boundary'] = {
                'status': 'resolved' if period_ok else 'missing',
                'row_filter': row_filter,
                'selected_rows': (matched_plan.get('preview') or {}).get('selected_rows'),
                'question': matched_plan.get('question'),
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
    tables = []
    for source in plan.get('sources') or []:
        if source.get('source_kind') == 'table':
            tables.append({
                'ref': source.get('ref') or 'main', 'role': 'record_source',
                'unique': True, 'source_id': source.get('source_id'),
                'selector': source.get('selector') or {},
            })
    if tables:
        spec['tables'] = tables
    return spec
