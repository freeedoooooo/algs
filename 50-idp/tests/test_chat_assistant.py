import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient

from c1_structure import app
from c1_structure.agent import chat_assistant, llm
from c1_structure.store.errors import BadRequest


class Request:
    def __init__(self, body):
        self.body = body
        self.state = SimpleNamespace()

    async def json(self):
        return self.body


class ChatAssistantTests(unittest.TestCase):
    def test_document_command_requires_attachment(self):
        result = chat_assistant.reply('重新解析当前资料', use_model=False)
        self.assertEqual('needs_document', result['mode'])
        self.assertIn('添加附件', result['reply'])

    def test_general_message_uses_model_and_receives_limited_history(self):
        history = [{'role': 'user', 'content_text': '巡检表'},
                   {'role': 'assistant', 'content_text': '请说明字段'}]
        with mock.patch.object(chat_assistant.config, 'SMART_STUB', False), \
                mock.patch.object(chat_assistant.llm, 'call_json',
                                  return_value=({'reply': '需要设备名称和异常描述。'}, {})) as call:
            result = chat_assistant.reply('先帮我梳理需求', history, '巡检项目')
        self.assertEqual('general_chat', result['mode'])
        self.assertEqual('需要设备名称和异常描述。', result['reply'])
        prompt = call.call_args.args[0]
        self.assertIn('巡检表', prompt)
        self.assertIn('巡检项目', prompt)

    def test_stub_mode_has_deterministic_help_reply(self):
        with mock.patch.object(chat_assistant.config, 'SMART_STUB', True), \
                mock.patch.object(chat_assistant.llm, 'call_json') as call:
            result = chat_assistant.reply('这个工具怎么上传附件？')
        self.assertEqual('general_chat', result['mode'])
        self.assertIn('添加附件', result['reply'])
        call.assert_not_called()

    def test_model_failure_falls_back_without_exposing_prompt(self):
        with mock.patch.object(chat_assistant.llm, 'call_json',
                               side_effect=llm.LLLError('failed')):
            result = chat_assistant.reply('你好', use_model=True)
        self.assertIn('小文', result['reply'])

    def test_stream_reply_yields_model_chunks(self):
        with mock.patch.object(chat_assistant.config, 'SMART_STUB', False), \
                mock.patch.object(chat_assistant.llm, 'stream_text',
                               return_value=iter(['先确认', '字段。'])) as call:
            chunks = list(chat_assistant.reply_stream('帮我梳理需求'))
        self.assertEqual(['先确认', '字段。'], chunks)
        self.assertIn('直接输出回复正文', call.call_args.args[0])

    def test_stream_reply_falls_back_when_model_is_unavailable(self):
        with mock.patch.object(chat_assistant.config, 'SMART_STUB', False), \
                mock.patch.object(chat_assistant.llm, 'stream_text',
                               side_effect=llm.LLLError('failed')):
            chunks = list(chat_assistant.reply_stream('你好'))
        self.assertIn('小文', ''.join(chunks))

    def test_oversized_message_is_rejected(self):
        with self.assertRaises(ValueError):
            chat_assistant.reply('需' * 4001, use_model=False)


