import json

from .. import db
from ..errors import BadRequest, NotFound
from ._common import _rows


def _thread(row):
    if not row:
        return None
    item = dict(row)
    for key in ('created_at', 'updated_at'):
        item[key] = str(item[key]) if item.get(key) else None
    return item


def _message(row):
    item = dict(row)
    item['payload'] = json.loads(item['payload_json'] or 'null')
    item.pop('payload_json', None)
    item['created_at'] = str(item['created_at']) if item.get('created_at') else None
    return item


def _documents(cur, thread_ids):
    if not thread_ids:
        return {}
    marks = ','.join(['%s'] * len(thread_ids))
    cur.execute(
        'SELECT td.thread_id, td.doc_id, td.selected_result_id, td.is_active,'
        ' td.created_at, d.name AS file_name, d.state, COUNT(r.id) AS result_count'
        ' FROM c1_chat_thread_doc td'
        ' JOIN c1_doc d ON d.id=td.doc_id'
        ' LEFT JOIN c1_extract_result r ON r.doc_id=d.id'
        ' WHERE td.thread_id IN (' + marks + ')'
        ' GROUP BY td.thread_id, td.doc_id, td.selected_result_id, td.is_active,'
        ' td.created_at, d.name, d.state'
        ' ORDER BY td.is_active DESC, td.created_at, td.doc_id', thread_ids)
    grouped = {}
    for row in _rows(cur):
        item = dict(row)
        item['is_active'] = bool(item['is_active'])
        item['created_at'] = str(item['created_at']) if item.get('created_at') else None
        grouped.setdefault(row['thread_id'], []).append(item)
    return grouped


def list_threads(project_id=None, limit=200, offset=0):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            where = ' WHERE t.project_id=%s' if project_id is not None else ''
            params = (project_id,) if project_id is not None else ()
            limit = max(1, min(200, int(limit)))
            offset = max(0, int(offset))
            cur.execute(
                'SELECT t.*, p.name AS project_name FROM c1_chat_thread t'
                ' JOIN c1_project p ON p.id=t.project_id' + where +
                ' ORDER BY t.updated_at DESC, t.id DESC LIMIT %s OFFSET %s',
                params + (limit, offset))
            threads = [_thread(row) for row in _rows(cur)]
            grouped = _documents(cur, [item['id'] for item in threads])
            for item in threads:
                item['documents'] = grouped.get(item['id'], [])
                item['document_count'] = len(item['documents'])
            return threads
    finally:
        conn.close()


def _validate_project(cur, project_id):
    cur.execute('SELECT id FROM c1_project WHERE id=%s', (project_id,))
    if not cur.rowcount:
        raise NotFound('项目不存在')


def _validate_doc(cur, project_id, doc_id):
    cur.execute('SELECT id FROM c1_doc WHERE id=%s AND project_id=%s',
                (doc_id, project_id))
    if not cur.rowcount:
        raise NotFound('资料不存在或不属于所选项目')


def _result_exists(cur, doc_id, result_id):
    cur.execute('SELECT id FROM c1_extract_result WHERE id=%s AND doc_id=%s',
                (result_id, doc_id))
    return cur.rowcount > 0


def _validate_result(cur, doc_id, result_id):
    if result_id is None:
        return
    if not _result_exists(cur, doc_id, result_id):
        raise BadRequest('抽取结果不属于当前资料')


def _active_document(cur, thread_id):
    cur.execute(
        'SELECT doc_id, selected_result_id FROM c1_chat_thread_doc'
        ' WHERE thread_id=%s AND is_active=1 LIMIT 1', (thread_id,))
    return cur.fetchone() if cur.rowcount else None


def _activate_document(cur, thread_id, doc_id):
    cur.execute('UPDATE c1_chat_thread_doc SET is_active=0 WHERE thread_id=%s',
                (thread_id,))
    cur.execute(
        'UPDATE c1_chat_thread_doc SET is_active=1'
        ' WHERE thread_id=%s AND doc_id=%s', (thread_id, doc_id))


def attach_document(thread_id, doc_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT project_id FROM c1_chat_thread WHERE id=%s',
                        (thread_id,))
            if not cur.rowcount:
                raise NotFound('会话不存在')
            _validate_doc(cur, cur.fetchone()[0], doc_id)
            cur.execute(
                'SELECT doc_id FROM c1_chat_thread_doc'
                ' WHERE thread_id=%s AND doc_id=%s', (thread_id, doc_id))
            if not cur.rowcount:
                cur.execute(
                    'INSERT INTO c1_chat_thread_doc (thread_id, doc_id)'
                    ' VALUES (%s,%s)', (thread_id, doc_id))
            _activate_document(cur, thread_id, doc_id)
            conn.commit()
            return get_thread(thread_id, include_messages=False)
    finally:
        conn.close()


def create_thread(project_id, title='新对话', doc_id=None, selected_result_id=None):
    try:
        project_id = int(project_id)
    except (TypeError, ValueError):
        raise BadRequest('新会话必须选择项目')
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            _validate_project(cur, project_id)
            if selected_result_id is not None and doc_id is None:
                raise BadRequest('选择抽取结果时必须指定资料')
            if doc_id is not None:
                _validate_doc(cur, project_id, doc_id)
                _validate_result(cur, doc_id, selected_result_id)
            title = str(title or '新对话').strip()[:200] or '新对话'
            cur.execute('INSERT INTO c1_chat_thread (project_id, title)'
                        ' VALUES (%s,%s)', (project_id, title))
            thread_id = cur.lastrowid
            if doc_id is not None:
                cur.execute(
                    'INSERT INTO c1_chat_thread_doc'
                    ' (thread_id, doc_id, selected_result_id, is_active)'
                    ' VALUES (%s,%s,%s,1)', (thread_id, doc_id, selected_result_id))
            conn.commit()
            return get_thread(thread_id, include_messages=False)
    finally:
        conn.close()


