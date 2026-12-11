import unittest
from unittest.mock import patch

from c1_structure.store.catalog import chat, files, projects
from c1_structure.store.errors import BadRequest, Conflict, NotFound


class FakeCursor:
    def __init__(self):
        self.projects = {
            1: {'name': '默认项目', 'is_default': 1, 'description': None},
            2: {'name': '巡检专项', 'is_default': 0, 'description': None},
            3: {'name': '空项目', 'is_default': 0, 'description': None},
        }
        self.docs = {27: {'project_id': 1, 'state': 'ready'},
                     28: {'project_id': 1, 'state': 'ready'},
                     29: {'project_id': 2, 'state': 'ready'},
                     30: {'project_id': 1, 'state': 'ready'}}
        self.threads = {9: {'project_id': 1, 'title': '双资料会话'}}
        self.links = {(9, 27): {'selected_result_id': 55, 'is_active': True}}
        self.results = {(55, 27), (56, 27), (57, 28)}
        self.messages = []
        self.result = None
        self.rowcount = 0
        self.lastrowid = 100
        self.sql = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, args=None):
        args = args or ()
        self.sql.append((sql, args))
        self.result = None
        self.rowcount = 0
        if sql == 'SELECT id FROM c1_project WHERE id=%s':
            self.result = (args[0],) if args[0] in self.projects else None
        elif sql == 'SELECT is_default FROM c1_project WHERE id=%s':
            project = self.projects.get(args[0])
            self.result = (project['is_default'],) if project else None
        elif sql == 'SELECT id FROM c1_doc WHERE id=%s AND project_id=%s':
            doc = self.docs.get(args[0])
            self.result = (args[0],) if doc and doc['project_id'] == args[1] else None
        elif sql == 'SELECT id FROM c1_extract_result WHERE id=%s AND doc_id=%s':
            self.result = (args[0],) if tuple(args) in self.results else None
        elif sql == 'SELECT id FROM c1_chat_thread WHERE id=%s':
            self.result = (args[0],) if args[0] in self.threads else None
        elif sql == 'SELECT project_id FROM c1_chat_thread WHERE id=%s':
            thread = self.threads.get(args[0])
            self.result = (thread['project_id'],) if thread else None
        elif sql == 'SELECT doc_id FROM c1_chat_thread_doc WHERE thread_id=%s AND doc_id=%s':
            key = tuple(args)
            self.result = (key[1],) if key in self.links else None
        elif sql == 'SELECT selected_result_id FROM c1_chat_thread_doc WHERE thread_id=%s AND doc_id=%s':
            link = self.links.get(tuple(args))
            self.result = (link['selected_result_id'],) if link else None
        elif sql == ('SELECT doc_id, selected_result_id FROM c1_chat_thread_doc'
                     ' WHERE thread_id=%s AND is_active=1 LIMIT 1'):
            active = [(doc_id, link) for (thread_id, doc_id), link
                      in self.links.items()
                      if thread_id == args[0] and link['is_active']]
            if active:
                doc_id, link = active[0]
                self.result = (doc_id, link['selected_result_id'])
        elif sql == 'SELECT id FROM c1_doc WHERE project_id=%s LIMIT 1':
            found = next((doc_id for doc_id, doc in self.docs.items()
                          if doc['project_id'] == args[0]), None)
            self.result = (found,) if found is not None else None
        elif sql == 'SELECT id FROM c1_chat_thread WHERE project_id=%s LIMIT 1':
            found = next((thread_id for thread_id, thread in self.threads.items()
                          if thread['project_id'] == args[0]), None)
            self.result = (found,) if found is not None else None
        elif sql == 'SELECT id FROM c1_project WHERE name=%s AND id<>%s':
            found = next((project_id for project_id, project in self.projects.items()
                          if project['name'] == args[0] and project_id != args[1]), None)
            self.result = (found,) if found is not None else None
        elif sql == 'SELECT state FROM c1_doc WHERE id=%s':
            doc = self.docs.get(args[0])
            self.result = (doc['state'],) if doc else None
        elif sql.startswith('INSERT INTO c1_chat_thread '):
            self.lastrowid = 10
            self.threads[10] = {'project_id': args[0], 'title': args[1]}
        elif sql.startswith('INSERT INTO c1_chat_thread_doc'):
            link = {'selected_result_id': None, 'is_active': False}
            if 'selected_result_id' in sql:
                link['selected_result_id'] = args[2]
            if 'is_active' in sql:
                link['is_active'] = bool(args[3]) if len(args) > 3 else True
            self.links[tuple(args[:2])] = link
        elif sql.startswith('INSERT INTO c1_chat_message'):
            self.messages.append(tuple(args))
            self.lastrowid = len(self.messages)
        elif sql == 'UPDATE c1_chat_thread_doc SET is_active=0 WHERE thread_id=%s':
            for (thread_id, _), link in self.links.items():
                if thread_id == args[0]:
                    link['is_active'] = False
        elif sql == ('UPDATE c1_chat_thread_doc SET is_active=1'
                     ' WHERE thread_id=%s AND doc_id=%s'):
            self.links[tuple(args)]['is_active'] = True
        elif sql.startswith('UPDATE c1_chat_thread_doc SET selected_result_id='):
            self.links[tuple(args[-2:])]['selected_result_id'] = args[0]
        elif sql.startswith('UPDATE c1_chat_thread SET updated_at='):
            pass
        elif sql.startswith('UPDATE c1_chat_thread SET title='):
            self.threads[args[-1]]['title'] = args[0]
        elif sql == 'DELETE FROM c1_chat_message WHERE thread_id=%s':
            self.messages = [row for row in self.messages if row[0] != args[0]]
        elif sql == 'DELETE FROM c1_chat_thread_doc WHERE thread_id=%s':
            self.links = {key: value for key, value in self.links.items()
                          if key[0] != args[0]}
        elif sql == 'DELETE FROM c1_chat_thread_doc WHERE doc_id=%s':
            self.links = {key: value for key, value in self.links.items()
                          if key[1] != args[0]}
        elif sql == ('SELECT thread_id, is_active FROM c1_chat_thread_doc'
                     ' WHERE doc_id=%s'):
            self.result = [(key[0], link['is_active']) for key, link in self.links.items()
                           if key[1] == args[0]]
        elif sql.startswith('SELECT doc_id FROM c1_chat_thread_doc WHERE thread_id=%s ORDER BY'):
            found = sorted(key[1] for key in self.links if key[0] == args[0])
            self.result = (found[0],) if found else None
        elif sql == 'DELETE FROM c1_chat_thread WHERE id=%s':
            self.threads.pop(args[0], None)
        elif sql == 'DELETE FROM c1_doc WHERE id=%s':
            self.docs.pop(args[0], None)
        elif sql == 'DELETE FROM c1_project WHERE id=%s':
            self.projects.pop(args[0], None)
        elif sql == 'DELETE FROM c1_parse_artifact WHERE doc_id=%s':
            pass
        else:
            raise AssertionError('unexpected SQL: ' + sql)
        self.rowcount = int(self.result is not None)

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result or []


