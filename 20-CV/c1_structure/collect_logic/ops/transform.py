"""变换族算子：trim / cut / replace / regex / number / date。

一律透传上游锚点并标 derived；不取值、不新增锚点，不碰入库期 transform。
"""
import datetime
import re

from .._common import as_text
from ..registry import register


@register('trim')
def op_trim(ctx, args, value, anchors):
    return as_text(value).strip(), anchors, {'derived': True}


@register('cut')
def op_cut(ctx, args, value, anchors):
    args = args or {}
    text = as_text(value)
    begin = args.get('begin', 0)
    end = args.get('end', len(text))
    return text[begin:end], anchors, {'derived': True}


@register('replace')
def op_replace(ctx, args, value, anchors):
    args = args or {}
    text = as_text(value)
    out = re.sub(str(args.get('pattern') or ''),
                 str(args.get('repl') or ''), text)
    return out, anchors, {'derived': True}


@register('regex')
def op_regex(ctx, args, value, anchors):
    args = args or {}
    m = re.search(str(args.get('pattern') or ''), as_text(value))
    if not m:
        return '', anchors, {'derived': True, 'issues': ['regex_no_match']}
    try:
        return m.group(args.get('group', 0)), anchors, {'derived': True}
    except (IndexError, TypeError):
        return '', anchors, {'derived': True, 'issues': ['regex_bad_group']}


@register('number')
def op_number(ctx, args, value, anchors):
    args = args or {}
    source_text = as_text(value)
    text = source_text
    strip = args.get('strip')
    if strip is True:
        # strip 的契约是"要删除的字符"，但生成侧常把它写成布尔开关（意图是去千分位）。
        # 兼容该写法：删除常见千分位符与货币符号，保留小数点与负号。
        for ch in ',，¥￥$€£\u00a0 ':
            text = text.replace(ch, '')
    elif strip:
        for ch in str(strip):
            text = text.replace(ch, '')
    else:
        # 未写 strip 时同样容错：仅当整串是标准逗号千分位数字（含负号/小数/货币符号）
        # 才去掉逗号。点号千分位（如 389.970.00）有歧义，不自动处理，保持解析失败。
        if re.fullmatch(r'[¥￥$€£]?\s*-?\d{1,3}(?:,\d{3})+(?:\.\d+)?', text):
            for ch in '¥￥$€£,':
                text = text.replace(ch, '')
    text = text.strip()
    try:
        num = float(text)
    except ValueError:
        # 抽取阶段不做数据标准化：解析不了/有歧义的值原样保留为字符串，
        # 避免数值在抽取环节被静默置空；诊断仍记录 number_parse_failed。
        return source_text, anchors, {
            'derived': True, 'issues': ['number_parse_failed']}
    return (int(num) if num.is_integer() else num), anchors, {'derived': True}


@register('date')
def op_date(ctx, args, value, anchors):
    args = args or {}
    text = as_text(value)
    try:
        dt = datetime.datetime.strptime(text, str(args.get('format') or '%Y-%m-%d'))
    except ValueError:
        return text, anchors, {'derived': True, 'issues': ['date_parse_failed']}
    return dt.strftime(str(args.get('out') or '%Y-%m-%d')), anchors, {'derived': True}
