"""Agent 模型公共层：QoderCN / Qoder Agent SDK + OpenAI 兼容端点 + 严格 JSON。

· PAT 只从 config 读取，不写库、不打印；
· 规则生成使用受限单轮查询，不允许文件或命令副作用；
· 缺配置显式抛 LLMUnconfigured，绝不静默降级；
· call_json 严格解析 + ≤2 次定点修复，llm 可注入供单测/Stub 使用。

模式由 C1_SMART_STUB=stub|live 控制（默认 stub）：
stub 时 call_json 不做网络调用，返回占位对象供联调、不烧 token；
live 时优先走 QoderCN / Qoder Agent SDK，未配置 PAT 时复用 C1_LLM_* OpenAI 兼容接口。
兼容旧值 1/0。
"""
import asyncio
import json
import logging
import queue
import re
import threading
import time
import urllib.error
import urllib.request

from .. import config
from ..logging_config import emit_event, text_fingerprint

logger = logging.getLogger(__name__)


class LLLError(Exception):
    """Agent LLM 层异常基类（类型化，便于 API 映射 HTTP 码）。"""


class LLMUnconfigured(LLLError):
    pass


class LLMTimeout(LLLError):
    pass


class LLMBadJSON(LLLError):
    pass


class LLMSchemaFail(LLLError):
    pass


def _strip_fence(text):
    text = str(text or '').strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text, flags=re.S)
    return text.strip()


def _load_qoder_sdk():
    module = ('qodercn_agent_sdk' if config.QODER_REGION == 'cn'
              else 'qoder_agent_sdk')
    try:
        return __import__(module)
    except ImportError as exc:
        raise LLMUnconfigured(
            '未安装 {}，请在项目环境执行 '
            'python -m pip install -r requirements.txt'.format(module)) from exc


def _sdk_failure(exc):
    name = type(exc).__name__
    code = getattr(exc, 'code', None)
    exit_code = getattr(exc, 'exit_code', None)
    stderr = str(getattr(exc, 'stderr', '') or '').lower()
    auth_codes = {'auth_not_configured',
                  'auth_access_token_env_var_not_configured',
                  'auth_service_account_env_var_not_configured'}
    if (code in auth_codes or exit_code == 41
            or ('token' in stderr and any(word in stderr for word in
                ('rejected', 'invalid', 'expired', 'not logged in')))):
        raise LLMUnconfigured(
            'Qoder Agent SDK 凭据无效或未配置（{}）'.format(name))
    if name in ('CLINotFoundError', 'CLIConnectionError',
                'ProtocolVersionMismatchError',
                'UnsupportedCliCapabilityError'):
        raise LLMUnconfigured(
            'Qoder Agent SDK 运行环境不可用（{}）'.format(name))
    if code == 10408 or name == 'ModelPolicyTimeoutError':
        raise LLMTimeout('Qoder Agent SDK 调用超时（{}）'.format(name))
    raise LLLError('Qoder Agent SDK 调用失败（{}）'.format(name))


def _provider(spec=None):
    spec = spec or {}
    if config.QODER_PERSONAL_ACCESS_TOKEN:
        provider = ('qodercn_agent_sdk' if config.QODER_REGION == 'cn'
                    else 'qoder_agent_sdk')
        return (provider,
                spec.get('model') or config.QODER_MODEL or 'account-default')
    model = spec.get('model') or config.LLM_MODEL
    if config.LLM_BASE_URL and config.LLM_API_KEY and model:
        return 'openai_compatible', model
    return None, (spec.get('model') or config.QODER_MODEL or model
                  or 'account-default')


def _usage_fields(usage):
    usage = usage if isinstance(usage, dict) else {}
    return {key: usage.get(key) for key in
            ('prompt_tokens', 'completion_tokens', 'total_tokens')
            if isinstance(usage.get(key), (int, float))}