class FakeConnection:
    def __init__(self, cursor):
        self.cur = cursor
        self.closed = False

    def cursor(self):
        return self.cur

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        self.closed = True


class ChatMultiDocTests(unittest.TestCase):
    def setUp(self):
        self.cur = FakeCursor()
        self.conn = FakeConnection(self.cur)

    def active_doc(self, thread_id=9):
        return next(doc_id for (owner, doc_id), link in self.cur.links.items()
                    if owner == thread_id and link['is_active'])

    def test_create_thread_rejects_cross_project_doc_and_orphan_result(self):
        with patch.object(chat.db, 'connect', return_value=self.conn):
            with self.assertRaises(NotFound):
                chat.create_thread(1, doc_id=29)
            with self.assertRaises(BadRequest):
                chat.create_thread(1, selected_result_id=55)

    def test_create_and_attach_store_document_associations(self):
        with patch.object(chat.db, 'connect', return_value=self.conn), \
                patch.object(chat, 'get_thread', side_effect=lambda tid, **kwargs: {'id': tid}):
            chat.create_thread(1, doc_id=27, selected_result_id=55)
            self.assertEqual({'selected_result_id': 55, 'is_active': True},
                             self.cur.links[(10, 27)])
            self.assertEqual({'project_id': 1, 'title': '新对话'},
                             self.cur.threads[10])
            chat.attach_document(9, 28)
            self.assertEqual(28, self.active_doc())
            self.assertIsNone(self.cur.links[(9, 28)]['selected_result_id'])
            chat.attach_document(9, 27)
            chat.attach_document(9, 27)
            self.assertEqual(27, self.active_doc())
            self.assertEqual(55, self.cur.links[(9, 27)]['selected_result_id'])
            self.assertEqual(2, len([key for key in self.cur.links if key[0] == 9]))

    def test_switching_document_does_not_change_conversation_order(self):
        with patch.object(chat.db, 'connect', return_value=self.conn), \
                patch.object(chat, 'get_thread', side_effect=lambda tid, **kwargs: {'id': tid}):
            self.cur.sql.clear()
            chat.attach_document(9, 28)
            self.assertFalse(any(sql.startswith('UPDATE c1_chat_thread SET updated_at=')
                                 for sql, _ in self.cur.sql))
            chat.add_message(9, 'user', '新消息')
            self.assertTrue(any(sql.startswith('UPDATE c1_chat_thread SET updated_at=')
                                for sql, _ in self.cur.sql))

    def test_attachment_rejects_other_project(self):
        with patch.object(chat.db, 'connect', return_value=self.conn):
            with self.assertRaises(NotFound):
                chat.attach_document(9, 29)

    def test_result_selection_is_per_document(self):
        with patch.object(chat.db, 'connect', return_value=self.conn), \
                patch.object(chat, 'get_thread', side_effect=lambda tid, **kwargs: {'id': tid}):
            chat.attach_document(9, 28)
            chat.update_thread(9, doc_id=28, selected_result_id=57)
            chat.update_thread(9, doc_id=27)
        self.assertEqual(55, self.cur.links[(9, 27)]['selected_result_id'])
        self.assertEqual(57, self.cur.links[(9, 28)]['selected_result_id'])
        self.assertEqual(27, self.active_doc())
        self.assertEqual(sum(link['is_active'] for (thread_id, _), link
                             in self.cur.links.items() if thread_id == 9), 1)

    def test_update_clears_stale_selected_result_instead_of_raising(self):
        # 会话里存的 55 已被重新抽取清除（从结果集移除）：
        # 不显式传 id 时应清空引用，而非抛「抽取结果不属于当前资料」。
        self.cur.results.discard((55, 27))
        with patch.object(chat.db, 'connect', return_value=self.conn), \
                patch.object(chat, 'get_thread',
                             side_effect=lambda tid, **kwargs: {'id': tid}):
            chat.update_thread(9, doc_id=27)
        self.assertIsNone(self.cur.links[(9, 27)]['selected_result_id'])

    def test_update_rejects_unlinked_document_and_wrong_result(self):
        with patch.object(chat.db, 'connect', return_value=self.conn):
            with self.assertRaises(NotFound):
                chat.update_thread(9, doc_id=29)
            with self.assertRaises(BadRequest):
                chat.update_thread(9, doc_id=30)
            with self.assertRaises(BadRequest):
                chat.update_thread(9, selected_result_id=57)

    def test_message_ownership_requires_thread_link(self):
        with patch.object(chat.db, 'connect', return_value=self.conn):
            chat.add_message(9, 'user', '通用交流')
            self.assertIsNone(self.cur.messages[-1][1])
            with self.assertRaises(NotFound):
                chat.add_message(9, 'user', '不能归属其他资料', doc_id=29)
            with self.assertRaises(BadRequest):
                chat.add_message(9, 'user', '不能归属未加入资料', doc_id=30)

    def test_thread_delete_preserves_documents_and_results(self):
        with patch.object(chat.db, 'connect', return_value=self.conn):
            chat.add_message(9, 'user', '待删除消息')
            chat.delete_thread(9)
        self.assertNotIn(9, self.cur.threads)
        self.assertFalse(any(key[0] == 9 for key in self.cur.links))
        self.assertEqual([], self.cur.messages)
        self.assertIn(27, self.cur.docs)
        self.assertIn((55, 27), self.cur.results)
        self.assertTrue(self.conn.closed)

    def test_project_delete_safeguards(self):
        with patch.object(chat.db, 'connect', return_value=self.conn):
            for project_id, error in ((1, Conflict), (2, Conflict), (3, None)):
                if error:
                    with self.assertRaises(error):
                        projects.delete_project(project_id)
                else:
                    projects.delete_project(project_id)
        self.assertNotIn(3, self.cur.projects)
        self.assertEqual(1, len(self.cur.threads))

    def test_project_name_validation(self):
        with patch.object(chat.db, 'connect', return_value=self.conn):
            with self.assertRaises(BadRequest):
                projects.create_project('   ')
            with self.assertRaises(BadRequest):
                projects.create_project('x' * 101)
            with self.assertRaises(Conflict):
                projects.create_project('默认项目')


