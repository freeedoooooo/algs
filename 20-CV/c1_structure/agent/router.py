"""文档路由：确定性特征候选优先，歧义交给用户澄清。"""
import difflib
import re

from . import semantic

_TABLE_WORDS = re.compile(r'表|报表|清单|明细|台账|记录')
_FIELD_REQUEST = re.compile(r'(?:抽取|提取|读取|识别)(?:出|一下)?\s*(.+)$')
_FIELD_PREFIX = re.compile(r'^.*?(?:中的|里的|当中|里面|里边|其中)\s*')
_FIELD_SPLIT = re.compile(r'[、,，/]|以及?|和')
_LABEL_NORMALIZE = re.compile(r'[\s：:，,。；;|]+')


def _normalize_label(value):
    return _LABEL_NORMALIZE.sub('', str(value or '')).casefold()


def _requested_labels(prompt):
    match = _FIELD_REQUEST.search(prompt or '')
    if not match:
        return []
    value = _FIELD_PREFIX.sub('', match.group(1)).strip()
    value = re.sub(r'^(?:其中|当中|里面|里边|中|里)(?:的)?\s*', '', value)
    labels = []
    for item in _FIELD_SPLIT.split(value):
        item = re.sub(r'的(?:所有|全部)?(?:数据|内容|信息)$', '', item).strip(' ：:')
        if not item or _TABLE_WORDS.search(item):
            continue
        if semantic.parse_requirement(item).get('period'):
            continue
        labels.append(item)
    return list(dict.fromkeys(labels))


def _label_candidates(text):
    text = str(text or '').strip()
    if not text:
        return []
    parts = [text]
    parts.extend(re.split(r'[：:\s|]+', text))
    return list(dict.fromkeys(part.strip(' ：:') for part in parts if part.strip(' ：:')))


def _match_label(label, text):
    needle = _normalize_label(label)
    if len(needle) < 2:
        return None
    best = None
    for candidate in _label_candidates(text):
        normalized = _normalize_label(candidate)
        if not normalized:
            continue
        windows = [candidate]
        for size in range(max(2, len(needle) - 1), len(needle) + 3):
            if size <= len(candidate):
                windows.extend(candidate[i:i + size]
                               for i in range(len(candidate) - size + 1))
        for window in windows:
            score = difflib.SequenceMatcher(None, needle, _normalize_label(window)).ratio()
            if best is None or score > best[0]:
                best = (score, window)
    if best is None:
        return None
    threshold = 0.75 if len(needle) >= 6 else 0.8 if len(needle) >= 4 else 0.95
    if best[0] < threshold:
        return None
    return best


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
    types = []
    if (doc or {}).get('pages'):
        types.append({'code': 'form_document', 'label': '表单型文档'})
    if profiles or (doc or {}).get('stitched_tables'):
        types.append({'code': 'tabular_document', 'label': '表格型文档'})
    return types or [{'code': 'generic_document', 'label': '通用文档'}]


def _inside_box(inner, outer):
    if not inner or not outer:
        return False
    center_y = (inner[1] + inner[3]) / 2
    return bool(inner[0] >= outer[0] and inner[2] <= outer[2]
                and outer[1] <= center_y <= outer[3])


def _field_targets(document_map, prompt):
    requested = _requested_labels(prompt)
    if not requested:
        return [], []
    best_matches = {label: None for label in requested}
    matched_pages = set()
    for line in document_map.lines:
        page_no = line.get('page')
        table_boxes = [table.get('bbox') for table in document_map.tables
                       if table.get('page') == page_no and table.get('bbox')]
        if any(_inside_box(line.get('bbox'), box) for box in table_boxes):
            headers = [header for table in document_map.tables
                       if table.get('page') == page_no
                       for header in table.get('headers') or []]
            if any(_normalize_label(header) == _normalize_label(line.get('text'))
                   for header in headers):
                continue
        for label in requested:
            matched = _match_label(label, line.get('text'))
            if matched is None:
                continue
            matched_pages.add(page_no)
            if best_matches[label] is None or matched[0] > best_matches[label][0]:
                best_matches[label] = matched
    if matched_pages:
        labels = [best_matches[label][1] if best_matches[label] else label
                  for label in requested]
        targets = [{'source_id': 'p{}:g1'.format(page_no), 'kind': 'region',
                    'role': 'form_instance'} for page_no in sorted(matched_pages)]
        return labels, targets
    return _table_field_targets(document_map, prompt)


def _table_field_targets(document_map, prompt):
    requested = _requested_labels(prompt)
    best_matches = {label: None for label in requested}
    matched_tables = []
    for table in document_map.tables:
        for header in table.get('headers') or []:
            for label in requested:
                matched = _match_label(label, header)
                if matched is None:
                    continue
                matched_tables.append(table['id'])
                if best_matches[label] is None or matched[0] > best_matches[label][0]:
                    best_matches[label] = matched
    if not matched_tables:
        return [], []
    labels = [best_matches[label][1] if best_matches[label] else label
              for label in requested]
    targets = [{'source_id': table_id, 'kind': 'table',
                'role': 'record_source'} for table_id in dict.fromkeys(matched_tables)]
    return list(dict.fromkeys(labels)), targets


def route_document(doc, prompt, document_map, *, selected_source_id=None,
                   doc_type_hint=None):
    prompt = str(prompt or '').strip()
    profiles = semantic.profile_tables(doc, document_map=document_map)
    requirement = semantic.parse_requirement(prompt)
    labels, field_targets = _field_targets(document_map, prompt)
    requested = _requested_labels(prompt)
    table_intent = bool(_TABLE_WORDS.search(prompt) or requirement.get('target'))
    use_table = bool(profiles and table_intent and not (
        labels and not _TABLE_WORDS.search(prompt)) and (
        not requested or _TABLE_WORDS.search(prompt)))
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
    if field_targets and any(item['kind'] == 'region' for item in field_targets):
        table_labels, table_targets = _table_field_targets(document_map, prompt)
        shared_labels = set(map(_normalize_label, labels)) & set(
            map(_normalize_label, table_labels))
        if shared_labels:
            if selected_source_id:
                chosen = next((item for item in table_targets
                               if item['source_id'] == selected_source_id), None)
                if chosen:
                    return dict(decision, status='tentative',
                                task_shape='table_records', output=_output('table_records'),
                                targets=[chosen], field_labels=table_labels)
            decision.update({
                'status': 'ambiguous', 'needs_clarification': True,
                'question': '目标字段同时出现在表单和表格中，请确认抽取表单字段还是表格记录。',
                'candidates': [
                    {'task_shape': ('repeated_forms' if len(field_targets) > 1
                                    else 'field_form'),
                     'targets': [item['source_id'] for item in field_targets],
                     'reasons': ['表单中的目标字段'], 'rejected': []},
                    {'task_shape': 'table_records',
                     'targets': [item['source_id'] for item in table_targets],
                     'reasons': ['表格中的目标字段'], 'rejected': []},
                ],
            })
            return decision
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
        region_texts = [(document_map.resolve(item['source_id']) or {}).get('text') or ''
                        for item in field_targets]
        complete_instances = bool(labels) and all(
            all(label in text for label in labels) for text in region_texts)
        if not complete_instances:
            decision.update({
                'status': 'ambiguous', 'needs_clarification': True,
                'question': '目标字段分布在多个页面区域，请确认是每页一份表单，还是一份表单跨页，避免重复或漏抽。',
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
