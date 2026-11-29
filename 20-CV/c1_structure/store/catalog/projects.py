from .. import db
from ..errors import BadRequest, Conflict
from ._common import _rows


def _public(row):
    if not row:
        return None
    return {'id': row['id'], 'name': row['name'], 'description': row['description'],
            'is_default': bool(row['is_default']),
            'doc_count': row.get('doc_count', 0),
            'created_at': str(row['created_at']) if row.get('created_at') else None}


def list_projects():
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT p.id, p.name, p.description, p.is_default, p.created_at,'
                ' COUNT(d.id) AS doc_count FROM c1_project p'
                ' LEFT JOIN c1_doc d ON d.project_id=p.id'
                ' GROUP BY p.id, p.name, p.description, p.is_default, p.created_at'
                ' ORDER BY p.is_default DESC, p.id')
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
            cur.execute('SELECT id FROM c1_project WHERE name=%s', (name,))
            if cur.rowcount:
                raise Conflict('项目名称已存在')
            cur.execute('INSERT INTO c1_project (name, description) VALUES (%s,%s)',
                        (name, str(description or '').strip() or None))
            project_id = cur.lastrowid
            conn.commit()
            return project_id
    finally:
        conn.close()
