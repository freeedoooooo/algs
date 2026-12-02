"""通用文档画像与规则读取工具（无任何针对文档形态的定制推理）。

本模块只提供与具体业务/文档形态无关的通用能力：
- parse_requirement：从需求文本解析目标、期间、字段（纯文本解析，不打分不推断）；
- profile_tables：表格结构性画像（表头/样例/上下文）；
- match_tables：按通用文本覆盖度做候选排序，不做合并/母公司口径打分；
- spec_period / spec_scope：从规则 JSON 读取期间与口径（读取，不推断）。

针对营业执照/期间报表的定制推理（口径识别、打分、期间块推断、字段推断、
kv 方向推断）已全部退役，改由 LLM 生成的规则 JSON 显式表达。
"""
import re

from .. import collect
from ..collect_logic._common import as_text
from ..collect_logic.selection import table_context_texts
from ..collect_logic.temporal import extract_temporal_markers, parse_period
from .document_map import build_document_map, table_source_id

_TABLE_NOUN = re.compile(r'表|报表|清单|明细|台账|记录')
_FIELD_STOP = {
    '数据', '的记录', '的数据', '记录', '行', '内容',
    '所有数据', '全部数据', '完整数据', '所有字段', '全部字段',
    '所有列', '全部列', '所有', '全部',
}


def _normalize(value):
    return re.sub(r'\s+', '', str(value or '')).casefold()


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
    """从明确语句中拆出目标、期间、字段；纯文本解析，不补造口径信息。"""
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
    return {'text': text, 'target': target or text, 'period': period,
            'explicit_fields': list(dict.fromkeys(explicit_fields)),
            'scope': None}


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
    """输出稳定、可解释的表格结构性画像；顺序与 collect._candidate_tables 一致。"""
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
            'context': context, 'scope_label': '范围未注明',
            'headers': headers, 'header_paths': _header_paths(table),
            'first_column': first_column[:60], 'row_count': len(rows),
            'samples': samples[:12], 'temporal_features': temporal[:40],
        })
    return profiles


def _similarity(requirement, profile):
    """通用文本覆盖度打分；不含合并/母公司口径定制权重。"""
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
    return round(max(0.0, min(1.0, score)), 4)


def match_tables(doc, requirement):
    """按通用文本覆盖度给出候选；不做口径识别或业务打分。"""
    profiles = profile_tables(doc)
    ranked = [dict(profile, score=_similarity(requirement, profile)) for profile in profiles]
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
        return {'selected': None, 'needs_clarification': True,
                'question': '找到多张相似目标表，请确认目标。',
                'candidates': candidates, 'ranked': ranked}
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
    """从规则 selector 读取口径；仅读取文档中真实存在的上下文，不做口径推断。"""
    if not isinstance(spec, dict):
        return None
    records = spec.get('records') or {}
    source_ref = records.get('source_ref') if isinstance(records, dict) else None
    selector = next((item for item in spec.get('tables') or []
                     if isinstance(item, dict)
                     and str(item.get('ref') or 'main') == source_ref), None)
    if selector is None:
        return None
    from ..collect_logic.selection import select_candidates
    picked = select_candidates(doc or {}, selector)
    if not picked:
        return None
    # 通用：口径来自规则 selector 的 context_contains，而非 Python 正则识别。
    match = selector.get('match') or selector
    texts = []
    for key in ('context_contains', 'title_contains'):
        if match.get(key):
            texts.append(str(match[key]))
    joined = ' '.join(texts)
    if '合并' in joined:
        return 'consolidated'
    if any(word in joined for word in ('母公司', '单体')):
        return 'parent'
    return None
