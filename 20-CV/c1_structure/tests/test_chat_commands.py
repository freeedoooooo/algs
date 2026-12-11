import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from c1_structure import app
from c1_structure.agent import chat_commands
from c1_structure.store.errors import BadRequest


def _context():
    return {
        'file_id': 27, 'file_name': 'inspection.pdf', 'state': 'to_load',
        'selected_result_id': 55,
        'results': [
            {'id': 55, 'rule_id': 7, 'rule_name': '设备巡检', 'status': 'ready'},
            {'id': 56, 'rule_id': 8, 'rule_name': '发票信息', 'status': 'ready'},
        ],
        'plan': {'status': 'ready', 'target': {'table': 'inspection_record',
                 'datasource_code': 'business'},
                 'mapping': {'fields': [{'name': '设备名称'}, {'name': '异常描述'}],
                             'field_map': {'设备名称': 'device_name',
                                           '异常描述': 'description'},
                             'write_mode': 'insert'}},
    }


class ChatCommandTests(unittest.TestCase):
    def test_common_commands_are_deterministic(self):
        context = _context()
        cases = {
            '重新抽取当前结果': ('reextract', {'result_id': 55}),
            '这个结果再跑一遍': ('reextract', {'result_id': 55}),
            '重新解析当前资料': ('reparse', {}),
            '测试重解析': ('reparse', {'test_mode': True}),
            '重新抽取结果2': ('reextract', {'result_id': 56}),
            '选择结果1': ('select_result', {'result_id': 55}),
            '预览当前结果入库': ('preview', {'result_id': 55}),
            '确认入库': ('load', {'result_id': 55}),
            '查看入库回执': ('show_receipts', {}),
            '查看抽取结果': ('show_results', {}),
            '查看结果2': ('select_result', {'result_id': 56}),
            '查看解析结果': ('show_parse', {}),
            '抽取 合并股东权益变动表 25年上半年的所有数据': (
                'extract_natural', {'prompt': '抽取 合并股东权益变动表 25年上半年的所有数据'}),
            '打开完整预览': ('open_preview', {}),
            '推荐目标表': ('plan', {'result_id': 55}),
            '目标表改为 inspection_record': ('set_target', {'target_table': 'inspection_record'}),
            '写入方式改为仅新增': ('update_mapping', {'write_mode': 'insert'}),
            '设备名称映射到 device_name': ('update_mapping', {
                'field_map': {'设备名称': 'device_name'}}),
        }
        for message, (name, expected) in cases.items():
            with self.subTest(message=message):
                action = chat_commands.interpret(message, context, use_model=False)
                self.assertEqual(name, action['action'])
                for key, value in expected.items():
                    self.assertEqual(value, action[key])

    def test_loaded_document_requires_test_mode_before_reparse(self):
        context = _context()
        context['state'] = 'loaded'
        action = chat_commands.interpret('重新解析', context, use_model=False)
        self.assertEqual('clarify', action['action'])
        self.assertIn('测试重解析', action['message'])
        self.assertEqual('reparse', chat_commands.interpret(
            '测试重解析', context, use_model=False)['action'])

    def test_target_change_can_switch_datasource(self):
        action = chat_commands.interpret(
            '业务库改为 reporting，目标表改为 invoice', _context(), use_model=False)
        self.assertEqual('set_target', action['action'])
        self.assertEqual('reporting', action['datasource_code'])
        self.assertEqual('invoice', action['target_table'])

    def test_only_selected_fields_are_kept(self):
        action = chat_commands.interpret(
            '只映射设备名称', _context(), use_model=False)
        self.assertEqual({'设备名称': 'device_name'}, action['field_map'])

    def test_ambiguous_result_asks_for_clarification(self):
        context = _context()
        context['selected_result_id'] = None
        action = chat_commands.interpret('重新抽取', context, use_model=False)
        self.assertEqual('clarify', action['action'])
        self.assertIn('结果编号', action['message'])

    def test_result_must_belong_to_current_document(self):
        with self.assertRaises(ValueError):
            chat_commands.validate_action(
                {'action': 'reextract', 'result_id': 999}, _context())

    def test_model_output_is_limited_to_whitelisted_actions(self):
        response = {'action': 'set_target', 'result_id': 56,
                    'target_table': 'invoice', 'confirmed': True}
        with mock.patch.object(chat_commands.llm, 'call_json',
                               return_value=(response, {})) as call:
            action = chat_commands.interpret('把它安排到发票表', _context())
        self.assertEqual('set_target', action['action'])
        self.assertNotIn('confirmed', action)
        call.assert_called_once()

    def test_model_cannot_execute_unknown_action(self):
        with mock.patch.object(chat_commands.llm, 'call_json',
                               return_value=({'action': 'drop_table'}, {})):
            action = chat_commands.interpret('随便做点什么', _context())
        self.assertEqual('clarify', action['action'])

    def test_mapping_columns_are_validated(self):
        with self.assertRaises(ValueError):
            chat_commands.validate_action(
                {'action': 'update_mapping', 'result_id': 55,
                 'field_map': {'设备名称': 'name; DROP TABLE x'}}, _context())

    def test_confirmation_explains_destructive_impact(self):
        info = chat_commands.confirmation(
            {'action': 'reparse', 'test_mode': False}, _context())
        self.assertIn('清空', info['summary'])
        info = chat_commands.confirmation(
            {'action': 'load', 'result_id': 55}, _context())
        self.assertIn('inspection_record', info['summary'])
        self.assertIn('2 个字段', info['summary'])


