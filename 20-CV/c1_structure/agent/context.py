"""把 parse.json 信封确定性压缩为带位置关系的 prompt 文档地图。

表顺序沿用 collect._candidate_tables；坐标归一化后仍标注原始 space，
不把 source/rectified 混为一谈。所有内容共享字符预算，长文档按页截断。
"""
import re

from .. import collect
from ..collect_logic.selection import table_context_texts

DEFAULT_BUDGET = 12000
SAMPLE_ROWS = 3
# 页级预算下限：即使文档很长，每页也尽量保留一个可辨认的地图骨架。
MIN_PAGE_CHARS = 320
# 文本行提示上限（与旧行为一致）
TEXT_HINT_CHARS = 1200
# 表召回门槛：只把"确实相关"的表装进 prompt，避免 0 分表与短词噪声挤占预算。
# 绝对下限 = 最长词项长度 × 表头权重(3)，含义：至少一个最长语义片段在表头命中；
# 相对下限 = 最高分 × RELATIVE_FLOOR_RATIO，随 query 尺度自适应；
# 两者同时满足才入选。Top-K 再兜一层数量上限。
HEADER_WEIGHT = 3
RELATIVE_FLOOR_RATIO = 0.25
RECALL_TOP_K = 30
# 门槛后 0 张通过时的保底数量：取最高分 Top3，避免阶段1 无表可选。
RECALL_FALLBACK_TOP3 = 3


def _xyxy(box):
    if not isinstance(box, (list, tuple)) or not box:
        return None
    if len(box) == 4 and all(isinstance(v, (int, float)) for v in box):
        x0, y0, x1, y1 = box
    elif all(isinstance(p, (list, tuple)) and len(p) >= 2 for p in box):
        xs = [p[0] for p in box if isinstance(p[0], (int, float))]
        ys = [p[1] for p in box if isinstance(p[1], (int, float))]
        if len(xs) != len(box) or len(ys) != len(box):
            return None
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    else:
        return None
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


def _position(box, size, space):
    rect = _xyxy(box)
    if rect is None or not isinstance(size, (list, tuple)) or len(size) < 2:
        return None
    w, h = size[:2]
    if not isinstance(w, (int, float)) or not isinstance(h, (int, float)) \
            or w <= 0 or h <= 0:
        return None
    return {'space': space or 'source',
            'bbox': [round(v, 3) for v in rect],
            'norm': [round(rect[0] / w, 4), round(rect[1] / h, 4),
                     round(rect[2] / w, 4), round(rect[3] / h, 4)]}


