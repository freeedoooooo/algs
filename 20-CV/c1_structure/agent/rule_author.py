"""规则生成 Agent（P0）：doc + 逻辑字段/需求 → v2 规则草稿 + 诊断。

六步生命周期：构造上下文 → 版本化提示词 → LLM 严格解析 → 静态校验 →
内存干跑 → 中间层标准答案对拍。产物是规则草稿，不写 staging、不建版本、
不碰 parse.json；单行规则的保存由调用方负责，人工确认后生效。

llm 可注入（与 build_smart 同构）；Stub 模式不烧 token。
"""
import copy
import hashlib
import json
import logging
import time

from . import context, llm, validate
from .prompts import rule_author_v1
from ..collect_logic import registry
from ..logging_config import emit_event

logger = logging.getLogger(__name__)


class GenerationResult:
    """生成产物：单条 spec 草稿，或含 rules 列表的多条规则容器（不落库）。"""

    def __init__(self, spec, schema, confidence, diagnostics, meta,
                 name=None, description=None, rules=None):
        self.spec = spec
        self.schema = schema
        self.confidence = confidence
        self.diagnostics = diagnostics
        self.meta = meta
        self.name = name
        self.description = description
        self.rules = rules

    def as_dict(self):
        if self.rules is not None:
            return {'rules': [rule.as_dict() for rule in self.rules],
                    'confidence': self.confidence,
                    'diagnostics': self.diagnostics,
                    '_agent_meta': self.meta}
        out = {'spec': self.spec, 'schema': self.schema,
               'confidence': self.confidence,
               'diagnostics': self.diagnostics, '_agent_meta': self.meta}
        if self.name is not None:
            out['name'] = self.name
        if self.description is not None:
            out['description'] = self.description
        return out


def _input_sha(doc, fields, refs, reference_docs=None, multiple_rules=False,
               selected_ref=None):
    payload = {'doc': doc, 'fields': fields, 'refs': refs or {},
               'reference_docs': reference_docs or [],
               'multiple_rules': bool(multiple_rules),
               'selected_ref': selected_ref}
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                      default=str)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _targets_from_middle(extract_result_id):
    """按抽取结果读取 confirmed/edited 记录；其余状态一律不采信。"""
    from ..store import content_db

    doc = content_db.get_records(extract_result_id) or {}
    records = doc.get('records')
    if records is None:
        records = [rec for f in doc.get('files') or []
                   for rec in f.get('records') or []]
    out = []
    for rec in records:
        review = rec.get('review') or {}
        if review.get('state') in ('confirmed', 'edited'):
            out.append({'index': rec.get('index'),
                        'values': rec.get('values') or {},
                        'original': rec.get('original') or {}})
    return out


def _confidence(diag, cmp):
    """置信度由确定性信号合成，不由 LLM 自报。"""
    acc = cmp.get('field_accuracy')
    coverage = diag.get('anchor_coverage') or 0.0
    if acc is None:
        return round(coverage * 0.6, 4)
    return round(0.6 * acc + 0.4 * coverage, 4)


def _rule_parts(raw, multiple_rules):
    """拆出多条规则契约；单条模式保持旧原始 spec 返回。"""
    if not multiple_rules:
        return [(None, None, raw)]
    rules = raw.get('rules') if isinstance(raw, dict) else None
    if not isinstance(rules, list) or not rules:
        raise llm.LLMSchemaFail('多条规则须返回非空 rules 数组')
    out = []
    for i, rule in enumerate(rules, 1):
        if not isinstance(rule, dict):
            raise llm.LLMSchemaFail('rules[{}] 须为对象'.format(i))
        name = rule.get('name')
        if not isinstance(name, str) or not name.strip():
            raise llm.LLMSchemaFail('rules[{}].name 须为非空规则名'.format(i))
        spec = rule.get('spec')
        if not isinstance(spec, dict):
            raise llm.LLMSchemaFail('rules[{}].spec 须为对象'.format(i))
        description = rule.get('description')
        if description is not None and not isinstance(description, str):
            raise llm.LLMSchemaFail('rules[{}].description 须为字符串'.format(i))
        out.append((name.strip(), description, spec))
    return out


def _generated_spec_issues(spec):
    """在通用校验上落实生成契约：中文逻辑字段、多表显式记录驱动。"""
    try:
        issues = validate.validate_spec(spec)
    except (AttributeError, TypeError, ValueError):
        issues = ['spec 包含非法结构类型']
    if not isinstance(spec, dict):
        return issues
    fields = spec.get('fields')
    if isinstance(fields, list):
        for i, field in enumerate(fields):
            target = field.get('target') if isinstance(field, dict) else None
            if target and not any('\u4e00' <= char <= '\u9fff'
                                  for char in str(target)):
                issues.append('fields[{}].target 须为中文逻辑字段名'.format(i))
    tables = spec.get('tables') or []
    if isinstance(tables, list) and len(tables) > 1:
        record_sources = [t.get('ref') for t in tables
                          if isinstance(t, dict)
                          and t.get('role') == 'record_source']
        records = spec.get('records') or {}
        source_ref = records.get('source_ref') if isinstance(records, dict) else None
        if not record_sources:
            issues.append('多表规则须显式声明 tables[].role=record_source')
        if not source_ref:
            issues.append('多表规则须显式声明 records.source_ref')
        elif record_sources and source_ref not in record_sources:
            issues.append('records.source_ref 须指向 role=record_source 的表')
    return issues


