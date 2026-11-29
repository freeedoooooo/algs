import json

from .. import db
from ..errors import BadRequest, NotFound
from ._common import _rows


def _thread(row):
    if not row:
        return None
    item = dict(row)
    item['selected_result_id'] = item.get('selected_result_id')
    for key in ('created_at', 'updated_at'):
        item[key] = str(item[key]) if item.get(key) else None
    return item


def _message(row):
    item = dict(row)
    item['payload'] = json.loads(item['payload_json'] or 'null')
    item.pop('payload_json', None)
    item['created_at'] = str(item['created_at']) if item.get('created_at') else None
    return item


def list_threads(project_id=None):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            where = ' WHERE t.project_id=%s' if project_id is not None else ''
            params = (project_id,) if project_id is not None else ()
            cur.execute(
                'SELECT t.*, p.name AS project_name, d.name AS file_name'
                ' FROM c1_chat_thread t JOIN c1_project p ON p.id=t.project_id'
                ' LEFT JOIN c1_doc d ON d.id=t.doc_id' + where +
                ' ORDER BY t.updated_at DESC, t.id DESC', params)
            return [_thread(row) for row in _rows(cur)]
    finally:
        conn.close()


def _validate_project(cur, project_id):
    cur.execute('SELECT id FROM c1_project WHERE id=%s', (project_id,))
    if not cur.rowcount:
        raise NotFound('项目不存在')


def create_thread(project_id, title='新对话', doc_id=None, selected_result_id=None):
    try:
        project_id = int(project_id)
    except (TypeError, ValueError):
        raise BadRequest('新会话必须选择项目')
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            _validate_project(cur, project_id)
            if doc_id is not None:
                cur.execute('SELECT id FROM c1_doc WHERE id=%s AND project_id=%s',
                            (doc_id, project_id))
                if not cur.rowcount:
                    raise NotFound('资料不存在或不属于所选项目')
            cur.execute(
                'INSERT INTO c1_chat_thread'
                ' (project_id, doc_id, title, selected_result_id) VALUES (%s,%s,%s,%s)',
                (project_id, doc_id, str(title or '新对话').strip()[:200], selected_result_id))
            thread_id = cur.lastrowid
            conn.commit()
            return get_thread(thread_id)
    finally:
        conn.close()


def get_thread(thread_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT t.*, p.name AS project_name, d.name AS file_name'
                ' FROM c1_chat_thread t JOIN c1_project p ON p.id=t.project_id'
                ' LEFT JOIN c1_doc d ON d.id=t.doc_id WHERE t.id=%s', (thread_id,))
            thread = _thread(_rows(cur)[0] if cur.rowcount else None)
            if thread is None:
                raise NotFound('会话不存在')
            cur.execute(
                'SELECT id, thread_id, role, content_text, kind, payload_json, created_at'
                ' FROM c1_chat_message WHERE thread_id=%s ORDER BY id', (thread_id,))
            thread['messages'] = [_message(row) for row in _rows(cur)]
            return thread
    finally:
        conn.close()


def update_thread(thread_id, doc_id=None, selected_result_id=None, title=None):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT project_id FROM c1_chat_thread WHERE id=%s', (thread_id,))
            if not cur.rowcount:
                raise NotFound('会话不存在')
            project_id = cur.fetchone()[0]
            if doc_id is not None:
                cur.execute('SELECT id FROM c1_doc WHERE id=%s AND project_id=%s',
                            (doc_id, project_id))
                if not cur.rowcount:
                    raise NotFound('资料不存在或不属于会话项目')
            updates, params = [], []
            for key, value in (('doc_id', doc_id), ('selected_result_id', selected_result_id),
                               ('title', title)):
                if value is not None:
                    updates.append(key + '=%s')
                    params.append(str(value).strip()[:200] if key == 'title' else value)
            if updates:
                params.append(thread_id)
                cur.execute('UPDATE c1_chat_thread SET ' + ','.join(updates) +
                            ' WHERE id=%s', tuple(params))
                conn.commit()
            return get_thread(thread_id)
    finally:
        conn.close()


def add_message(thread_id, role, content_text, kind='text', payload=None):
    if role not in ('user', 'assistant'):
        raise BadRequest('无效的消息角色')
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT id FROM c1_chat_thread WHERE id=%s', (thread_id,))
            if not cur.rowcount:
                raise NotFound('会话不存在')
            cur.execute(
                'INSERT INTO c1_chat_message'
                ' (thread_id, role, content_text, kind, payload_json)'
                ' VALUES (%s,%s,%s,%s,%s)',
                (thread_id, role, str(content_text or '')[:2000000], kind,
                 json.dumps(payload, ensure_ascii=False) if payload is not None else None))
            message_id = cur.lastrowid
            cur.execute('UPDATE c1_chat_thread SET updated_at=CURRENT_TIMESTAMP WHERE id=%s',
                        (thread_id,))
            conn.commit()
            return message_id
    finally:
        conn.close()
