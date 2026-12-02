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


def _selector_text(sel):
    if not isinstance(sel, dict):
        return _txt(sel)
    bits = []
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
    if sel.get('region'):
        bits.append('限定区域{}'.format(_txt(sel['region'])))
    return '、'.join(bits) or '按默认顺序'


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


def _source_step(step):
    op = step.get('op')
    region = _region_text(step.get('region') or {})
    if op == 'cell':
        col = step.get('column')
        if isinstance(col, dict):
            col = col.get('name') or col.get('header_contains') or \
                col.get('header_regex') or \
                ('第{}列'.format(col['index']) if col.get('index') else _txt(col))
        return '从表格取「{}」列的值{}'.format(col or '指定列',
                                          ('，' + region) if region else '')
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

    tables = spec.get('tables') or []
    if tables:
        lines.append('【记录来源】')
        for sel in tables:
            if not isinstance(sel, dict):
                continue
            ref = sel.get('ref') or 'main'
            role = sel.get('role') or '参与抽取'
            lines.append('  · {}：{}（{}）'.format(
                ref, _selector_text(sel.get('selector') or sel), role))
    records = spec.get('records') or {}
    if isinstance(records, dict) and records:
        scope = records.get('scope') or records.get('strategy')
        if scope:
            lines.append('  记录范围：{}{}'.format(
                scope, ('，第{}页'.format(records['page']))
                if records.get('page') else ''))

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