def raw_call(prompt, spec=None):
    """单次受限模型查询，返回解析后的 dict（不修复、不校验）。"""
    spec = spec or {}
    provider, model = _provider(spec)
    if provider not in ('qoder_agent_sdk', 'qodercn_agent_sdk',
                        'openai_compatible'):
        raise LLMUnconfigured(
            'Agent 模型未配置：需设置 QODERCN_PERSONAL_ACCESS_TOKEN '
            '（或 QODER_PERSONAL_ACCESS_TOKEN），'
            '或完整配置 C1_LLM_BASE_URL / C1_LLM_API_KEY / C1_LLM_MODEL')
    started = time.monotonic()
    logger.info('event=llm_call_start provider=%s model=%s prompt_version=%s prompt_%s',
                provider, model, spec.get('prompt_version'),
                text_fingerprint(prompt))
    emit_event('info', 'llm', 'llm_call_start', '调用模型：{} / {}'.format(
        provider, model), provider=provider, model=model,
        prompt_version=spec.get('prompt_version'),
        prompt_fingerprint=text_fingerprint(prompt))
    try:
        if provider in ('qoder_agent_sdk', 'qodercn_agent_sdk'):
            result = _qoder_call(prompt, spec)
        else:
            result = _openai_call(prompt, spec)
    except LLLError as exc:
        emit_event('error', 'llm', 'llm_call_failed', '模型调用失败',
                   started=started, provider=provider, model=model,
                   error_type=type(exc).__name__)
        logger.error('event=llm_call_failed provider=%s model=%s error_type=%s elapsed_ms=%d',
                     provider, model, type(exc).__name__,
                     int((time.monotonic() - started) * 1000))
        raise
    except Exception as exc:
        emit_event('error', 'llm', 'llm_call_failed', '模型调用失败',
                   started=started, provider=provider, model=model,
                   error_type=type(exc).__name__)
        logger.error('event=llm_call_failed provider=%s model=%s error_type=%s elapsed_ms=%d',
                     provider, model, type(exc).__name__,
                     int((time.monotonic() - started) * 1000))
        raise
    logger.info('event=llm_call_complete provider=%s model=%s elapsed_ms=%d result_%s',
                provider, model, int((time.monotonic() - started) * 1000),
                text_fingerprint(result))
    emit_event('info', 'llm', 'llm_call_complete', '模型返回有效 JSON',
               started=started, provider=provider, model=model,
               result_keys=len(result) if isinstance(result, dict) else None)
    return result


def _qoder_options(spec, system_prompt):
    token = config.QODER_PERSONAL_ACCESS_TOKEN
    sdk = _load_qoder_sdk()
    model = spec.get('model') or config.QODER_MODEL or None
    options = {
        'auth': sdk.access_token(token),
        'system_prompt': system_prompt,
        'tools': [],
        'allowed_tools': [],
        'permission_mode': 'dontAsk',
        'max_turns': 1,
        'skills': [],
        'mcp_servers': {},
        'allowed_mcp_server_names': [],
        'strict_mcp_config': True,
        'setting_sources': [],
        'memory': {},
        'extra_args': {'reasoning-effort': config.QODER_REASONING_EFFORT},
    }
    if model:
        options['model'] = model
    if config.QODER_CLI_PATH:
        options['cli_path'] = config.QODER_CLI_PATH
    if config.QODER_TMP_DIR:
        options['env'] = {'TEMP': config.QODER_TMP_DIR,
                          'TMP': config.QODER_TMP_DIR}
    return sdk, options