class DocumentDeleteChatCleanupTests(unittest.TestCase):
    def test_delete_active_document_selects_remaining_document(self):
        cur = FakeCursor()
        cur.docs[27]['state'] = 'empty'
        cur.links[(9, 28)] = {'selected_result_id': 57, 'is_active': False}
        conn = FakeConnection(cur)
        with patch.object(files.db, 'connect', return_value=conn), \
                patch.object(files, 'purge_document_results'), \
                patch('c1_structure.store.compute_layout_repo.delete_for_def'):
            files.delete_file(27)
        self.assertEqual((9, 28), next(key for key, link in cur.links.items()
                                       if link['is_active']))
        self.assertNotIn('doc_id', cur.threads[9])
        self.assertNotIn('selected_result_id', cur.threads[9])

    def test_delete_inactive_document_preserves_active_document(self):
        cur = FakeCursor()
        cur.docs[28]['state'] = 'empty'
        cur.links[(9, 28)] = {'selected_result_id': 57, 'is_active': False}
        conn = FakeConnection(cur)
        with patch.object(files.db, 'connect', return_value=conn), \
                patch.object(files, 'purge_document_results'), \
                patch('c1_structure.store.compute_layout_repo.delete_for_def'):
            files.delete_file(28)
        self.assertEqual({(9, 27)}, set(cur.links))
        self.assertTrue(cur.links[(9, 27)]['is_active'])

    def test_delete_last_document_leaves_general_thread_without_links(self):
        cur = FakeCursor()
        cur.docs[27]['state'] = 'empty'
        conn = FakeConnection(cur)
        with patch.object(files.db, 'connect', return_value=conn), \
                patch.object(files, 'purge_document_results'), \
                patch('c1_structure.store.compute_layout_repo.delete_for_def'):
            files.delete_file(27)
        self.assertEqual({}, cur.links)
        self.assertEqual(9, next(iter(cur.threads)))
        self.assertNotIn('doc_id', cur.threads[9])


if __name__ == '__main__':
    unittest.main()
