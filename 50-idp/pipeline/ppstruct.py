"""
pipeline/ppstruct.py — 图片 / 扫描件的「单次推理」路线（升级后主路线）。

一次 PPStructureV3 推理，官方 JSON 为唯一事实源：
  · 官方 JSON（裁死字段）→ rec['parsing']   唯一事实源，落盘
  · table_res_list      → _TableParser → raw 表（下游 resplit/structure 零改动）
  · doc_preprocessor    → rectified.png（仅 unwarp=on）

文字投影 texts/scores/boxes 与版面 layout **不在这里算**：
它们由 adapter.hydrate() 在提取期从 parsing 一次算好（官方 overall_ocr_res /
parsing_res_list 的薄视图），随 parse.json 预生成落盘。parsing 经 _slim_parsing
裁掉代码从不读取的死字段（table_ocr_pred / rec_boxes / rec_polys 重复 /
layout_det_res / 参数回显 / 本机 input_path），原样落 raw/paddle.json。

坐标空间：内部 OCR 与 cell_box 都基于矫正图。unwarp=on → text_space='rectified'；
off 时矫正图与原图逐像素一致 → text_space='source'。与 cell_grid 的 coord.space 一致。
"""
import os
import re
import statistics
import time
from html.parser import HTMLParser

from PIL import Image

from .. import config
import threading

from . import engines

# PPStructureV3 是进程级单例（engines._STRUCT），predict 非线程安全。
# 多页 PDF 并行解析时，模型页必须串行通过此锁；文本层页不碰模型，不受影响。
_MODEL_LOCK = threading.Lock()
from .ocr import det_kwargs


def _plain(v):
    """官方结果 → 可 JSON 序列化；丢掉图像 ndarray（output_img 单独落盘）。"""
    if hasattr(v, 'tolist'):
        return _plain(v.tolist())
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()
                if k not in ('output_img', 'img')}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return str(v)


def _inner(res):
    data = res.json if hasattr(res, 'json') else res
    if isinstance(data, dict) and isinstance(data.get('res'), dict):
        return data['res']
    return data if isinstance(data, dict) else {}


def _slim_parsing(p):
    """裁掉官方 JSON 里代码从不读取的死字段 / 自我重复 / 参数回显 / 本机路径。

    保留语义源：parsing_res_list、
    overall_ocr_res.{rec_texts,rec_scores,rec_polys,rec_boxes,dt_polys}、
    table_res_list.{pred_html,cell_box_list}、width/height、doc_preprocessor_res.angle。
    rec_polys/rec_boxes 与 rec_texts 一一对应，是 adapter 配框的首选源；
    dt_polys 数量可能更少，不能单独用于配框。
    """
    for k in ('input_path', 'model_settings', 'page_index', 'page_count',
              'layout_det_res'):
        p.pop(k, None)
    o = p.get('overall_ocr_res')
    if isinstance(o, dict):
        for k in ('input_path', 'page_index', 'model_settings',
                  'textline_orientation_angles', 'text_det_params',
                  'text_type', 'text_rec_score_thresh', 'return_word_box'):
            o.pop(k, None)
    for t in p.get('table_res_list') or []:
        if isinstance(t, dict):
            t.pop('table_ocr_pred', None)
    d = p.get('doc_preprocessor_res')
    if isinstance(d, dict):
        for k in ('input_path', 'page_index', 'model_settings'):
            d.pop(k, None)
    return p


