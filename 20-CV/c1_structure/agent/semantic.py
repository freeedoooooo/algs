"""自然语言需求理解、表格画像、语义选表与通用行范围计划。"""
import copy
import re

from .. import collect
from ..collect_logic._common import as_text
from ..collect_logic.selection import (select_candidates, select_row_indexes,
                                       table_context_texts)
from ..collect_logic.temporal import extract_temporal_markers, parse_period
from .document_map import build_document_map, table_source_id

_TABLE_NOUN = re.compile(r'表|报表|清单|明细|台账|记录')
_SCOPE_CONSOLIDATED = re.compile(r'合并|consolidated', re.I)
_SCOPE_PARENT = re.compile(r'母公司|单体|parent', re.I)
_SCOPE_OCR_TRANSLATION = str.maketrans({'井': '并', '並': '并', '弁': '并'})
_FIELD_STOP = {
    '数据', '的记录', '的数据', '记录', '行', '内容',
    '所有数据', '全部数据', '完整数据', '所有字段', '全部字段',
    '所有列', '全部列', '所有', '全部',
}


def _normalize(value):
    return re.sub(r'\s+', '', str(value or '')).casefold()


def _scope_normalize(value):
    return _normalize(value).translate(_SCOPE_OCR_TRANSLATION)


def _terms(value):
    text = _normalize(value)
    terms = set(re.findall(r'[a-z0-9_]+', text))
    for run in re.findall(r'[\u4e00-\u9fff]+', text):
        if len(run) == 1:
            terms.add(run)
        else:
            terms.update(run[i:i + 2] for i in range(len(run) - 1))
    return terms


def _coverage(terms, value):
    if not terms:
        return 0.0
    return len(terms & _terms(value)) / float(len(terms))


def parse_requirement(text):
    """从明确语句中拆出目标、期间、字段与范围；不补造用户未说的信息。"""
    text = str(text or '').strip()
    period = parse_period(text)
    cleaned = text
    if period and period.get('raw'):
        cleaned = cleaned.replace(period['raw'], ' ')
    clauses = [c.strip() for c in re.split(r'[，,。；;\n]+', cleaned) if c.strip()]
    explicit_fields = []
    target_clauses = []
    for clause in clauses:
        field_match = re.search(
            r'(?:字段|列|只需要|仅需要|只要|保留)(?:有|为|是|：|:)?\s*(.+)$',
            clause)
        if not field_match:
            field_match = re.search(r'(?<=表)(?:中|里)?(?:的)?\s*([^，,。；;\n]+)$', clause)
        if field_match:
            prefix = clause[:field_match.start()].strip()
            if prefix and _TABLE_NOUN.search(prefix):
                target_clauses.append(prefix if prefix.endswith('表') else prefix + '表')
            values = [v.strip() for v in re.split(r'[、,，/]|以及?|和', field_match.group(1))]
            values = [v[1:] if len(v) > 1 and v.startswith('的') else v
                      for v in values]
            explicit_fields.extend(v for v in values
                                   if v and v not in _FIELD_STOP and parse_period(v) is None)
            continue
        target_clauses.append(clause)
    target_clauses.sort(key=lambda c: (bool(_TABLE_NOUN.search(c)), len(c)), reverse=True)
    target = target_clauses[0] if target_clauses else cleaned
    target = re.sub(r'^(?:请|帮我|我要|我想|需要|提取|抽取|生成|导出|整理|仅需要|只需要)+',
                    '', target).strip(' ：:')
    scope = None
    if _SCOPE_CONSOLIDATED.search(text):
        scope = 'consolidated'
    elif _SCOPE_PARENT.search(text):
        scope = 'parent'
    return {'text': text, 'target': target or text, 'period': period,
            'explicit_fields': list(dict.fromkeys(explicit_fields)),
            'scope': scope}


def _header_paths(table):
    headers = [as_text(h) for h in table.get('headers') or []]
    rows = table.get('header_rows') or []
    if not isinstance(rows, list) or not rows:
        return [[header] if header else [] for header in headers]
    paths = []
    for ci in range(len(headers)):
        path = []
        for row in rows:
            if not isinstance(row, list) or ci >= len(row):
                continue
            value = as_text(row[ci]).strip()
            if value and value not in path:
                path.append(value)
        if not path and headers[ci]:
            path = [headers[ci]]
        paths.append(path)
    return paths


def _scope_label(table, context):
    text = _scope_normalize(' '.join(
        [as_text(table.get('title')), ' '.join(context)]))
    if _SCOPE_CONSOLIDATED.search(text):
        return '合并报表'
    if _SCOPE_PARENT.search(text):
        return '母公司单体报表'
    if re.search(r'公司.{0,12}(?:权益|资产负债|利润|现金流|变动).*表', text):
        return '公司单体报表'
    return '范围未注明'