def get_thread(thread_id, include_messages=True):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT t.*, p.name AS project_name FROM c1_chat_thread t'
                ' JOIN c1_project p ON p.id=t.project_id WHERE t.id=%s',
                (thread_id,))
            thread = _thread(_rows(cur)[0] if cur.rowcount else None)
            if thread is None:
                raise NotFound('会话不存在')
            thread['documents'] = _documents(cur, [thread_id]).get(thread_id, [])
            thread['document_count'] = len(thread['documents'])
            thread['messages'] = []
            if include_messages:
                cur.execute(
                    'SELECT id, thread_id, doc_id, role, content_text, kind,'
                    ' payload_json, created_at FROM c1_chat_message'
                    ' WHERE thread_id=%s ORDER BY id', (thread_id,))
                thread['messages'] = [_message(row) for row in _rows(cur)]
            return thread
    finally:
        conn.close()


def update_thread(thread_id, doc_id=None, selected_result_id=None, title=None):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT project_id FROM c1_chat_thread WHERE id=%s',
                        (thread_id,))
            if not cur.rowcount:
                raise NotFound('会话不存在')
            project_id = cur.fetchone()[0]
            if doc_id is not None:
                _validate_doc(cur, project_id, doc_id)
                cur.execute(
                    'SELECT selected_result_id FROM c1_chat_thread_doc'
                    ' WHERE thread_id=%s AND doc_id=%s', (thread_id, doc_id))
                if not cur.rowcount:
                    raise BadRequest('资料尚未加入此会话')
                if selected_result_id is None:
                    # 未显式指定时沿用会话已选结果；若该结果已被重新抽取清除，
                    # 清空引用而非报错（失效引用不应阻断聊天解释）。
                    stored = cur.fetchone()[0]
                    selected_result_id = (
                        stored if stored is not None
                        and _result_exists(cur, doc_id, stored) else None)
                else:
                    _validate_result(cur, doc_id, selected_result_id)
                cur.execute(
                    'UPDATE c1_chat_thread_doc SET selected_result_id=%s'
                    ' WHERE thread_id=%s AND doc_id=%s',
                    (selected_result_id, thread_id, doc_id))
                _activate_document(cur, thread_id, doc_id)
            elif selected_result_id is not None:
                active = _active_document(cur, thread_id)
                if active is None:
                    raise BadRequest('当前会话没有活动资料')
                active_doc_id = active[0]
                _validate_result(cur, active_doc_id, selected_result_id)
                cur.execute(
                    'UPDATE c1_chat_thread_doc SET selected_result_id=%s'
                    ' WHERE thread_id=%s AND doc_id=%s',
                    (selected_result_id, thread_id, active_doc_id))
            if title is not None:
                title = str(title).strip()[:200]
                if not title:
                    raise BadRequest('会话名称不能为空')
                cur.execute('UPDATE c1_chat_thread SET title=%s WHERE id=%s',
                            (title, thread_id))
            conn.commit()
            return get_thread(thread_id, include_messages=False)
    finally:
        conn.close()


def add_message(thread_id, role, content_text, kind='text', payload=None,
                doc_id=None):
    if role not in ('user', 'assistant'):
        raise BadRequest('无效的消息角色')
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT project_id FROM c1_chat_thread WHERE id=%s',
                        (thread_id,))
            if not cur.rowcount:
                raise NotFound('会话不存在')
            project_id = cur.fetchone()[0]
            if doc_id is not None:
                _validate_doc(cur, project_id, doc_id)
                cur.execute(
                    'SELECT doc_id FROM c1_chat_thread_doc'
                    ' WHERE thread_id=%s AND doc_id=%s', (thread_id, doc_id))
                if not cur.rowcount:
                    raise BadRequest('资料尚未加入此会话')
            cur.execute(
                'INSERT INTO c1_chat_message'
                ' (thread_id, doc_id, role, content_text, kind, payload_json)'
                ' VALUES (%s,%s,%s,%s,%s,%s)',
                (thread_id, doc_id, role, str(content_text or '')[:2000000],
                 kind, json.dumps(payload, ensure_ascii=False)
                 if payload is not None else None))
            message_id = cur.lastrowid
            cur.execute('UPDATE c1_chat_thread SET updated_at=CURRENT_TIMESTAMP'
                        ' WHERE id=%s', (thread_id,))
            conn.commit()
            return message_id
    finally:
        conn.close()


def delete_thread(thread_id):
    conn = db.connect()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT id FROM c1_chat_thread WHERE id=%s', (thread_id,))
            if not cur.rowcount:
                raise NotFound('会话不存在')
            cur.execute('DELETE FROM c1_chat_message WHERE thread_id=%s',
                        (thread_id,))
            cur.execute('DELETE FROM c1_chat_thread_doc WHERE thread_id=%s',
                        (thread_id,))
            cur.execute('DELETE FROM c1_chat_thread WHERE id=%s', (thread_id,))
            conn.commit()
    finally:
        conn.close()
