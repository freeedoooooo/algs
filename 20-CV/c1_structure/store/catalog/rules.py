"""目录库 · 单行抽取规则（c1_extract_rule）。

规则没有版本表。get_rule 返回可直接复制到 c1_extract_result 的完整规则
快照；历史结果只读取自己的 rule_snapshot_json，不随规则编辑变化。
"""
import json

from .. import db
from ..errors import BadRequest, Conflict, NotFound
from ...extract_mode import EXTRACTION_MODES, extraction_mode
from ._common import _j, _rows

_COLS = ('id, name, description, output_schema_json, extraction_spec_json,'
         ' reference_doc_ids_json, validation_report_json, flow_explanation,'
         ' created_at, updated_at')
_LEGACY_COLS = _COLS.replace(', flow_explanation', '')
_JSON_COLS = ('output_schema_json', 'extraction_spec_json',
              'reference_doc_ids_json', 'validation_report_json')


def _cols(cur):
    """迁移 019 未执行时降级到旧列集，避免规则 API 整体 500。"""
    cur.execute('SHOW COLUMNS FROM c1_extract_rule LIKE %s',
                ('flow_explanation',))
    return _COLS if cur.fetchone() else _LEGACY_COLS


def _decode(row):
    if row:
        for key in _JSON_COLS:
            row[key] = _j(row.get(key))
    return row


def _exists(cur, rule_id):
    cur.execute('SELECT id FROM c1_extract_rule WHERE id=%s', (rule_id,))
    if not cur.fetchone():
        raise NotFound('抽取规则不存在')


def _json_object(value, label):
    if value is not None and not isinstance(value, dict):
        raise BadRequest('{}须为 JSON 对象'.format(label))
    return json.dumps(value or {}, ensure_ascii=False)


def _extraction_spec(value, *, allow_legacy=False):
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise BadRequest('抽取规则定义须为 JSON 对象')
    spec = dict(value)
    mode = spec.get('extraction_mode')
    if mode is not None:
        if mode not in EXTRACTION_MODES:
            raise BadRequest('抽取模式须为 simple、complex 或 intelligent')
        spec.pop('spec_version', None)
        spec.pop('origin', None)
    elif allow_legacy and spec.get('spec_version') in (2, 3):
        spec['extraction_mode'] = extraction_mode(spec)
        spec.pop('spec_version', None)
        spec.pop('origin', None)
    elif allow_legacy and spec.get('spec_version') == 1:
        return json.dumps(spec, ensure_ascii=False)
    else:
        raise BadRequest('请指定抽取模式：simple、complex 或 intelligent')
    return json.dumps(spec, ensure_ascii=False)


def list_rules():
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT ' + _cols(cur) +
                        ' FROM c1_extract_rule ORDER BY id')
            return [_decode(row) for row in _rows(cur)]
    finally:
        conn.close()


def get_rule(rule_id=None, name=None):
    """完整规则快照；rule_id 优先，可按唯一名称查询。不存在返回 None。"""
    if rule_id is None and not name:
        raise BadRequest('请指定 rule_id 或规则名')
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            if rule_id is not None:
                cur.execute('SELECT ' + _cols(cur) +
                            ' FROM c1_extract_rule WHERE id=%s', (rule_id,))
            else:
                cur.execute('SELECT ' + _cols(cur) +
                            ' FROM c1_extract_rule WHERE name=%s', (name,))
            rows = _rows(cur)
        return _decode(rows[0]) if rows else None
    finally:
        conn.close()


