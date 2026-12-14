"""把聊天消息解析为可验证的任务动作，不直接执行任何业务操作。"""
import json
import re

from . import llm

ACTIONS = {
    'show_results', 'show_parse', 'open_preview', 'select_result', 'reparse',
    'reextract', 'plan', 'set_target', 'update_mapping', 'preview', 'load',
    'show_receipts', 'extract_natural', 'clarify',
}
DANGEROUS = {'reparse', 'reextract', 'load'}
WRITE_MODES = {'insert', 'update', 'upsert'}
_NUMBERS = {'一': 1, '二': 2, '两': 2, '三': 3, '四': 4, '五': 5,
            '六': 6, '七': 7, '八': 8, '九': 9, '十': 10}
_IDENTIFIER = re.compile(r'^[A-Za-z_][A-Za-z0-9_.$]*$')


def _action(name, **kwargs):
    return dict({'action': name}, **kwargs)


def _resolve_result(context, text):
    results = context.get('results') or []
    current = context.get('selected_result_id')
    if not results:
        return None, '当前资料还没有抽取结果，请先完成抽取。'
    if '当前' in text and current:
        return current, ''
    match = re.search(r'结果\s*#?\s*(\d+)', text, re.I)
    if not match:
        match = re.search(r'第\s*([一二两三四五六七八九十\d]+)\s*个?(?:结果|规则)', text)
    if match:
        raw = match.group(1)
        wanted = int(raw) if raw.isdigit() else _NUMBERS.get(raw)
        if wanted is not None:
            if wanted <= len(results):
                return results[wanted - 1]['id'], ''
            return None, '结果序号超出范围，当前共有 {} 个结果。'.format(len(results))
    for result in sorted(results, key=lambda item: len(item.get('rule_name') or ''), reverse=True):
        name = str(result.get('rule_name') or '').strip()
        if name and name in text:
            return result['id'], ''
    if current:
        return current, ''
    if len(results) == 1:
        return results[0]['id'], ''
    return None, '请说明结果编号，例如“选择结果 1”或“重新抽取结果 2”。'


def _field_map(context, text):
    plan = context.get('plan') or {}
    mapping = plan.get('mapping') or {}
    fields = [item.get('name') for item in mapping.get('fields') or []]
    fields = [name for name in fields if name]
    result = {}
    for field in sorted(fields, key=len, reverse=True):
        pattern = re.escape(field) + r'\s*(?:映射|对应|写入)(?:到|至|为)?\s*[`"\']?([A-Za-z_][A-Za-z0-9_.$]*)'
        match = re.search(pattern, text)
        if match:
            result[field] = match.group(1)
    only = re.search(r'(?:只|仅)(?:需要|保留|映射|入库)(?:的)?(?:字段)?[：:]?\s*(.+)', text)
    if only:
        selected = [field for field in fields if field in only.group(1)]
        if not selected:
            return None, '没有识别到可映射的抽取字段，请使用结果中的中文字段名。'
        base = dict(mapping.get('field_map') or {})
        result = {field: base[field] for field in selected if base.get(field)}
        if not result:
            return None, '所选字段尚无目标列，请同时说明映射关系，例如“设备名称映射到 device_name”。'
    return (result, '') if result else (None, '')


