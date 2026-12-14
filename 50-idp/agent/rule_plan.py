"""规则直驱：从规则 JSON 直接构造 route 与执行计划。

本模块不调用任何针对文档形态的 Python 启发式（router 分类、semantic 打分、
期间识别、模糊标签匹配、kv 方向推断）。所有决策必须已在规则 JSON 中显式声明：
目标来源来自 tables[].selector，字段来自 fields[].pipeline，行范围来自
records.row_filter，实例策略来自 records.strategy。缺失信息返回澄清，不现场推断。
"""
import copy
import re

from .. import collect
from ..collect_logic.selection import select_candidates
from .document_map import table_id_of


def normalize_refs(spec):
    """单表规则的表 ref 归一化为 main，统一 tables/records/fields 的引用。

    LLM 可能给 tables[].ref 任意编号（t0），而字段 source 与 records.source_ref
    引用不一致。单表规则统一为 main；多表规则保留原 ref。原地修改并返回。
    """
    tables = spec.get('tables') if isinstance(spec, dict) else None
    if not isinstance(tables, list) or len(tables) != 1:
        return spec
    sel = tables[0]
    old = str(sel.get('ref') or 'main')
    if old == 'main':
        return spec
    sel['ref'] = 'main'
    records = spec.get('records') or {}
    if isinstance(records, dict) and str(records.get('source_ref')) == old:
        records['source_ref'] = 'main'
    for field in spec.get('fields') or []:
        if not isinstance(field, dict):
            continue
        for step in field.get('pipeline') or []:
            if isinstance(step, dict) and step.get('source') == old:
                step['source'] = 'main'
    return spec


def normalize_table_selectors(spec):
    """把嵌套 tables[].selector 中的选表条件提升到顶层，兼容 LLM 的两种写法。

    提示词曾允许 selector.match，而执行器 select_candidates() 只读顶层 match，
    导致嵌套写法被静默忽略、unique:true 命中多张表整单失败。这里在干跑前把
    selector 下的 match/region/header_contains/index/scope/source_id 提升到顶层
    （顶层同名字段优先），原地修改并返回修正说明列表。
    """
    repairs = []
    if not isinstance(spec, dict):
        return repairs
    for i, sel in enumerate(spec.get('tables') or []):
        if not isinstance(sel, dict):
            continue
        nested = sel.get('selector')
        if not isinstance(nested, dict):
            continue
        for key in ('match', 'region', 'header_contains', 'index', 'scope',
                    'source_id'):
            if key in nested and key not in sel:
                sel[key] = nested[key]
                repairs.append('tables[{}].selector.{} 提升至顶层'.format(i, key))
        # selector.value 是 source_id 的历史别名（selection.py 也读它）。
        if 'value' in nested and 'source_id' not in sel:
            sel['source_id'] = nested['value']
            repairs.append('tables[{}].selector.value 提升至顶层 source_id'.format(i))
    return repairs


def _table_core_title(title):
    """从表标题提取可比对的核心名：去年份前缀与（续)/（续表）后缀。"""
    text = str(title or '').strip()
    text = re.sub(r'^\d{4}\s*年?度?', '', text)
    text = re.sub(r'[（(]续[表]?[）)]\s*$', '', text)
    return text.strip()


def _page_table_title(doc, page_no):
    """从页面文本里取表格标题候选：以「表」或（续）结尾的短文本。"""
    pages = doc.get('pages') or []
    page = next((p for p in pages if p.get('index') == page_no), None)
    if not page:
        return ''
    pattern = re.compile(r'(表|[）)])\s*$')
    for item in page.get('texts') or []:
        text = str(item.get('text') if isinstance(item, dict) else item).strip()
        if 4 <= len(text) <= 40 and '表' in text and pattern.search(text):
            core = _table_core_title(text)
            if core:
                return core
    return ''


