"""c1-structure/1 的只读寻址投影与稳定解析指纹。"""
import copy
import hashlib
import json
import re

SCHEMA = 'c1-document-map/1'
PARSER_VERSION = 'paddle-ppstructurev3-c1-structure-1'
_CELL_ID = re.compile(r'^(p\d+|s\d+)(?::t(\d+))?:r(\d+)(?::c(\d+))?$')
_VOLATILE_KEYS = {
    'elapsed', 'stats', 'notes', 'image', 'rectified_image', 'boxes_image',
    'csv_file', 'score', 'scores', 'low_score', 'low_score_lines',
}
# boxes_image 已从新产物移除，但保留在此：历史 parse.json 仍带该字段，
# 忽略它才能维持旧文档的解析指纹不变（gate 证据校验依赖指纹稳定）。


def _bbox(box):
    if not isinstance(box, (list, tuple)) or not box:
        return None
    if len(box) >= 4 and all(isinstance(p, (list, tuple)) and len(p) >= 2
                             for p in box[:4]):
        xs = [float(p[0]) for p in box[:4]]
        ys = [float(p[1]) for p in box[:4]]
        return [min(xs), min(ys), max(xs), max(ys)]
    flat = []
    for point in box:
        if isinstance(point, (list, tuple)) and len(point) >= 2:
            flat.extend((float(point[0]), float(point[1])))
        else:
            flat.append(float(point))
    if len(flat) < 4:
        return None
    return [min(flat[0::2]), min(flat[1::2]),
            max(flat[0::2]), max(flat[1::2])]


def _clean(value):
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()
                if key not in _VOLATILE_KEYS}
    if isinstance(value, list):
        return [_clean(item) for item in value]
    return value


def parse_fingerprint(doc, source_sha256=None, parse_params=None,
                      parser_version=PARSER_VERSION):
    payload = {
        'parser_version': parser_version,
        'source_sha256': str(source_sha256 or '').removeprefix('sha256:'),
        'parse_params': parse_params if parse_params is not None
        else (doc or {}).get('params') or {},
        'structure': _clean({
            'schema': (doc or {}).get('schema'),
            'pages': (doc or {}).get('pages') or [],
            'stitched_tables': (doc or {}).get('stitched_tables') or [],
        }),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                     separators=(',', ':'), default=str).encode('utf-8')
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def table_source_id(scope, index, page):
    """按序号派生表地址（早期 parse.json 未固化字段时的确定性计算）。"""
    if scope == 'page':
        return 'p{}:t{}'.format(page, index + 1)
    return 's{}'.format(index + 1)


def table_id_of(table, scope, index, page):
    """表的权威物理地址：优先读 parse.json 固化字段，否则按序号派生。

    固化字段由 adapter 在生成标准 JSON 时写入（p{n}:t{i} / s{n}），
    是唯一权威来源；派生分支仅服务未回填的历史 doc / 测试 fixture，
    两者对同一张表给出相同 ID。
    """
    if isinstance(table, dict) and table.get('source_id'):
        return str(table['source_id'])
    return table_source_id(scope, index, page)


def _table_bbox(table):
    boxes = []
    for row in table.get('cells') or []:
        for cell in row:
            box = cell.get('bbox') if isinstance(cell, dict) else cell
            box = _bbox(box)
            if box:
                boxes.append(box)
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _header_paths(table):
    headers = [str(value or '') for value in table.get('headers') or []]
    rows = table.get('header_rows') or []
    if not rows:
        return [[header] if header else [] for header in headers]
    paths = []
    for ci, header in enumerate(headers):
        path = []
        for row in rows:
            if not isinstance(row, list) or ci >= len(row):
                continue
            value = str(row[ci] or '').strip()
            if value and value not in path:
                path.append(value)
        paths.append(path or ([header] if header else []))
    return paths