def _deterministic(message, context):
    text = message.strip()
    lower = text.lower()
    if re.search(r'(回执|入库记录|写入记录)', text):
        return _action('show_receipts')
    if re.search(r'(完整预览|打开预览|查看数据|查看记录)', text):
        return _action('open_preview')
    if re.search(r'(查看|显示).*(解析结果|解析报告|解析产物)', text):
        return _action('show_parse')
    if '预览' in text or '预演' in text or 'dry.?run' in lower:
        result_id, error = _resolve_result(context, text)
        return (_action('preview', result_id=result_id) if result_id else
                _action('clarify', message=error))
    if re.search(r'(重新解析|重解析|再解析|解析一遍)', text):
        test_mode = bool(re.search(r'测试|试跑', text))
        if context.get('state') == 'loaded' and not test_mode:
            return _action('clarify', message='该资料已入库。请说“测试重解析”，正式数据与入库回执会保留。')
        return _action('reparse', test_mode=test_mode)
    if re.search(r'(重新抽取|重抽取|再抽取|抽取一遍|跑一遍|重跑.*抽取|重新跑.*抽取|抽取.*重跑|抽一遍|再跑一遍)', text):
        result_id, error = _resolve_result(context, text)
        return (_action('reextract', result_id=result_id) if result_id else
                _action('clarify', message=error))
    if re.search(r'(确认.*(入库|写入)|(入库|写入).*(确认|执行)|确认并写入)', text):
        result_id, error = _resolve_result(context, text)
        return (_action('load', result_id=result_id) if result_id else
                _action('clarify', message=error))
    field_map, error = _field_map(context, text)
    if error:
        return _action('clarify', message=error)
    if field_map:
        result_id, error = _resolve_result(context, text)
        return (_action('update_mapping', result_id=result_id, field_map=field_map)
                if result_id else _action('clarify', message=error))
    write_mode = None
    if re.search(r'(仅|只)(?:新增|插入)|仅新增', text):
        write_mode = 'insert'
    elif re.search(r'(仅|只)更新|仅更新', text):
        write_mode = 'update'
    elif re.search(r'(覆盖|更新)或新增|upsert', lower):
        write_mode = 'upsert'
    target = None
    datasource = None
    ds_match = re.search(r'(?:业务库|数据源)\s*(?:改为|改成|设置为|为|是|到|至|：|:)?\s*[`"\']?([A-Za-z_][A-Za-z0-9_.-]*)', text)
    if ds_match:
        datasource = ds_match.group(1)
    quoted = re.search(r'[`"\']([A-Za-z_][A-Za-z0-9_.$]*)[`"\']', text)
    if quoted:
        target = quoted.group(1)
    else:
        match = re.search(r'(?:目标表|业务表|表|入库到|写入到|切换到|选择|使用|用)\s*(?:改为|改成|设置为|为|是|到|至|：|:)?\s*([A-Za-z_][A-Za-z0-9_.$]*)', text)
        if match:
            target = match.group(1).rstrip('。，；;')
    if write_mode or target:
        result_id, error = _resolve_result(context, text)
        if not result_id:
            return _action('clarify', message=error)
        if target:
            return _action('set_target', result_id=result_id, target_table=target,
                           datasource_code=datasource)
        return _action('update_mapping', result_id=result_id, write_mode=write_mode)
    if re.search(r'(推荐|规划|方案|映射|目标表|业务表)', text):
        result_id, error = _resolve_result(context, text)
        return (_action('plan', result_id=result_id) if result_id else
                _action('clarify', message=error))
    explicit_result = re.search(r'结果\s*#?\s*[一二两三四五六七八九十\d]+\s*$|第\s*[一二两三四五六七八九十\d]+\s*个?(结果|规则)', text)
    if re.search(r'(选择|切换|打开).*(结果|规则)|第\s*[一二两三四五六七八九十\d]+\s*个?(结果|规则)', text) or (
            re.search(r'(查看|显示).*(结果|规则)', text) and explicit_result):
        result_id, error = _resolve_result(context, text)
        if not result_id and ('当前' in text or len(context.get('results') or []) == 1):
            result_id, error = _resolve_result({**context, 'selected_result_id': context.get('selected_result_id')}, '当前')
        return (_action('select_result', result_id=result_id) if result_id else
                _action('clarify', message=error))
    if re.search(r'(查看|显示|有哪些).*(结果|规则)|抽取结果', text):
        return _action('show_results')
    if re.search(r'(抽取|提取)', text):
        return _action('extract_natural', prompt=text)
    return None


def _prompt(message, context):
    plan = context.get('plan') or {}
    mapping = plan.get('mapping') or {}
    safe_plan = {'status': plan.get('status'), 'target': plan.get('target') or {},
                 'mapping': {'fields': mapping.get('fields') or [],
                             'field_map': mapping.get('field_map') or {},
                             'write_mode': mapping.get('write_mode')}}
    safe_context = {
        'file_id': context.get('file_id'),
        'file_name': context.get('file_name'),
        'state': context.get('state'),
        'selected_result_id': context.get('selected_result_id'),
        'results': context.get('results') or [],
        'plan': safe_plan,
    }
    return (
        '你是文档处理助手的命令解析器。只返回一个 JSON 对象，不要解释。'
        '可用 action: ' + ','.join(sorted(ACTIONS - {'clarify'})) + '。'
        '参数: result_id(整数), target_table(现有表名), field_map(中文字段到数据库列的对象), '
        'write_mode(insert/update/upsert), test_mode(布尔), prompt(自然语言抽取需求)。'
        '无法确定时返回 {"action":"clarify","message":"需要用户补充的问题"}。'
        '不要生成 confirmed，不要执行操作，不要猜测不存在的 result_id。\n'
        '上下文: ' + json.dumps(safe_context, ensure_ascii=False) + '\n用户: ' + message
    )