def _qoder_call(prompt, spec):
    model = spec.get('model') or config.QODER_MODEL or None
    sdk, options = _qoder_options(
        spec, '你是规则生成器。只根据用户提示返回一个合法 JSON '
        '对象，不要解释，不要调用工具。')

    async def consume():
        stream = sdk.query(prompt=prompt,
                           options=sdk.QoderAgentOptions(**options))
        final_text = ''
        last_text = ''
        result_seen = False
        try:
            async for message in stream:
                if isinstance(message, sdk.AssistantMessage):
                    for block in message.content:
                        if isinstance(block, sdk.TextBlock):
                            last_text = block.text
                        elif isinstance(block, sdk.ToolUseBlock):
                            raise LLLError(
                                'Qoder Agent 尝试调用工具，规则生成已阻止')
                elif isinstance(message, sdk.ResultMessage):
                    result_seen = True
                    if message.subtype != 'success' or message.is_error:
                        code = getattr(message, 'error_code', None)
                        terminal = getattr(message, 'terminal_reason', '') or ''
                        errors = getattr(message, 'errors', None) or []
                        auth_error = any(
                            'access token' in str(item).lower()
                            and any(word in str(item).lower()
                                    for word in ('rejected', 'invalid', 'expired'))
                            for item in errors)
                        if (code == 105 or auth_error or terminal in (
                                'auth_payload_invalid', 'access_token_invalid')):
                            raise LLMUnconfigured(
                                'Qoder Agent 凭据已过期、无效或运行时不可用')
                        if code == 10408:
                            raise LLMTimeout('Qoder Agent 生成超时')
                        raise LLLError(
                            'Qoder Agent 生成失败（subtype={}, reason={}）'.format(
                                message.subtype, terminal or code))
                    final_text = message.result or last_text
                    usage = _usage_fields(getattr(message, 'usage', None))
                    emit_event('info', 'llm', 'llm_sdk_result',
                               'SDK 返回结果', model=model or 'account-default',
                               **usage)
                    logger.info('event=llm_sdk_result model=%s prompt_tokens=%s completion_tokens=%s total_tokens=%s response_%s',
                                model or 'account-default',
                                usage.get('prompt_tokens'),
                                usage.get('completion_tokens'),
                                usage.get('total_tokens'),
                                text_fingerprint(final_text))
            if not result_seen:
                raise LLLError('Qoder Agent 消息流结束但未返回结果')
            if not final_text:
                raise LLLError('Qoder Agent 未返回文本结果')
            return final_text
        finally:
            close = getattr(stream, 'aclose', None)
            if close is not None:
                await close()

    try:
        content = asyncio.run(asyncio.wait_for(
            consume(), timeout=config.QODER_TIMEOUT))
    except asyncio.TimeoutError as exc:
        raise LLMTimeout('Qoder Agent SDK 调用超时') from exc
    except (LLLError, LLMBadJSON):
        raise
    except Exception as exc:
        _sdk_failure(exc)
    try:
        return json.loads(_strip_fence(content))
    except ValueError:
        raise LLMBadJSON('Qoder Agent 返回的不是合法 JSON')