class DocumentMap:
    def __init__(self, doc, source_sha256=None, parse_params=None,
                 parser_version=PARSER_VERSION):
        self.doc = doc or {}
        self.fingerprint = parse_fingerprint(
            self.doc, source_sha256, parse_params, parser_version)
        self.pages = []
        self.blocks = []
        self.lines = []
        self.tables = []
        self.regions = []
        self._resources = {}
        self._cells = {}
        self._build()

    def _add(self, resource):
        source_id = resource['id']
        if source_id in self._resources:
            raise ValueError('DocumentMap 资源 ID 重复: {}'.format(source_id))
        self._resources[source_id] = resource

    def _build(self):
        for page in self.doc.get('pages') or []:
            page_no = int(page.get('index') or 1)
            page_id = str(page.get('source_id') or 'p{}'.format(page_no))
            page_size = page.get('size') or [0, 0]
            table_ids = [table_id_of(t, 'page', i, page_no)
                         for i, t in enumerate(page.get('tables') or [], 1)]
            resource = {
                'id': page_id, 'source_kind': 'page', 'index': page_no,
                'page': page_no, 'space': page.get('space') or 'source',
                'bbox': [0, 0, page_size[0], page_size[1]],
                'size': page_size, 'text_count': len(page.get('texts') or []),
                'block_count': len(page.get('blocks') or []),
                'table_ids': table_ids,
            }
            self.pages.append(resource)
            self._add(resource)
            for i, block in enumerate(page.get('blocks') or [], 1):
                resource = {
                    'id': 'p{}:b{}'.format(page_no, i), 'source_kind': 'block',
                    'page': page_no, 'space': page.get('space') or 'source',
                    'role': block.get('role'), 'bbox': _bbox(block.get('bbox')),
                    'text': str(block.get('text') or ''),
                }
                self.blocks.append(resource)
                self._add(resource)
            for i, line in enumerate(page.get('texts') or [], 1):
                resource = {
                    'id': 'p{}:l{}'.format(page_no, i), 'source_kind': 'text_line',
                    'page': page_no, 'space': page.get('space') or 'source',
                    'box': copy.deepcopy(line.get('box')),
                    'bbox': _bbox(line.get('box')),
                    'text': str(line.get('text') or ''),
                }
                self.lines.append(resource)
                self._add(resource)
            region_text = str(page.get('plain_text') or '')
            if not region_text.strip():
                region_text = '\n'.join(str(line.get('text') or '')
                                        for line in page.get('texts') or [])
            region = {
                'id': str(page.get('region_id') or 'p{}:g1'.format(page_no)),
                'source_kind': 'region',
                'page': page_no, 'space': page.get('space') or 'source',
                'bbox': [0, 0, page_size[0], page_size[1]],
                'text': region_text,
                'definition': {'kind': 'page', 'page': page_no},
            }
            self.regions.append(region)
            self._add(region)
            for ti, table in enumerate(page.get('tables') or [], 1):
                self._add_table(table, 'page', ti, page_no, page)
        for si, table in enumerate(self.doc.get('stitched_tables') or [], 1):
            first_page = None
            for part in table.get('parts') or []:
                if part.get('page') is not None:
                    first_page = part['page']
                    break
            self._add_table(table, 'stitched', si, first_page, None)

    def _add_table(self, table, scope, index, page, page_doc):
        table_id = table_id_of(table, scope, index - 1, page)
        rows = table.get('rows') or []
        headers = table.get('headers') or []
        space = ((table.get('coord') or {}).get('space')
                 or (page_doc or {}).get('space') or 'source')
        resource = {
            'id': table_id, 'source_kind': 'table', 'page': page,
            'scope': scope, 'space': space, 'title': str(table.get('title') or ''),
            'bbox': _table_bbox(table), 'row_count': len(rows),
            'col_count': len(headers), 'headers': list(headers),
            'header_paths': _header_paths(table),
            'cell_id_pattern': table_id + ':r{row}:c{col}',
        }
        self.tables.append(resource)
        self._add(resource)
        for ri, row in enumerate(rows, 1):
            for ci, value in enumerate(row, 1):
                cell = None
                if ri < len(table.get('cells') or []) and ci <= len(
                        (table.get('cells') or [])[ri]):
                    cell = (table.get('cells') or [])[ri][ci - 1]
                if scope == 'page':
                    cell_page = page
                    cell_space = space
                    box = cell if isinstance(cell, list) else None
                else:
                    cell = cell or {}
                    cell_page = cell.get('page') or page
                    cell_space = cell.get('space') or space
                    box = cell.get('bbox')
                cell_resource = {
                    'id': '{}:r{}:c{}'.format(table_id, ri, ci),
                    'source_kind': 'cell', 'table_id': table_id,
                    'row': ri, 'column': ci, 'page': cell_page,
                    'space': cell_space, 'bbox': _bbox(box),
                    'raw_text': str(value or ''),
                }
                self._cells[cell_resource['id']] = cell_resource

    def summary(self):
        return {
            'page_count': len(self.pages), 'block_count': len(self.blocks),
            'line_count': len(self.lines), 'table_count': len(self.tables),
            'region_count': len(self.regions),
        }

    def to_dict(self):
        return {
            'schema': SCHEMA, 'parse_fingerprint': self.fingerprint,
            **self.summary(), 'pages': copy.deepcopy(self.pages),
            'blocks': copy.deepcopy(self.blocks), 'lines': copy.deepcopy(self.lines),
            'tables': copy.deepcopy(self.tables),
            'regions': copy.deepcopy(self.regions),
        }

    def resolve(self, source_id):
        source_id = str(source_id or '')
        if source_id in self._resources:
            return copy.deepcopy(self._resources[source_id])
        if source_id in self._cells:
            return copy.deepcopy(self._cells[source_id])
        match = _CELL_ID.match(source_id)
        if not match:
            return None
        table_id = match.group(1)
        if match.group(2):
            table_id += ':t' + match.group(2)
        row_no = int(match.group(3))
        col_no = match.group(4)
        table = self._resources.get(table_id)
        if table is None:
            return None
        cells = [self._cells[key] for key in self._cells
                 if self._cells[key]['table_id'] == table_id
                 and self._cells[key]['row'] == row_no]
        if col_no:
            cells = [cell for cell in cells if cell['column'] == int(col_no)]
        if not cells:
            return None
        boxes = [cell['bbox'] for cell in cells if cell.get('bbox')]
        pages = [cell['page'] for cell in cells if cell.get('page')]
        return {
            'id': source_id, 'source_kind': 'row', 'table_id': table_id,
            'row': row_no, 'page': pages[0] if pages else table.get('page'),
            'space': cells[0].get('space') or table.get('space'),
            'bbox': [min(b[0] for b in boxes), min(b[1] for b in boxes),
                     max(b[2] for b in boxes), max(b[3] for b in boxes)]
            if boxes else table.get('bbox'),
            'raw_text': '\n'.join(cell.get('raw_text') or '' for cell in cells),
        }

    def anchor(self, source_id, *, anchor_role='value', raw_text=None):
        resource = self.resolve(source_id)
        if resource is None:
            raise ValueError('DocumentMap 证据不存在: {}'.format(source_id))
        return {
            'source_kind': resource['source_kind'], 'source_id': resource['id'],
            'anchor_role': anchor_role, 'parse_fingerprint': self.fingerprint,
            'page': resource.get('page'),
            'space': resource.get('space') or 'source',
            'bbox': resource.get('bbox'),
            'raw_text': resource.get('raw_text') if raw_text is None else raw_text,
            'input_refs': [], 'transforms': [],
        }


def build_document_map(doc, source_sha256=None, parse_params=None,
                       parser_version=PARSER_VERSION):
    return DocumentMap(doc, source_sha256, parse_params, parser_version)