def _validate_model_action(value, context):
    if not isinstance(value, dict) or value.get('action') not in ACTIONS:
        return None
    name = value['action']
    if name == 'clarify':
        message = str(value.get('message') or '').strip()
        return _action('clarify', message=message[:300]) if message else None
    if name == 'reparse':
        return _action('reparse', test_mode=value.get('test_mode') is True)
    if name in ('show_results', 'show_parse', 'open_preview'):
        return _action(name)
    if name == 'extract_natural':
        prompt = str(value.get('prompt') or '').strip()
        return _action(name, prompt=prompt[:1000]) if prompt else None
    if name == 'show_receipts':
        return _action('show_receipts')
    result_id = value.get('result_id')
    valid_ids = {item['id'] for item in context.get('results') or []}
    if not isinstance(result_id, int) or isinstance(result_id, bool) or result_id not in valid_ids:
        return None
    if name == 'select_result':
        return _action(name, result_id=result_id)
    if name == 'reextract':
        return _action(name, result_id=result_id)
    if name in ('plan', 'preview', 'load'):
        return _action(name, result_id=result_id)
    if name == 'set_target':
        target = str(value.get('target_table') or '').strip()
        datasource = str(value.get('datasource_code') or '').strip() or None
        if not _IDENTIFIER.match(target) or (datasource and not re.match(r'^[A-Za-z_][A-Za-z0-9_.-]*$', datasource)):
            return None
        return _action(name, result_id=result_id, target_table=target,
                       datasource_code=datasource)
    if name == 'update_mapping':
        raw_map = value.get('field_map')
        fields = {item.get('name') for item in (context.get('plan') or {}).get('mapping', {}).get('fields') or []}
        field_map = {}
        if isinstance(raw_map, dict):
            for field, column in raw_map.items():
                column = str(column or '').strip()
                if field in fields and _IDENTIFIER.match(column):
                    field_map[field] = column
        mode = value.get('write_mode')
        if not field_map and mode not in WRITE_MODES:
            return None
        return _action(name, result_id=result_id, field_map=field_map,
                       write_mode=mode if mode in WRITE_MODES else None)
    return None


def validate_action(value, context):
    clean = _validate_model_action(value, context)
    if clean:
        return clean
    raise ValueError('无法识别该操作，或操作对象不属于当前资料')


def interpret(message, context, *, use_model=True):
    message = str(message or '').strip()
    if not message:
        return _action('clarify', message='请描述需要执行的操作。')
    if len(message) > 1000:
        return _action('clarify', message='命令过长，请简化描述。')
    parsed = _deterministic(message, context)
    if parsed:
        return validate_action(parsed, context)
    if use_model:
        value, _meta = llm.call_json(_prompt(message, context), {},
                                     spec={'prompt_version': 'chat_command_v1'})
        parsed = _validate_model_action(value, context)
        if parsed:
            return parsed
    return _action('clarify', message='我暂时无法确定这个操作。可以试试“查看结果”“重新解析”“推荐目标表”或“预览入库”。')


def confirmation(action, context):
    name = action['action']
    if name == 'reparse':
        summary = '将使用原文件重新解析资料 #{}。'.format(context['file_id'])
        if action.get('test_mode'):
            summary += '这是测试重解析，正式产物和入库数据保持不变。'
        else:
            summary += '现有解析产物、抽取结果、字段映射与回执会被清空。'
        return {'title': '确认重新解析？', 'summary': summary}
    if name == 'reextract':
        return {'title': '确认重新抽取？', 'summary':
                '将按结果 #{} 的规则快照重新抽取，并覆盖该结果的记录与入库绑定。'.format(action['result_id'])}
    plan = context.get('plan') or {}
    target = plan.get('target') or {}
    mapping = plan.get('mapping') or {}
    return {'title': '确认写入业务数据库？', 'summary':
            '将把结果 #{} 写入 {}.{}，包含 {} 个字段、{} 条记录，写入方式为 {}。'.format(
                action['result_id'], target.get('datasource_code') or '业务库',
                target.get('table') or '未选择业务表', len(mapping.get('field_map') or {}),
                mapping.get('record_count') or 0, mapping.get('write_mode') or 'insert')}