def _validate_and_dry_run(spec, doc, label='生成规则', allow_empty=False):
    # LLM 常把期间写成 start/end 字符串或用了别名 op；先做等价规范化，
    # 再做静态校验，避免一条可执行的规则因写法差异整单失败。
    from .validate import normalize_row_filter, normalize_pipeline_ops
    repairs = normalize_row_filter(spec)
    if repairs:
        emit_event('info', 'rule', 'rule_row_filter_normalized',
                   '行筛选条件已规范化', repairs=len(repairs), details=repairs)
        logger.info('event=rule_row_filter_normalized label=%s repairs=%s',
                    label, ' | '.join(repairs))
    op_repairs = normalize_pipeline_ops(spec)
    if op_repairs:
        emit_event('info', 'rule', 'rule_pipeline_ops_normalized',
                   '独立 strip 算子已规范化', repairs=len(op_repairs),
                   details=op_repairs)
        logger.info('event=rule_pipeline_ops_normalized label=%s repairs=%s',
                    label, ' | '.join(op_repairs))
    # 跨页同构表：LLM 常按页写多个同 ref 的 record_source 条目，触发 ref 重复
    # 与多 record_source 校验。引擎支持单选择器命中多表逐行遍历，这里在校验前
    # 归一成引擎认的形状（合并条目 + 按列名对齐字段），避免整单失败。
    from .rule_plan import normalize_multi_table_sources
    src_repairs = normalize_multi_table_sources(spec, doc)
    if src_repairs:
        emit_event('info', 'rule', 'rule_multi_table_sources_normalized',
                   '跨页同构表条目已合并', repairs=len(src_repairs),
                   details=src_repairs)
        logger.info('event=rule_multi_table_sources_normalized label=%s repairs=%s',
                    label, ' | '.join(src_repairs))
    issues = _generated_spec_issues(spec)
    if issues:
        emit_event('warn', 'rule', 'rule_static_validation_failed',
                   '规则静态校验未通过', issues=len(issues))
        logger.warning('event=rule_static_validation_failed label=%s issues=%s',
                       label, ' | '.join(issues))
        raise llm.LLMSchemaFail(label + '未通过静态校验：' + '；'.join(issues))
    # 通用规范化：单表 ref 统一为 main；嵌套选表条件提升到顶层；
    # 净化编造的表单实例 ID。均在干跑前完成，避免写法差异导致整单失败。
    from .document_map import build_document_map
    from .rule_plan import (normalize_refs, normalize_table_selectors,
                            sanitize_source_ids)
    normalize_refs(spec)
    selector_repairs = normalize_table_selectors(spec)
    if selector_repairs:
        emit_event('info', 'rule', 'rule_table_selector_normalized',
                   '嵌套选表条件已提升到顶层', repairs=len(selector_repairs),
                   details=selector_repairs)
        logger.info('event=rule_table_selector_normalized label=%s repairs=%s',
                    label, ' | '.join(selector_repairs))
    sanitize_source_ids(spec, build_document_map(doc))
    # 选表 title_* 命中 0 张（财报表名多在正文、title 字段为空）：降级为
    # context_* 再干跑，避免「records.source_ref 未命中表: main」整单失败。
    from .rule_plan import normalize_title_to_context
    title_repairs = normalize_title_to_context(spec, doc)
    if title_repairs:
        emit_event('info', 'rule', 'rule_title_match_downgraded',
                   '选表标题条件已降级为正文条件', repairs=len(title_repairs),
                   details=title_repairs)
        logger.info('event=rule_title_match_downgraded label=%s repairs=%s',
                    label, ' | '.join(title_repairs))
    diag = validate.dry_run(spec, doc)
    if diag.get('error'):
        logger.error('event=rule_dry_run_failed label=%s error=%s',
                     label, diag['error'])
        raise llm.LLMSchemaFail(label + '干跑失败：' + diag['error'])
    task_shape = spec.get('task_shape')
    if task_shape == 'field_form' and diag.get('records_n') != 1:
        raise llm.LLMSchemaFail(
            '{}形状不一致：field_form 须恰好 1 条记录，实际 {} 条'.format(
                label, diag.get('records_n')))
    # live 模式不允许「干跑全空」的规则落库执行：门禁必然 blocked，
    # 且会留下一个看似生成成功、实际取不到值的规则。stub 联调仍保留 warning。
    if not allow_empty:
        targets = [str(item.get('target')) for item in (spec.get('fields') or [])
                   if isinstance(item, dict) and item.get('target')]
        hits = diag.get('field_hits') or {}
        if targets and all(not hits.get(target) for target in targets):
            raise llm.LLMSchemaFail(
                '{}干跑未命中任何字段值：{}'.format(label, '、'.join(targets)))
    logger.info('event=rule_validation_complete label=%s fields=%s records=%s anchor_coverage=%s empty_fields=%s',
                label, len(spec.get('fields') or []), diag.get('records_n'),
                diag.get('anchor_coverage'), len(diag.get('empty_fields') or []))
    return diag


