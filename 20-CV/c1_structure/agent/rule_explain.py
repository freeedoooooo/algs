"""把抽取规则配置翻译成人可读的执行流程说明。

纯函数、无 I/O：输入 extraction_spec（dict），输出中文分步文本。
用途：c1_extract_rule.flow_explanation 字段、规则列表与流程页只读展示。
算子语义与 collect_logic/ops 保持一致；未知算子只做参数直述，不臆测行为。
"""
import json

_MODE_NAMES = {'simple': '简单抽取', 'complex': '复杂抽取',
               'intelligent': '智能抽取'}
_TASK_NAMES = {'field_form': '整份文档一条表单记录',
               'table_records': '表格逐行记录',
               'repeated_forms': '多份表单各一条记录'}
_DIRECTIONS = {'right': '右侧', 'inline': '同一行冒号后', 'below': '下一行',
               'left': '左侧', 'above': '上一行'}


def _txt(value):
    if value is None:
        return ''
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)


def _mode(spec):
    mode = spec.get('extraction_mode')
    if mode in _MODE_NAMES:
        return mode
    version = spec.get('spec_version')
    if version == 3:
        return 'intelligent'
    if version == 2:
        return 'simple' if spec.get('origin') == 'simple' else 'complex'
    return 'complex'


def _flatten_selector(sel):
    """把嵌在 selector 里的条件提升到顶层，顶层优先（与选表算子一致）。"""
    if not isinstance(sel, dict):
        return {}
    nested = sel.get('selector')
    if not isinstance(nested, dict):
        return dict(sel)
    merged = dict(nested)
    merged.update({key: value for key, value in sel.items()
                   if key != 'selector'})
    return merged


def _human_id(raw):
    """把内部物理地址 p{n}:t{m} 翻成「页n表m」；区域 s{n} 翻成「区域n」。

    无法识别的地址原样返回，避免把用户可读说明里的线索丢掉。
    """
    text = str(raw or '').strip()
    import re
    m = re.fullmatch(r'p(\d+):t(\d+)', text)
    if m:
        return '页{}表{}'.format(m.group(1), m.group(2))
    m = re.fullmatch(r'p(\d+):g(\d+)', text)
    if m:
        return '页{}区域{}'.format(m.group(1), m.group(2))
    m = re.fullmatch(r'p(\d+)', text)
    if m:
        return '第{}页'.format(m.group(1))
    m = re.fullmatch(r's(\d+)', text)
    if m:
        return '区域{}'.format(m.group(1))
    m = re.fullmatch(r't(\d+)', text)
    if m:
        return '表{}'.format(m.group(1))
    return text


def _physical_text(sel):
    ids = sel.get('source_ids')
    if isinstance(ids, list) and ids:
        return '、'.join(_human_id(x) for x in ids)
    sid = sel.get('source_id') or (sel.get('selector') or {}).get('value')
    return _human_id(sid) if sid else ''


def _selector_text(sel):
    if not isinstance(sel, dict):
        return _txt(sel)
    sel = _flatten_selector(sel)
    bits = []
    physical = _physical_text(sel)
    if physical:
        bits.append(physical)
    for key, label in (('index', '第'), ('header_contains', '表头包含'),
                       ('title_contains', '标题包含'),
                       ('context_contains', '上下文包含'),
                       ('header_regex', '表头匹配'),
                       ('first_column_contains', '首列包含'),
                       ('row_contains', '行包含')):
        if key in sel:
            value = sel[key]
            bits.append('第{}张表'.format(value) if key == 'index'
                        else '{}「{}」'.format(label, value))
    match = sel.get('match')
    if isinstance(match, dict):
        for key, label in (('all', '同时满足'), ('any', '任一满足')):
            group = match.get(key)
            if isinstance(group, list) and group:
                parts = [_selector_text(item) for item in group]
                parts = [p for p in parts if p]
                if parts:
                    bits.append('{}：{}'.format(label, '、'.join(parts)))
        rest = {k: v for k, v in match.items()
                if k not in ('all', 'any')}
        if rest:
            bits.append(_selector_text(rest))
    region = _region_text(sel.get('region'))
    if region:
        bits.append('限定' + region)
    if sel.get('unique'):
        bits.append('须唯一命中一张表')
    return '、'.join(bits) or '未限定（按文档顺序扫描全部候选表）'