class ChatMessageApiTests(unittest.TestCase):
    def _chat(self, thread):
        return SimpleNamespace(
            create_thread=mock.Mock(return_value=thread),
            get_thread=mock.Mock(return_value=thread),
            add_message=mock.Mock(side_effect=[11, 12]))

    def test_first_text_message_creates_thread_and_saves_both_messages(self):
        thread = {'id': 9, 'project_id': 1, 'project_name': '默认项目',
                  'doc_id': None, 'title': '梳理需求', 'messages': []}
        chat = self._chat(thread)
        assistant = SimpleNamespace(reply=mock.Mock(return_value={
            'mode': 'general_chat', 'reply': '请补充字段。'}))
        with mock.patch.object(app, '_load', side_effect={
                'store.catalog.chat': chat,
                'agent.chat_assistant': assistant}.__getitem__), \
                mock.patch.object(app.config, 'SMART_STUB', True):
            result = asyncio.run(app.api_chat_message(Request({
                'project_id': 1, 'message': '我想提取巡检字段'})))
        chat.create_thread.assert_called_once_with(
            1, '我想提取巡检字段', None, None)
        self.assertEqual(['user', 'assistant'],
                         [call.args[1] for call in chat.add_message.call_args_list])
        self.assertEqual('请补充字段。', result['reply'])
        self.assertEqual(9, result['thread']['id'])

    def test_existing_text_thread_keeps_project_and_context(self):
        thread = {'id': 9, 'project_id': 1, 'project_name': '默认项目',
                  'doc_id': None, 'title': '梳理需求',
                  'messages': [{'role': 'user', 'content_text': '上一句'}]}
        chat = self._chat(thread)
        assistant = SimpleNamespace(reply=mock.Mock(return_value={
            'mode': 'general_chat', 'reply': '继续'}))
        with mock.patch.object(app, '_load', side_effect={
                'store.catalog.chat': chat,
                'agent.chat_assistant': assistant}.__getitem__):
            asyncio.run(app.api_chat_message(Request({
                'thread_id': 9, 'project_id': 1, 'message': '下一句'})))
        chat.create_thread.assert_not_called()
        self.assertEqual(thread['messages'], assistant.reply.call_args.args[1])

    def test_document_thread_accepts_general_text_without_changing_document(self):
        thread = {'id': 9, 'project_id': 1, 'doc_id': 27,
                  'documents': [{'doc_id': 27}], 'messages': []}
        chat = self._chat(thread)
        assistant = SimpleNamespace(reply=mock.Mock(return_value={
            'mode': 'general_chat', 'reply': '你好，可以继续描述需求。'}))
        with mock.patch.object(app, '_load', side_effect={
                'store.catalog.chat': chat,
                'agent.chat_assistant': assistant}.__getitem__):
            result = asyncio.run(app.api_chat_message(Request({
                'thread_id': 9, 'message': '你好'})))
        self.assertEqual('你好，可以继续描述需求。', result['reply'])
        self.assertEqual(2, chat.add_message.call_count)
        for call in chat.add_message.call_args_list:
            self.assertIsNone(call.args[5] if len(call.args) > 5 else None)

    def test_stream_endpoint_emits_meta_deltas_and_done(self):
        thread = {'id': 9, 'project_id': 1, 'project_name': '默认项目',
                  'doc_id': None, 'title': '梳理需求', 'messages': []}
        chat = self._chat(thread)
        assistant = SimpleNamespace(reply_stream=mock.Mock(
            return_value=iter(['请补充', '字段。'])))
        with mock.patch.object(app, '_load', side_effect={
                'store.catalog.chat': chat,
                'agent.chat_assistant': assistant}.__getitem__):
            response = TestClient(app.app).post(
                '/api/chat/message/stream',
                json={'project_id': 1, 'message': '帮我梳理需求'},
                headers={'X-Request-ID': 'req-stream-test'})
        self.assertEqual(200, response.status_code)
        self.assertIn('event: meta', response.text)
        self.assertIn('event: delta', response.text)
        self.assertIn('event: done', response.text)
        self.assertIn('req-stream-test', response.text)
        self.assertEqual(['user', 'assistant'],
                         [call.args[1] for call in chat.add_message.call_args_list])
        self.assertEqual('请补充字段。', chat.add_message.call_args_list[1].args[2])

    def test_foreign_project_cannot_send_to_existing_thread(self):
        thread = {'id': 9, 'project_id': 1, 'doc_id': None, 'messages': []}
        chat = self._chat(thread)
        with mock.patch.object(app, '_load', return_value=chat):
            with self.assertRaisesRegex(BadRequest, '不属于所选项目'):
                asyncio.run(app.api_chat_message(Request({
                    'thread_id': 9, 'project_id': 2, 'message': '你好'})))
        chat.add_message.assert_not_called()


if __name__ == '__main__':
    unittest.main()