def _json_spec(rule):
    """从规则行解析 extraction_spec_json（dict 或 JSON 字符串）。"""
    value = rule.get('extraction_spec_json') or rule.get('extraction_spec') or {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = {}
    return copy.deepcopy(value if isinstance(value, dict) else {})


def _apply_overrides(spec, overrides):
    """把复用决策的参数覆盖写入 spec（点分路径，只写已有结构的值）。"""
    for path, value in (overrides or {}).items():
        if not isinstance(path, str) or '.' not in path:
            continue
        keys = path.split('.')
        node = spec
        for key in keys[:-1]:
            if not isinstance(node, dict):
                break
            node = node.setdefault(key, {})
        else:
            if isinstance(node, dict):
                node[keys[-1]] = copy.deepcopy(value)
    return spec


def _stub_multiple(raw, doc):
    """内置 stub 也遵守多条规则外层契约，返回一条可联调的占位规则。"""
    name = str(((doc or {}).get('file') or {}).get('name') or '生成规则')
    return {'rules': [{'name': name, 'description': 'Stub 占位规则', 'spec': raw}]}


def _plan_filter_repairs(plan, doc):
    """按表事实校正阶段1的期间过滤，返回校正说明列表。

    period_block 只在「行标签列带日期标记、表内按行堆叠多个期间」时成立。
    财报常把期间写在表头（如「2025年半年度」），整张表就是该期间；此时
    LLM 若仍产出 period_block，会把所有行裁掉，使阶段2 生成一条全空规则。
    确定性判据（不改引擎语义）：过滤后 0 行、目标表表头均出现所需年份 ⇒
    期间由选表表达，移除 row_filter；否则保留原计划，不在运行时兜底猜口径。
    """
    rf = plan.get('row_filter')
    if not isinstance(rf, dict) or rf.get('kind') != 'period_block' or not doc:
        return []
    year = str((rf.get('period') or {}).get('start') or '')[:4]
    if len(year) != 4 or not year.isdigit():
        return []
    from .. import collect
    from ..collect_logic.selection import select_row_indexes
    from .document_map import table_id_of
    targets = {str(item) for item in (
        plan.get('source_tables') or [plan.get('source_table')]) if item}
    tables = [table for table, scope, ti, page in collect._candidate_tables(doc)
              if table_id_of(table, scope, ti, page) in targets]
    if not tables:
        return []
    if any(select_row_indexes(table, rf) for table in tables):
        return []
    if not all(year in ' '.join(str(h or '') for h in (table.get('headers') or []))
               for table in tables):
        return []
    plan['row_filter'] = None
    return ['期间写在表头、行标签列无期间标记，已移除 period_block（{}）'.format(year)]


def _table_label(sid, doc, table=None):
    """表地址的可读标签：跨页表直接带表头源地址，页表保持「页N表M(pN:tM)」。"""
    import re
    from .rule_explain import _human_id
    sid = str(sid or '')
    matched = re.fullmatch(r's(\d+)', sid)
    if matched:
        if table is None:
            from ..collect import _candidate_tables
            from .document_map import table_id_of
            table = next((t for t, scope, ti, page in _candidate_tables(doc or {})
                          if str(table_id_of(t, scope, ti, page)) == sid), None)
        if table and table.get('parts'):
            head = table['parts'][0] or {}
            page, tbl = head.get('page'), head.get('tbl')
            ref = ('p{}:t{}'.format(page, tbl + 1)
                   if tbl is not None else 'p{}'.format(page))
            return '跨页表{}({}, 表头{})'.format(matched.group(1), sid, ref)
    return '{}({})'.format(_human_id(sid), sid)


def _selected_table_briefs(ids, doc, ctx):
    """把选中的表地址展开成可定位的日志片段（人读名/页码/规模/召回分/表头）。"""
    from ..collect import _candidate_tables
    from .document_map import table_id_of
    scores = {str(row.get('id')): row.get('score')
              for row in ((ctx or {}).get('table_recall') or {}).get('top') or []}
    by_id = {}
    for table, scope, ti, page in _candidate_tables(doc or {}):
        by_id[str(table_id_of(table, scope, ti, page))] = (table, page)
    briefs = []
    for sid in (ids or []):
        sid = str(sid)
        table, page = by_id.get(sid, ({}, None))
        brief = _table_label(sid, doc, table)
        pages = table.get('source_pages') or ([page] if page else [])
        if str(sid) in by_id and table.get('parts'):
            span = '→'.join(str(p) for p in pages) if pages else ''
            if span:
                brief += ' 跨{}'.format(span)
        elif pages:
            brief += ' 页{}'.format(','.join(str(p) for p in pages))
        n_rows = table.get('n_rows') or len(table.get('rows') or [])
        n_cols = table.get('n_cols') or len(table.get('headers') or [])
        if n_rows or n_cols:
            brief += ' {}行×{}列'.format(n_rows, n_cols)
        if sid in scores:
            brief += ' 召回{}分'.format(scores[sid])
        headers = [str(h or '') for h in (table.get('headers') or [])]
        if headers:
            head = '/'.join(h[:30] for h in headers[:3])
            brief += ' 表头[{}]'.format(head + ('...' if len(headers) > 3 else ''))
        briefs.append(brief)
    return briefs


def _spec_source_ids(spec):
    """规则实际生效的表地址（tables[] 与表单 instance_selector），去重保序。"""
    ids = []
    for sel in (spec.get('tables') or []):
        if not isinstance(sel, dict):
            continue
        if sel.get('source_ids'):
            ids.extend(str(item) for item in sel['source_ids'])
        elif sel.get('source_id'):
            ids.append(str(sel['source_id']))
    inst = ((spec.get('records') or {}).get('instance_selector') or {})
    if inst.get('source_ids'):
        ids.extend(str(item) for item in inst['source_ids'])
    return list(dict.fromkeys(ids))


def _emit_selected_tables(event, msg, ids, doc, ctx, **fields):
    """统一输出选表日志：事件名 + 精简摘要 + 完整结构化字段。"""
    briefs = _selected_table_briefs(ids, doc, ctx)
    short = [brief.split(' 表头[')[0] for brief in briefs]
    emit_event('warn', 'rule', event,
               '{}：{}'.format(msg, '；'.join(short) if short else '无'),
               selected_tables='；'.join(briefs) or '-',
               source_ids=','.join(str(sid) for sid in (ids or [])) or '-',
               **fields)


def _plan_stage(ctx, user_prompt, refs, *, llm_fn=None, stub_fn=None, doc=None):
    """阶段1：让 LLM 先定选表/行口径/字段清单，返回 (plan, meta)。

    失败不抛整单：规划不可用时返回 (None, meta)，阶段2 退回原提示词自由生成，
    保证两阶段改造不会让原本能生成的规则反而失败。
    """
    from .prompts import rule_plan_author
    started = time.perf_counter()
    prompt = rule_plan_author.render(ctx, user_prompt, refs)
    spec_conf = {'prompt_version': rule_plan_author.PROMPT_VERSION,
                 'schema': rule_plan_author.PLAN_SCHEMA}
    emit_event('stage', 'rule', 'rule_plan_start', '开始生成抽取规划',
               prompt_version=rule_plan_author.PROMPT_VERSION,
               candidates=len(ctx.get('tables') or []))
    meta = {'prompt_version': rule_plan_author.PROMPT_VERSION,
            'provider': 'stub' if stub_fn else ('injected' if llm_fn else None)}
    try:
        if stub_fn is not None:
            raw = stub_fn(prompt)
            meta['stub'] = True
        else:
            # 不传 stub：call_json 见 stub 会无条件走占位、不再调 llm/raw_call。
            # 生产路径 llm_fn=None 时让它走真实 raw_call，与阶段2 行为一致。
            raw, call_meta = llm.call_json(
                prompt, spec_conf.get('schema'), llm=llm_fn, spec=spec_conf)
            meta.update({k: call_meta.get(k)
                         for k in ('provider', 'model', 'repairs', 'stub')})
        plan = rule_plan_author.parse_plan(raw)
    except Exception as exc:
        emit_event('warn', 'rule', 'rule_plan_failed', '生成规划失败，退回单阶段',
                   error_type=type(exc).__name__, error=str(exc))
        logger.warning('event=rule_plan_failed error=%s', exc)
        return None, meta
    meta['elapsed_ms'] = int((time.perf_counter() - started) * 1000)
    if plan is None:
        emit_event('warn', 'rule', 'rule_plan_invalid', '规划结果不合法，退回单阶段')
        return None, meta
    repairs = _plan_filter_repairs(plan, doc)
    if repairs:
        meta['plan_filter_repairs'] = repairs
        emit_event('warn', 'rule', 'rule_plan_filter_adjusted',
                   '阶段1期间过滤与表结构不符，已按表事实校正',
                   repairs=repairs, source_tables=plan.get('source_tables'))
        logger.info('event=rule_plan_filter_adjusted source=%s repairs=%s',
                    plan.get('source_tables'), ' | '.join(repairs))
    _emit_selected_tables(
        'rule_plan_selected_tables', '阶段1规划选表',
        plan.get('source_tables') or [plan.get('source_table')], doc, ctx,
        task_shape=plan['task_shape'],
        row_filter=json.dumps(plan.get('row_filter'), ensure_ascii=False))
    emit_event('info', 'rule', 'rule_plan_complete', '抽取规划完成',
               source_table=plan['source_table'],
               source_tables=plan.get('source_tables') or [plan['source_table']],
               task_shape=plan['task_shape'],
               fields=len(plan['fields']), elapsed_ms=meta['elapsed_ms'])
    logger.info('event=rule_plan_complete source=%s sources=%s shape=%s strategy=%s fields=%s',
                plan['source_table'], plan.get('source_tables'),
                plan['task_shape'], plan['strategy'], len(plan['fields']))
    return plan, meta


def _plan_injection(plan):
    """把阶段1规划转成追加到阶段2提示词的硬约束段落。"""
    tables = [t for t in (plan.get('source_tables') or [])
              if isinstance(t, str) and t.strip()]
    if not tables:
        tables = [str(plan.get('source_table') or '')]
    multi = len(tables) > 1
    rows = [
        '【已完成的规划——必须遵守，不得另选表/另定口径/增删字段】',
        ('目标表 id（共 {} 张，必须全部抽取，不得只取其中一张）：{}'.format(
            len(tables), '、'.join(tables)) if multi
         else '目标表 id：' + tables[0]),
        '任务形状：' + str(plan.get('task_shape')),
        '记录策略：' + str(plan.get('strategy')),
    ]
    rf = plan.get('row_filter')
    rows.append('行过滤：' + (json.dumps(rf, ensure_ascii=False)
                             if rf else '无（不得自行添加期间/行过滤）'))
    rows.append('字段清单（target 逐字使用，不得改名或增删）：')
    for f in (plan.get('fields') or []):
        rows.append('  - ' + str(f.get('target')) +
                    ('：' + str(f.get('description')) if f.get('description') else ''))
    if multi:
        # 跨页/续表：单选择器 source_ids 命中全部表；unique:true 会让选择器要求
        # 唯一命中并裁掉续表，字段必须用 name 对齐最宽表表头，避免 p2 串列。
        rows.append('表格策略（多表强制）：只声明一条 tables[] 条目，'
                    'source_ids 填上面全部 {} 张表的 id、role=record_source、'
                    '禁止写 unique:true 或单 source_id；'
                    'records.source_ref 指向该表 ref。'.format(len(tables)))
        rows.append('字段落点：每个 cell.source 留空、column 一律用 name 精确匹配'
                    '（禁止 index / header_contains），按最宽表表头列名对齐，'
                    '其他表对不上的列留空。不得改变字段清单与行过滤口径。')
    else:
        rows.append('表格策略必须 tables[].source_id 填上面目标表 id、role=record_source、'
                    'records.source_ref 指向该表 ref；字段按表头列映射到 pipeline，'
                    '不要改变字段清单与行过滤口径。')
    return '\n'.join(rows)


# 未入选表日志最多逐行列出多少张；0 分表只计数不逐行（doc40 有 319 张候选、
# 190 张 0 分，全列会淹没真正入选的表）。
RECALL_EXCLUDED_LOG_LIMIT = 20


def _emit_table_recall_ranking(ctx, doc=None):
    """把阶段0召回打分与门槛决策写进日志（仅 query 模式有分数）。

    过门槛表全列；未过门槛表按分数降序最多列 RECALL_EXCLUDED_LOG_LIMIT 张，
    其余汇总；0 分表只计数。日志头部显示双门槛参数（绝对下限/相对线/Top-K），
    便于解释"为何这张表没进"。大文档（doc40 数百张表）据此不刷屏。
    """
    recall = ctx.get('table_recall') or {}
    rows = recall.get('top') or []
    if not rows:
        return
    included_ids = {t.get('id') for t in (ctx.get('tables') or [])}

    def label(r):
        return _table_label(r.get('id'), doc)

    def line(r):
        return '  {}. {}  {} 分'.format(r.get('rank'), label(r), r.get('score'))

    passed = [r for r in rows if r.get('passed')]
    included = [r for r in passed if r.get('id') in included_ids]
    # 过门槛但因预算被挤掉的表：top-k 之后仍装不进 prompt，需单独标出。
    dropped = [r for r in passed if r.get('id') not in included_ids]
    excluded = [r for r in rows if not r.get('passed')]
    excluded_scored = [r for r in excluded if (r.get('score') or 0) > 0]
    zero_n = len(excluded) - len(excluded_scored)

    lines = ['表召回打分排名（{} 张候选，过门槛 {} 张，进入 prompt {} 张）：'.format(
        len(rows), len(passed), len(included))]
    lines.append('门槛：绝对下限 {} 分，相对线 {:.1f} 分，Top-K {}'.format(
        recall.get('floor', 0), recall.get('relative_line', 0),
        recall.get('top_k', 0)))
    if recall.get('fallback'):
        lines.append('【门槛无通过·保底取最高分 Top3：{}】'.format(
            '、'.join(label(r) for r in passed)))
    lines.append('【进入 prompt {} 张】'.format(len(included)))
    lines.extend(line(r) for r in included)
    if dropped:
        lines.append('【过门槛但预算挤掉 {} 张】'.format(len(dropped)))
        lines.extend(line(r) + '  【预算截断】' for r in dropped)
    lines.append('【未过门槛 {} 张，按分数降序最多列 {} 张】'.format(
        len(excluded), RECALL_EXCLUDED_LOG_LIMIT))
    shown = excluded_scored[:RECALL_EXCLUDED_LOG_LIMIT]
    lines.extend(line(r) for r in shown)
    hidden = len(excluded_scored) - len(shown)
    if hidden:
        lines.append('  …另有 {} 张有分但未过门槛未列出'.format(hidden))
    if zero_n:
        lines.append('  …另有 {} 张 0 分表未逐行列出'.format(zero_n))

    # 换行清单放 msg（页面 .tx 为 pre-wrap，直接可见）；字段只留数值避免重复长串。
    ranking_text = '\n'.join(lines)
    emit_event('warn', 'rule', 'table_recall_ranking', ranking_text,
               scored=recall.get('scored'))
    logger.info('event=table_recall_ranking scored=%s\n%s',
                recall.get('scored'), ranking_text)


def generate_rule(doc, fields=None, refs=None, *, doc_type=None,
                  generation=None, targets=None,
                  sample_extract_result_id=None, llm_fn=None, stub_fn=None,
                  user_prompt=None, reference_docs=None,
                  multiple_rules=False, selected_ref=None,
                  rules=None, reuse_llm_fn=None):
    """生成 v2 规则草稿（精确模式 / 自然语言模式二选一）。

    精确模式：fields=[{target,description}]，用 v1 提示词（用户定字段名）。
    自然语言模式：user_prompt=需求描述，用 v2 提示词，AI 推断中文逻辑字段、
                  字段类型与记录模式；不接收数据库物理列白名单。
    reference_docs 支持 [{file_id,name,doc_type,doc}, ...] 或解析 doc 列表；
    所有参考附件进入提示词，但仅主 doc 参与干跑。multiple_rules=True 时返回
    GenerationResult.rules；默认 False 保持旧单条 GenerationResult。
    """
    started = time.perf_counter()
    fields = [f for f in (fields or [])
              if isinstance(f, dict) and f.get('target')]
    natural = bool(str(user_prompt or '').strip())
    if natural and fields:
        raise ValueError('fields 与 user_prompt 只能二选一')
    if not natural and not fields:
        raise ValueError('须提供 fields（精确模式）或 user_prompt（自然语言模式）')
    # 附件规范化同时校验输入，空列表与未提供等价。
    context.normalize_reference_docs(reference_docs)
    multiple_rules = bool(multiple_rules)
    inp_sha = _input_sha(doc, fields if fields else user_prompt, refs,
                         reference_docs, multiple_rules, selected_ref)

    if targets is None and sample_extract_result_id is not None:
        targets = _targets_from_middle(sample_extract_result_id)

    # 自然语言模式把用户需求带进上下文构建：关键词优先保留相关页/文本行，
    # 避免大页因预算被整页丢弃（精确模式仍按原有确定性采样）。
    ctx = context.doc_to_context(doc, query=user_prompt if natural else None)
    if natural:
        _emit_table_recall_ranking(ctx, doc)
        # 生成前先查库：确定性召回 + LLM 语义判定可复用规则。
        if rules and not multiple_rules:
            from . import rule_reuse_llm
            candidates = rule_reuse_llm.recall(
                user_prompt, rules, output_fields=fields)
            decision = rule_reuse_llm.decide_reuse(
                user_prompt, ctx.get('document_map') or ctx.get('shape') or {},
                candidates, llm_fn=reuse_llm_fn)
            if decision and decision.get('reuse'):
                hit = next((r for r in rules
                            if str(r.get('id')) == str(decision['rule_id'])), None)
                if hit:
                    spec_reuse = _json_spec(hit)
                    _apply_overrides(spec_reuse,
                                     decision.get('parameter_overrides') or {})
                    try:
                        diag = _validate_and_dry_run(
                            spec_reuse, doc, label='复用规则#{}'.format(hit['id']))
                    except llm.LLMSchemaFail as exc:
                        # 复用候选在本资料上抽不到值：不落库，退回生成路径。
                        emit_event('warn', 'rule', 'rule_reuse_dry_run_failed',
                                   '复用规则干跑未命中，改为生成',
                                   rule_id=hit['id'], error=str(exc))
                        logger.warning('event=rule_reuse_dry_run_failed rule_id=%s error=%s',
                                       hit['id'], exc)
                    else:
                        _emit_selected_tables(
                            'rule_final_selected_tables', '复用规则最终选表',
                            _spec_source_ids(spec_reuse), doc, ctx,
                            rule_id=hit['id'], records_n=diag.get('records_n'))
                        meta_reuse = {
                            'generator': 'rule_author', 'mode': 'natural',
                            'prompt_version': 'v2-reuse',
                            'input_sha256': inp_sha, 'multiple_rules': False,
                            'reuse': True, 'reused_rule_id': decision['rule_id'],
                            'reuse_reason': decision.get('reason') or '',
                            'reuse_parameter_overrides': decision.get('parameter_overrides') or {},
                            'user_prompt_sha256': hashlib.sha256(
                                str(user_prompt).encode('utf-8')).hexdigest(),
                        }
                        emit_event('warn', 'rule', 'rule_reused',
                                   '复用已有规则：{}'.format(decision['rule_id']),
                                   rule_id=decision['rule_id'])
                        return _finalize(
                            spec_reuse, diag, targets, fields or None,
                            meta_reuse, inp_sha, doc_type,
                            sample_extract_result_id,
                            name=hit.get('name'),
                            description=hit.get('description'))
        # 规则直驱：LLM 从文档画像直接生成完整规则（selector/row_filter/pipeline）。
        # 不再用 Python 启发式（semantic/router）做形态判定、选表打分或期间规划。
        from .prompts import rule_author_v2
        prompt = rule_author_v2.render(ctx, user_prompt, refs, reference_docs,
                                       multiple_rules=multiple_rules,
                                       selected_ref=selected_ref)
        pv = rule_author_v2.PROMPT_VERSION
        stub_targets = [{'target': '占位字段'}]
        # 两阶段（仅单规则）：阶段1 先规划选表/行口径/字段清单，再注入阶段2。
        # 多规则模式各条规则目标不同，单一 plan 不适用，保持原路径。
        # 规划失败时 prompt 不变、退回单阶段，不让改造引入新失败点。
        if not multiple_rules:
            plan, plan_meta = _plan_stage(
                ctx, user_prompt, refs, llm_fn=llm_fn, stub_fn=stub_fn, doc=doc)
            if plan is not None:
                prompt = prompt + '\n\n' + _plan_injection(plan)
    else:
        prompt = rule_author_v1.render(ctx, fields, refs)
        pv = rule_author_v1.PROMPT_VERSION
        stub_targets = fields
        extra = []
        reference_text = context.render_reference_docs(reference_docs)
        if reference_text:
            extra.append('参考附件上下文（仅供主文档规则参考）：\n' + reference_text)
        if multiple_rules:
            from .prompts._schema import schema_text
            extra.append('多条规则模式：以上单条 JSON 契约替换为以下契约；'
                         '只返回 rules 数组，每条规则独立完整：\n'
                         + schema_text(multiple_rules=True))
        if extra:
            prompt += '\n\n' + '\n\n'.join(extra)
    spec_conf = {'prompt_version': pv,
                 'tool_version': str(len(registry.OPS)),
                 'multiple_rules': multiple_rules}
    emit_event('stage', 'rule', 'rule_generate_start',
               '开始生成规则（{}模式）'.format('natural' if natural else 'precise'),
               mode='natural' if natural else 'precise', prompt_version=pv,
               pages=ctx.get('shape', {}).get('page_count'),
               tables=ctx.get('shape', {}).get('table_count'),
               truncated=ctx.get('truncated'),
               omitted_pages=ctx.get('document_map', {}).get('omitted_pages'),
               omitted_tables=ctx.get('document_map', {}).get('omitted_tables'),
               references=len(reference_docs or []), multiple_rules=multiple_rules,
               input_sha256=inp_sha[:12])
    logger.info('event=rule_generate_start mode=%s prompt_version=%s input_sha256=%s pages=%s tables=%s truncated=%s omitted_pages=%s omitted_tables=%s references=%s multiple_rules=%s sample_extract_result_id=%s',
                'natural' if natural else 'precise', pv, inp_sha[:12],
                ctx.get('shape', {}).get('page_count'),
                ctx.get('shape', {}).get('table_count'),
                ctx.get('truncated'),
                ctx.get('document_map', {}).get('omitted_pages'),
                ctx.get('document_map', {}).get('omitted_tables'),
                len(reference_docs or []), multiple_rules,
                sample_extract_result_id)
    try:
        raw, meta = llm.call_json(prompt, None, llm=llm_fn, stub=stub_fn,
                                  spec=spec_conf, stub_fields=stub_targets)
    except Exception as exc:
        emit_event('error', 'rule', 'rule_generate_failed', '规则生成失败',
                   started=started, prompt_version=pv,
                   error_type=type(exc).__name__)
        raise
    if multiple_rules and meta.get('stub') and raw.get('_stub') \
            and 'rules' not in raw:
        raw = _stub_multiple(raw, doc)
    # 一次抽取 = 一条规则 = 一个结果：模型即使误回 rules 数组，也只取第一条。
    collapsed_name = None
    if not multiple_rules and isinstance(raw, dict) \
            and isinstance(raw.get('rules'), list) and raw['rules']:
        first = raw['rules'][0]
        if isinstance(first, dict) and isinstance(first.get('spec'), dict):
            candidates_n = len(raw['rules'])
            collapsed_name = first.get('name')
            raw = first['spec']
            emit_event('warn', 'rule', 'rule_single_response_collapsed',
                       '单规则模式收到多条候选，仅保留第一条',
                       candidates=candidates_n)
            logger.warning('event=rule_single_response_collapsed kept=1')
    try:
        parts = _rule_parts(raw, multiple_rules)
    except llm.LLMSchemaFail as exc:
        logger.error('event=rule_schema_failed mode=%s prompt_version=%s error_type=%s',
                     'natural' if natural else 'precise', pv,
                     type(exc).__name__)
        raise
    emit_event('info', 'rule', 'rule_candidates_received',
               '收到 {} 个规则候选'.format(len(parts)), candidates=len(parts),
               provider=meta.get('provider'), model=meta.get('model'),
               repairs=meta.get('repairs'))
    logger.info('event=rule_candidates_received mode=%s candidates=%s provider=%s model=%s repairs=%s',
                'natural' if natural else 'precise', len(parts),
                meta.get('provider'), meta.get('model'), meta.get('repairs'))
    logger.info('event=rule_validation_start mode=%s candidates=%s prompt_version=%s',
                'natural' if natural else 'precise', len(parts), pv)
    # stub 是联调占位，允许全空字段；live 规则必须至少命中一个字段值。
    allow_empty = bool(meta.get('stub'))
    meta['mode'] = 'natural' if natural else 'precise'
    meta['multiple_rules'] = multiple_rules
    if natural:
        meta['user_prompt_sha256'] = hashlib.sha256(
            str(user_prompt).encode('utf-8')).hexdigest()
        if not multiple_rules:
            meta['two_stage'] = plan is not None
            if plan is not None:
                meta['plan'] = plan
                meta['plan_prompt_version'] = plan_meta.get('prompt_version')
                meta['plan_elapsed_ms'] = plan_meta.get('elapsed_ms')

    if not multiple_rules:
        _, _, spec = parts[0]
        diag = _validate_and_dry_run(spec, doc, allow_empty=allow_empty)
        _emit_selected_tables(
            'rule_final_selected_tables', '生成规则最终选表',
            _spec_source_ids(spec), doc, ctx,
            records_n=diag.get('records_n'))
        # 自然语言模式下 fields 由模型产出，schema 从 spec 推导（见 _finalize）
        return _finalize(spec, diag, targets, fields or None, meta, inp_sha,
                         doc_type, sample_extract_result_id,
                         name=collapsed_name)

    results = []
    rule_targets = targets if len(parts) == 1 else None
    for i, (name, description, spec) in enumerate(parts, 1):
        label = '第{}条规则（{}）'.format(i, name)
        diag = _validate_and_dry_run(spec, doc, label, allow_empty=allow_empty)
        _emit_selected_tables(
            'rule_final_selected_tables', '{}最终选表'.format(label),
            _spec_source_ids(spec), doc, ctx,
            rule_index=i, records_n=diag.get('records_n'))
        results.append(_finalize(
            spec, diag, rule_targets, fields or None, meta, inp_sha, doc_type,
            sample_extract_result_id, name=name, description=description,
            rule_index=i, rules_n=len(parts)))
    aggregate_meta = dict(meta)
    aggregate_meta.update({
        'generator': 'rule_author', 'input_sha256': inp_sha,
        'doc_type': doc_type,
        'sample_extract_result_id': sample_extract_result_id,
        'rules_n': len(results),
    })
    aggregate_diag = {'rules_n': len(results), 'all_valid': True}
    confidence = round(sum(r.confidence for r in results) / len(results), 4)
    logger.info('event=rule_generate_batch_complete rules=%s confidence=%s input_sha256=%s',
                len(results), confidence, inp_sha[:12])
    return GenerationResult(None, None, confidence, aggregate_diag,
                            aggregate_meta, rules=results)


def _finalize(spec, diag, targets, fields, meta, inp_sha,
              doc_type=None, sample_extract_result_id=None, name=None,
              description=None, rule_index=None, rules_n=None):
    """校验结果组装：对拍 → 警告 → 置信度 → GenerationResult（P0/P0.5 共用）。"""
    cmp = validate.compare_targets(diag['records'], targets or [])
    diag['compare'] = cmp
    diag['warning'] = None
    if cmp.get('targets_n') and not cmp.get('count_match'):
        diag['warning'] = '样例不完整：记录数与已确认样本不一致'
    if diag.get('empty_fields'):
        diag['warning'] = '存在全空字段：' + '、'.join(diag['empty_fields'])

    result_meta = dict(meta)
    result_meta.update({'generator': 'rule_author',
                        'input_sha256': inp_sha,
                        'doc_type': doc_type,
                        'sample_extract_result_id': sample_extract_result_id,
                        'targets_n': cmp.get('targets_n', 0)})
    if name is not None:
        result_meta.update({'name': name, 'description': description})
    if rule_index is not None:
        result_meta.update({'rule_index': rule_index, 'rules_n': rules_n})
    log = logger.warning if diag.get('warning') else logger.info
    emit_event('warn', 'rule', 'rule_generate_complete',
               '规则校验通过：{} 字段 / {} 条记录'.format(
                   len(spec.get('fields') or []), diag.get('records_n')),
               rule_index=rule_index, rules_n=rules_n,
               fields=len(spec.get('fields') or []), records=diag.get('records_n'),
               anchor_coverage=diag.get('anchor_coverage'),
               field_accuracy=cmp.get('field_accuracy'),
               confidence=_confidence(diag, cmp), warning=diag.get('warning') or '-')
    log('event=rule_generate_complete rule_index=%s rules_n=%s fields=%s records=%s anchor_coverage=%s field_accuracy=%s confidence=%s warning=%s',
       rule_index, rules_n, len(spec.get('fields') or []),
       diag.get('records_n'), diag.get('anchor_coverage'),
       cmp.get('field_accuracy'), _confidence(diag, cmp),
       diag.get('warning') or '-')
    spec = copy.deepcopy(spec)
    spec['_agent_meta'] = result_meta
    if fields is None:
        # 自然语言模式：字段名由模型产出，schema 从生成结果推导
        eff = [f for f in (spec.get('fields') or [])
               if isinstance(f, dict) and f.get('target')]
    else:
        eff = fields
    schema_fields = []
    for f in eff:
        field = {'name': str(f['target'])}
        # 自然语言模式的类型契约来自模型输出；精确模式保持既有 text 默认值。
        field['type'] = str(f.get('type') or 'text') if fields is None else 'text'
        schema_fields.append(field)
    schema = {'fields': schema_fields}
    return GenerationResult(spec, schema, _confidence(diag, cmp), diag,
                            result_meta, name=name, description=description)


def is_acceptable(diag, targets, acc_threshold=0.95, cov_threshold=0.95):
    """确定性达标判定（不由 LLM 自评）。

    有中间层标准答案：记录数一致 + 字段一致率达标 + 锚点覆盖达标；
    无标准答案：仅以锚点覆盖与全空字段判定（ weaker，warning 标注）。
    """
    if diag.get('error') or diag.get('empty_fields'):
        return False
    coverage = diag.get('anchor_coverage') or 0.0
    if coverage < cov_threshold:
        return False
    cmp = diag.get('compare') or {}
    if cmp.get('targets_n'):
        if not cmp.get('count_match'):
            return False
        acc = cmp.get('field_accuracy')
        return acc is not None and acc >= acc_threshold
    return True


def generate_rule_react(doc, fields, refs=None, *, doc_type=None,
                        targets=None, sample_extract_result_id=None,
                        llm_fn=None, stub_fn=None, max_rounds=6,
                        acc_threshold=0.95, cov_threshold=0.95):
    """受限 ReAct 迭代生成：首轮不达标才进入工具循环（样本触发）。

    P0 一次性路径保持不变；本入口默认不启用，需显式调用或 use_react=True。
    工具白名单封闭：inspect_tables / validate_spec / dry_run / revise_spec。
    """
    from . import react as react_mod

    fields = [f for f in (fields or [])
              if isinstance(f, dict) and f.get('target')]
    if not fields:
        raise ValueError('目标字段不能为空')
    inp_sha = _input_sha(doc, fields, refs)
    if targets is None and sample_extract_result_id is not None:
        targets = _targets_from_middle(sample_extract_result_id)

    ctx = context.doc_to_context(doc)
    prompt = rule_author_v1.render(ctx, fields, refs)
    spec_conf = {'prompt_version': rule_author_v1.PROMPT_VERSION,
                 'tool_version': str(len(registry.OPS))}
    logger.info('event=react_generate_start fields=%s pages=%s tables=%s max_rounds=%s input_sha256=%s',
                len(fields), ctx.get('shape', {}).get('page_count'),
                ctx.get('shape', {}).get('table_count'), max_rounds,
                inp_sha[:12])

    # 首轮：复用 P0 一次性生成（严格解析 + 静态校验 + 干跑）
    raw, meta = llm.call_json(prompt, None, llm=llm_fn, stub=stub_fn,
                              spec=spec_conf, stub_fields=fields)
    if validate.validate_spec(raw):
        raise llm.LLMSchemaFail('生成规则未通过静态校验')
    diag = validate.dry_run(raw, doc)
    if diag.get('error'):
        raise llm.LLMSchemaFail('生成规则干跑失败：' + diag['error'])
    diag['compare'] = validate.compare_targets(diag['records'], targets or [])

    def tool_inspect(args):
        """看候选表列与样例"""
        return {'tables': ctx['tables'], 'text_hint': ctx['text_hint']}

    def tool_validate_spec(args):
        """静态校验指定 spec"""
        return {'issues': validate.validate_spec(args.get('spec') or {})}

    def tool_dry_run(args):
        """内存试跑指定 spec，返回诊断与对拍"""
        spec = args.get('spec') or {}
        d = validate.dry_run(spec, doc)
        d['compare'] = validate.compare_targets(d.get('records') or [],
                                                targets or [])
        return d

    def tool_revise_spec(args):
        """替换当前 spec 草稿，并立即重算诊断（闭环关键：改完即验）"""
        spec = args.get('spec')
        if not isinstance(spec, dict):
            raise llm.LLMSchemaFail('revise_spec 须提供 spec 对象')
        issues = validate.validate_spec(spec)
        if issues:
            raise llm.LLMSchemaFail(
                'revise_spec 的 spec 未通过静态校验：' + '；'.join(issues))
        d = validate.dry_run(spec, doc)
        if d.get('error'):
            return {'spec': spec, 'diag': d, 'revise_error': d['error']}
        d['compare'] = validate.compare_targets(d['records'], targets or [])
        return {'spec': spec, 'diag': d, 'result': spec}

    tools = {'inspect_tables': tool_inspect,
             'validate_spec': tool_validate_spec,
             'dry_run': tool_dry_run,
             'revise_spec': tool_revise_spec}

    def done_check(state, observation):
        d = state.get('diag') or {}
        return is_acceptable(d, targets, acc_threshold, cov_threshold)

    init = {'spec': raw, 'diag': diag, 'result': raw, 'fields': fields}
    loop = react_mod.ReActLoop(tools, done_check, llm_fn, max_rounds)

    if is_acceptable(diag, targets, acc_threshold, cov_threshold):
        logger.info('event=react_generate_skipped reason=initial_rule_acceptable')
        meta.update({'react_rounds': 0, 'react_done': True,
                     'react_trace': [], 'react_triggered': False})
        return _finalize(raw, diag, targets, fields, meta, inp_sha,
                         doc_type, sample_extract_result_id)

    logger.info('event=react_generate_triggered reason=initial_rule_not_acceptable max_rounds=%s',
                max_rounds)
    result = loop.run('生成达标规则', initial=init)
    final_spec = result.value or init['spec']
    final_diag = validate.dry_run(final_spec, doc)
    meta.update({'react_rounds': result.rounds, 'react_done': result.done,
                 'react_triggered': True, 'react_trace': result.trace})
    logger.info('event=react_generate_complete done=%s rounds=%s',
                result.done, result.rounds)
    return _finalize(final_spec, final_diag, targets, fields, meta, inp_sha,
                     doc_type, sample_extract_result_id)