def _region_text(region):
    if not isinstance(region, dict):
        return ''
    page = region.get('page')
    rect = region.get('rect')
    space = region.get('space') or 'source'
    parts = []
    if page is not None:
        parts.append('第{}页'.format(page))
    if isinstance(rect, list) and len(rect) >= 4:
        parts.append('归一化区域[{},{}]×[{},{}]（{}坐标）'.format(
            rect[0], rect[1], rect[2], rect[3],
            '矫正后' if space == 'rectified' else '原图'))
    return ''.join(parts)


def _column_text(col):
    if not isinstance(col, dict):
        return '指定列'
    if col.get('name') is not None:
        return '列名「{}」'.format(col['name'])
    if col.get('index') is not None:
        return '第{}列'.format(col['index'])
    if col.get('header_contains'):
        return '表头包含「{}」的列'.format(col['header_contains'])
    return '指定列'


def _condition_text(cond):
    cond = cond if isinstance(cond, dict) else {}
    col = _column_text(cond.get('column'))
    op = cond.get('op') or 'eq'
    if op == 'empty':
        return '{}为空'.format(col)
    if op == 'not_empty':
        return '{}非空'.format(col)
    names = {'eq': '等于', 'neq': '不等于', 'contains': '包含',
             'not_contains': '不包含', 'regex': '匹配正则'}
    return '{}{}「{}」'.format(col, names.get(op, op), _txt(cond.get('value')))


def _row_filter_text(rf):
    if not isinstance(rf, dict):
        return '按配置 {} 过滤行'.format(_txt(rf))
    bits = []
    if rf.get('kind') == 'period_block':
        period = rf.get('period') or {}
        start = period.get('start') or '不限'
        end = period.get('end') or start
        label = _column_text(rf.get('label_column') or {'index': 1})
        bits.append('按期间块定位：在{}中识别 {} 至 {} 的期间标记，'
                    '取起止标记之间的连续行'.format(label, start, end))
    elif rf.get('start') or rf.get('end'):
        bits.append('取第{}行到第{}行之间的行'.format(
            _txt(rf.get('start')), _txt(rf.get('end'))))
    for cond in rf.get('where') or []:
        bits.append('且{}'.format(_condition_text(cond)))
    return '；'.join(bits) or '按配置 {} 过滤行'.format(_txt(rf))


def _location_lines(spec):
    """把「靠什么命中目标内容」放到说明最前面，先于字段细节。"""
    records = spec.get('records') or {}
    tables = [s for s in (spec.get('tables') or []) if isinstance(s, dict)]
    fields = [f for f in (spec.get('fields') or []) if isinstance(f, dict)]
    is_table = (spec.get('task_shape') == 'table_records'
                or records.get('strategy') == 'row' or bool(tables))
    lines = ['【定位方式】']
    if is_table:
        multi = False
        for sel in tables:
            flat = _flatten_selector(sel)
            ids = flat.get('source_ids')
            if isinstance(ids, list) and len(ids) > 1:
                multi = True
            role = '作为记录来源' if sel.get('role') == 'record_source' \
                else '参与抽取'
            lines.append('  · 选表（{}）：{}'.format(role, _selector_text(sel)))
        if not tables:
            lines.append('  · 选表：规则未声明表，按文档候选表顺序取第一张。')
        if multi:
            name_cols = index_cols = 0
            for field in fields:
                for step in (field.get('pipeline') or []):
                    if not isinstance(step, dict) or step.get('op') != 'cell':
                        continue
                    col = step.get('column')
                    if not isinstance(col, dict):
                        continue
                    if col.get('name') is not None:
                        name_cols += 1
                    elif col.get('index') is not None:
                        index_cols += 1
            if name_cols:
                lines.append('  · 多表合并：按列名定位的字段会在每张表按自己的表头重新找列，'
                             '列名对不上的留空；命中几张表就逐表逐行抽取。')
            if index_cols:
                lines.append('  · 列号提示：规则中有 {} 个字段按固定列号取值；'
                             '多表列数或列序不同时可能错位，建议改为按列名定位。'.format(index_cols))
            lines.append('  · 异表过滤：生成/归一阶段会按最宽表的标题核心名剔除异名表'
                         '（例如母公司表）；若目标表由人工直接指定且未经归一，'
                         '异名表仍可能参与抽取，请核对页表清单。')
        rf = records.get('row_filter')
        lines.append('  · 选行：{}'.format(
            _row_filter_text(rf) if rf else '命中表的全部数据行，不做行过滤。'))
    else:
        inst = records.get('instance_selector')
        if isinstance(inst, dict) and inst:
            lines.append('  · 表单定位：{}'.format(_selector_text(inst)))
        else:
            lines.append('  · 表单定位：未指定实例，按文档自身区域逐份展开。')
    has_source = any(
        isinstance(f.get('pipeline'), list)
        and any(isinstance(s, dict) and s.get('source')
                for s in f['pipeline'])
        for f in fields)
    if has_source:
        lines.append('  · 取值落点：字段指定了来源表的按指定表取值，其余从当前行所属表取值。')
    lines.append('  · 判断标准：选表条件与选行条件同时满足的内容才会被抽取；'
                 '任一条件不满足，该表或该行不产出记录。')
    return lines


