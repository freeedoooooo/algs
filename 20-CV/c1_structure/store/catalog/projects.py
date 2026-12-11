import uuid

from .. import db
from ..errors import BadRequest, Conflict, NotFound
from ._common import _rows


def _public(row):
    if not row:
        return None
    return {'id': row['id'], 'name': row['name'], 'description': row['description'],
            'is_default': bool(row['is_default']),
            'doc_count': row.get('doc_count', 0),
            'sort_order': row.get('sort_order', 0),
            'created_at': str(row['created_at']) if row.get('created_at') else None}


def list_projects():
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT p.id, p.name, p.description, p.is_default, p.created_at,'
                ' p.sort_order, COUNT(d.id) AS doc_count FROM c1_project p'
                ' LEFT JOIN c1_doc d ON d.project_id=p.id'
                ' GROUP BY p.id, p.name, p.description, p.is_default, p.created_at,'
                ' p.sort_order'
                ' ORDER BY p.sort_order, p.id')
            return [_public(row) for row in _rows(cur)]
    finally:
        conn.close()


def get_project(project_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT * FROM c1_project WHERE id=%s', (project_id,))
            return _public(_rows(cur)[0] if cur.rowcount else None)
    finally:
        conn.close()


def get_default_project():
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT * FROM c1_project WHERE is_default=1 ORDER BY id LIMIT 1')
            rows = _rows(cur)
            if rows:
                return _public(rows[0])
            cur.execute("SELECT * FROM c1_project WHERE code='default' ORDER BY id LIMIT 1")
            rows = _rows(cur)
            if not rows:
                raise Conflict('默认项目尚未初始化，请先执行数据库迁移')
            return _public(rows[0])
    finally:
        conn.close()


def create_project(name, description=None):
    name = str(name or '').strip()
    if not name:
        raise BadRequest('项目名称不能为空')
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            name = _validate_name(cur, name)
            if str(description or '').strip() and len(str(description).strip()) > 512:
                raise BadRequest('项目说明不能超过 512 字')
            cur.execute('SELECT COALESCE(MAX(sort_order), -1) + 1 FROM c1_project')
            sort_order = cur.fetchone()[0]
            cur.execute(
                'INSERT INTO c1_project (name, description, code, sort_order)'
                ' VALUES (%s,%s,%s,%s)',
                (name, str(description or '').strip() or None,
                 'project_' + uuid.uuid4().hex[:16], sort_order))
            project_id = cur.lastrowid
            conn.commit()
            return project_id
    finally:
        conn.close()


def _validate_name(cur, name, exclude_id=None):
    name = str(name or '').strip()
    if not name:
        raise BadRequest('项目名称不能为空')
    if len(name) > 100:
        raise BadRequest('项目名称不能超过 100 字')
    cur.execute('SELECT id FROM c1_project WHERE name=%s AND id<>%s',
                (name, exclude_id or 0))
    if cur.rowcount:
        raise Conflict('项目名称已存在')
    return name


def update_project(project_id, name=None, description=None):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT is_default FROM c1_project WHERE id=%s',
                        (project_id,))
            if not cur.rowcount:
                raise NotFound('项目不存在')
            updates, params = [], []
            if name is not None:
                updates.append('name=%s')
                params.append(_validate_name(cur, name, project_id))
            if description is not None:
                description = str(description).strip()
                if len(description) > 512:
                    raise BadRequest('项目说明不能超过 512 字')
                updates.append('description=%s')
                params.append(description or None)
            if updates:
                params.append(project_id)
                cur.execute('UPDATE c1_project SET ' + ','.join(updates) +
                            ' WHERE id=%s', tuple(params))
                conn.commit()
            return get_project(project_id)
    finally:
        conn.close()


def delete_project(project_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT is_default FROM c1_project WHERE id=%s',
                        (project_id,))
            if not cur.rowcount:
                raise NotFound('项目不存在')
            if cur.fetchone()[0]:
                raise Conflict('默认项目不能删除')
            cur.execute('SELECT id FROM c1_doc WHERE project_id=%s LIMIT 1',
                        (project_id,))
            if cur.rowcount:
                raise Conflict('项目仍有资料，请先移走或删除资料')
            cur.execute('SELECT id FROM c1_chat_thread WHERE project_id=%s'
                        ' LIMIT 1', (project_id,))
            if cur.rowcount:
                raise Conflict('项目仍有会话，请先删除会话')
            cur.execute('DELETE FROM c1_project WHERE id=%s', (project_id,))
            conn.commit()
    finally:
        conn.close()


def reorder_projects(project_ids):
    if not isinstance(project_ids, list):
        raise BadRequest('项目排序须为 ID 数组')
    try:
        ordered = [int(value) for value in project_ids]
    except (TypeError, ValueError):
        raise BadRequest('项目排序包含无效 ID')
    if len(ordered) != len(set(ordered)):
        raise BadRequest('项目排序包含重复 ID')
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT id FROM c1_project ORDER BY sort_order, id')
            existing = [row[0] for row in cur.fetchall()]
            if set(ordered) != set(existing) or len(ordered) != len(existing):
                raise BadRequest('项目排序须包含全部项目')
            for index, project_id in enumerate(ordered):
                cur.execute('UPDATE c1_project SET sort_order=%s WHERE id=%s',
                            (index, project_id))
            conn.commit()
    finally:
        conn.close()