def generalize_source_ids(spec, doc):
    """把 tables[] 的物理地址改成语义 match 条件（人工泛化入口，纯函数）。

    对每个 tables[] 条目：
      - 若含 source_id/source_ids，用其在 doc 上实际命中的表生成语义条件；
      - 表名从表标题或页面标题提取，写成 context_contains（比 title_contains
        更可靠，标题常在正文而非 table.title 字段）；
      - 已有 header_contains 等 match 条件保留，与表名用 all 组合；
      - 移除 source_id/source_ids/region，得到不依赖页码的通用规则。

    原地修改 spec，返回说明列表。无法解析出表名时保留原条目不动，避免生成
    空条件导致选表失效。
    """
    repairs = []
    if not isinstance(spec, dict) or not doc:
        return repairs
    for sel in spec.get('tables') or []:
        if not isinstance(sel, dict):
            continue
        sid = sel.get('source_id')
        sids = sel.get('source_ids')
        if not sid and not isinstance(sids, list):
            continue
        wanted = {str(s) for s in (sids or [sid]) if s}
        if not wanted:
            continue
        # 按地址取实际命中表，提取标题核心名（不依赖 select_candidates 的
        # 嵌套 match 逻辑，直接用 document_map 的候选表地址比对）。
        titles = []
        from .document_map import table_id_of
        from .. import collect
        for table, scope, ti, page in collect._candidate_tables(doc):
            if table_id_of(table, scope, ti, page) not in wanted:
                continue
            core = _table_core_title(table.get('title')) or _page_table_title(doc, page)
            if core and core not in titles:
                titles.append(core)
        if not titles:
            repairs.append('地址 {} 未能提取表名，保留原样'.format(sorted(wanted)))
            continue
        old_match = sel.get('match') if isinstance(sel.get('match'), dict) else {}
        conditions = []
        for title in titles:
            conditions.append({'context_contains': title})
        # 已有语义条件作为附加约束（用 all 组合，避免丢掉 header_contains）。
        if old_match:
            conditions.append(dict(old_match))
        sel['match'] = conditions[0] if len(conditions) == 1 else {'all': conditions}
        for key in ('source_id', 'source_ids', 'region', 'index'):
            sel.pop(key, None)
        repairs.append('地址 {} → 语义 match {}'.format(
            sorted(wanted), sel['match']))
    return repairs


