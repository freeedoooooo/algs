"""文档路由：确定性特征候选优先，歧义交给用户澄清。"""
import re

from . import semantic
_FINANCIAL = re.compile(r'资产负债|利润|现金流|股东权益|财务|报表|科目')
_LICENSE = re.compile(r'营业执照|统一社会信用代码|社会信用代码')
_FIELD_WORDS = re.compile(r'代码|名称|地址|电话|日期|金额|账号|开户|法定代表人|邮箱')
_TABLE_WORDS = re.compile(r'表|报表|清单|明细|台账|记录')


def _output(task_shape):
    if task_shape == 'table_records':
        return {'shape': 'list', 'item_kind': 'table_row',
                'record_unit': 'table_row'}
    if task_shape == 'repeated_forms':
        return {'shape': 'list', 'item_kind': 'form',
                'record_unit': 'form_instance'}
    return {'shape': 'form', 'item_kind': 'form',
            'record_unit': 'document_form'}


def _document_types(doc, prompt, profiles):
    text = ' '.join([prompt or ''] + [
        (profile.get('title') or '') + ' ' +
        ' '.join(profile.get('context') or []) for profile in profiles])
    types = []
    if _FINANCIAL.search(text):
        types.append({'code': 'financial_statement', 'label': '财务报表'})
    if _LICENSE.search(text):
        types.append({'code': 'business_license', 'label': '营业执照'})
    if not types:
        types.append({'code': 'generic_document', 'label': '通用文档'})
    return types


def _inside_box(inner, outer):
    return bool(inner and outer and inner[0] >= outer[0] and inner[1] >= outer[1]
                and inner[2] <= outer[2] and inner[3] <= outer[3])


def _field_targets(document_map, prompt):
    labels = []
    match = re.search(r'(?:抽取|提取|读取|识别)(?:出|一下)?\s*(.+)$', prompt or '')
    if match:
        value = re.sub(r'^(?:(?:其中|当中|里面|里边|中|里)(?:的)?|的)\s*',
                       '', match.group(1)).strip()
        for value in re.split(r'[、,，/]|以及?|和', value):
            value = re.sub(r'的(?:所有|全部)?(?:数据|内容|信息)$', '', value).strip(' ：:')
            if value and _FIELD_WORDS.search(value):
                labels.append(value)
    if not labels:
        for value in re.findall(r'[\u4e00-\u9fff]{2,12}(?:代码|名称|地址|电话|日期|金额|账号|开户行|法定代表人)',
                                prompt or ''):
            if value not in labels:
                labels.append(value)
    targets = []
    for page in document_map.pages:
        page_no = page.get('index')
        table_boxes = [table.get('bbox') for table in document_map.tables
                       if table.get('page') == page_no and table.get('bbox')]
        texts = [line.get('text') or '' for line in document_map.lines
                 if line.get('page') == page_no and not any(
                     _inside_box(line.get('bbox'), box) for box in table_boxes)]
        if not texts:
            texts = [document_map.resolve('p{}:g1'.format(page_no)).get('text') or '']
        if any(label in text for label in labels for text in texts):
            targets.append({'source_id': 'p{}:g1'.format(page_no), 'kind': 'region',
                            'role': 'form_instance'})
    if labels and not targets:
        for table in document_map.tables:
            if any(label in str(header or '') for label in labels
                   for header in table.get('headers') or []):
                targets.append({'source_id': table['id'], 'kind': 'table',
                                'role': 'record_source'})
    return labels, targets


def route_document(doc, prompt, document_map, *, selected_source_id=None,
                   doc_type_hint=None):
    prompt = str(prompt or '').strip()
    profiles = semantic.profile_tables(doc, document_map=document_map)
    requirement = semantic.parse_requirement(prompt)
    labels, field_targets = _field_targets(document_map, prompt)
    table_intent = bool(_TABLE_WORDS.search(prompt) or requirement.get('target'))
    use_table = bool(profiles and table_intent and not (
        labels and not _TABLE_WORDS.search(prompt)))
    decision = {
        'schema': 'c1-route-decision/1',
        'parse_fingerprint': document_map.fingerprint,
        'status': 'tentative',
        'document_types': _document_types(doc, prompt, profiles),
        'task_shape': 'field_form', 'output': _output('field_form'),
        'targets': field_targets, 'candidates': [],
        'needs_clarification': False, 'question': None,
        'decision_source': ['deterministic_features'],
        'field_labels': labels,
    }
    if doc_type_hint:
        decision['document_types'].insert(0, {
            'code': str(doc_type_hint), 'label': str(doc_type_hint)})
    if use_table:
        matched = semantic.match_tables(doc, requirement)
        selected = matched.get('selected')
        if selected_source_id:
            selected = next((item for item in matched.get('ranked') or []
                             if item.get('id') == selected_source_id), None)
            matched = dict(matched, selected=selected,
                           needs_clarification=not selected,
                           question=None if selected else '指定候选不存在')
        candidates = []
        for item in matched.get('candidates') or []:
            candidates.append({
                'task_shape': 'table_records', 'targets': [item['id']],
                'reasons': ['标题匹配', '表头包含期间列', '上下文说明报表口径'],
                'rejected': [],
            })
        decision['candidates'] = candidates
        if matched.get('needs_clarification') or not selected:
            decision.update({
                'status': 'ambiguous', 'task_shape': 'table_records',
                'output': _output('table_records'), 'targets': [],
                'needs_clarification': True,
                'question': matched.get('question') or '目标表不唯一，请选择候选。',
            })
        else:
            decision.update({
                'task_shape': 'table_records',
                'output': _output('table_records'),
                'targets': [{'source_id': selected['id'], 'kind': 'table',
                             'role': 'record_source'}],
            })
        return decision
    if not field_targets:
        decision.update({
            'status': 'ambiguous', 'targets': [], 'needs_clarification': True,
            'question': '没有找到可定位的表或表单区域，请补充目标字段或文档类型。',
        })
        return decision
    if field_targets and all(item['kind'] == 'table' for item in field_targets):
        if len(field_targets) == 1:
            decision.update(task_shape='table_records',
                            output=_output('table_records'))
        else:
            decision.update(status='ambiguous', needs_clarification=True,
                            question='目标字段命中多张表，请选择目标表。')
        return decision
    if len(field_targets) > 1:
        region_text = ' '.join((document_map.resolve(item['source_id']) or {}).get('text') or ''
                               for item in field_targets)
        if '营业执照' in prompt or '营业执照' in region_text:
            decision.update({
                'status': 'ambiguous', 'needs_clarification': True,
                'question': '多页都可能包含营业执照字段，请确认是每页一份执照，还是一份执照跨页，避免重复建单。',
                'candidates': [{'task_shape': 'field_form',
                                'targets': [item['source_id'] for item in field_targets],
                                'reasons': ['一份跨页表单'], 'rejected': []},
                               {'task_shape': 'repeated_forms',
                                'targets': [item['source_id'] for item in field_targets],
                                'reasons': ['每页一份表单'], 'rejected': []}],
            })
            return decision
        decision.update({
            'task_shape': 'repeated_forms', 'output': _output('repeated_forms'),
            'candidates': [{
                'task_shape': 'repeated_forms',
                'targets': [item['source_id'] for item in field_targets],
                'reasons': ['多个页面区域包含目标字段标签'], 'rejected': [],
            }],
        })
    else:
        decision['candidates'] = [{
            'task_shape': 'field_form',
            'targets': [item['source_id'] for item in field_targets],
            'reasons': ['目标字段标签可定位'], 'rejected': [],
        }]
    return decision
