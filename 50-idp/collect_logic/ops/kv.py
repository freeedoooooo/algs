"""kv 算子：非表格文档的“标签 + 值”定位。

输入来自 page.texts[{text,score,box}]（四点 polygon）或 page.blocks[{role,bbox,text}]，
不依赖表格识别。先按标签文本找锚点行，再按方向取旁边的值，最后用 regex 兜底。
返回双锚点：值行在前、标签行在后，血缘能证明值来自哪个标签旁边。
"""
import re

from .._common import as_text, box_to_bbox, make_anchor
from ..registry import register
from ..spatial import item_in_region


def _label_span(text, label):
    label = label or {}
    mode = label.get('match') or 'contains'
    pattern = as_text(label.get('text') if label.get('text') is not None
                      else label.get('pattern'))
    if not pattern:
        return None
    if mode == 'exact':
        return (0, len(pattern)) if text.strip() == pattern.strip() else None
    if mode == 'regex':
        m = re.search(pattern, text)
        return m.span() if m else None
    i = text.find(pattern)
    return (i, i + len(pattern)) if i >= 0 else None


def _value_of(text, cfg):
    pattern = cfg.get('regex')
    if pattern:
        m = re.search(str(pattern), text)
        if not m:
            return None
        try:
            return m.group(cfg.get('group', 0))
        except (IndexError, TypeError):
            return None
    return text.strip() or None


def _items(ctx, args):
    """展平候选文本行/版面块，附带页信息与归一化 bbox。"""
    doc = ctx.get('doc') or {}
    pages = doc.get('pages') or []
    want = args.get('page')
    if want is not None:
        pages = [pg for pg in pages if pg.get('index') == want]
    elif ctx.get('page_only') and ctx.get('page'):
        # 单实例策略（form_instances）：kv 只在本实例所在页找标签，避免跨页串值
        cur = ctx['page'].get('index')
        pages = [pg for pg in pages if pg.get('index') == cur]
    source = args.get('source') or 'texts'
    out = []
    for pg in pages:
        items = (pg.get('texts') or []) if source == 'texts' \
            else (pg.get('blocks') or [])
        for index, it in enumerate(items, 1):
            raw = it.get('box') if source == 'texts' else it.get('bbox')
            if not item_in_region(raw, pg, args.get('region')):
                continue
            kind = 'l' if source == 'texts' else 'b'
            out.append({'page': pg.get('index'), 'space': pg.get('space'),
                        'source_id': 'p{}:{}{}'.format(pg.get('index'), kind, index),
                        'text': as_text(it.get('text')),
                        'bbox': box_to_bbox(raw)})
    return out


def _by_direction(label, items, cfg):
    """按 right / below 找候选 (gap, item)，过远者丢弃。"""
    direction = cfg.get('direction') or 'right'
    max_gap = cfg.get('max_gap')
    lb = label['bbox']
    if not lb:
        return []
    out = []
    for it in items:
        if it is label or not it['bbox']:
            continue
        cb = it['bbox']
        if direction == 'right':
            if cb[0] < lb[2]:
                continue
            if min(cb[3], lb[3]) - max(cb[1], lb[1]) <= 0:
                continue
            gap = cb[0] - lb[2]
        elif direction == 'below':
            if cb[1] < lb[3]:
                continue
            if min(cb[2], lb[2]) - max(cb[0], lb[0]) <= 0:
                continue
            gap = cb[1] - lb[3]
        else:
            continue
        if max_gap is not None and gap > float(max_gap):
            continue
        out.append((gap, it))
    return sorted(out, key=lambda x: x[0])