class _Request:
    def __init__(self, body):
        self.body = body

    async def json(self):
        return self.body


class ChatCommandApiTests(unittest.TestCase):
    def test_key_error_is_not_reported_as_platform_db_failure(self):
        with mock.patch.object(app.logger, 'exception'):
            response = asyncio.run(app.fallback_error_handler(
                None, KeyError('project_id')))
        self.assertEqual(500, response.status_code)
        self.assertIn('服务器内部错误', response.body.decode())

    def _modules(self, service):
        catalog = SimpleNamespace(
            get_file=mock.Mock(return_value={'name': 'inspection.pdf', 'state': 'to_load'}),
            list_extract_results=mock.Mock(return_value=_context()['results']))
        planner = SimpleNamespace(get_plan=mock.Mock(return_value=_context()['plan']))
        return {'store.catalog': catalog, 'store.load_planner': planner,
                'agent.chat_commands': chat_commands, 'service': service}

    def test_destructive_action_requires_confirmation_before_service_call(self):
        service = SimpleNamespace(reparse=mock.Mock())
        with mock.patch.object(app, '_load', side_effect=self._modules(service).__getitem__):
            result = asyncio.run(app.api_chat_execute(_Request({
                'file_id': 27, 'action': {'action': 'reparse'}, 'confirmed': False})))
        self.assertTrue(result['requires_confirmation'])
        service.reparse.assert_not_called()

    def test_confirmed_reparse_reuses_existing_service(self):
        service = SimpleNamespace(reparse=mock.Mock(return_value={'ok': True}))
        with mock.patch.object(app, '_load', side_effect=self._modules(service).__getitem__):
            result = asyncio.run(app.api_chat_execute(_Request({
                'file_id': 27, 'action': {'action': 'reparse'}, 'confirmed': True})))
        service.reparse.assert_called_once_with(27, test_mode=False)
        self.assertTrue(result['background'])

    def test_natural_extraction_reuses_background_service(self):
        automatic = SimpleNamespace(launch_existing=mock.Mock(return_value={'ok': True}))
        service = SimpleNamespace(reparse=mock.Mock())
        modules = self._modules(service)
        modules['auto_service'] = automatic
        prompt = '抽取 合并股东权益变动表 25年上半年的所有数据'
        with mock.patch.object(app, '_load', side_effect=modules.__getitem__):
            result = asyncio.run(app.api_chat_execute(_Request({
                'file_id': 27, 'action': {'action': 'extract_natural',
                                          'prompt': prompt}})))
        automatic.launch_existing.assert_called_once_with(
            27, {'description': prompt}, chat_thread_id=None)
        service.reparse.assert_not_called()
        self.assertTrue(result['background'])

    def test_natural_extraction_does_not_write_stale_selected_result(self):
        # 请求开始时选中的 #55 会在 launch_existing 里被清除（简化抽取：删旧写新），
        # 回写会话时必须复核，不能把失效 id 传给 update_thread。
        current = {'results': _context()['results']}
        catalog = SimpleNamespace(
            get_file=mock.Mock(return_value={'name': 'inspection.pdf',
                                             'state': 'to_review'}),
            list_extract_results=mock.Mock(
                side_effect=lambda doc_id: current['results']))

        def _launch(file_id, intent, chat_thread_id=None):
            current['results'] = []
            return {'ok': True}

        automatic = SimpleNamespace(launch_existing=mock.Mock(side_effect=_launch))
        chat_store = SimpleNamespace(add_message=mock.Mock(),
                                     update_thread=mock.Mock())
        modules = self._modules(SimpleNamespace())
        modules['store.catalog'] = catalog
        modules['auto_service'] = automatic
        modules['store.catalog.chat'] = chat_store
        prompt = '只抽取第一页的营业执照上的统一社会信用代码'
        with mock.patch.object(app, '_chat_thread', return_value={'id': 9}), \
                mock.patch.object(app, '_load', side_effect=modules.__getitem__):
            result = asyncio.run(app.api_chat_execute(_Request({
                'thread_id': 9, 'file_id': 27, 'selected_result_id': 55,
                'action': {'action': 'extract_natural', 'prompt': prompt}})))
        self.assertTrue(result['background'])
        automatic.launch_existing.assert_called_once_with(
            27, {'description': prompt}, chat_thread_id=9)
        self.assertEqual((9, 27, None), chat_store.update_thread.call_args.args)

    def test_execute_keeps_valid_selected_result(self):
        chat_store = SimpleNamespace(add_message=mock.Mock(),
                                     update_thread=mock.Mock())
        modules = self._modules(SimpleNamespace())
        modules['store.catalog.chat'] = chat_store
        with mock.patch.object(app, '_chat_thread', return_value={'id': 9}), \
                mock.patch.object(app, '_load', side_effect=modules.__getitem__):
            asyncio.run(app.api_chat_execute(_Request({
                'thread_id': 9, 'file_id': 27, 'selected_result_id': 55,
                'action': {'action': 'open_preview'}})))
        self.assertEqual((9, 27, 55), chat_store.update_thread.call_args.args)

    def test_live_result_id_drops_missing_result(self):
        catalog = SimpleNamespace(list_extract_results=mock.Mock(
            return_value=[{'id': 55}]))
        with mock.patch.object(app, '_load', return_value=catalog):
            self.assertEqual(55, app._live_result_id(27, 55))
            self.assertIsNone(app._live_result_id(27, 999))
            self.assertIsNone(app._live_result_id(27, None))

    def test_parse_and_preview_commands_are_read_only(self):
        service = SimpleNamespace(reparse=mock.Mock())
        with mock.patch.object(app, '_load', side_effect=self._modules(service).__getitem__):
            parse = asyncio.run(app.api_chat_execute(_Request({
                'file_id': 27, 'action': {'action': 'show_parse'}})))
            preview = asyncio.run(app.api_chat_execute(_Request({
                'file_id': 27, 'selected_result_id': 55,
                'action': {'action': 'open_preview'}})))
        self.assertTrue(parse['refresh']['parse'])
        self.assertEqual(55, preview['result_id'])
        service.reparse.assert_not_called()

    def test_execute_rejects_foreign_result(self):
        service = SimpleNamespace(run_extract=mock.Mock())
        with mock.patch.object(app, '_load', side_effect=self._modules(service).__getitem__):
            with self.assertRaises(BadRequest):
                asyncio.run(app.api_chat_execute(_Request({
                    'file_id': 27, 'action': {'action': 'reextract', 'result_id': 999},
                    'confirmed': True})))
        service.run_extract.assert_not_called()

    def test_user_message_is_saved_before_model_reply_with_history(self):
        events = []
        history = [{'role': 'user', 'content_text': '之前的设备问题'}]
        thread = {'id': 9, 'project_id': 1, 'project_name': '默认项目',
                  'messages': history}
        chat_store = SimpleNamespace(add_message=mock.Mock(
            side_effect=lambda *args: events.append(args)))
        assistant = SimpleNamespace(reply=mock.Mock(
            side_effect=lambda *args, **kwargs: events.append('reply') or
            {'reply': '你好', 'mode': 'general_chat'}))
        modules = {'store.catalog.chat': chat_store,
                   'agent.chat_assistant': assistant}
        with mock.patch.object(app, '_chat_thread', return_value=thread), \
                mock.patch.object(app, '_load', side_effect=modules.__getitem__):
            result = asyncio.run(app.api_chat_message(_Request({
                'thread_id': 9, 'project_id': 1, 'message': '你好'})))
        self.assertEqual(['user', 'reply', 'assistant'],
                         [events[0][1], events[1], events[2][1]])
        self.assertIs(history, assistant.reply.call_args.args[1])
        self.assertEqual('你好', result['reply'])

    def test_thread_persists_clarification_and_selected_result(self):
        chat_store = SimpleNamespace(
            get_thread=mock.Mock(return_value={'id': 9,
                'project_id': 1,
                'documents': [{'doc_id': 27, 'selected_result_id': 55,
                               'is_active': True}]}),
            update_thread=mock.Mock(), add_message=mock.Mock())
        modules = self._modules(SimpleNamespace())
        modules['store.catalog.chat'] = chat_store
        with mock.patch.object(app, '_load', side_effect=modules.__getitem__), \
                mock.patch.object(chat_commands, 'interpret',
                                  return_value={'action': 'clarify', 'message': '请说明结果编号'}):
            result = asyncio.run(app.api_chat_interpret(_Request({
                'thread_id': 9, 'file_id': 27, 'selected_result_id': 55,
                'message': '重新抽取'})))
        self.assertEqual(9, result['thread']['id'])
        self.assertEqual([
            mock.call(9, 'user', '重新抽取', 'text', None, 27),
            mock.call(9, 'assistant', '请说明结果编号', 'text', None, 27)],
            chat_store.add_message.call_args_list)
        self.assertEqual((9, 27, 55), chat_store.update_thread.call_args.args)

    def test_plan_update_merges_existing_mapping(self):
        planner = SimpleNamespace(
            get_intent=mock.Mock(return_value={'description': '巡检表'}),
            get_plan=mock.Mock(return_value=_context()['plan']),
            save_intent=mock.Mock(),
            plan_for_extract_result=mock.Mock(return_value={'status': 'ready'}))
        with mock.patch.object(app, '_load', return_value=planner):
            app._chat_plan(27, 55, {'action': 'update_mapping',
                                    'field_map': {'设备名称': 'name'}})
        saved = planner.save_intent.call_args.args[1]
        self.assertEqual({'设备名称': 'name', '异常描述': 'description'},
                         saved['field_map'])