def _sample_indexes(count):
    if count <= SAMPLE_ROWS:
        return list(range(count))
    return sorted({0, (count - 1) // 2, count - 1})


def _cell_boxes(cells, page=None):
    for row in cells or []:
        for cell in row:
            if isinstance(cell, dict):
                if page is None or cell.get('page') == page:
                    yield cell.get('bbox')
            else:
                yield cell


def _table_bbox(table, page=None):
    boxes = [b for b in _cell_boxes(table.get('cells'), page)
             if _xyxy(b) is not None]
    if not boxes:
        return None
    rects = [_xyxy(b) for b in boxes]
    return [min(b[0] for b in rects), min(b[1] for b in rects),
            max(b[2] for b in rects), max(b[3] for b in rects)]


def _neighbors(ref, regions):
    current = next((r for r in regions if r['ref'] == ref), None)
    if not current or not current.get('norm'):
        return {}
    x0, y0, x1, y1 = current['norm']
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    found = {}
    for other in regions:
        if other['ref'] == ref or not other.get('norm') \
                or other.get('space') != current.get('space'):
            continue
        ox0, oy0, ox1, oy1 = other['norm']
        ocx, ocy = (ox0 + ox1) / 2, (oy0 + oy1) / 2
        candidates = []
        if oy1 <= y0:
            candidates.append('above')
        if oy0 >= y1:
            candidates.append('below')
        if ox1 <= x0:
            candidates.append('left')
        if ox0 >= x1:
            candidates.append('right')
        for direction in candidates:
            distance = (ocx - cx) ** 2 + (ocy - cy) ** 2
            if direction not in found or distance < found[direction][0]:
                found[direction] = (distance, other['ref'])
    return {k: v[1] for k, v in found.items()}


def _query_terms(query, limit=60):
    """从用户需求里提取可匹配的语义片段（通用，不绑定任何字段/文档）。"""
    raw = str(query or '')
    terms = []
    for run in re.findall(r'[A-Za-z0-9]{3,}|[\u4e00-\u9fff]{2,}', raw):
        if run[0].isascii():
            terms.append(run.lower())
            continue
        # 中文按 2~6 字滑窗切分，既能命中完整标签也能命中部分标签。
        for size in (6, 5, 4, 3, 2):
            for pos in range(len(run) - size + 1):
                terms.append(run[pos:pos + size])
    seen = set()
    out = []
    for term in terms:
        if term not in seen:
            seen.add(term)
            out.append(term)
        if len(out) >= limit:
            break
    return out


def _even_indexes(count, want):
    """均匀取 want 个索引；数量不足时全取。"""
    if count <= 0:
        return []
    if want <= 0:
        return []
    if count <= want:
        return list(range(count))
    if want == 1:
        return [count // 2]
    return sorted({round(i * (count - 1) / (want - 1)) for i in range(want)})


def _focus_indexes(texts, terms):
    """命中需求的文本行及其邻近行（值常在标签的下一行）。"""
    if not terms:
        return []
    hits = set()
    for i, item in enumerate(texts):
        text = str(item.get('text') or '').lower()
        if any(term in text for term in terms):
            hits.add(i)
    # 命中行优先，随后是紧邻行（下一行优先于上一行，值常紧跟标签）。
    ordered = []
    seen = set()
    for i in sorted(hits):
        if i not in seen:
            seen.add(i)
            ordered.append(i)
    for i in sorted(hits):
        for step in (1, 2, -1, -2):
            j = i + step
            if 0 <= j < len(texts) and j not in seen:
                seen.add(j)
                ordered.append(j)
    return ordered[:12]


def _table_relevance(doc, cand, terms):
    """按需求词项给候选表打分：表头/邻域正文/样例行三层，取最高层×词长。

    通用机制，不绑定任何表名或文档。词项由 _query_terms 滑窗切分而来；
    得分随词长线性放大，长表名片段区分度高，2 字短词只占低分、无法刷分。
    cand 为 collect._candidate_tables 的四元组 (table, scope, ti, page)。
    """
    table = cand[0] or {}
    headers = [str(h or '') for h in (table.get('headers') or [])]
    try:
        context_texts = table_context_texts(doc, cand)
    except Exception:
        context_texts = []
    samples = [str(c or '')
               for row in (table.get('rows') or [])[:SAMPLE_ROWS]
               for c in row]
    layers = ((headers, 3), (context_texts, 2), (samples, 1))
    texts = [(text.lower(), weight)
             for group, weight in layers for text in group if text]
    score = 0
    for term in terms:
        token = str(term).lower()
        if not token:
            continue
        best = 0
        for text, weight in texts:
            if token in text and weight > best:
                best = weight
        score += best * len(token)
    return score


def _page_subset(pmap, text_idx=None, block_idx=None):
    """按保留的文本/块索引重建页面地图，区域同步收缩，表格区域保留。"""
    texts = pmap.get('texts') or []
    blocks = pmap.get('blocks') or []
    pick_texts = list(text_idx) if text_idx is not None else list(range(len(texts)))
    pick_blocks = block_idx if block_idx is not None else list(range(len(blocks)))
    kept_texts = [dict(texts[i]) for i in pick_texts if 0 <= i < len(texts)]
    kept_blocks = [dict(blocks[i]) for i in pick_blocks if 0 <= i < len(blocks)]
    text_refs = {item['ref'] for item in kept_texts}
    block_refs = {item['ref'] for item in kept_blocks}
    regions = [dict(region) for region in (pmap.get('regions') or [])
               if region.get('kind') == 'table'
               or (region.get('kind') == 'text' and region.get('ref') in text_refs)
               or (region.get('kind') == 'block' and region.get('ref') in block_refs)]
    out = dict(pmap)
    out['texts'] = kept_texts
    out['blocks'] = kept_blocks
    out['regions'] = regions
    return out


def _compact_page(pmap, cap, terms):
    """大页降级压缩：先保需求命中行及邻近行，再按均匀采样补齐，不整页丢弃。"""
    if len(str(pmap)) <= cap:
        return pmap
    texts = pmap.get('texts') or []
    blocks = pmap.get('blocks') or []
    if not texts and not blocks:
        return pmap
    # 命中行按「匹配到的最长语义片段」排序，越具体越优先；
    # 最终兜底保留最具体的一行及其下一行（标签与其值常相邻）。
    scored = []
    for i, item in enumerate(texts):
        text = str(item.get('text') or '').lower()
        score = max((len(term) for term in terms if term in text), default=0)
        if score:
            scored.append((-score, i))
    hits = [i for _, i in sorted(scored)]
    focus = _focus_indexes(texts, terms)[:12]
    block_all = list(range(len(blocks)))
    for n_text, n_block in ((24, len(blocks)), (16, 6), (12, 4),
                            (8, 3), (5, 2), (2, 1)):
        idx = sorted(set(focus) | set(_even_indexes(len(texts), n_text)))
        bdx = block_all if n_block >= len(blocks) else _even_indexes(len(blocks), n_block)
        reduced = _page_subset(pmap, idx, bdx)
        if len(str(reduced)) <= cap:
            return reduced
    if hits:
        # 值可能紧跟标签，也可能隔一行（如证照上方还有身份码），保留后两行。
        idx = [i for i in (hits[0], hits[0] + 1, hits[0] + 2)
               if 0 <= i < len(texts)]
    else:
        idx = _even_indexes(len(texts), 3)
    minimal = _page_subset(pmap, idx, _even_indexes(len(blocks), 1))
    for item in minimal['texts']:
        item['text'] = str(item.get('text') or '')[:60]
    for item in minimal['blocks']:
        item['text'] = str(item.get('text') or '')[:60]
    return minimal


def _page_map(page, page_tables):
    pindex = page.get('index')
    space = page.get('space') or 'source'
    # 坐标空间决定归一化基准：矫正后的文本/块坐标落在 rectified_size 里，
    # 不能再用原始 size，否则 norm 会失真（甚至 >1），误导 LLM 判断上下左右。
    source_size = page.get('size')
    rect_size = page.get('rectified_size')
    size = rect_size if space == 'rectified' and rect_size else source_size
    blocks = []
    for i, block in enumerate(page.get('blocks') or []):
        item = {'ref': 'p{}.b{}'.format(pindex, i),
                'role': block.get('role'), 'text': str(block.get('text') or ''),
                'position': _position(block.get('bbox'), size, space)}
        if item['position']:
            blocks.append(item)
    texts = []
    for i, line in enumerate(page.get('texts') or []):
        item = {'ref': 'p{}.x{}'.format(pindex, i),
                'text': str(line.get('text') or ''),
                'position': _position(line.get('box'), size, space)}
        if item['position']:
            texts.append(item)
    tables = []
    for table_id, table in page_tables:
        coord = table.get('coord') or {}
        tspace = coord.get('space') or space
        tsize = rect_size if tspace == 'rectified' and rect_size else source_size
        region = {'ref': table_id, 'kind': 'table',
                  'position': _position(_table_bbox(
                      table, pindex if table_id.startswith('stitched.') else None),
                      tsize, tspace)}
        if region['position']:
            tables.append(region)
    regions = []
    for group, kind in ((blocks, 'block'), (texts, 'text'), (tables, 'table')):
        for item in group:
            region = {'ref': item['ref'], 'kind': kind, 'space': '',
                      'norm': None}
            if kind == 'block':
                region['role'] = item.get('role')
            region.update(item['position'])
            regions.append(region)
    regions.sort(key=lambda r: ((r['norm'] or [0, 0])[1],
                                (r['norm'] or [0, 0])[0], r['ref']))
    return {'index': pindex, 'size': size, 'rectified_size': page.get('rectified_size'),
            'space': space, 'route': page.get('route'),
            'table_count': len(page.get('tables') or []),
            'blocks': blocks, 'texts': texts, 'tables': tables,
            'regions': regions}


def doc_to_context(doc, budget=DEFAULT_BUDGET, query=None):
    """c1-structure 信封 → 旧版上下文键 + document_map；纯函数，不改输入。"""
    from .document_map import table_id_of
    doc = doc or {}
    pages = doc.get('pages') or []
    cands = collect._candidate_tables(doc)
    tables = []
    table_meta = {}
    page_tables = {p.get('index'): [] for p in pages}
    for t, scope, ti, page_default in cands:
        table_id = table_id_of(t, scope, ti, page_default)
        headers = [str(h or '') for h in (t.get('headers') or [])]
        rows = t.get('rows') or []
        picked = _sample_indexes(len(rows))
        samples = [[str(c or '') for c in rows[i]] for i in picked]
        item = {'ref': 't{}'.format(ti), 'id': table_id, 'index': ti,
                'scope': scope, 'page': page_default, 'headers': headers,
                'samples': samples, 'row_count': len(rows),
                'sample_rows': picked}
        table_meta[table_id] = item
        tables.append(item)
        if scope == 'page':
            page_tables[page_default].append((table_id, t))

    for si, t in enumerate(doc.get('stitched_tables') or []):
        table_id = table_id_of(t, 'stitched', si, None)
        for part in t.get('parts') or []:
            if part.get('page') in page_tables:
                page_tables[part['page']].append((table_id, t))

    maps = []
    for pg in pages:
        pmap = _page_map(pg, page_tables.get(pg.get('index'), []))
        for region in pmap['regions']:
            if region['kind'] == 'table':
                table_meta[region['ref']]['neighbors'] = _neighbors(
                    region['ref'], pmap['regions'])
        for region in pmap['tables']:
            item = table_meta[region['ref']]
            item.setdefault('positions', []).append({
                'page': pg.get('index'), **region['position']})
            if 'position' not in item:
                item['position'] = region['position']
        maps.append(pmap)

    # query 非空时按需求相关性召回表：先给全量表打分排序，过双门槛后按预算装表。
    # 无 query 时保持原文档顺序（参考附件等调用路径行为不变）。
    terms = _query_terms(query) if query else []
    recall_scores = []
    floor = 0
    relative_line = 0
    fallback = False
    if terms:
        scored = [(i, _table_relevance(doc, cands[i], terms))
                  for i in range(len(cands))]
        scored.sort(key=lambda pair: (-pair[1], pair[0]))
        # 双门槛：绝对下限（最长词项片段必须在表头命中一次）
        # + 相对下限（相对最高分，随 query 词长/词数尺度自适应）。
        # 0 分被绝对下限自然排除；短词噪声（1-5 分）被两层门槛一起挡掉。
        longest = max((len(t) for t in terms), default=2)
        floor = longest * HEADER_WEIGHT
        top_score = scored[0][1] if scored else 0
        relative_line = top_score * RELATIVE_FLOOR_RATIO
        order = [i for i, s in scored
                 if s > 0 and s >= floor and s >= relative_line][:RECALL_TOP_K]
        # 保底：门槛过严导致 0 张通过时（如表头仅 2 字词、需求措辞与文档差异大），
        # 取最高分 Top3 装入，避免阶段1 无表可选而使整个抽取瘫痪。日志标 fallback。
        fallback = not order and bool(scored)
        if fallback:
            order = [i for i, _ in scored[:RECALL_FALLBACK_TOP3]]
        # 全量排名（不截断）：带名次、表 id、页码、得分、是否过门槛，供日志直接输出。
        # tables 与 cands 等长同序（stitched 只进 page_tables，不追加到 tables）。
        passed = set(order)
        recall_scores = [
            {'rank': rank, 'index': i, 'id': tables[i].get('id'),
             'page': tables[i].get('page'), 'score': score,
             'passed': i in passed}
            for rank, (i, score) in enumerate(scored, 1)
        ]
    else:
        order = list(range(len(tables)))
    out_tables = []
    map_pages = []
    used = 0
    truncated = False
    for i in order:
        item = tables[i]
        chunk = len(str(item))
        if used + chunk > budget:
            truncated = True
            continue
        out_tables.append(item)
        used += chunk
    # 邻域正文（表名常在正文、table.title 为空）：阶段1 规划据此定位表。
    # 在预算装填之后补，避免占用表预算；render_context 不渲染，不进阶段2 prompt。
    if query:
        try:
            picked_by_id = {id(item): cands[i] for i, item in enumerate(tables)}
            for item in out_tables:
                item['context_text'] = table_context_texts(
                    doc, picked_by_id[id(item)])
        except Exception:
            pass
    # 预留文本提示预算后把剩余预算平均分给各页：大页在页内压缩，
    # 不再因为体积大就整页丢弃（否则证照/封面等关键页会静默消失）。
    page_budget = max(
        MIN_PAGE_CHARS,
        (budget - used - TEXT_HINT_CHARS) // max(1, len(maps)))
    for pmap in maps:
        compact = _compact_page(pmap, page_budget, terms)
        chunk = len(str(compact))
        if used + chunk > budget:
            truncated = True
            continue
        if chunk != len(str(pmap)):
            truncated = True
        map_pages.append(compact)
        used += chunk
    if len(out_tables) != len(tables) or len(map_pages) != len(maps):
        truncated = True
    # 页内压缩后，表格邻居按保留区域重算，避免指向被丢弃的文本行。
    for pmap in map_pages:
        for region in pmap.get('tables') or []:
            ref = region.get('ref')
            if ref in table_meta:
                table_meta[ref]['neighbors'] = _neighbors(
                    ref, pmap.get('regions') or [])

    texts = []
    for pg in pages:
        lines = pg.get('texts') or []
        idx = set(_sample_indexes(len(lines)))
        if terms:
            idx.update(_focus_indexes(lines, terms)[:6])
        for i in sorted(idx):
            text = str((lines[i] or {}).get('text') or '')
            if text.strip():
                texts.append('p{}: {}'.format(pg.get('index'), text))
    hint = '\n'.join(texts)
    if len(hint) > TEXT_HINT_CHARS:
        hint = hint[:TEXT_HINT_CHARS]
        truncated = True
    if used + len(hint) > budget:
        truncated = True
    return {
        'shape': {'page_count': len(pages), 'table_count': len(cands),
                  'kind': (doc.get('file') or {}).get('kind')},
        'tables': out_tables, 'text_hint': hint, 'truncated': truncated,
        'document_map': {'pages': map_pages,
                         'omitted_pages': len(maps) - len(map_pages),
                         'omitted_tables': len(tables) - len(out_tables)},
        # 召回诊断：只供验证/日志，render_context 不渲染，不进 LLM prompt。
        'table_recall': {'scored': len(recall_scores),
                         'top': recall_scores,
                         'floor': floor, 'relative_line': relative_line,
                         'top_k': RECALL_TOP_K, 'fallback': fallback},
    }


def normalize_reference_docs(reference_docs):
    """规范化参考附件：接受带元数据的信封或直接解析 doc 列表。"""
    if reference_docs is None:
        return []
    if not isinstance(reference_docs, (list, tuple)):
        raise ValueError('reference_docs 须为列表')
    out = []
    for i, item in enumerate(reference_docs, 1):
        if not isinstance(item, dict):
            raise ValueError('reference_docs[{}] 须为解析 doc 或附件对象'.format(i))
        if 'doc' in item:
            doc = item.get('doc')
            meta = item
        else:
            doc = item
            meta = {}
        if not isinstance(doc, dict):
            raise ValueError('reference_docs[{}].doc 须为解析对象'.format(i))
        file_info = doc.get('file') or {}
        out.append({
            'ref': 'ref{}'.format(i),
            'file_id': meta.get('file_id'),
            'name': str(meta.get('name') or file_info.get('name')
                        or '参考附件{}'.format(i)),
            'doc_type': meta.get('doc_type') or file_info.get('kind'),
            'doc': doc,
        })
    return out


def render_reference_docs(reference_docs, budget=DEFAULT_BUDGET):
    """逐份渲染参考附件，每份独立预算，避免附件之间争抢或静默丢失。"""
    sections = []
    for item in normalize_reference_docs(reference_docs):
        ctx = doc_to_context(item['doc'], budget=budget)
        sections.append(
            '参考附件 {}（file_id={}, name={}, doc_type={}）：\n{}'.format(
                item['ref'], item.get('file_id'), item['name'],
                item.get('doc_type'), render_context(ctx)))
    return '\n\n'.join(sections)


def render_context(ctx):
    """上下文渲染为 prompt 文本片段（与 doc_to_context 配套，纯函数）。"""
    lines = ['文档形状：{}'.format(ctx.get('shape') or {})]
    for t in ctx.get('tables') or []:
        lines.append('表 {}（id={}, scope={}, page={}, {}行）：'.format(
            t['ref'], t.get('id', t['ref']), t.get('scope'), t.get('page'),
            t.get('row_count')))
        if t.get('position'):
            lines.append('  位置：{}'.format(t['position']))
        if t.get('neighbors'):
            lines.append('  相邻区域：{}'.format(t['neighbors']))
        lines.append('  列名：{}'.format(t.get('headers')))
        picked = t.get('sample_rows') or list(range(len(t.get('samples') or [])))
        for row_index, row in zip(picked, t.get('samples') or []):
            lines.append('  样例[第{}行]：{}'.format(row_index, row))
    if ctx.get('text_hint'):
        lines.append('文本行：\n{}'.format(ctx['text_hint']))
    doc_map = ctx.get('document_map') or {}
    if doc_map.get('pages'):
        lines.append('文档地图（norm=[左,上,右,下]，相对各坐标空间页面）：')
        for pg in doc_map['pages']:
            lines.append('  第{}页 size={} space={} route={}：'.format(
                pg.get('index'), pg.get('size'), pg.get('space'), pg.get('route')))
            lines.append('    区域顺序：{}'.format([
                (r['ref'], r['kind'], r.get('norm')) for r in pg.get('regions') or []]))
            for block in pg.get('blocks') or []:
                lines.append('    块 {} {} norm={} 文本={}'.format(
                    block['ref'], block.get('role'),
                    (block.get('position') or {}).get('norm'), block['text']))
            for text in pg.get('texts') or []:
                lines.append('    文字 {} norm={} 文本={}'.format(
                    text['ref'], (text.get('position') or {}).get('norm'), text['text']))
            for table in pg.get('tables') or []:
                lines.append('    表 {} norm={}'.format(
                    table['ref'], (table.get('position') or {}).get('norm')))
    if doc_map.get('omitted_pages') or doc_map.get('omitted_tables'):
        lines.append('预算截断：省略{}页、{}张表。'.format(
            doc_map.get('omitted_pages', 0), doc_map.get('omitted_tables', 0)))
    if ctx.get('truncated'):
        lines.append('上下文因预算不足已截断。')
    return '\n'.join(lines)