def normalize_multi_table_sources(spec, doc=None):
    """跨页同构表归一为单选择器 + 表头对齐字段（两种 LLM 写法都覆盖）。

    LLM 面对「取某表全部行」且该表跨页时有两种写法：
      A. 按页写多个同 ref 的 record_source 条目（触发 ref 重复校验）；
      B. 单条 tables[] 直接写 source_ids 命中多张表。
    两者意图相同：一个选择器命中多表逐行遍历。引擎支持该形状，这里把
    两种写法都归一到同一形状，避免 p2 续表在规则转计划时被裁掉。

    触发条件（严格，避免误伤真正的多表规则）：
      - A：tables >= 2 且 ref 全相同、>= 2 条 record_source、
        records.source_ref 未声明或指向该 ref；
      - B：tables == 1 且 source_ids 在 doc 上命中 >= 2 张表。

    动作：
      - 用 doc 把命中的表解析为物理地址 source_id（p1:t1 形式，1 起）；
      - 按表标题核心名聚类，只保留与"最宽表"（列数最多）同名的一组，
        排除母公司表等不同表（列数/列序都不同，强行对齐会错位）；
      - tables 合并为 1 条，用 source_ids 精确命中这些表，去掉 region /
        unique / match / source_id；A 形态无 doc 时退回 match 的 any 组合；
      - fields 的 cell.source 移除，使其按当前行所属表取值；
      - cell.column 由 index/header_contains 改为按字段 target 的 name
        精确匹配 —— 以最宽表表头为基准，其他表对不上的列留空，避免
        header_contains 在粘连表头上把多个字段命中同一列。

    原地修改 spec 并返回修正说明列表。
    """
    repairs = []
    if not isinstance(spec, dict):
        return repairs
    tables = spec.get('tables')
    if not isinstance(tables, list) or not tables:
        return repairs
    if not all(isinstance(t, dict) for t in tables):
        return repairs

    mode = None
    ref = None
    if len(tables) >= 2:
        refs = [str(t.get('ref') or 'main') for t in tables]
        if len(set(refs)) == 1:
            candidate = refs[0]
            source_pos = [i for i, t in enumerate(tables)
                          if t.get('role') == 'record_source']
            records = spec.get('records') if isinstance(spec.get('records'), dict) else {}
            if len(source_pos) >= 2 and (
                    not records.get('source_ref')
                    or str(records['source_ref']) == candidate):
                mode, ref = 'multi_entries', candidate
    if mode is None and len(tables) == 1 and doc:
        sel0 = tables[0]
        if isinstance(sel0.get('source_ids'), list) and sel0['source_ids']:
            from ..collect_logic.selection import select_candidates
            if len(select_candidates(doc, sel0)) >= 2:
                mode, ref = 'single_multi', str(sel0.get('ref') or 'main')
    if mode is None:
        return repairs

    source_ids = []
    if doc:
        from .document_map import table_id_of
        from ..collect_logic.selection import select_candidates
        seen = set()
        picked = []
        for sel in (tables if mode == 'multi_entries' else [tables[0]]):
            for table, scope, ti, page in select_candidates(doc, sel):
                sid = table_id_of(table, scope, ti, page)
                if sid not in seen:
                    seen.add(sid)
                    title = _table_core_title(table.get('title')) \
                        or _page_table_title(doc, page)
                    picked.append((sid, table, title))
        if picked:
            # 以列数最多的表为基准，按标题核心名过滤掉不同表（如母公司表）。
            widest = max(picked, key=lambda x: len(x[1].get('headers') or []))
            core = widest[2]
            if core:
                picked = [x for x in picked if x[2] == core]
            source_ids = [sid for sid, _, _ in picked]

    if mode == 'multi_entries':
        merged = {k: v for k, v in tables[0].items()
                  if k not in ('region', 'unique', 'match', 'source_ids')}
        merged['ref'] = ref
        merged['role'] = 'record_source'
    else:
        merged = {k: v for k, v in tables[0].items() if k != 'unique'}

    if source_ids:
        merged['source_ids'] = source_ids
        merged.pop('source_id', None)
        merged.pop('region', None)
        merged.pop('unique', None)
        repairs.append('同 ref 条目按物理地址合并：{}'.format(','.join(source_ids)))
    elif mode == 'multi_entries':
        matches = [t.get('match') for t in tables
                   if isinstance(t.get('match'), dict)]
        common = matches[0] if matches and all(m == matches[0] for m in matches) \
            else ({'any': matches} if matches else None)
        if common is not None:
            merged['match'] = common
        repairs.append('{} 个同 ref 表条目合并为单选择器'.format(len(tables)))
    else:
        return repairs
    spec['tables'] = [merged]

    for field in spec.get('fields') or []:
        if not isinstance(field, dict):
            continue
        target = str(field.get('target') or '')
        for step in field.get('pipeline') or []:
            if not isinstance(step, dict) or step.get('op') != 'cell':
                continue
            src = step.get('source')
            # 单条目形态下字段 source 可省略或写任意别名，全部按当前行取值。
            if mode == 'multi_entries' and src is not None and str(src) != ref:
                continue
            col = step.get('column')
            if isinstance(col, dict) and target:
                step['column'] = {'name': target}
                repairs.append('{} 列定位改为按列名精确匹配'.format(target))
            step.pop('source', None)
    return repairs


def _has_title_criterion(match):
    """match 里是否含 title_contains/title_regex（含 all/any 嵌套）。"""
    if not isinstance(match, dict):
        return False
    for key, value in match.items():
        if key in ('title_contains', 'title_regex'):
            return True
        if key in ('all', 'any') and isinstance(value, list):
            if any(_has_title_criterion(child) for child in value):
                return True
    return False