def _page_context(doc, page_no):
    page = next((item for item in (doc or {}).get('pages') or []
                 if item.get('index') == page_no), {})
    values = [str(page.get('plain_text') or '')]
    values.extend(str(block.get('text') or '') for block in page.get('blocks') or []
                  if block.get('role') not in ('table', 'seal', 'figure'))
    values.extend(str(line.get('text') or '') for line in page.get('texts') or [])
    return list(dict.fromkeys(value for value in values if value.strip()))


def _profile_context(doc, page):
    return list(dict.fromkeys(table_context_texts(doc or {}, (None, 'page', 0, page))
                              + _page_context(doc, page)))


def profile_tables(doc, *, document_map=None):
    """输出稳定、可解释的表格画像；顺序与 collect._candidate_tables 一致。"""
    document_map = document_map or build_document_map(doc or {})
    profiles = []
    for index, cand in enumerate(collect._candidate_tables(doc or {})):
        table, scope, ti, page = cand
        table = table or {}
        headers = [as_text(h) for h in table.get('headers') or []]
        rows = table.get('rows') or []
        context = _profile_context(doc or {}, page)
        first_column = []
        for row in rows:
            value = as_text((row or [''])[0]).strip()
            if value and value not in first_column:
                first_column.append(value)
        samples = []
        picked = {0, len(rows) // 2, len(rows) - 1} if rows else set()
        for i, row in enumerate(rows):
            if extract_temporal_markers((row or [''])[0]):
                picked.add(i)
        for i in sorted(i for i in picked if 0 <= i < len(rows)):
            samples.append({'row_index': i + 1, 'row': [as_text(c) for c in rows[i]]})
        temporal = []
        for value in first_column + headers:
            temporal.extend(extract_temporal_markers(value))
        profiles.append({
            'ref': 't{}'.format(index + 1),
            'id': table_source_id(scope, ti, page),
            'index': index + 1, 'scope': scope, 'page': page,
            'title': as_text(table.get('title')),
            'context': context, 'scope_label': _scope_label(table, context),
            'headers': headers, 'header_paths': _header_paths(table),
            'first_column': first_column[:60], 'row_count': len(rows),
            'samples': samples[:12], 'temporal_features': temporal[:40],
        })
    return profiles


def _score(requirement, profile):
    target = requirement.get('target') or ''
    terms = _terms(target)
    if not terms:
        return 0.0
    title = ' '.join([profile.get('title') or '', ' '.join(profile.get('context') or [])])
    headers = ' '.join(profile.get('headers') or [])
    first = ' '.join(profile.get('first_column') or [])
    score = (0.50 * _coverage(terms, title) + 0.20 * _coverage(terms, headers)
             + 0.15 * _coverage(terms, first) + 0.15 * _coverage(terms, target))
    if _normalize(target) and _normalize(target) in _normalize(title):
        score += 0.20
    scope = requirement.get('scope')
    label = profile.get('scope_label') or ''
    if scope == 'consolidated':
        score += 0.18 if label == '合并报表' else -0.22
    elif scope == 'parent':
        score += 0.18 if label in ('公司单体报表', '母公司单体报表') else -0.22
    return round(max(0.0, min(1.0, score)), 4)


def match_tables(doc, requirement):
    profiles = profile_tables(doc)
    ranked = [dict(profile, score=_score(requirement, profile)) for profile in profiles]
    ranked.sort(key=lambda item: (-item['score'], item['index']))
    candidates = [{key: item.get(key) for key in
                   ('ref', 'id', 'page', 'title', 'scope_label', 'headers',
                    'row_count', 'score')} for item in ranked[:5]]
    if not ranked or ranked[0]['score'] < 0.24:
        return {'selected': None, 'needs_clarification': True,
                'question': '没有找到足够匹配的目标表，请补充表名或目标字段。',
                'candidates': candidates, 'ranked': ranked}
    top = ranked[0]
    ambiguous = len(ranked) > 1 and ranked[1]['score'] >= max(0.20, top['score'] - 0.06)
    if ambiguous:
        labels = []
        for item in ranked[:2]:
            label = item.get('scope_label') or '第{}页的表'.format(item.get('page'))
            if label not in labels:
                labels.append(label)
        question = '找到多张相似目标表，请确认范围：{}。'.format('，还是'.join(labels))
        return {'selected': None, 'needs_clarification': True,
                'question': question, 'candidates': candidates, 'ranked': ranked}
    return {'selected': top, 'needs_clarification': False,
            'question': None, 'candidates': candidates, 'ranked': ranked}


def match_table_selector(profiles, match):
    def accepts(profile, condition):
        if 'all' in condition:
            return all(accepts(profile, item) for item in condition['all'])
        if 'any' in condition:
            return any(accepts(profile, item) for item in condition['any'])
        values = {
            'header_contains': profile.get('headers') or [],
            'title_contains': [profile.get('title') or ''],
            'context_contains': profile.get('context') or [],
        }
        for key, texts in values.items():
            if key in condition and not any(
                    str(condition[key]) in str(text) for text in texts):
                return False
        return True

    return [profile for profile in profiles
            if isinstance(match, dict) and accepts(profile, match)]


def _distinctive_header(profile):
    headers = [h for h in profile.get('headers') or [] if h.strip()]
    if not headers:
        return None
    return max(headers, key=lambda h: (len(h), h))


def _selector(requirement, profile):
    rules = []
    header = _distinctive_header(profile)
    if header:
        rules.append({'header_contains': header})
    context_values = profile.get('context') or []
    scope = requirement.get('scope')
    scope_text = None
    if scope == 'consolidated':
        scope_text = next((value for value in context_values
                           if _SCOPE_CONSOLIDATED.search(
                               _scope_normalize(value))), None)
    elif scope == 'parent':
        scope_text = next((value for value in context_values
                           if '母公司' in value), None)
        if not scope_text:
            scope_text = next((value for value in context_values
                               if re.search(
                                   r'公司.{0,12}(?:权益|资产负债|利润|现金流|变动).*表',
                                   _scope_normalize(value))), None)
    if not scope_text:
        label = profile.get('scope_label')
        if label == '合并报表':
            scope_text = next((value for value in context_values
                               if _SCOPE_CONSOLIDATED.search(
                                   _scope_normalize(value))), None)
        elif label in ('公司单体报表', '母公司单体报表'):
            scope_text = next((value for value in context_values
                               if re.search(
                                   r'公司.{0,12}(?:权益|资产负债|利润|现金流|变动).*表',
                                   _scope_normalize(value))), None)
    if scope_text:
        rules.append({'context_contains': scope_text})
    elif profile.get('title'):
        rules.append({'title_contains': profile['title']})
    else:
        target_terms = _terms(requirement.get('target'))
        context_candidates = [value for value in context_values
                              if _TABLE_NOUN.search(value)]
        if context_candidates:
            evidence = max(context_candidates,
                           key=lambda value: (_coverage(target_terms, value),
                                              -len(value)))
            if _coverage(target_terms, evidence) > 0:
                rules.append({'context_contains': evidence})
    return {'ref': 'main', 'role': 'record_source', 'unique': True,
            'match': {'all': rules}}


def _period_filter(requirement, profile, table):
    period = requirement.get('period')
    if not period:
        return None
    rows = table.get('rows') or []
    width = max(len(profile.get('headers') or []),
                max((len(row) for row in rows), default=0))
    nonempty_rows = sum(1 for row in rows if any(as_text(cell).strip() for cell in row))
    fallback = None
    for ci in range(width):
        markers_by_row = []
        for row in rows:
            value = as_text(row[ci]) if ci < len(row or []) else ''
            markers_by_row.append(extract_temporal_markers(value))
        dated_rows = [i for i, markers in enumerate(markers_by_row)
                      if any(marker.get('kind') == 'date' for marker in markers)]
        unique_dates = {marker['start'] for markers in markers_by_row
                        for marker in markers if marker.get('kind') == 'date'}
        if len(dated_rows) >= 3 and nonempty_rows \
                and len(dated_rows) / float(nonempty_rows) >= 0.8 \
                and len(unique_dates) >= 2:
            return {'where': [{'column': {'index': ci + 1},
                               'op': 'date_between',
                               'start': period['start'], 'end': period['end']}]}
        overlaps = [(i, marker) for i, markers in enumerate(markers_by_row)
                    for marker in markers if marker['start'] <= period['end']
                    and marker['end'] >= period['start']]
        if overlaps and fallback is None:
            fallback = {'kind': 'period_block',
                        'period': {'start': period['start'], 'end': period['end']},
                        'label_column': {'index': ci + 1}}
    return fallback


def _unique_target(value, index, used):
    value = re.sub(r'\s+', ' ', str(value or '')).strip(' /')
    if not value:
        value = '列{}'.format(index + 1)
    base, suffix = value, 2
    while value in used:
        value = '{}_{}'.format(base, suffix)
        suffix += 1
    used.add(value)
    return value


def infer_fields(requirement, profile, *, diagnostics=None):
    headers = profile.get('headers') or []
    paths = profile.get('header_paths') or []
    requested = requirement.get('explicit_fields') or []
    chosen = []
    if requested:
        matched = set()
        for field in requested:
            best = None
            for ci, header in enumerate(headers):
                path = paths[ci] if ci < len(paths) else [header]
                score = _coverage(_terms(field), ' '.join(path))
                if _normalize(field) in _normalize(' '.join(path)):
                    score += 0.5
                if best is None or score > best[0]:
                    best = (score, ci)
            if best and best[0] >= 0.2:
                chosen.append(best[1])
                matched.add(field)
        chosen = list(dict.fromkeys(chosen))
        if diagnostics is not None:
            diagnostics['unmatched_fields'] = [field for field in requested
                                               if field not in matched]
    if not chosen and not requested:
        period = requirement.get('period')
        header_periods = [extract_temporal_markers(header) for header in headers]
        has_period_headers = any(header_periods)
        label_index = next((ci for ci, markers in enumerate(header_periods)
                            if headers[ci].strip() and not markers), None)
        for ci, header in enumerate(headers):
            if not header.strip():
                continue
            if period and has_period_headers:
                overlaps = [m for m in header_periods[ci]
                            if m['start'] <= period['end'] and m['end'] >= period['start']]
                if not overlaps and ci != label_index:
                    continue
            chosen.append(ci)
        if not chosen and not (period and has_period_headers):
            chosen = list(range(len(headers)))
    used, fields = set(), []
    for ci in chosen:
        path = paths[ci] if ci < len(paths) and paths[ci] else [headers[ci]]
        leaf = path[-1] if path else headers[ci]
        if ci == 0 and not re.search(r'项目|名称|科目|日期|期间|行', leaf):
            leaf = '行标签'
        target = _unique_target(leaf, ci, used)
        fields.append({'target': target, 'type': 'text',
                       'pipeline': [{'op': 'cell', 'source': 'main',
                                     'column': {'index': ci + 1}}]})
    return fields


def build_plan(doc, prompt, *, selected_ref=None):
    requirement = parse_requirement(prompt)
    matched = match_tables(doc, requirement)
    selected = matched.get('selected')
    if selected_ref:
        selected = next((item for item in matched.get('ranked') or []
                         if item['ref'] == selected_ref), None)
        if selected and not requirement.get('scope'):
            label = selected.get('scope_label')
            if label == '合并报表':
                requirement = dict(requirement, scope='consolidated')
            elif label in ('公司单体报表', '母公司单体报表'):
                requirement = dict(requirement, scope='parent')
        matched = dict(matched, selected=selected, needs_clarification=not selected,
                       question=None if selected else '指定候选表不存在')
    plan = {'requirement': requirement, 'needs_clarification': matched.get('needs_clarification'),
            'question': matched.get('question'), 'candidates': matched.get('candidates') or [],
            'selected': None, 'row_filter': None, 'fields': [], 'preview': None,
            'field_diagnostics': {}}
    if not selected:
        return plan
    cands = collect._candidate_tables(doc)
    table = cands[selected['index'] - 1][0]
    period = requirement.get('period')
    row_filter = _period_filter(requirement, selected, table)
    indexes = select_row_indexes(table, row_filter)
    rows = table.get('rows') or []
    field_diagnostics = {}
    fields = infer_fields(requirement, selected, diagnostics=field_diagnostics)
    header_periods = [extract_temporal_markers(header)
                      for header in selected.get('headers') or []]
    period_in_headers = bool(period and any(
        marker['start'] <= period['end'] and marker['end'] >= period['start']
        for markers in header_periods for marker in markers))
    plan.update({
        'selected': {key: selected.get(key) for key in
                     ('ref', 'id', 'page', 'title', 'scope_label', 'headers',
                      'row_count', 'score')},
        'table_selector': _selector(requirement, selected),
        'row_filter': row_filter,
        'fields': fields,
        'field_diagnostics': field_diagnostics,
        'preview': {'original_rows': len(rows), 'selected_rows': len(indexes),
                    'first_index': indexes[0] + 1 if indexes else None,
                    'last_index': indexes[-1] + 1 if indexes else None,
                    'first': rows[indexes[0]] if indexes else None,
                    'last': rows[indexes[-1]] if indexes else None},
    })
    if period and row_filter is None and not period_in_headers:
        plan.update(needs_clarification=True,
                    question='选中表没有找到所需期间的日期或期间列，请确认文档和期间。')
    elif period and row_filter is not None and not indexes:
        plan.update(needs_clarification=True,
                    question='所需期间在选中表中没有匹配记录，请确认期间或目标表。')
    elif field_diagnostics.get('unmatched_fields'):
        plan.update(needs_clarification=True,
                    question='选中表未找到字段：{}。'.format(
                        '、'.join(field_diagnostics['unmatched_fields'])))
    elif not fields:
        plan.update(needs_clarification=True, question='未能从选中表确定输出字段。')
    return plan


def plan_to_spec(plan):
    if not plan or plan.get('needs_clarification') or not plan.get('selected'):
        return None
    records = {'strategy': 'row', 'source_ref': 'main'}
    if plan.get('row_filter'):
        records['row_filter'] = plan['row_filter']
    return {'extraction_mode': 'complex',
            'tables': [plan['table_selector']], 'records': records,
            'fields': plan.get('fields') or []}


def apply_plan_to_spec(spec, plan):
    """把已确认的计划落实为执行约束，模型不能绕过选表或期间。"""
    out = copy.deepcopy(spec or {})
    if not plan or plan.get('needs_clarification') or not plan.get('selected'):
        return out
    old_records = out.get('records') or {}
    old_source = old_records.get('source_ref') if isinstance(old_records, dict) else None
    old_tables = out.get('tables') if isinstance(out.get('tables'), list) else []
    if not old_source:
        old_source = next((str(table.get('ref') or 'main') for table in old_tables
                           if isinstance(table, dict)
                           and table.get('role') == 'record_source'), None)
    extra_tables = [table for table in old_tables
                    if isinstance(table, dict)
                    and str(table.get('ref') or 'main') not in (old_source, 'main')]
    extra_refs = {str(table.get('ref') or 'main') for table in extra_tables}
    out['extraction_mode'] = 'complex'
    out['tables'] = [plan['table_selector']] + extra_tables
    records = dict(old_records) if isinstance(old_records, dict) else {}
    records.update({'strategy': 'row', 'source_ref': 'main'})
    if plan.get('row_filter'):
        records['row_filter'] = plan['row_filter']
    else:
        records.pop('row_filter', None)
    out['records'] = records
    extra_fields = []
    for field in out.get('fields') or []:
        if not isinstance(field, dict):
            continue
        sources = {str(step.get('source')) for step in field.get('pipeline') or []
                   if isinstance(step, dict) and step.get('op') in (
                       'cell', 'join', 'link', 'sum', 'count') and step.get('source')}
        if sources and sources <= extra_refs:
            extra_fields.append(field)
    plan_fields = copy.deepcopy(plan.get('fields') or [])
    if plan_fields:
        out['fields'] = extra_fields + plan_fields
    return out


def spec_period(spec):
    records = spec.get('records') or {} if isinstance(spec, dict) else {}
    row_filter = records.get('row_filter') or {} if isinstance(records, dict) else {}
    period = row_filter.get('period')
    if isinstance(period, dict) and period.get('start'):
        return {'start': period['start'], 'end': period.get('end') or period['start']}
    for cond in row_filter.get('where') or []:
        if cond.get('op') in ('date_between', 'date_overlaps') and cond.get('start'):
            return {'start': cond['start'], 'end': cond.get('end') or cond['start']}
    return None


def spec_scope(spec, doc):
    if not isinstance(spec, dict):
        return None
    records = spec.get('records') or {}
    source_ref = records.get('source_ref') if isinstance(records, dict) else None
    selector = next((item for item in spec.get('tables') or []
                     if isinstance(item, dict)
                     and str(item.get('ref') or 'main') == source_ref), None)
    if selector is None:
        return None
    picked = select_candidates(doc or {}, selector)
    labels = set()
    for table, _scope, _ti, page in picked:
        labels.add(_scope_label(table, table_context_texts(doc or {},
                                                          (table, _scope, _ti, page))))
    if labels == {'合并报表'}:
        return 'consolidated'
    if labels <= {'公司单体报表', '母公司单体报表'} and labels:
        return 'parent'
    return None


def render_plan(plan):
    if not plan:
        return '无语义计划。'
    if plan.get('needs_clarification'):
        return '需要澄清：{}\n候选：{}'.format(
            plan.get('question'), plan.get('candidates') or [])
    return '需求：{}\n选中表：{}\n行筛选：{}\n干跑预览：{}\n候选字段：{}'.format(
        plan.get('requirement'), plan.get('selected'), plan.get('row_filter'),
        plan.get('preview'), [f.get('target') for f in plan.get('fields') or []])