def _openai_call(prompt, spec):
    base = config.LLM_BASE_URL.rstrip('/')
    model = spec.get('model') or config.LLM_MODEL
    body = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': ('你是规则生成器。只根据用户提示返回一个合法 JSON '
                                           '对象，不要解释，不要调用工具。')},
            {'role': 'user', 'content': prompt},
        ],
        'temperature': spec.get('temperature', config.LLM_TEMPERATURE),
    }
    req = urllib.request.Request(
        base + '/chat/completions',
        data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
        headers={'Content-Type': 'application/json',
                 'Authorization': 'Bearer ' + config.LLM_API_KEY},
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise LLMUnconfigured(
                'OpenAI 兼容模型凭据无效或无权访问（HTTP {}）'.format(exc.code))
        raise LLLError('OpenAI 兼容模型调用失败（HTTP {}）'.format(exc.code))
    except (TimeoutError, urllib.error.URLError) as exc:
        reason = getattr(exc, 'reason', exc)
        if isinstance(reason, TimeoutError):
            raise LLMTimeout('OpenAI 兼容模型调用超时') from exc
        raise LLLError('OpenAI 兼容模型网络调用失败（{}）'.format(
            type(reason).__name__))
    except (ValueError, OSError) as exc:
        raise LLLError('OpenAI 兼容模型响应读取失败（{}）'.format(
            type(exc).__name__))
    try:
        content = payload['choices'][0]['message']['content']
    except (KeyError, IndexError, TypeError):
        raise LLLError('OpenAI 兼容模型响应缺少 choices[0].message.content')
    if not str(content or '').strip():
        raise LLLError('OpenAI 兼容模型未返回文本结果')
    usage = _usage_fields(payload.get('usage'))
    emit_event('info', 'llm', 'llm_http_result', 'HTTP 模型返回结果',
               model=model, **usage)
    logger.info('event=llm_http_result model=%s prompt_tokens=%s completion_tokens=%s total_tokens=%s response_%s',
                model, usage.get('prompt_tokens'), usage.get('completion_tokens'),
                usage.get('total_tokens'), text_fingerprint(content))
    try:
        return json.loads(_strip_fence(content))
    except ValueError:
        raise LLMBadJSON('OpenAI 兼容模型返回的不是合法 JSON')


def stream_text(prompt, spec=None):
    """流式返回模型文本；传输层只负责增量，不解析 JSON。"""
    spec = spec or {}
    provider, model = _provider(spec)
    if provider not in ('qoder_agent_sdk', 'qodercn_agent_sdk',
                        'openai_compatible'):
        raise LLMUnconfigured(
            'Agent 模型未配置：需设置 QODERCN_PERSONAL_ACCESS_TOKEN '
            '（或 QODER_PERSONAL_ACCESS_TOKEN），'
            '或完整配置 C1_LLM_BASE_URL / C1_LLM_API_KEY / C1_LLM_MODEL')
    started = time.monotonic()
    logger.info('event=llm_stream_start provider=%s model=%s prompt_version=%s prompt_%s',
                provider, model, spec.get('prompt_version'),
                text_fingerprint(prompt))
    emit_event('info', 'llm', 'llm_stream_start', '开始流式调用模型',
               provider=provider, model=model,
               prompt_version=spec.get('prompt_version'))
    chunks = 0
    try:
        source = (_qoder_stream_text(prompt, spec)
                  if provider in ('qoder_agent_sdk', 'qodercn_agent_sdk')
                  else _openai_stream_text(prompt, spec))
        for chunk in source:
            if chunk:
                chunks += 1
                yield chunk
        if not chunks:
            raise LLLError('模型未返回文本结果')
    except Exception as exc:
        logger.error('event=llm_stream_failed provider=%s model=%s chunks=%s error_type=%s elapsed_ms=%d',
                     provider, model, chunks, type(exc).__name__,
                     int((time.monotonic() - started) * 1000))
        emit_event('error', 'llm', 'llm_stream_failed', '流式模型调用失败',
                   provider=provider, model=model, chunks=chunks,
                   error_type=type(exc).__name__)
        raise
    logger.info('event=llm_stream_complete provider=%s model=%s chunks=%s elapsed_ms=%d',
                provider, model, chunks,
                int((time.monotonic() - started) * 1000))
    emit_event('info', 'llm', 'llm_stream_complete', '流式模型回复完成',
               provider=provider, model=model, chunks=chunks)


def _qoder_stream_text(prompt, spec):
    sdk, options = _qoder_options(
        spec, spec.get('system_prompt') or
        '你是企业级 IDP 智能文档助理“小文”。请用简洁、专业、亲切的中文直接回答用户，'
        '不要调用工具，不要声称已经执行用户没有确认的操作。')
    options['include_partial_messages'] = True
    events = queue.Queue()
    stream_event_type = getattr(sdk, 'StreamEvent', ())

    async def consume():
        stream = sdk.query(prompt=prompt,
                           options=sdk.QoderAgentOptions(**options))
        result_seen = False
        seen_text = False
        streamed_text = ''
        final_text = ''
        try:
            async for message in stream:
                if isinstance(message, sdk.AssistantMessage):
                    for block in message.content:
                        if isinstance(block, sdk.TextBlock) and block.text:
                            if not seen_text:
                                events.put(block.text)
                                streamed_text += block.text
                            seen_text = True
                        elif isinstance(block, sdk.ToolUseBlock):
                            raise LLLError('聊天模型尝试调用工具，已阻止')
                elif isinstance(message, stream_event_type):
                    event = message.event or {}
                    if event.get('type') == 'content_block_delta':
                        text = (event.get('delta') or {}).get('text')
                        if text:
                            seen_text = True
                            streamed_text += text
                            events.put(text)
                elif isinstance(message, sdk.ResultMessage):
                    result_seen = True
                    if message.subtype != 'success' or message.is_error:
                        code = getattr(message, 'error_code', None)
                        terminal = getattr(message, 'terminal_reason', '') or ''
                        if code == 105 or terminal in (
                                'auth_payload_invalid', 'access_token_invalid'):
                            raise LLMUnconfigured(
                                'Qoder Agent 凭据已过期、无效或运行时不可用')
                        if code == 10408:
                            raise LLMTimeout('Qoder Agent 生成超时')
                        raise LLLError(
                            'Qoder Agent 生成失败（subtype={}, reason={}）'.format(
                                message.subtype, terminal or code))
                    final_text = message.result or ''
                    if final_text and not seen_text:
                        events.put(final_text)
                    elif final_text and final_text.startswith(streamed_text):
                        suffix = final_text[len(streamed_text):]
                        if suffix:
                            events.put(suffix)
            if not result_seen:
                raise LLLError('Qoder Agent 消息流结束但未返回结果')
        finally:
            close = getattr(stream, 'aclose', None)
            if close is not None:
                await close()

    def produce():
        try:
            asyncio.run(asyncio.wait_for(
                consume(), timeout=config.QODER_TIMEOUT))
        except BaseException as exc:
            events.put(exc)
        finally:
            events.put(None)

    threading.Thread(target=produce, daemon=True).start()
    while True:
        item = events.get()
        if item is None:
            return
        if isinstance(item, BaseException):
            if isinstance(item, LLLError):
                raise item
            _sdk_failure(item)
        yield item


def _openai_stream_text(prompt, spec):
    base = config.LLM_BASE_URL.rstrip('/')
    model = spec.get('model') or config.LLM_MODEL
    body = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': spec.get('system_prompt') or
             '你是企业级 IDP 智能文档助理“小文”。请用简洁、专业、亲切的中文直接回答用户。'},
            {'role': 'user', 'content': prompt},
        ],
        'temperature': spec.get('temperature', config.LLM_TEMPERATURE),
        'stream': True,
    }
    req = urllib.request.Request(
        base + '/chat/completions',
        data=json.dumps(body, ensure_ascii=False).encode('utf-8'),
        headers={'Content-Type': 'application/json',
                 'Authorization': 'Bearer ' + config.LLM_API_KEY},
        method='POST')
    try:
        with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT) as resp:
            for raw in resp:
                line = raw.decode('utf-8').strip()
                if not line.startswith('data:'):
                    continue
                data = line[5:].strip()
                if data == '[DONE]':
                    break
                try:
                    payload = json.loads(data)
                    content = payload['choices'][0]['delta'].get('content')
                except (ValueError, KeyError, IndexError, TypeError):
                    continue
                if content:
                    yield content
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise LLMUnconfigured(
                'OpenAI 兼容模型凭据无效或无权访问（HTTP {}）'.format(exc.code))
        raise LLLError('OpenAI 兼容模型调用失败（HTTP {}）'.format(exc.code))
    except (TimeoutError, urllib.error.URLError) as exc:
        reason = getattr(exc, 'reason', exc)
        if isinstance(reason, TimeoutError):
            raise LLMTimeout('OpenAI 兼容模型调用超时') from exc
        raise LLLError('OpenAI 兼容模型网络调用失败（{}）'.format(
            type(reason).__name__))
    except (ValueError, OSError) as exc:
        raise LLLError('OpenAI 兼容模型响应读取失败（{}）'.format(
            type(exc).__name__))