def _downgrade_title_match(match):
    """把 match 里的 title_* 条件递归换成 context_*，返回 (新match, 替换数)。"""
    if not isinstance(match, dict):
        return match, 0
    out = {}
    changed = 0
    for key, value in match.items():
        if key in ('all', 'any') and isinstance(value, list):
            children = []
            for child in value:
                new_child, n = _downgrade_title_match(child)
                children.append(new_child)
                changed += n
            out[key] = children
        elif key == 'title_contains':
            out['context_contains'] = value
            changed += 1
        elif key == 'title_regex':
            out['context_regex'] = value
            changed += 1
        else:
            out[key] = value
    return out, changed


def normalize_title_to_context(spec, doc=None):
    """选表 title_* 命中 0 张时降级为 context_*（表格标题常在正文）。

    财报类解析产物的 table.title 常为空，表名实际落在 page.texts 里。LLM 按
    title_contains 选表时 select_candidates 命中 0 张，_record_cands 随即以
    「records.source_ref 未命中表」硬错中止整单（生成失败，非空结果）。这里
    在干跑前检测该情形：原 match 0 命中、把 title_* 换成 context_* 后能命中
    至少一张表时才改写 spec；仍 0 命中则保持原样，不猜测、不放宽条件。

    原地修改 spec，返回修正说明列表。与 normalize_multi_table_sources 同为
    生成侧归一化（dry_run 之前完成、写入规则），非运行时兜底。
    """
    repairs = []
    if not isinstance(spec, dict) or not doc:
        return repairs
    from ..collect_logic.selection import select_candidates
    for sel in spec.get('tables') or []:
        if not isinstance(sel, dict):
            continue
        nested = sel.get('selector') if isinstance(sel.get('selector'), dict) else None
        match = sel.get('match') if isinstance(sel.get('match'), dict) else (
            nested.get('match') if nested and isinstance(nested.get('match'), dict) else None)
        if not _has_title_criterion(match):
            continue
        if select_candidates(doc, sel):
            continue
        downgraded, changed = _downgrade_title_match(match)
        if not changed:
            continue
        trial = dict(sel)
        if nested and nested.get('match') and not sel.get('match'):
            trial['selector'] = dict(nested, match=downgraded)
        else:
            trial['match'] = downgraded
        picked = select_candidates(doc, trial)
        if not picked:
            continue
        sel.update(trial)
        repairs.append(
            'tables[{}] title_* 选表 0 命中 → 降级 context_*（命中 {} 张表）'.format(
                sel.get('ref') or 'main', len(picked)))
    return repairs


def sanitize_source_ids(spec, document_map):
    """净化规则中的表单实例 ID：只保留文档中真实存在的区域。

    LLM 可能编造 source_ids；文档自身区域列表是事实源。全部无效时置空，
    由执行器按文档区域展开。原地修改 spec 并返回它。非资料定制的通用校验。
    """
    records = spec.get('records') if isinstance(spec, dict) else None
    if not isinstance(records, dict):
        return spec
    inst = records.get('instance_selector')
    if not isinstance(inst, dict) or not inst.get('source_ids'):
        return spec
    kept = [str(sid) for sid in inst['source_ids']
            if document_map.resolve(str(sid)) is not None]
    inst['source_ids'] = kept
    return spec


def _shape_from_spec(spec):
    """记录形状由规则显式给出，不从需求文本推断。"""
    shape = str(spec.get('task_shape') or '').strip()
    if shape in ('table_records', 'field_form', 'repeated_forms'):
        return shape
    strategy = str((spec.get('records') or {}).get('strategy') or '')
    if strategy == 'row':
        return 'table_records'
    if strategy == 'form_instances':
        return 'repeated_forms' if (spec.get('records') or {}).get('instance_selector', {}).get('scope') == 'page' \
            else 'field_form'
    if strategy in ('key_value', 'group_by'):
        return 'field_form'
    return None


def _output_for(shape):
    if shape == 'table_records':
        return {'shape': 'list', 'item_kind': 'table_row', 'record_unit': 'table_row'}
    if shape == 'repeated_forms':
        return {'shape': 'list', 'item_kind': 'form', 'record_unit': 'form_instance'}
    return {'shape': 'form', 'item_kind': 'form', 'record_unit': 'document_form'}


