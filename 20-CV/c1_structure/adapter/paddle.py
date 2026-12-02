"""
adapter/paddle.py — PPStructureV3 路线适配（全仓唯一认识官方 parsing 结构的模块）。

derive()：官方 overall_ocr_res / parsing_res_list → 派生投影（原 viewmodel 逻辑，
迁移后在提取期一次算好，渲染期不再现算）。page()：内部页 → c1-structure 页。
"""
from .. import config
from . import base


def _as_poly(value):
    """OCR 框 → 四点 polygon（texts[].box 契约）；扁平 [x0,y0,x1,y1] 也接受。"""
    if not isinstance(value, (list, tuple)) or not value:
        return []
    if len(value) >= 4 and all(isinstance(p, (list, tuple)) and len(p) >= 2
                               for p in value[:4]):
        return [list(p[:2]) for p in value[:4]]
    flat = []
    for part in value:
        if isinstance(part, (list, tuple)):
            flat.extend(part)
        else:
            flat.append(part)
    if len(flat) < 4:
        return []
    x0, y0, x1, y1 = [float(z) for z in flat[:4]]
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _ocr_boxes(o, n):
    """按 texts 数量配框，返回 n 项四点 polygon。

    rec_texts / rec_scores / rec_polys / rec_boxes 同为识别阶段产物，严格一一对应；
    dt_polys 是检测阶段产物，数量可能更少，按位置配会错位。故优先用与文字
    一一对应的框数组，缺失时按长度回退，最后补齐/截断到 n 项。
    """
    keys = ('rec_polys', 'rec_boxes', 'dt_polys')
    for key in keys:
        polys = o.get(key) or []
        if len(polys) == n:
            return [_as_poly(poly) for poly in polys]
    best = []
    for key in keys:
        polys = o.get(key) or []
        if len(polys) > len(best):
            best = polys
    boxes = [_as_poly(poly) for poly in best[:n]]
    return boxes + [[] for _ in range(n - len(boxes))]


def derive(page):
    """从官方 parsing 现算投影 texts/scores/boxes + 版面 + 统计（就地、幂等）。"""
    p = page.get('parsing')
    if not p:
        return page
    o = p.get('overall_ocr_res') or {}
    texts = list(o.get('rec_texts') or [])
    full = [float(s) for s in (o.get('rec_scores') or [])]
    page['texts'] = texts
    page['scores'] = [round(s, 4) for s in full]
    page['boxes'] = _ocr_boxes(o, len(texts))
    page['lines'] = len(texts)
    page['avg_score'] = round(sum(full) / len(full), 4) if full else 0.0
    page['low_score_lines'] = sum(1 for s in full if s < config.LOW_SCORE)
    page['layout'] = [{
        'label': b.get('block_label'),
        'content': b.get('block_content'),
        'bbox': b.get('block_bbox'),
    } for b in (p.get('parsing_res_list') or [])]
    return page


def page(pg):
    out = base._page_shell(pg)
    out['texts'] = base._texts(pg)
    out['blocks'] = base._blocks(pg.get('layout'))
    out['tables'] = [base._table(t) for t in pg.get('structured_tables') or []]
    return out