def _source_step(step):
    op = step.get('op')
    region = _region_text(step.get('region') or {})
    if op == 'cell':
        col = step.get('column')
        how = ''
        if isinstance(col, dict):
            if col.get('name') is not None:
                how = '（按列名精确匹配）'
            elif col.get('index') is not None:
                how = '（按固定列号）'
            elif col.get('header_contains'):
                how = '（按表头包含匹配）'
            col = col.get('name') or col.get('header_contains') or \
                col.get('header_regex') or \
                ('第{}列'.format(col['index']) if col.get('index') else _txt(col))
        return '从表格取「{}」列的值{}{}'.format(
            col or '指定列', how, ('，' + region) if region else '')
    if op == 'kv':
        label = step.get('label') or {}
        text = label.get('text') if isinstance(label, dict) else label
        direction = ((step.get('value') or {}).get('direction')
                     if isinstance(step.get('value'), dict) else None)
        how = _DIRECTIONS.get(direction, '按配置位置')
        page = step.get('page')
        where = '第{}页'.format(page) if page else '全文'
        extra = []
        value = step.get('value') or {}
        if isinstance(value, dict) and value.get('collect'):
            extra.append('向下连续多行收集（最多{}行）'.format(
                value.get('max_lines') or 'N'))
        return '在{}中找标签「{}」，取{}的值{}'.format(
            where, text or '指定标签', how,
            ('；' + '；'.join(extra)) if extra else '')
    if op == 'row':
        return '取整行所有单元格{}'.format(('，' + region) if region else '')
    if op == 'block':
        cond = []
        if step.get('role'):
            cond.append('版面块角色为「{}」'.format(step['role']))
        if step.get('contains'):
            cond.append('含「{}」'.format(step['contains']))
        if step.get('index') is not None:
            cond.append('第{}个块'.format(step['index']))
        return '取{}的文本{}'.format('、'.join(cond) or '版面块',
                                  ('，' + region) if region else '')
    if op == 'page_text':
        return '取{}的整页文字'.format(region or '当前页')
    if op == 'region_text':
        return '在{}内按从上到下、从左到右收集文本行'.format(region or '指定区域')
    if op == 'concat':
        return '取上游组合值'
    return '执行取值算子「{}」{}'.format(op, ('，' + region) if region else '')