def _resolve_table_sources(doc, spec, document_map):
    """用通用选表算子解析 tables[].selector；不打分、不推断口径。

    一个选择器命中多张表时全部保留（如跨页主表 + 续表）：同一 ref 产出多条
    source，后续逐行遍历；不再只取 chosen[0] 丢掉续表。
    """
    tables = spec.get('tables') or []
    sources = []
    for sel in tables:
        if not isinstance(sel, dict):
            continue
        chosen = select_candidates(doc, sel)
        if not chosen:
            continue
        for table, scope, ti, page in chosen:
            source_id = table_id_of(table, scope, ti, page)
            resolved = document_map.resolve(source_id)
            sources.append({
                'ref': str(sel.get('ref') or 'main'),
                'source_kind': 'table' if (resolved or {}).get('source_kind') == 'table' else 'table',
                'source_id': source_id,
                'selector': copy.deepcopy(sel),
            })
    return sources


def route_from_rule(doc, spec, document_map, *, selected_source_id=None):
    """从规则生成 route。规则未显式声明目标时返回澄清，不做 Python 推断。"""
    spec = spec or {}
    shape = _shape_from_spec(spec)
    if not shape:
        return {
            'schema': 'c1-route-decision/1', 'status': 'ambiguous',
            'task_shape': None, 'needs_clarification': True,
            'question': '规则未声明 task_shape 或 records.strategy，无法直接执行。',
            'targets': [], 'decision_source': ['rule_json'],
        }

    records = spec.get('records') or {}
    strategy = records.get('strategy')

    if shape == 'table_records':
        sources = _resolve_table_sources(doc, spec, document_map)
        if selected_source_id:
            sources = [item for item in sources
                       if item['source_id'] == selected_source_id] or [
                {'ref': 'main', 'source_kind': 'table',
                 'source_id': selected_source_id,
                 'selector': {'source_id': selected_source_id}}]
        if not sources:
            return {
                'schema': 'c1-route-decision/1', 'status': 'ambiguous',
                'task_shape': shape, 'needs_clarification': True,
                'question': '规则 selectors 未命中任何表。',
                'targets': [], 'decision_source': ['rule_json'],
            }
        # 一个选择器命中多张表（如跨页主表 + 续表）时全部保留，逐行遍历。
        targets = [{'source_id': item['source_id'], 'kind': 'table',
                    'role': 'record_source'} for item in sources]
    else:
        # 规则中的 source_ids 只在文档中真实存在时才采信；LLM 编造的 ID 一律丢弃。
        # 全部无效时置空，交给执行器按文档自身区域列表展开（通用行为，非资料定制）。
        inst = records.get('instance_selector') or {}
        ids = [str(item) for item in (inst.get('source_ids') or [])
               if document_map.resolve(str(item)) is not None]
        if selected_source_id:
            ids = [selected_source_id] if document_map.resolve(selected_source_id) else ids
        if not ids:
            # 文档自身的区域列表是事实源；规则未给有效 ID 时按区域展开。
            ids = [r['id'] for r in document_map.to_dict().get('regions') or []
                   if r.get('id')]
        if not ids:
            return {
                'schema': 'c1-route-decision/1', 'status': 'ambiguous',
                'task_shape': shape, 'needs_clarification': True,
                'question': '文档未识别到可用的表单实例区域。',
                'targets': [], 'decision_source': ['rule_json'],
            }
        targets = [{'source_id': sid, 'kind': 'region', 'role': 'form_instance'}
                   for sid in ids]

    return {
        'schema': 'c1-route-decision/1', 'status': 'resolved',
        'task_shape': shape, 'output': _output_for(shape),
        'needs_clarification': False, 'question': None,
        'targets': targets, 'decision_source': ['rule_json'],
        'field_labels': [str(f.get('target')) for f in spec.get('fields') or []
                         if isinstance(f, dict) and f.get('target')],
    }