class _TableParser(HTMLParser):
    """文字网格 + 每格对应的原始 <td> 序号（用来配 cell_box_list）。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.box_tables = [], []
        self._table = self._boxtable = None
        self._row = self._boxrow = None
        self._buf = None
        self._colspan = 1
        self._td_index = 0
        self._cur_box = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self._table, self._boxtable, self._td_index = [], [], 0
        elif tag == 'tr' and self._table is not None:
            self._row, self._boxrow = [], []
        elif tag in ('td', 'th') and self._row is not None:
            self._buf = []
            self._cur_box = self._td_index
            self._td_index += 1
            try:
                self._colspan = max(1, int(dict(attrs).get('colspan', 1)))
            except (TypeError, ValueError):
                self._colspan = 1
        elif tag == 'br' and self._buf is not None:
            self._buf.append(' ')

    def handle_data(self, data):
        if self._buf is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self._buf is not None:
            cell = re.sub(r'\s+', ' ', ''.join(self._buf)).strip()
            self._row.extend([cell] + [''] * (self._colspan - 1))
            self._boxrow.extend([self._cur_box] * self._colspan)
            self._buf, self._colspan, self._cur_box = None, 1, None
        elif tag == 'tr' and self._row is not None and self._table is not None:
            self._table.append(self._row)
            self._boxtable.append(self._boxrow)
            self._row = self._boxrow = None
        elif tag == 'table' and self._table is not None:
            self.tables.append(self._table)
            self.box_tables.append(self._boxtable)
            self._table = self._boxtable = None


def parse_table_html_with_boxes(html_text):
    if not html_text or '<table' not in str(html_text).lower():
        return [], []
    parser = _TableParser()
    try:
        parser.feed(str(html_text))
        parser.close()
    except Exception:
        return [], []
    return parser.tables, parser.box_tables


def _html_blocks(res):
    html_map = getattr(res, 'html', None) or {}
    blocks = [v for v in html_map.values()
              if v and '<table' in str(v).lower()]
    if blocks:
        return blocks
    out = []
    for b in _inner(res).get('parsing_res_list', []) or []:
        if 'table' not in str(b.get('block_label', '')).lower():
            continue
        content = str(b.get('block_content', '') or '')
        if '<table' in content.lower():
            out.append(content)
    return out


def _cell_boxes(res):
    try:
        return [list(t.get('cell_box_list') or [])
                for t in (_inner(res).get('table_res_list') or [])]
    except Exception:
        return []


def _box4(value):
    if not isinstance(value, (list, tuple)) or len(value) < 4:
        return None
    if all(isinstance(v, (int, float)) for v in value[:4]):
        x0, y0, x1, y1 = value[:4]
    elif all(isinstance(p, (list, tuple)) and len(p) >= 2 for p in value[:4]):
        xs = [float(p[0]) for p in value[:4]]
        ys = [float(p[1]) for p in value[:4]]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    else:
        return None
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


def _ocr_items(parsing):
    ocr = parsing.get('overall_ocr_res') or {}
    items = []
    for text, poly in zip(ocr.get('rec_texts') or [], ocr.get('dt_polys') or []):
        box = _box4(poly)
        text = str(text or '').strip()
        if not box or not text:
            continue
        items.append({'text': text, 'box': box,
                      'cx': (box[0] + box[2]) / 2,
                      'cy': (box[1] + box[3]) / 2})
    return items


def _cluster_lines(items, tolerance):
    lines = []
    for item in sorted(items, key=lambda value: value['cy']):
        if not lines or item['cy'] - statistics.median(
                value['cy'] for value in lines[-1]) > tolerance:
            lines.append([])
        lines[-1].append(item)
    return lines


def _is_number_text(text):
    return bool(re.search(r'\d', text) and re.fullmatch(
        r'[\s\-—–=+\d,./()（）]+', text))


def _header_norm(text):
    return re.sub(r'[\s/]+', '', str(text or '')).casefold()


def _union_box(boxes):
    boxes = [box for box in boxes if box]
    if not boxes:
        return None
    return [min(box[0] for box in boxes), min(box[1] for box in boxes),
            max(box[2] for box in boxes), max(box[3] for box in boxes)]


def _rebuild_from_ocr(rows, brows, cell_boxes, ocr_items):
    """按 OCR 几何重建可视行列，避开模型 HTML 的列序与合并格错误。"""
    boxes = [_box4(box) for box in cell_boxes]
    boxes = [box for box in boxes if box]
    if not rows or not brows or len(boxes) < 4 or not ocr_items:
        return None
    x0 = min(box[0] for box in boxes)
    x1 = max(box[2] for box in boxes)
    y0 = min(box[1] for box in boxes)
    y1 = max(box[3] for box in boxes)
    items = [item for item in ocr_items
             if x0 - 4 <= item['cx'] <= x1 + 4 and y0 - 4 <= item['cy'] <= y1 + 4]
    if not items:
        return None
    heights = [item['box'][3] - item['box'][1] for item in items]
    line_tolerance = max(4, min(10, statistics.median(heights) * 0.55))
    lines = _cluster_lines(items, line_tolerance)

    header_boxes = [boxes[index] for index in brows[0]
                    if isinstance(index, int) and 0 <= index < len(boxes)]
    if header_boxes:
        header_top = min(box[1] for box in header_boxes)
        header_bottom = max(box[3] for box in header_boxes)
    else:
        first_data = next((i for i, line in enumerate(lines)
                           if sum(_is_number_text(item['text']) for item in line) >= 2
                           and (sum(bool(re.search(r'(?:19|20)\d{2}\s*[年./-]',
                                                   item['text'])) for item in line)
                                or sum(_is_number_text(item['text'])
                                       for item in line) >= 3)), None)
        if first_data is None:
            return None
        header_top = min(item['cy'] for line in lines[:first_data] for item in line)
        header_bottom = max(item['cy'] for line in lines[:first_data] for item in line)

    header_items = [item for item in items
                    if header_top - 4 <= item['cy'] <= header_bottom + 4]
    data_lines = [line for line in lines
                  if statistics.median(item['cy'] for item in line) > header_bottom + 2]
    data_boxes = [box for box in boxes
                  if (box[1] + box[3]) / 2 > header_bottom + 2]
    if not header_items or not data_lines or not data_boxes:
        return None
    widths = [box[2] - box[0] for box in data_boxes if box[2] > box[0]]
    median_width = statistics.median(widths) if widths else 20
    support_tolerance = max(10, median_width * 0.32)
    data_centers = sorted((box[0] + box[2]) / 2 for box in data_boxes)

    candidates = []
    for item in header_items:
        if _is_number_text(item['text']):
            continue
        support = sum(abs(center - item['cx']) <= support_tolerance
                      for center in data_centers)
        if support >= 2:
            candidates.append((item, support))
    if not candidates:
        return None
    min_support = max(2, max(support for _item, support in candidates) * 0.25)
    candidates = [(item, support) for item, support in candidates
                  if support >= min_support]
    candidates.sort(key=lambda value: value[0]['cx'])
    groups = []
    for candidate in candidates:
        if not groups or candidate[0]['cx'] - statistics.median(
                value[0]['cx'] for value in groups[-1]) > support_tolerance:
            groups.append([])
        groups[-1].append(candidate)

    columns, headers, header_grid = [], [], []
    for group in groups:
        group.sort(key=lambda value: value[0]['cy'])
        center = statistics.median(item['cx'] for item, _support in group)
        nearby = [value for value in data_centers
                  if abs(value - center) <= support_tolerance]
        columns.append(statistics.median(nearby) if nearby else center)
        headers.append('/'.join(dict.fromkeys(item['text'] for item, _support in group)))
        header_grid.append(_union_box([item['box'] for item, _support in group]))
    if len(columns) < 2:
        return None
    order = sorted(range(len(columns)), key=lambda index: columns[index])
    columns = [columns[index] for index in order]
    headers = [headers[index] for index in order]
    header_grid = [header_grid[index] for index in order]

    for ci, box_index in enumerate(brows[0]):
        if ci >= len(rows[0]) or not isinstance(box_index, int) \
                or not 0 <= box_index < len(boxes):
            continue
        text = str(rows[0][ci] or '').strip()
        box = boxes[box_index]
        if not text:
            continue
        center = (box[0] + box[2]) / 2
        target = min(range(len(columns)), key=lambda index: abs(columns[index] - center))
        if abs(columns[target] - center) > support_tolerance:
            continue
        current = _header_norm(headers[target])
        html_text = _header_norm(text)
        if not current or len(current) <= 1 or current in html_text:
            headers[target] = text
            header_grid[target] = box

    rebuilt_rows, rebuilt_grid = [], []
    for line in data_lines:
        row = [''] * len(columns)
        grid = [None] * len(columns)
        for item in sorted(line, key=lambda value: value['cx']):
            target = min(range(len(columns)),
                         key=lambda index: abs(columns[index] - item['cx']))
            if item['box'][0] <= columns[0] + support_tolerance \
                    and item['box'][2] - item['box'][0] > median_width * 1.6:
                target = 0
            row[target] += item['text']
            grid[target] = _union_box([grid[target], item['box']])
        if any(row):
            rebuilt_rows.append(row)
            rebuilt_grid.append(grid)
    if not rebuilt_rows or len(rebuilt_rows) < max(1, int(len(rows) * 0.55)):
        return None
    if len(columns) > max(2, len(rows[0]) + 2):
        return None
    return [headers] + rebuilt_rows, [header_grid] + rebuilt_grid


def _save_rectified(res, case_abs, rect_name):
    try:
        out = res['doc_preprocessor_res']['output_img']   # ndarray, BGR
        im = Image.fromarray(out[:, :, ::-1])             # BGR → RGB
        path = os.path.join(case_abs, 'pages', rect_name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.splitext(rect_name)[1].lower() == '.webp':
            im.save(path, 'WEBP', quality=80, method=6)
        else:
            im.save(path)
        return [im.size[0], im.size[1]]
    except Exception:
        return None


def _coord(use_unwarp, rect_size, rect_name):
    if use_unwarp:
        return {
            'space': 'rectified',
            'image': 'pages/' + rect_name,
            'origin': 'PPStructureV3', 'exact': bool(rect_size),
            'note': '单元格框取自模型矫正图，1:1 叠加；UVDoc 保持开启',
        }
    return {
        'space': 'source',
        'origin': 'PPStructureV3', 'exact': True,
        'note': '文档矫正关闭（电子版平整截图），矫正图与原图逐像素一致，'
                '单元格框直接叠在 source 图上',
    }


def extract(img_path, case_abs, use_unwarp=True, params=None, emit=None,
            rect_name=None):
    """单次推理，返回 parsing（裁死字段）/raw/notes/rect_size/text_space/elapsed。

    投影与 layout 不在此计算——由 adapter.hydrate 在提取期从 parsing 派生。
    rect_name 决定矫正图落盘名（多页逐页传 p{n}_rectified.png，避免互相覆盖）。
    """
    rect_name = rect_name or config.RECTIFIED_NAME
    t0 = time.perf_counter()
    notes = []

    def note(level, msg):
        notes.append(msg)
        if emit:
            emit(level, 'model', msg)

    note('info', '加载 PPStructureV3 并单次推理（文档矫正={}，首次约 20~40s）…'
         .format('开' if use_unwarp else '关'))
    parsing = None
    raw, rect_size = [], None
    # 在锁内完成整轮 predict（生成器需消费完），避免并行页并发访问单例模型。
    with _MODEL_LOCK:
        results = list(engines.structure(use_unwarp).predict(
            img_path, **det_kwargs(params)))
    for pno, res in enumerate(results, 1):
        inner = _inner(res)
        parsing = _slim_parsing(_plain(inner))

        # 矫正图必须按页独立落盘，不能依赖是否解析出表格：
        # use_unwarp=on 时 OCR 坐标属于矫正图空间，缺图会导致框与底图错位、
        # parse.json 的 rectified_image 为空。
        if use_unwarp:
            rect_size = _save_rectified(res, case_abs, rect_name)
            if rect_size:
                note('ok', '第 {} 页：已保存矫正图 pages/{}（{}×{}），框 1:1 叠加'
                     .format(pno, rect_name,
                             rect_size[0], rect_size[1]))
        else:
            note('ok', '第 {} 页：文档矫正已关闭，框基于原图（space=source），'
                 '坐标 1:1 精确'.format(pno))

        htmls = _html_blocks(res)
        boxes_by_table = _cell_boxes(res)
        ocr_items = _ocr_items(parsing)
        parsed = []
        for ti, html_text in enumerate(htmls):
            tables_html, box_tables = parse_table_html_with_boxes(html_text)
            tb = boxes_by_table[ti] if ti < len(boxes_by_table) else []
            for rows, brows in zip(tables_html, box_tables):
                if rows:
                    parsed.append((rows, brows, tb))
        if not parsed:
            continue
        coord = _coord(use_unwarp, rect_size, rect_name)
        for rows, brows, tb in parsed:
            rebuilt = _rebuild_from_ocr(rows, brows, tb, ocr_items)
            if rebuilt:
                rows, grid = rebuilt
            else:
                grid = [[
                    [round(float(v), 1) for v in list(tb[bi])[:4]]
                    if bi is not None and bi < len(tb) and len(tb[bi]) >= 4
                    else None for bi in br
                ] for br in brows]
            item = {
                'page': pno, 'rows': rows, 'cell_grid': grid,
                'strategy': 'ppstruct', 'source': 'PPStructureV3',
                'coord': coord,
            }
            if rebuilt:
                item['header_count'] = 1
            raw.append(item)
    if not raw:
        note('warn', '表格模型未还原出表格（parsing_res_list 无 table 块）')
    else:
        note('ok', '单次推理还原出 {} 张表'.format(len(raw)))
    elapsed = round(time.perf_counter() - t0, 2)
    return {
        'parsing': parsing,
        'text_space': 'rectified' if use_unwarp else 'source',
        'elapsed': elapsed,
        'raw': raw,
        'notes': notes,
        'rect_size': rect_size,
    }