def _transform_step(step):
    op = step.get('op')
    if op == 'trim':
        return '去掉首尾空格'
    if op == 'cut':
        return '截取第{}到{}位'.format(step.get('begin', 0),
                                   step.get('end', '末尾'))
    if op == 'replace':
        return '把匹配「{}」的内容替换为「{}」'.format(
            step.get('pattern') or '', step.get('repl') or '')
    if op == 'regex':
        return '用正则「{}」提取匹配内容'.format(step.get('pattern') or '')
    if op == 'number':
        return '转成数字{}'.format(
            ('（先去掉「{}」）'.format(step['strip'])) if step.get('strip') else '')
    if op == 'date':
        return '按「{}」解析日期并输出为「{}」'.format(
            step.get('format') or '%Y-%m-%d', step.get('out') or '%Y-%m-%d')
    if op == 'template':
        return '按模板拼装：{}'.format(_txt(step.get('template')))
    if op == 'coalesce':
        return '依次尝试多个来源，取第一个非空值'
    if op == 'lookup':
        return '按查表映射替换值'
    if op in ('if', 'switch'):
        return '按条件{}选择值'.format('分支' if op == 'if' else '多分支')
    if op in ('sum', 'count', 'join'):
        return {'sum': '对数值求和', 'count': '统计条数',
                'join': '把多行用分隔符拼接'}[op]
    if op == 'link':
        return '按关联条件从其他表取值'
    if op == 'validate':
        return '校验字段'
    return '执行变换算子「{}」'.format(op)


def _validate_text(items):
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        op = item.get('op')
        if op == 'required':
            out.append('不能为空')
        elif op == 'regex':
            out.append('须匹配「{}」'.format(item.get('pattern') or ''))
        elif op == 'enum':
            out.append('须属于「{}」'.format(_txt(item.get('values'))))
        elif op == 'range':
            out.append('须在 {} 到 {} 之间'.format(
                item.get('min', '不限'), item.get('max', '不限')))
        elif op == 'cross_field':
            out.append('须满足字段间条件')
        else:
            out.append('校验「{}」'.format(op or '配置'))
    return '；'.join(out)


def explain(spec):
    """返回人类可读的分步执行说明；空配置返回空字符串。"""
    if not isinstance(spec, dict) or not spec:
        return ''
    mode = _mode(spec)
    task = spec.get('task_shape')
    lines = ['【抽取模式】{}{}'.format(
        _MODE_NAMES.get(mode, mode),
        ('；记录粒度：' + _TASK_NAMES[task]) if task in _TASK_NAMES else '')]

    lines.extend(_location_lines(spec))

    fields = [f for f in (spec.get('fields') or [])
              if isinstance(f, dict)]
    if fields:
        lines.append('【字段抽取】')
    for field in fields:
        target = field.get('target') or field.get('name') or '未命名字段'
        lines.append('  · {}：'.format(target))
        pipeline = field.get('pipeline') or []
        if not pipeline:
            if field.get('description'):
                lines.append('      1. 由模型按字段说明直接理解：{}'.format(
                    field['description']))
            else:
                lines.append('      1. 无明确取值步骤，由执行引擎按字段语义取值')
            step_no = 2
        else:
            step_no = 1
            for step in pipeline:
                if not isinstance(step, dict):
                    continue
                op = step.get('op') or ''
                text = _source_step(step) if op in (
                    'cell', 'kv', 'row', 'block', 'page_text',
                    'region_text', 'concat') else _transform_step(step)
                lines.append('      {}. {}'.format(step_no, text))
                step_no += 1
        checks = _validate_text(field.get('validate'))
        if checks:
            lines.append('      {}. 结果校验：{}'.format(step_no, checks))
        if field.get('description'):
            lines.append('      字段含义：{}'.format(field['description']))

    smart = spec.get('smart') or {}
    if isinstance(smart, dict) and smart:
        lines.append('【智能抽取提示】')
        if smart.get('prompt_template'):
            lines.append('  · {}'.format(smart['prompt_template']))
        if smart.get('model'):
            lines.append('  · 指定模型：{}'.format(smart['model']))
    requirement = spec.get('requirement_prompt')
    if requirement:
        lines.append('【原始需求】{}'.format(requirement))
    return '\n'.join(lines)


def ensure_explanation(spec, existing=None):
    """已有解释则原样保留；否则按配置生成。"""
    if isinstance(existing, str) and existing.strip():
        return existing
    return explain(spec)