class ChatThreadLoadingTests(unittest.TestCase):
    def test_validation_uses_summary_but_reply_loads_history(self):
        chat = SimpleNamespace(get_thread=mock.Mock(return_value={'id': 9}))
        with mock.patch.object(app, '_load', return_value=chat):
            app._chat_thread({'thread_id': 9})
            app._chat_thread({'thread_id': 9}, include_messages=True)
        self.assertEqual([
            mock.call(9, include_messages=False),
            mock.call(9, include_messages=True)],
            chat.get_thread.call_args_list)


class ChatUploadPersistenceTests(unittest.TestCase):
    def setUp(self):
        # 保存真实函数引用：_decode_upload_files 被 mock 后，需临时恢复以验证
        # 它确实给 ctx 补了 project_id（否则 mock 会掩盖线上 bug）。
        self.real_decode = app._decode_upload_files
        self.files = [{'file_id': 27, 'name': 'inspection.pdf',
                       'project_id': 1}]
        self.decoded = (['scratch/inspection.pdf'], self.files, 0)
        patches = [
            mock.patch.object(app.tempfile, 'mkdtemp', return_value='scratch'),
            mock.patch.object(app, '_decode_upload_files',
                              return_value=self.decoded),
            mock.patch.object(app.service, 'rmtree_retry'),
        ]
        self.temp = patches[0].start()
        self.decode = patches[1].start()
        self.cleanup = patches[2].start()
        for item in patches:
            self.addCleanup(item.stop)

    def test_upload_failure_cleans_scratch_directory(self):
        with mock.patch.object(app.service, 'launch',
                               side_effect=RuntimeError('平台库不可用')):
            with self.assertRaisesRegex(RuntimeError, '平台库不可用'):
                app._launch_upload(self.files, 1, {}, [])
        self.cleanup.assert_called_once_with('scratch')

    def test_auto_process_hands_exact_prompt_to_background_launch(self):
        prompt = '抽取 合并股东权益变动表 25年上半年的所有数据'
        thread = {'id': 9, 'project_id': 1}
        chat = SimpleNamespace(attach_document=mock.Mock(),
                               add_message=mock.Mock())
        automatic = SimpleNamespace(launch=mock.Mock(return_value={'ok': True}))
        modules = {'store.catalog.chat': chat, 'auto_service': automatic}
        with mock.patch.object(app, '_chat_thread', return_value=thread), \
                mock.patch.object(app, '_load', side_effect=modules.__getitem__):
            result = app._launch_auto_process(
                {'thread_id': 9, 'project_id': 1, 'files': self.files},
                {'description': prompt}, {}, [])
        self.assertIs(thread, result['thread'])
        self.assertEqual(prompt, automatic.launch.call_args.args[4]['description'])
        self.assertIn(prompt, chat.add_message.call_args.args[2])
        self.cleanup.assert_not_called()

    def test_decode_upload_files_injects_project_id_into_ctx(self):
        """真实 register_file 不返回 project_id，_decode_upload_files 必须补上。"""
        import base64
        raw = b'%PDF-1.4 ctx-project-test'
        files = [{'name': 'inspection.pdf',
                  'data': base64.b64encode(raw).decode('ascii')}]
        register_return = {'file_id': 27, 'sha256': 'abc', 'dedup': False}
        with mock.patch.object(app, '_decode_upload_files', self.real_decode), \
                mock.patch.object(app, '_required_project_id', return_value=1), \
                mock.patch.object(app.service, 'register_file',
                                  return_value=register_return), \
                mock.patch.object(app.tempfile, 'mkdtemp', return_value='scratch'), \
                mock.patch.object(app, 'open', mock.mock_open(), create=True):
            _paths, ctx, _extra = app._decode_upload_files(files, 'scratch', 1)
        self.assertEqual(1, ctx[0]['project_id'])
        self.assertEqual(27, ctx[0]['file_id'])

    def test_auto_process_with_matching_thread_project_launches(self):
        """带 thread_id 且项目一致时必须正常启动（回归会话11的400）。"""
        chat = SimpleNamespace(attach_document=mock.Mock(),
                               add_message=mock.Mock())
        automatic = SimpleNamespace(launch=mock.Mock(return_value={'ok': True}))
        modules = {'store.catalog.chat': chat, 'auto_service': automatic}
        with mock.patch.object(app, '_chat_thread', return_value={
                'id': 9, 'project_id': 1}), \
                mock.patch.object(app, '_load', side_effect=modules.__getitem__):
            app._launch_auto_process(
                {'thread_id': 9, 'project_id': 1, 'files': self.files},
                {'description': '抽取设备巡检表'}, {}, [])
        automatic.launch.assert_called_once()
        chat.attach_document.assert_called_once_with(9, 27)

    def test_auto_process_rejects_project_mismatch(self):
        automatic = SimpleNamespace(launch=mock.Mock())
        with mock.patch.object(app, '_chat_thread', return_value={
                'id': 9, 'project_id': 99}), \
                mock.patch.object(app, '_load', return_value=automatic):
            with self.assertRaisesRegex(BadRequest, '会话不属于所选项目'):
                app._launch_auto_process(
                    {'thread_id': 9, 'project_id': 1, 'files': self.files},
                    {'description': '抽取设备巡检表'}, {}, [])
        automatic.launch.assert_not_called()

    def test_auto_process_rejects_missing_thread_project_without_launch(self):
        automatic = SimpleNamespace(launch=mock.Mock())
        selected = self.files
        with mock.patch.object(app, '_chat_thread', return_value={'id': 9}), \
                mock.patch.object(app, '_load', return_value=automatic):
            with self.assertRaisesRegex(BadRequest, '会话项目信息缺失或无效'):
                app._launch_auto_process(
                    {'thread_id': 9, 'files': selected},
                    {'description': '抽取设备巡检表'}, {}, [])
        automatic.launch.assert_not_called()
        self.cleanup.assert_called_once_with('scratch')

    def test_successful_upload_keeps_scratch_for_background_parser(self):
        with mock.patch.object(app.service, 'launch',
                               return_value={'ok': True, 'file_id': 27}):
            result = app._launch_upload(self.files, 1, {}, [])
        self.assertEqual(27, result['file_id'])
        self.cleanup.assert_not_called()

    def test_auto_process_persists_attachment_before_background_launch(self):
        events = []
        chat = SimpleNamespace(
            attach_document=mock.Mock(side_effect=lambda *args: events.append('attach')),
            add_message=mock.Mock(side_effect=lambda *args, **kwargs: events.append('message')))
        automatic = SimpleNamespace(launch=mock.Mock(
            side_effect=lambda *args: events.append('launch') or {'ok': True}))
        modules = {'store.catalog.chat': chat, 'auto_service': automatic}
        self.decode.return_value = (self.decoded[0], self.files, 1)
        selected = self.files + [{'name': 'reference.pdf', 'data': '...'}]
        with mock.patch.object(app, '_chat_thread', return_value={
                'id': 9, 'project_id': 1}), \
                mock.patch.object(app, '_load', side_effect=modules.__getitem__):
            app._launch_auto_process(
                {'thread_id': 9, 'files': selected},
                {'description': '抽取设备巡检表'}, {}, [])
        self.assertEqual(['attach', 'message', 'launch'], events)
        chat.add_message.assert_called_once_with(
            9, 'user', '附件：inspection.pdf、reference.pdf\n抽取设备巡检表'
            '\n（仅处理首份资料，其余 1 份已忽略）', doc_id=27)
        self.cleanup.assert_not_called()


if __name__ == '__main__':
    unittest.main()