def call_json(prompt, schema, *, llm=None, max_repair=2, spec=None,
              stub=None, stub_fields=None):
    """返回 (dict, meta)：严格 JSON 解析，失败时把报错回喂模型定点修复。

    llm 注入签名 llm(prompt, spec) -> dict；stub 注入签名 stub(prompt) -> dict。
    生产路径：SMART_STUB=True（stub）用占位，否则走 raw_call。
    """
    provider, model = _provider(spec)
    if stub is not None or (llm is None and config.SMART_STUB):
        provider, model = 'stub', 'stub'
    elif llm is not None:
        provider, model = 'injected', (spec or {}).get('model') or 'injected'
    meta = {'prompt_version': (spec or {}).get('prompt_version'),
            'provider': provider or 'qoder_agent_sdk',
            'model': model,
            'repairs': 0, 'stub': False}
    started = time.monotonic()
    logger.info('event=llm_json_start provider=%s model=%s prompt_version=%s prompt_%s',
                meta['provider'], meta['model'], meta['prompt_version'],
                text_fingerprint(prompt))
    emit_event('stage', 'llm', 'llm_json_start', '请求结构化 JSON',
               provider=meta['provider'], model=meta['model'],
               prompt_version=meta['prompt_version'])
    if stub is not None:
        meta['stub'] = True
        result = stub(prompt)
        logger.info('event=llm_json_complete provider=stub stub=true result_%s',
                    text_fingerprint(result))
        return result, meta
    if llm is None and config.SMART_STUB:
        # Stub 必须返回结构合法的占位 spec，供前端/API 联调走完整链路；
        # pipeline 留空（不取值），干跑标"全空字段"警告，不会误当可用规则。
        # target 跟随用户字段，保证前端填入编辑器的草稿与用户目标一致。
        targets = [str(f.get('target')) for f in (stub_fields or [])
                   if isinstance(f, dict) and f.get('target')] or ['_stub']
        meta['stub'] = True
        result = {'extraction_mode': 'complex',
                  'fields': [{'target': t, 'pipeline': []} for t in targets],
                  '_stub': True}
        logger.info('event=llm_json_complete provider=stub stub=true fields=%s',
                    len(targets))
        return result, meta

    # 修复是 call_json 的职责，与传输来源无关：注入的 llm 也走同一循环。
    transport = llm if llm is not None else raw_call
    current = prompt
    last_error = None
    for attempt in range(max_repair + 1):
        logger.debug('event=llm_json_attempt_start attempt=%s max_attempts=%s',
                     attempt + 1, max_repair + 1)
        try:
            obj = transport(current, spec or {})
        except LLMBadJSON as exc:
            last_error = exc
            logger.warning('event=llm_json_repair attempt=%s error_type=%s',
                           attempt + 1, type(exc).__name__)
            emit_event('warn', 'llm', 'llm_json_repair',
                       'JSON 解析失败，定点修复 {}/{}'.format(
                           attempt + 1, max_repair),
                       attempt=attempt + 1, error_type=type(exc).__name__)
            if attempt >= max_repair:
                break
            current = (prompt + '\n\n上次返回的不是合法 JSON：{}\n'
                       '请只返回合法 JSON，不要解释。'.format(exc))
            meta['repairs'] += 1
            continue
        if not isinstance(obj, dict):
            last_error = LLMBadJSON('Agent 模型返回的 JSON 顶层不是对象')
            logger.warning('event=llm_json_repair attempt=%s error_type=%s',
                           attempt + 1, type(last_error).__name__)
            if attempt >= max_repair:
                break
            current = (prompt + '\n\n上次返回的 JSON 顶层不是对象，'
                       '请返回一个 JSON 对象。')
            meta['repairs'] += 1
            continue
        logger.info('event=llm_json_complete provider=%s model=%s attempts=%s repairs=%s result_keys=%s result_%s elapsed_ms=%d',
                    meta['provider'], meta['model'], attempt + 1,
                    meta['repairs'], ','.join(sorted(obj)), text_fingerprint(obj),
                    int((time.monotonic() - started) * 1000))
        emit_event('info', 'llm', 'llm_json_complete', '结构化 JSON 已返回',
                   started=started, attempts=attempt + 1,
                   repairs=meta['repairs'], result_keys=len(obj))
        return obj, meta
    logger.error('event=llm_json_failed provider=%s model=%s attempts=%s repairs=%s error_type=%s elapsed_ms=%d',
                 meta['provider'], meta['model'], max_repair + 1,
                 meta['repairs'], type(last_error).__name__,
                 int((time.monotonic() - started) * 1000))
    emit_event('error', 'llm', 'llm_json_failed', '模型未能返回合法 JSON',
               started=started, attempts=max_repair + 1,
               repairs=meta['repairs'],
               error_type=type(last_error).__name__)
    raise last_error or LLMBadJSON('Agent 模型未能返回合法 JSON')