def _collect_lines(first, items, cfg):
    """从首行起按阅读顺序收集同一文字列里的连续多行。

    通用能力，不针对任何资料：判定条件只有「左边界与首行同列」和
    「与上一行的纵向间距不超过首行行高的 line_gap 倍」。
    max_lines 上限防止跨到下一块内容；默认关闭，旧规则行为不变。
    """
    try:
        max_lines = int(cfg.get('max_lines') or 8)
    except (TypeError, ValueError):
        max_lines = 8
    max_lines = max(1, min(max_lines, 50))
    try:
        ratio = float(cfg.get('line_gap') or 1.6)
    except (TypeError, ValueError):
        ratio = 1.6
    ratio = max(0.5, min(ratio, 4.0))

    fb = first['bbox']
    line_h = max(1.0, fb[3] - fb[1])
    col_tol = max(12.0, (fb[2] - fb[0]) * 0.35)
    # OCR 框是斜四边形：相邻行的 y 极值可能互相侵入几个像素，
    # 用半个行高作为回跳容差，既不漏行也不会跳回上一行。
    overlap_tol = max(3.0, line_h * 0.5)
    picked = [first]
    rest = [it for it in items if it is not first and it.get('bbox')]
    prev = first
    while len(picked) < max_lines:
        bottom = prev['bbox'][3]
        best = None
        for it in rest:
            cb = it['bbox']
            if cb[1] < bottom - overlap_tol:  # 不允许回跳到上一行
                continue
            if abs(cb[0] - fb[0]) > col_tol:  # 串到另一列
                continue
            gap = cb[1] - bottom
            if gap > line_h * ratio:          # 段落/板块之间断开
                continue
            if best is None or gap < best[0] or (gap == best[0]
                                                and cb[0] < best[1]['bbox'][0]):
                best = (gap, it)
        if best is None:
            break
        picked.append(best[1])
        rest.remove(best[1])
        prev = best[1]
    return picked


@register('kv', kind='source')
def op_kv(ctx, args, value, anchors):
    """按 label 找锚点行，按 direction 取值；返回 [值锚点, 标签锚点]。"""
    args = args or {}
    vcfg = args.get('value') or {}
    items = _items(ctx, args)
    hit = None
    for it in items:
        span = _label_span(it['text'], args.get('label'))
        if span is not None:
            hit = (it, span)
            break
    if hit is None:
        return '', [], {'issues': ['kv_label_not_found']}

    label, span = hit
    label_anchor = make_anchor(ctx.get('document_map'), label['source_id'],
                               label['text'], anchor_role='label')
    direction = vcfg.get('direction') or 'right'

    if direction == 'inline':
        tail = label['text'][span[1]:].replace('：', ':')
        if ':' in tail:
            tail = tail.split(':', 1)[1]
        found = _value_of(tail, vcfg)
        if not found:
            return '', [label_anchor], {'issues': ['kv_value_not_found']}
        value_anchor = make_anchor(ctx.get('document_map'), label['source_id'],
                                   found, anchor_role='value')
        value_anchor['transforms'] = [{'op': 'kv_inline', 'args': {'regex': vcfg.get('regex')}}]
        return found, [value_anchor, label_anchor], {}

    if vcfg.get('collect'):
        candidates = _by_direction(label, items, vcfg)
        if not candidates:
            return '', [label_anchor], {'issues': ['kv_value_not_found']}
        lines = _collect_lines(candidates[0][1], items, vcfg)
        sep = str(vcfg.get('sep', '\n'))
        parts, value_anchors = [], []
        for it in lines:
            part = _value_of(it['text'], vcfg)
            if not part:
                continue
            parts.append(part)
            anchor = make_anchor(ctx.get('document_map'), it['source_id'],
                                 part, anchor_role='value')
            if vcfg.get('regex'):
                anchor['transforms'] = [{'op': 'regex',
                                         'args': {'pattern': vcfg.get('regex'),
                                                  'group': vcfg.get('group', 0)}}]
            value_anchors.append(anchor)
        if not parts:
            return '', [label_anchor], {'issues': ['kv_value_not_found']}
        return sep.join(parts), value_anchors + [label_anchor], {}

    for _gap, it in _by_direction(label, items, vcfg):
        found = _value_of(it['text'], vcfg)
        if not found:
            continue
        value_anchor = make_anchor(ctx.get('document_map'), it['source_id'],
                                   found, anchor_role='value')
        if vcfg.get('regex'):
            value_anchor['transforms'] = [{'op': 'regex',
                                           'args': {'pattern': vcfg.get('regex'),
                                                    'group': vcfg.get('group', 0)}}]
        return found, [value_anchor, label_anchor], {}
    return '', [label_anchor], {'issues': ['kv_value_not_found']}
