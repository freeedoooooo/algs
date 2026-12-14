"""无附件会话的通用交流与文档操作门禁。"""
import json
import logging
import re

from .. import config
from . import llm

logger = logging.getLogger(__name__)

_MAX_MESSAGE = 4000
_MAX_HISTORY_CHARS = 12000
_DOCUMENT_COMMAND = re.compile(
    r'(?:重新|再次|重新再|帮我|请|开始|执行|运行|进行).*(?:解析|抽取|提取|入库|映射|预演|预览)'
    r'|(?:查看|显示|打开).*(?:解析结果|抽取结果|处理结果|数据预览|入库回执|当前资料)'
    r'|(?:推荐|选择|切换|设置|指定).*(?:目标表|业务表)'
    r'|^(?:重新解析|重新抽取|查看结果|查看抽取结果|预览入库|确认入库|取消)$'
)
_HELP = (
    '我可以先帮你梳理文档类型、需要提取的字段、信息位置和目标业务表，'
    '也可以回答这个工具怎么使用。你可以直接用文字描述需求；需要读取文档内容时，'
    '再通过“添加附件”上传文件，我会在当前项目和当前会话中继续处理。'
)


def _history(messages):
    selected = []
    total = 0
    for message in reversed(messages or []):
        if message.get('role') not in ('user', 'assistant'):
            continue
        text = str(message.get('content_text') or '').strip()
        if not text:
            continue
        text = text[:1200]
        if total + len(text) > _MAX_HISTORY_CHARS:
            break
        selected.append({'role': message['role'], 'content': text})
        total += len(text)
    return list(reversed(selected))


def _prompt(message, messages, project_name):
    return (
        '你是企业级 IDP 智能文档助理“小文”。当前会话还没有关联任何文档。'
        '请用简洁、专业、亲切的中文回答用户，帮助澄清文档处理需求或说明产品用法。'
        '不要声称已经读取、解析、抽取、映射或写入了任何文档；不要编造文档内容、表名、字段或执行结果。'
        '涉及具体文档处理时，明确提示用户上传附件；不要自动创建业务表。'
        '只返回一个 JSON 对象：{"reply":"给用户的回复"}，不要输出 Markdown 代码块。\n'
        '当前项目：' + str(project_name or '未命名项目') + '\n'
        '近期对话：' + json.dumps(_history(messages), ensure_ascii=False) + '\n'
        '用户最新消息：' + message
    )


def _stream_prompt(message, messages, project_name):
    return (
        '你是企业级 IDP 智能文档助理“小文”。当前会话还没有关联任何文档。'
        '请用简洁、专业、亲切的中文直接回答用户，帮助澄清文档处理需求或说明产品用法。'
        '不要声称已经读取、解析、抽取、映射或写入了任何文档；不要编造文档内容、表名、字段或执行结果。'
        '涉及具体文档处理时，明确提示用户上传附件；不要自动创建业务表。'
        '直接输出回复正文，不要输出 Markdown 代码块，也不要解释你的内部过程。\n'
        '当前项目：' + str(project_name or '未命名项目') + '\n'
        '近期对话：' + json.dumps(_history(messages), ensure_ascii=False) + '\n'
        '用户最新消息：' + message
    )


def _fallback(message):
    if re.search(r'(你好|您好|在吗|hello|hi)', message, re.I):
        return '你好，我是小文。你可以直接描述想处理的文档和要提取的信息；需要读取文档时再添加附件即可。'
    if re.search(r'(怎么|如何|在哪|入口).*(上传|使用|开始|附件)', message):
        return '在聊天输入框点击“添加附件”选择文件，再补充处理要求后发送；也可以先从文字描述需求开始。'
    if re.search(r'(提取|抽取|字段|规则|巡检|发票|文档|入库|映射)', message):
        return '我先记下这个需求。为了读取真实内容并生成结果，请点击“添加附件”上传文档；上传后我会在当前会话中继续处理。'
    return _HELP


def reply(message, messages=None, project_name='', *, use_model=True):
    message = str(message or '').strip()
    if not message:
        raise ValueError('消息不能为空')
    if len(message) > _MAX_MESSAGE:
        raise ValueError('消息过长，请精简到 4000 字以内')
    if _DOCUMENT_COMMAND.search(message):
        return {
            'mode': 'needs_document',
            'reply': '当前会话还没有关联文档，暂时不能执行这个操作。请先点击“添加附件”上传文档，再继续处理。',
        }
    if use_model and not config.SMART_STUB:
        try:
            value, _meta = llm.call_json(
                _prompt(message, messages, project_name), {},
                spec={'prompt_version': 'chat_assistant_v1'})
            text = str(value.get('reply') or '').strip()
            if text:
                return {'mode': 'general_chat', 'reply': text[:4000]}
        except llm.LLLError as exc:
            logger.warning('event=chat_assistant_fallback error_type=%s',
                           type(exc).__name__)
    return {'mode': 'general_chat', 'reply': _fallback(message)}


def reply_stream(message, messages=None, project_name='', *, use_model=True):
    message = str(message or '').strip()
    if not message:
        raise ValueError('消息不能为空')
    if len(message) > _MAX_MESSAGE:
        raise ValueError('消息过长，请精简到 4000 字以内')
    if _DOCUMENT_COMMAND.search(message):
        yield '当前会话还没有关联文档，暂时不能执行这个操作。请先点击“添加附件”上传文档，再继续处理。'
        return
    emitted = False
    if use_model and not config.SMART_STUB:
        try:
            for chunk in llm.stream_text(
                    _stream_prompt(message, messages, project_name),
                    spec={'prompt_version': 'chat_assistant_stream_v1'}):
                if chunk:
                    emitted = True
                    yield chunk
            if emitted:
                return
        except llm.LLLError as exc:
            logger.warning('event=chat_assistant_stream_fallback error_type=%s emitted=%s',
                           type(exc).__name__, emitted)
    if emitted:
        yield '\n\n（模型连接中断，以上为已收到的部分回复。）'
        return
    yield _fallback(message)