def create_rule(name, description=None, output_schema_json=None,
                extraction_spec_json=None, reference_doc_ids_json=None,
                validation_report_json=None, flow_explanation=None):
    """创建一条完整规则，返回 rule_id（不是版本 ID）。"""
    name = str(name or '').strip()
    if not name:
        raise BadRequest('规则名不能为空')
    schema = _json_object(output_schema_json, '输出字段契约')
    spec_value = extraction_spec_json if isinstance(
        extraction_spec_json, dict) else {}
    spec = _extraction_spec(extraction_spec_json)
    refs = reference_doc_ids_json
    if refs is not None and not isinstance(refs, (list, tuple)):
        raise BadRequest('参考文档 ID 须为数组')
    report = _json_object(validation_report_json, '校验报告')
    from ...agent import rule_explain
    explanation = rule_explain.ensure_explanation(spec_value, flow_explanation)
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT id FROM c1_extract_rule WHERE name=%s', (name,))
            if cur.fetchone():
                raise Conflict('规则名已存在')
            has_flow = bool(_cols(cur) == _COLS)
            if has_flow:
                cur.execute(
                    'INSERT INTO c1_extract_rule (name, description,'
                    ' output_schema_json, extraction_spec_json,'
                    ' reference_doc_ids_json, validation_report_json,'
                    ' flow_explanation)'
                    ' VALUES (%s,%s,%s,%s,%s,%s,%s)',
                    (name, description, schema, spec,
                     json.dumps(list(refs or []), ensure_ascii=False), report,
                     explanation or None))
            else:
                cur.execute(
                    'INSERT INTO c1_extract_rule (name, description,'
                    ' output_schema_json, extraction_spec_json,'
                    ' reference_doc_ids_json, validation_report_json)'
                    ' VALUES (%s,%s,%s,%s,%s,%s)',
                    (name, description, schema, spec,
                     json.dumps(list(refs or []), ensure_ascii=False), report))
            rule_id = cur.lastrowid
            conn.commit()
            return rule_id
    finally:
        conn.close()


def update_rule(rule_id, name=None, description=None,
                output_schema_json=None, extraction_spec_json=None,
                reference_doc_ids_json=None, validation_report_json=None,
                flow_explanation=None):
    """原地更新规则；已生成结果继续使用各自快照。"""
    updates, args = [], []
    if name is not None:
        name = str(name).strip()
        if not name:
            raise BadRequest('规则名不能为空')
        updates.append('name=%s')
        args.append(name)
    if description is not None:
        updates.append('description=%s')
        args.append(description)
    for key, value, label in (
            ('output_schema_json', output_schema_json, '输出字段契约'),
            ('validation_report_json', validation_report_json, '校验报告')):
        if value is not None:
            updates.append(key + '=%s')
            args.append(_json_object(value, label))
    if extraction_spec_json is not None:
        updates.append('extraction_spec_json=%s')
        args.append(_extraction_spec(extraction_spec_json, allow_legacy=True))
    if flow_explanation is not None:
        # 显式空串表示「按当前配置重新生成」，未传该键则保持原值。
        from ...agent import rule_explain
        explanation = str(flow_explanation).strip()
        if not explanation:
            latest = extraction_spec_json if extraction_spec_json is not None \
                else (get_rule(rule_id) or {}).get('extraction_spec_json')
            explanation = rule_explain.explain(latest if isinstance(latest, dict) else {})
        # 迁移未执行时无该列，暂存到内存后由迁移回填，避免 UPDATE 报错。
        conn_check = db.connect()
        try:
            with conn_check.cursor() as chk:
                has_flow = bool(_cols(chk) == _COLS)
        finally:
            conn_check.close()
        if has_flow:
            updates.append('flow_explanation=%s')
            args.append(explanation or None)
    if reference_doc_ids_json is not None:
        if not isinstance(reference_doc_ids_json, (list, tuple)):
            raise BadRequest('参考文档 ID 须为数组')
        updates.append('reference_doc_ids_json=%s')
        args.append(json.dumps(list(reference_doc_ids_json), ensure_ascii=False))
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            _exists(cur, rule_id)
            if name is not None:
                cur.execute('SELECT id FROM c1_extract_rule'
                            ' WHERE name=%s AND id<>%s', (name, rule_id))
                if cur.fetchone():
                    raise Conflict('规则名已存在')
            if updates:
                args.append(rule_id)
                cur.execute('UPDATE c1_extract_rule SET ' +
                            ', '.join(updates) + ' WHERE id=%s', args)
            conn.commit()
    finally:
        conn.close()


def delete_rule(rule_id):
    """被任一抽取结果引用时禁删；规则编辑不会改写历史快照。"""
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            _exists(cur, rule_id)
            cur.execute('SELECT COUNT(*) FROM c1_extract_result'
                        ' WHERE rule_id=%s', (rule_id,))
            if cur.fetchone()[0]:
                raise Conflict('该抽取规则已被资料结果引用，禁止删除')
            cur.execute('DELETE FROM c1_extract_rule WHERE id=%s', (rule_id,))
            conn.commit()
    finally:
        conn.close()