def plan_from_rule(doc, spec, document_map, *, rule_id=None, rule_snapshot=None,
                   selected_source_id=None):
    """从规则构造 plan。字段、行过滤、实例策略全部直接取自规则 JSON。"""
    spec = spec or {}
    normalize_refs(spec)
    route = route_from_rule(doc, spec, document_map,
                            selected_source_id=selected_source_id)
    shape = route.get('task_shape')
    plan = {
        'schema': 'c1-extraction-plan/1',
        'parse_fingerprint': document_map.fingerprint,
        'rule_id': rule_id, 'rule_snapshot': rule_snapshot or {},
        'task_shape': shape, 'output': route.get('output') or {},
        'route': {'task_shape': shape,
                  'target_source_ids': [t['source_id'] for t in route['targets']]},
        'sources': [], 'fields': [], 'records': {},
        'decision_source': 'rule_json',
    }
    if route.get('needs_clarification'):
        plan['gate'] = {'status': 'pending', 'blocking_errors': []}
        return plan, route

    records = copy.deepcopy(spec.get('records') or {})
    plan['fields'] = copy.deepcopy(
        [f for f in spec.get('fields') or []
         if isinstance(f, dict) and f.get('target')])

    if shape == 'table_records':
        # 多张表（跨页主表 + 续表）全部进计划，由引擎逐行遍历；
        # 单个 tables 选择器带 source_ids，字段按 name 对齐后对不上的列留空。
        table_sources = _resolve_table_sources(doc, spec, document_map)
        if selected_source_id:
            table_sources = [item for item in table_sources
                             if item['source_id'] == selected_source_id]
        plan['sources'] = table_sources or [{
            'ref': 'main', 'source_kind': 'table',
            'source_id': route['targets'][0]['source_id'],
            'selector': {'source_id': route['targets'][0]['source_id']},
        }]
        records.setdefault('strategy', 'row')
        records.setdefault('source_ref', 'main')
        row_filter = records.get('row_filter')
        if row_filter:
            plan['row_filter'] = row_filter
            records['row_filter'] = row_filter
        period = _period_from_filter(row_filter)
        if period:
            plan['period'] = period
            plan['period_boundary'] = {'status': 'resolved',
                                       'row_filter': row_filter,
                                       'selected_rows': None, 'question': None}
    else:
        ids = [t['source_id'] for t in route['targets']]
        inst = records.get('instance_selector') or {}
        # 无效 ID 已被 route 过滤；这里同步清理，空列表由执行器按文档区域展开。
        inst['source_ids'] = ids
        records['instance_selector'] = inst
        if ids:
            for sid in ids:
                resolved = document_map.resolve(sid) or {}
                plan['sources'].append({
                    'ref': sid, 'source_kind': resolved.get('source_kind') or 'region',
                    'source_id': sid, 'selector': {'source_id': sid},
                })
        else:
            # 按文档实际区域展开，targets/sources 与执行器保持一致。
            for region in document_map.to_dict().get('regions') or []:
                sid = region.get('id')
                if sid:
                    plan['sources'].append({
                        'ref': sid, 'source_kind': 'region',
                        'source_id': sid, 'selector': {'source_id': sid},
                    })
    plan['records'] = records
    if not plan['fields']:
        plan['gate'] = {'status': 'pending', 'blocking_errors': []}
        route = dict(route, needs_clarification=True,
                     question='规则未声明 fields，无法直接执行。', targets=[])
    else:
        plan['gate'] = {'status': 'pending', 'blocking_errors': []}
    return plan, route


def _period_from_filter(row_filter):
    if not isinstance(row_filter, dict):
        return None
    period = row_filter.get('period')
    if isinstance(period, dict) and period.get('start'):
        return {'start': period['start'],
                'end': period.get('end') or period['start']}
    for cond in row_filter.get('where') or []:
        if isinstance(cond, dict) and cond.get('op') in ('date_between', 'date_overlaps') \
                and cond.get('start'):
            return {'start': cond['start'],
                    'end': cond.get('end') or cond['start']}
    return None
