"""
c1_structure/app.py — Web 工具入口（FastAPI + uvicorn）。只负责 HTTP 路由与请求校验；
运行引擎与共享运行状态（STATE/LOCK、task_batch）在 service.py。

启动：
    D:\\miniforge3\\envs\\paddle\\python.exe c1_structure/app.py
    浏览器打开 http://127.0.0.1:8765

路由（页面地址＝产品名词，与 web/ 文件一一对应）：
    GET  /              首页＝智能助理 chat（web/chat.html）
    GET  /chat          智能助理 chat 别名（兼容旧书签/深链）
    GET  /workbench     工作台（web/home.html，原首页迁至非根路径）
    GET  /sources       资料清单（唯一功能入口） · /parse 解析 · /extract 抽取规则
    GET  /preview       资料数据预览（preview.html，二级页）
    GET  /review        校验壳页 · /rules 入库映射 · /dashboard 数据看板
    GET  /healthz       健康检查
    POST /api/upload    上传解析（base64 JSON；单文件）
    GET  /api/status    处理进度
    GET  /parse-report   解析报告（重定向到最新资料的报告真实地址）
    /files/<file_id>/<path>   产物（DB BLOB，白名单，raw 403）
    /srcfiles/<file_id>       原件（c1_doc_file.content BLOB）
    /static/<path>      页面 css / js

模型：一条资料记录 = 一次运行（单文件，file_id 为唯一主键）；无 task 概念。
全部流程 API 收敛在 /api/sources/{file_id}/... 下；配置 API 见 /api/extract-rules
与 /api/load/*。存储契约：DB 唯一事实源，原件字节 c1_doc_file.content，
产物字节 c1_parse_artifact（file_id 粒度）；磁盘仅 tmp/ 运行期 scratch。
DB 不可用显式 503/failed，不降级。
审计/file:// 用 export_artifacts.py。解析逻辑在 pipeline/，报告在 parse_report/。
"""
import base64
import copy
import importlib
import json
import logging
import os
import re
import sys
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from fnmatch import fnmatch
from urllib.parse import unquote

from starlette.concurrency import run_in_threadpool

# ★ 零 IDE 配置的关键：内部模块一律以「包」方式加载。
# 静态分析器能直接解析包内相对导入（from .. import config），不需要标记
# Sources Root / extraPaths；同时下面四种启动方式都成立：
#   python app.py · python c1_structure/app.py · uvicorn app:app · uvicorn c1_structure.app:app
# 包名从目录名动态取，整个目录拷走改名也照样能跑。
ROOT = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(ROOT)
PKG = os.path.basename(ROOT)
for _p in (PARENT, ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _load(name):
    """以 <包名>.<name> 加载内部模块，保证包内相对导入始终有效。"""
    return importlib.import_module(PKG + '.' + name)


config = _load('config')  # 必须在 paddle 相关导入之前：设置模型源环境变量
logging_setup = _load('logging_config')
logging_setup.configure_logging()
logger = logging.getLogger(PKG + '.app')
params_mod = _load('params')  # 调试参数 schema / 校验（纯 Python，不碰模型）
service = _load('service')  # 运行引擎：STATE/LOCK、launch、task_batch
tasklog_mod = _load('tasklog')
from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import (HTMLResponse, JSONResponse, FileResponse,
                               RedirectResponse, PlainTextResponse, Response,
                               StreamingResponse)
from fastapi.staticfiles import StaticFiles


def _do_warmup(engines, log=None):
    """按清单预热模型并逐项打点；逐项独立，单项失败不影响其余槽位。"""
    log = log if log is not None else logger
    # 清单驱动：真实模型名取自 config，改档位后日志自动跟随，不会漂移。
    models = '{}+{}'.format(config.DET_MODEL, config.REC_MODEL)
    items = (
        # (可读名, 用途, 构造函数)
        ('OCR', '文字检测与识别', lambda: engines.ocr()),
        ('PPStructureV3_unwarp_on',
         '版面/表格/文字+方向分类+UVDoc矫正', lambda: engines.structure(True)),
        ('PPStructureV3_unwarp_off',
         '版面/表格/文字+无预处理', lambda: engines.structure(False)),
    )
    log.info('event=model_warmup_start count=%d', len(items))
    for idx, (name, role, _) in enumerate(items, 1):
        log.info('event=model_warmup_plan index=%d name=%s models=%s role=%s',
                 idx, name, models, role)
    total_started = time.perf_counter()
    failed = 0
    for name, _role, build in items:
        started = time.perf_counter()
        try:
            build()
        except Exception as exc:
            failed += 1
            log.warning('event=model_warmup_item name=%s status=failed '
                        'error_type=%s elapsed_ms=%d',
                        name, type(exc).__name__,
                        int((time.perf_counter() - started) * 1000))
        else:
            # 耗时行用 warning，方便在 info.log 里一眼看到。
            log.warning('event=model_warmup_item name=%s status=ok elapsed_ms=%d',
                        name, int((time.perf_counter() - started) * 1000))
    log.warning('event=model_warmup_complete total_ms=%d items=%d failed=%d',
                int((time.perf_counter() - total_started) * 1000), len(items), failed)


@asynccontextmanager
async def lifespan(_app):
    """
    默认后台预热模型（OCR + structure 两个 use_unwarp 槽位），避免首个
    模型请求等 20~40s。预热放进独立守护线程，lifespan 立即 yield →
    uvicorn 立刻 listen，首页 /healthz /上传页不等模型即可访问；
    预热未完成时到来的模型请求会阻塞在 engines 的锁上，等预热好的单例，
    不会重复构造（无并发冲突、无 OOM）。
    设 C1_STRUCTURE_WARMUP=0 可关闭，恢复纯懒加载（首次模型构造慢）。
    两种启动方式（app.py / uvicorn app:app）都生效。
    """
    try:
        _load('store.catalog').ensure_default_datasource()
    except Exception as exc:
        logger.warning('event=startup_default_datasource_failed error_type=%s',
                       type(exc).__name__)
    else:
        logger.info('event=startup_default_datasource_ready')
    if config.WARMUP_ON_START:
        engines = _load('pipeline.engines')

        # daemon=True：进程退出不等待预热，避免 shutdown 卡住；
        # engines 的锁保证线程安全，预热失败也不影响后续请求按需重试构造。
        threading.Thread(target=_do_warmup, args=(engines,),
                         name='model-warmup', daemon=True).start()
    logger.info('event=app_startup warmup=%s', config.WARMUP_ON_START)
    yield
    logger.info('event=app_shutdown')


app = FastAPI(title='结构化工具', version='0.1', lifespan=lifespan)
# 响应压缩（2026-11-21 性能轮）：报告 HTML 均值 530KB/最大 1.9MB、
# 记录 JSON ~150KB，远端访问下文本 1KB 起压可省 ~85% 传输。
app.add_middleware(GZipMiddleware, minimum_size=1024)

# ---- 错误分类：业务错误类型化（StoreError.code→HTTP），DB 故障 503，
# 编程错误 500（uvicorn 记 traceback）。不再把一切异常伪装成「平台库不可用」。----
store_errors = _load('store.errors')


@app.exception_handler(store_errors.StoreError)
async def store_error_handler(_request, exc):
    return JSONResponse({'ok': False, 'error': exc.msg}, status_code=exc.code)


@app.exception_handler(_load('agent.llm').LLLError)
async def agent_llm_error_handler(_request, exc):
    """Agent LLM 失败显式返回，不静默降级、不伪装成平台库故障。"""
    _agent_llm = _load('agent.llm')
    codes = {_agent_llm.LLMUnconfigured: 400,
             _agent_llm.LLMTimeout: 504,
             _agent_llm.LLMBadJSON: 502,
             _agent_llm.LLMSchemaFail: 422}
    code = codes.get(type(exc), 500)
    return JSONResponse({'ok': False, 'error': str(exc)}, status_code=code)


@app.exception_handler(Exception)
async def fallback_error_handler(_request, exc):
    import pymysql
    if isinstance(exc, (pymysql.MySQLError, OSError)):
        logger.error('平台库不可用：error_type=%s', type(exc).__name__)
        return JSONResponse({'ok': False, 'error': '平台库不可用'},
                            status_code=503)
    logger.exception('未处理请求异常：%s: %s', type(exc).__name__, exc)
    return JSONResponse({'ok': False, 'error': '服务器内部错误'},
                        status_code=500)


# ---- 产物白名单：页面只见预生成的自有标准视图 ----
# raw/（引擎原样）与旧 result.json 一律 403 —— 引擎结构不出适配层（防方案抄袭）。
_TOP_FILES = {config.PARSE_JSON,
              config.PARSE_REPORT_NAME, 'index.html'}
_IMAGE_SRCS = {'source' + e for e in config.IMAGE_EXTS}
_CSV_PATTERNS = ('table_*.csv', 'stitched_*.csv', 'p*_table_*.csv')


def _files_guard(rel):
    """白名单校验：None=放行，否则 HTTP 状态码。"""
    head = rel.split('/')[0]
    if head == 'raw' or rel == 'result.json':
        return 403
    check = rel
    if rel.startswith('test/'):
        check = rel[len('test/'):]
        if check.startswith('raw/') or check == 'result.json':
            return 403
    ok = (check in _TOP_FILES
          or (check.startswith('pages/')
              and check.endswith(('.png', '.webp')))
          or check in _IMAGE_SRCS
          or (check.endswith('.md') and '/' not in check)
          or any(fnmatch(check, p) for p in _CSV_PATTERNS))
    return None if ok else 404


def _blob_response(data, mime, sha, request):
    """BLOB 输出：ETag=sha256（内容变才变），If-None-Match 命中回 304。"""
    etag = '"{}"'.format(sha)
    if request.headers.get('if-none-match') == etag:
        return Response(status_code=304, headers={'ETag': etag})
    return Response(data, media_type=mime, headers={'ETag': etag})


@app.get('/files/{path:path}')
def files_db(path: str, request: Request):
    """/files/<file_id>/<产物相对路径>：白名单 + raw 403。"""
    norm = unquote(path).replace('\\', '/')
    parts = [p for p in norm.split('/') if p not in ('', '.')]
    if not parts or '..' in parts:
        return PlainTextResponse('403 Forbidden', status_code=403)
    if len(parts) < 2 or not parts[0].isdigit():
        return PlainTextResponse('404 Not Found', status_code=404)
    rel = '/'.join(parts[1:])
    code = _files_guard(rel)
    if code:
        msg = ('403 Forbidden（引擎原始层不对外）' if code == 403
               else '404 Not Found')
        return PlainTextResponse(msg, status_code=code)
    a = _load('store.artifact').get(int(parts[0]), rel)
    if a is None:
        return PlainTextResponse('404 Not Found', status_code=404)
    return _blob_response(a['data'], a['mime'], a['sha'], request)


@app.get('/srcfiles/{file_id:int}')
def srcfiles_db(file_id: int, request: Request, download: int = 0):
    """/srcfiles/<file_id>：原件字节（c1_doc_file.content）。
    用 id 不用名字——同名不同字节是两行，名字会撞。
    ?download=1 时加 Content-Disposition: attachment 触发下载。"""
    s = _load('store.catalog').get_file_content(file_id)
    if s is None:
        return PlainTextResponse('404 Not Found', status_code=404)
    mime = _load('store.artifact').mime_of(s['name'])
    if download:
        from urllib.parse import quote
        resp = _blob_response(s['data'], mime, s['sha'], request)
        resp.headers['Content-Disposition'] = (
                "attachment; filename*=UTF-8''" + quote(s['name']))
        return resp
    return _blob_response(s['data'], mime, s['sha'], request)


app.mount('/static', StaticFiles(directory=config.WEB_DIR), name='static')


@app.middleware('http')
async def no_cache(request, call_next):
    """本地调试工具：禁止浏览器启发式缓存。StaticFiles/FileResponse 带 ETag/
    Last-Modified，no-cache 让每次使用前先校验（未变 304、变了 200），
    避免「改了 css/js 或重启服务后页面仍是旧样式」——缓存发生在浏览器侧，重启服务无效。"""
    resp = await call_next(request)
    resp.headers['Cache-Control'] = 'no-cache'
    return resp


@app.middleware('http')
async def request_logging(request, call_next):
    incoming_id = request.headers.get('x-request-id', '')
    request_id = incoming_id if re.fullmatch(r'[A-Za-z0-9._-]{1,64}', incoming_id) \
        else uuid.uuid4().hex[:12]
    token = logging_setup.bind_request_id(request_id)
    request.state.request_id = request_id
    started = time.perf_counter()
    path = request.url.path
    is_static = path == '/static' or path.startswith('/static/')
    try:
        try:
            resp = await call_next(request)
        except Exception:
            if not is_static:
                logger.error(
                    'event=http_request method=%s path=%s status=500 duration_ms=%d',
                    request.method, path,
                    int((time.perf_counter() - started) * 1000))
            raise
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        if not is_static:
            level = logging.ERROR if resp.status_code >= 500 else \
                logging.WARNING if resp.status_code >= 400 else logging.INFO
            logger.log(
                level,
                'event=http_request method=%s path=%s status=%d duration_ms=%d',
                request.method, path, resp.status_code, elapsed_ms)
        resp.headers['X-Request-ID'] = request_id
        return resp
    finally:
        logging_setup.reset_request_id(token)


def asset(name):
    with open(os.path.join(config.WEB_DIR, name), 'r',
              encoding='utf-8') as f:
        return f.read()


@app.get('/', response_class=HTMLResponse)
def index():
    """首页：智能助理 chat 页面（原 /chat 提升为根路径）。"""
    return HTMLResponse(asset('chat.html'))


@app.get('/chat', response_class=HTMLResponse)
def chat_page():
    """智能助理 chat：兼容旧链接的别名，内容与首页一致。"""
    return HTMLResponse(asset('chat.html'))


@app.get('/workbench', response_class=HTMLResponse)
def workbench_page():
    """工作台：从根路径迁出的原首页（web/home.html）。"""
    return HTMLResponse(asset('home.html'))


@app.get('/parse', response_class=HTMLResponse)
def parse_page():
    return HTMLResponse(asset('parse.html'))


@app.get('/sources', response_class=HTMLResponse)
def sources_page():
    return HTMLResponse(asset('sources.html'))


@app.get('/process', response_class=HTMLResponse)
def process_page():
    return HTMLResponse(asset('process.html'))


@app.get('/preview', response_class=HTMLResponse)
def preview_page():
    return HTMLResponse(asset('preview.html'))


@app.get('/review', response_class=HTMLResponse)
def review_page():
    """校验壳页：自动化校验待实现；记录核对入口在任务的数据预览。"""
    return HTMLResponse(asset('review_home.html'))


@app.get('/extract', response_class=HTMLResponse)
def extract_page():
    return HTMLResponse(asset('extract.html'))


@app.get('/rules', response_class=HTMLResponse)
def rules_page():
    return HTMLResponse(asset('rules.html'))


@app.get('/governance', response_class=HTMLResponse)
def governance_page():
    """原始业务表数据治理与全链路血缘追踪，当前为待实现占位页。"""
    return HTMLResponse(asset('governance.html'))


@app.get('/compute', response_class=HTMLResponse)
def compute_page():
    """计算审计：指标→规则→框架 + 全链路追溯 + 复现校验。"""
    return HTMLResponse(asset('compute.html'))


@app.get('/dashboard', response_class=HTMLResponse)
def dashboard_page():
    """数据看板：分页查看业务表数据，按 record_id 跳预览做血缘回溯。"""
    return HTMLResponse(asset('dashboard.html'))


@app.get('/healthz')
def health():
    return {'ok': True, 'service': 'c1-structure',
            'running': service.STATE['running']}


@app.get('/api/params')
def api_params():
    """返回参数 schema（顺序=优先级）与当前默认值，上传页据此渲染面板。"""
    return {'schema': params_mod.public_schema(),
            'defaults': params_mod.defaults()}


def _dedup_name(name, used):
    """同一批里重名文件加 -2/-3 区分（scratch 内避免互相覆盖）。"""
    if name not in used:
        return name
    stem, e = os.path.splitext(name)
    k = 2
    while '{}-{}{}'.format(stem, k, e) in used:
        k += 1
    return '{}-{}{}'.format(stem, k, e)


async def _json_body(request):
    try:
        return await request.json()
    except Exception:
        raise store_errors.BadRequest('请求体不是合法 JSON')


def _reject_retired_load_keys(body):
    """P2c：上传不再携带入库目标。旧契约键显式 400（防旧浏览器缓存静默错行），
    目标改在 POST /api/sources/{id}/load 时选择。"""
    if any(k in body for k in ('mode', 'load_datasource_id', 'load_table_id')):
        raise store_errors.BadRequest(
            '上传不再携带入库目标，请在任务入库时选择')
    if 'rule_version_id' in body:
        raise store_errors.BadRequest(
            '上传不再选择抽取规则，请在「执行抽取」时选择')


def _required_project_id(value):
    try:
        project_id = int(value)
    except (TypeError, ValueError):
        raise store_errors.BadRequest('上传资料前必须选择项目')
    if project_id <= 0 or _load('store.catalog').get_project(project_id) is None:
        raise store_errors.NotFound('项目不存在')
    return project_id


def _decode_upload_files(files, in_dir, project_id=None):
    project_id = _required_project_id(project_id)
    if not files:
        raise store_errors.BadRequest('未收到文件')
    extra_n = max(0, len(files) - 1)
    files = files[:1]
    paths, used, ctx = [], set(), []
    for item in files:
        name = service.safe_name(item.get('name', ''))
        ext = os.path.splitext(name)[1].lower()
        if ext not in config.ALLOWED_EXTS:
            raise store_errors.BadRequest('不支持的格式：{}'.format(ext))
        name = _dedup_name(name, used)
        used.add(name)
        try:
            data = base64.b64decode(str(item.get('data', '')).split(',')[-1])
        except Exception:
            raise store_errors.BadRequest('{} 的 base64 数据无效'.format(name))
        if len(data) > config.MAX_FILE_MB * 1024 * 1024:
            raise store_errors.BadRequest(
                '{} 超过 {}MB'.format(name, config.MAX_FILE_MB))
        path = os.path.join(in_dir, name)
        with open(path, 'wb') as f:
            f.write(data)
        paths.append(path)
        info = service.register_file(name, data, project_id=project_id)
        ctx.append(dict(info, name=name, path=path, project_id=project_id))
    return paths, ctx, extra_n


def _launch_upload(files, project_id, params, warns):
    in_dir = tempfile.mkdtemp(prefix='in_', dir=config.TMP_INPUT)
    launched = False
    try:
        paths, ctx, extra_n = _decode_upload_files(
            files, in_dir, project_id=project_id)
        if extra_n:
            warns.insert(0, '一次只解析一个文件，已忽略另外 {} 个文件'.format(extra_n))
        result = service.launch(paths, params, warns, ctx)
        launched = True
        return result
    finally:
        if not launched:
            service.rmtree_retry(in_dir)


@app.post('/api/upload')
async def upload(request: Request):
    if service.STATE['running']:
        return JSONResponse(
            {'ok': False, 'error': '已有任务正在处理，请等待其完成'},
            status_code=409)
    body = await _json_body(request)
    _reject_retired_load_keys(body)
    files = body.get('files') or []
    params, warns = params_mod.normalize(body.get('params'))
    return await run_in_threadpool(
        _launch_upload, files, body.get('project_id'), params, warns)


def _launch_auto_process(body, intent, params, warns):
    in_dir = tempfile.mkdtemp(prefix='in_', dir=config.TMP_INPUT)
    launched = False
    try:
        paths, ctx, extra_n = _decode_upload_files(
            body.get('files') or [], in_dir, project_id=body.get('project_id'))
        thread = _chat_thread({'thread_id': body.get('thread_id')}) if body.get('thread_id') else None
        if thread:
            try:
                thread_project_id = int(thread['project_id'])
                file_project_id = int(ctx[0]['project_id'])
            except (KeyError, TypeError, ValueError):
                raise store_errors.BadRequest('会话项目信息缺失或无效，请刷新后重试')
            if thread_project_id != file_project_id:
                raise store_errors.BadRequest('会话不属于所选项目')
        if extra_n:
            warns.insert(0, '一次只解析一个文件，已忽略另外 {} 个文件'.format(extra_n))
        if thread:
            chat = _load('store.catalog.chat')
            chat.attach_document(thread['id'], ctx[0]['file_id'])
            description = str(intent.get('description') or intent.get('prompt') or '').strip()
            names = [service.safe_name(item.get('name')) for item in
                     (body.get('files') or [])]
            attachment_text = '附件：{}\n{}'.format('、'.join(names), description)
            if extra_n:
                attachment_text += '\n（仅处理首份资料，其余 {} 份已忽略）'.format(extra_n)
            chat.add_message(thread['id'], 'user', attachment_text,
                             doc_id=ctx[0]['file_id'])
        result = _load('auto_service').launch(
            paths, params, warns, ctx, intent)
        result['thread'] = thread
        launched = True
        return result
    finally:
        if not launched:
            service.rmtree_retry(in_dir)


@app.post('/api/auto/process')
async def auto_process(request: Request):
    """上传 + 自然语言意图 → 解析、规则生成、抽取、表推荐/映射、自动入库。"""
    if service.STATE['running']:
        return JSONResponse(
            {'ok': False, 'error': '已有任务正在处理，请等待其完成'},
            status_code=409)
    body = await _json_body(request)
    _reject_retired_load_keys(body)
    intent = body.get('intent') or {}
    if not isinstance(intent, dict):
        raise store_errors.BadRequest('intent 须为 JSON 对象')
    if not intent.get('description') and body.get('description'):
        intent = dict(intent, description=body.get('description'))
    if not intent.get('target_table') and body.get('target_table'):
        intent = dict(intent, target_table=body.get('target_table'))
    if intent.get('datasource_id') is None and body.get('datasource_id') is not None:
        intent = dict(intent, datasource_id=body.get('datasource_id'))
    if not str(intent.get('description') or intent.get('prompt') or '').strip():
        raise store_errors.BadRequest('自动处理需要自然语言描述')
    params, warns = params_mod.normalize(body.get('params'))
    return await run_in_threadpool(_launch_auto_process, body, intent, params, warns)


@app.get('/api/status')
async def status():
    with service.LOCK:
        return dict(service.STATE)


_LOG_LEVEL_FILES = {
    'info': 'LOG_INFO_FILE', 'warn': 'LOG_WARN_FILE', 'error': 'LOG_ERROR_FILE',
}


@app.get('/api/logs')
def api_logs(request: Request):
    """下载按级别分流的日志；默认 info（含全部级别，兼容既有前端）。"""
    level = (request.query_params.get('level') or 'info').lower()
    attr = _LOG_LEVEL_FILES.get(level)
    if attr is None:
        return JSONResponse({'ok': False, 'error': '未知日志级别'}, status_code=400)
    try:
        with open(getattr(config, attr), 'rb') as f:
            content = f.read()
    except FileNotFoundError:
        return JSONResponse({'ok': False, 'error': '暂无日志'}, status_code=404)
    return Response(content, media_type='text/plain; charset=utf-8',
                    headers={'Content-Disposition':
                             'attachment; filename="{}.log"'.format(level)})


@app.get('/parse-report')
def parse_report():
    """解析报告：重定向到最新资料的 解析报告.html 真实地址。
    报告内资源全是相对路径，必须落在该资料的 URL 下才能解析；
    file:// 直开用 export_artifacts.py 按需导出。"""
    from urllib.parse import quote
    fid = _load('store.artifact').latest_file_with(config.PARSE_REPORT_NAME)
    if fid is not None:
        return RedirectResponse('/files/{}/{}'.format(
            fid, quote(config.PARSE_REPORT_NAME, safe='')))
    return HTMLResponse(
        '<h3>还没有解析报告</h3><p><a href="/workbench">返回工作台</a>先上传文件发起解析。</p>')


# ---- 数据链路 API（P0：资料库 / 抽取规则 / 任务 / 预生成内容读取）----
# 全部经 catalog / content / artifact repo 查 DB。错误分类归异常处理器：
# StoreError→对应码，DB 故障→503，编程错误→500。任务以 task id 为键；
# 资料/产物/记录/回执一律以 file_id 为键（一资料=一次运行）。


@app.get('/api/projects')
def api_projects():
    return {'items': _load('store.catalog').list_projects()}


@app.post('/api/projects')
async def api_project_add(request: Request):
    body = await _json_body(request)
    project_id = _load('store.catalog').create_project(
        body.get('name'), body.get('description'))
    return {'ok': True, 'id': project_id}


@app.patch('/api/projects/order')
async def api_project_order(request: Request):
    body = await _json_body(request)
    _load('store.catalog').reorder_projects(body.get('project_ids'))
    return {'ok': True}


@app.patch('/api/projects/{project_id}')
async def api_project_update(project_id: int, request: Request):
    body = await _json_body(request)
    project = await run_in_threadpool(
        _load('store.catalog').update_project, project_id,
        body.get('name'), body.get('description'))
    return {'ok': True, 'project': project}


@app.delete('/api/projects/{project_id}')
async def api_project_delete(project_id: int):
    await run_in_threadpool(_load('store.catalog').delete_project, project_id)
    return {'ok': True}


@app.get('/api/sources')
def api_sources(q: str = None, kind: str = None, tag: str = None,
                state: str = None, page: int = 1, size: int = 20,
                project_id: int = None):
    return _load('store.catalog').list_files(
        q, kind, tag, page, per_page=max(1, min(size, 200)), state=state,
        project_id=project_id)


@app.post('/api/sources')
async def api_sources_add(request: Request):
    """只登记不解析（资料页上传）。哈希命中回已有 id。"""
    body = await _json_body(request)
    name = service.safe_name(body.get('name', ''))
    ext = os.path.splitext(name)[1].lower()
    if ext not in config.ALLOWED_EXTS:
        return JSONResponse({'ok': False, 'error': '不支持的格式：{}'.format(ext)},
                            status_code=400)
    try:
        data = base64.b64decode(str(body.get('data', '')).split(',')[-1])
    except Exception:
        return JSONResponse({'ok': False, 'error': 'base64 数据无效'},
                            status_code=400)
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        return JSONResponse(
            {'ok': False, 'error': '{} 超过 {}MB'.format(name, config.MAX_FILE_MB)},
            status_code=400)
    info = service.register_file(
        name, data, project_id=_required_project_id(body.get('project_id')))
    return {'ok': True, 'id': info['file_id'], 'dedup': info['dedup']}


@app.delete('/api/sources/{file_id}')
def api_sources_del(file_id: int):
    _load('store.catalog').delete_file(file_id)
    return {'ok': True}


@app.get('/api/sources/{file_id}/pipeline')
def api_sources_pipeline(file_id: int):
    """资料流程追踪：解析产物、全部抽取结果及独立入库绑定。"""
    catalog = _load('store.catalog')
    f = catalog.get_file(file_id)
    if f is None:
        raise store_errors.NotFound('资料文件不存在')
    content_db = _load('store.content_db')
    arts = [a['name'] for a in _load('store.artifact').list(file_id)]
    results = []
    for result in catalog.list_extract_results(file_id):
        gate = content_db.gate_counts(result['id'])
        binding = catalog.get_binding(extract_result_id=result['id'])
        results.append({
            'extract_result_id': result['id'], 'rule_id': result['rule_id'],
            'rule_name': result['rule_name'], 'status': result['status'],
            'rule_snapshot_json': result.get('rule_snapshot_json'),
            'record_count': result['record_count'], 'error': result['error'],
            'review_counts': {k: gate[k] for k in
                              ('confirmed', 'edited', 'rejected', 'pending')},
            'load_binding': binding,
        })
    return {'ok': True, 'file': f,
            'pipeline': {'file_id': file_id, 'state': f['state'],
                         'parse_params': f.get('params_json') or {},
                         'parse_schema': params_mod.public_schema(),
                         'parse_artifacts': arts, 'results': results}}


@app.get('/api/sources/{file_id}/stage-results')
def api_sources_stage_results(file_id: int):
    """聊天阶段卡片：解析摘要与全部抽取结果摘要。"""
    _file_or_404(file_id)
    summary = _load('stage_summary')
    content = _load('store.content')
    content_db = _load('store.content_db')
    catalog = _load('store.catalog')
    artifacts = [a['name'] for a in _load('store.artifact').list(file_id)]
    extracts = []
    for result in catalog.list_extract_results(file_id):
        item = summary.extract_summary(content_db.get_records(result['id']))
        item.update(extract_result_id=result['id'], rule_id=result['rule_id'],
                    rule_name=result['rule_name'], status=result['status'],
                    plan=_load('store.load_planner').get_plan(result['id']),
                    binding=catalog.get_binding(extract_result_id=result['id']))
        extracts.append(item)
    return {'ok': True,
            'parse': summary.parse_summary(content.get_extract(file_id), artifacts),
            'extract': extracts}


@app.get('/api/extract-rules')
def api_rules():
    return {'items': _load('store.catalog').list_rules()}


@app.post('/api/extract-rules')
async def api_rules_add(request: Request):
    body = await _json_body(request)
    rule_id = _load('store.catalog').create_rule(
        body.get('name'), body.get('description'),
        body.get('output_schema_json'),
        body.get('extraction_spec_json'),
        reference_doc_ids_json=body.get('reference_doc_ids_json'),
        validation_report_json=body.get('validation_report_json'),
        flow_explanation=body.get('flow_explanation'))
    return {'ok': True, 'rule_id': rule_id}


@app.get('/api/extract-rules/{rule_id}')
def api_rule_get(rule_id: int):
    rule = _load('store.catalog').get_rule(rule_id)
    if rule is None:
        raise store_errors.NotFound('抽取规则不存在')
    return rule


@app.patch('/api/extract-rules/{rule_id}')
async def api_rule_patch(rule_id: int, request: Request):
    body = await _json_body(request)
    _load('store.catalog').update_rule(
        rule_id, name=body.get('name'),
        description=body.get('description'),
        output_schema_json=body.get('output_schema_json'),
        extraction_spec_json=body.get('extraction_spec_json'),
        reference_doc_ids_json=body.get('reference_doc_ids_json'),
        validation_report_json=body.get('validation_report_json'),
        flow_explanation=body.get('flow_explanation') if 'flow_explanation' in body else None)
    return {'ok': True}


@app.delete('/api/extract-rules/{rule_id}')
def api_rule_del(rule_id: int):
    _load('store.catalog').delete_rule(rule_id)
    return {'ok': True}


@app.post('/api/extract-rules/generalize')
async def api_rule_generalize(request: Request):
    """人工泛化入口：把规则里的物理地址 source_id/source_ids 改成语义 match。

    需要一份样本文档（doc_id）来提取表名上下文；转换是纯函数，不改库，
    返回泛化后的 spec 与逐条说明，由前端展示并让用户确认后再保存。
    """
    from .agent import rule_plan
    body = await _json_body(request)
    spec = body.get('spec')
    doc_id = body.get('doc_id')
    if not isinstance(spec, dict):
        raise store_errors.BadRequest('spec 须为 JSON 对象')
    if doc_id is None:
        raise store_errors.BadRequest('请指定用于提取表名的样本文档 doc_id')
    doc = _load('store.content').get_extract(int(doc_id))
    if not doc:
        raise store_errors.NotFound('样本文档不存在')
    work = copy.deepcopy(spec)
    repairs = rule_plan.generalize_source_ids(work, doc)
    return {'ok': True, 'spec': work, 'repairs': repairs}


# ---- Agent 规则生成（P0）----
# ---- 智能助手命令：模型只解析动作，执行复用现有服务并再次校验 ----
def _chat_thread(body, create=False, include_messages=False):
    if body.get('thread_id') is None and not create:
        return None
    chat = _load('store.catalog.chat')
    thread_id = body.get('thread_id')
    if thread_id is None:
        if not create:
            return None
        thread = chat.create_thread(
            body.get('project_id'), body.get('title') or '新对话',
            body.get('file_id'), body.get('selected_result_id'))
        return thread
    try:
        thread_id = int(thread_id)
    except (TypeError, ValueError):
        raise store_errors.BadRequest('会话编号无效')
    thread = chat.get_thread(thread_id, include_messages=include_messages)
    if body.get('file_id') is not None:
        doc_id = int(body['file_id'])
        linked = {int(item['doc_id']) for item in thread.get('documents') or []}
        if doc_id not in linked:
            raise store_errors.BadRequest('资料不属于该会话')
    return thread


def _save_chat_message(thread, role, text, kind='text', payload=None,
                       doc_id=None):
    if not thread:
        return
    _load('store.catalog.chat').add_message(
        thread['id'], role, text, kind, payload, doc_id)


async def _save_chat_message_async(thread, role, text, kind='text', payload=None,
                                   doc_id=None):
    await run_in_threadpool(_save_chat_message, thread, role, text, kind,
                            payload, doc_id)


@app.get('/api/chat/threads')
async def api_chat_threads(request: Request):
    project_id = request.query_params.get('project_id')
    if project_id is not None:
        try:
            project_id = int(project_id)
        except ValueError:
            raise store_errors.BadRequest('项目编号无效')
    return {'ok': True, 'items': await run_in_threadpool(
        _load('store.catalog.chat').list_threads, project_id,
        request.query_params.get('limit') or 200,
        request.query_params.get('offset') or 0)}


@app.post('/api/chat/threads')
async def api_chat_thread_create(request: Request):
    body = await _json_body(request)
    return await run_in_threadpool(_chat_thread, body, True)


@app.get('/api/chat/threads/{thread_id}')
async def api_chat_thread_get(thread_id: int):
    return await run_in_threadpool(_load('store.catalog.chat').get_thread, thread_id)


@app.patch('/api/chat/threads/{thread_id}')
async def api_chat_thread_update(thread_id: int, request: Request):
    body = await _json_body(request)
    if body.get('file_id') is not None:
        await run_in_threadpool(_chat_thread, dict(body, thread_id=thread_id))
    thread = await run_in_threadpool(
        _load('store.catalog.chat').update_thread, thread_id,
        body.get('file_id'), body.get('selected_result_id'), body.get('title'))
    return {'ok': True, 'thread': thread}


@app.post('/api/chat/threads/{thread_id}/documents')
async def api_chat_thread_attach(thread_id: int, request: Request):
    body = await _json_body(request)
    thread = await run_in_threadpool(
        _load('store.catalog.chat').attach_document, thread_id, body.get('file_id'))
    return {'ok': True, 'thread': thread}


@app.delete('/api/chat/threads/{thread_id}')
async def api_chat_thread_delete(thread_id: int):
    await run_in_threadpool(_load('store.catalog.chat').delete_thread, thread_id)
    return {'ok': True}


@app.post('/api/chat/threads/{thread_id}/messages')
async def api_chat_thread_message(thread_id: int, request: Request):
    body = await _json_body(request)
    message_id = await run_in_threadpool(
        _load('store.catalog.chat').add_message, thread_id, body.get('role'),
        body.get('content_text'), body.get('kind') or 'text', body.get('payload'),
        body.get('doc_id'))
    return {'ok': True, 'id': message_id}


def _sse(event, data):
    return 'event: {}\ndata: {}\n\n'.format(
        event, json.dumps(data, ensure_ascii=False, default=str))


def _next_stream_chunk(iterator):
    try:
        return next(iterator)
    except StopIteration:
        return None


@app.post('/api/chat/message/stream')
async def api_chat_message_stream(request: Request):
    body = await _json_body(request)
    message = body.get('message')
    if not isinstance(message, str) or not message.strip():
        raise store_errors.BadRequest('请输入消息')
    if len(message.strip()) > 4000:
        raise store_errors.BadRequest('消息过长，请精简到 4000 字以内')
    if body.get('project_id') is not None and (
            not isinstance(body['project_id'], int) or isinstance(body['project_id'], bool)
            or body['project_id'] <= 0):
        raise store_errors.BadRequest('项目编号无效')
    started = time.perf_counter()
    logger.info('event=chat_stream_start thread_id=%s', body.get('thread_id'))
    if body.get('thread_id') is None:
        body.setdefault('title', message.strip()[:80])
    thread = await run_in_threadpool(
        _chat_thread, body, create=True, include_messages=True)
    if body.get('project_id') is not None and body['project_id'] != int(thread['project_id']):
        raise store_errors.BadRequest('会话不属于所选项目')
    chat = _load('store.catalog.chat')
    await run_in_threadpool(chat.add_message, thread['id'], 'user', message.strip())
    request_id = getattr(request.state, 'request_id', '-')
    chunks = []

    async def events():
        yield _sse('meta', {'ok': True, 'thread': thread,
                            'request_id': request_id, 'mode': 'stream'})
        try:
            iterator = _load('agent.chat_assistant').reply_stream(
                message.strip(), thread.get('messages'), thread.get('project_name'),
                use_model=not config.SMART_STUB)
            while True:
                chunk = await run_in_threadpool(_next_stream_chunk, iterator)
                if chunk is None:
                    break
                chunks.append(chunk)
                yield _sse('delta', {'text': chunk})
            reply = ''.join(chunks).strip()
            if not reply:
                raise RuntimeError('助手未生成回复')
            await run_in_threadpool(chat.add_message, thread['id'], 'assistant', reply)
            logger.info('event=chat_stream_complete thread_id=%s chunks=%s elapsed_ms=%d',
                        thread['id'], len(chunks),
                        int((time.perf_counter() - started) * 1000))
            yield _sse('done', {'ok': True, 'thread': thread, 'reply': reply,
                                'mode': 'stream', 'request_id': request_id})
        except Exception as exc:
            logger.exception('event=chat_stream_failed thread_id=%s chunks=%s error_type=%s',
                             thread['id'], len(chunks), type(exc).__name__)
            yield _sse('error', {'ok': False, 'request_id': request_id,
                                 'error': '回复生成失败，请根据请求编号查看日志后重试。'})

    return StreamingResponse(
        events(), media_type='text/event-stream',
        headers={'Cache-Control': 'no-cache, no-transform',
                 'X-Accel-Buffering': 'no'})


@app.post('/api/chat/message')
async def api_chat_message(request: Request):
    body = await _json_body(request)
    started = time.perf_counter()
    logger.info('event=chat_message_start thread_id=%s', body.get('thread_id'))
    message = body.get('message')
    if not isinstance(message, str) or not message.strip():
        raise store_errors.BadRequest('请输入消息')
    if len(message.strip()) > 4000:
        raise store_errors.BadRequest('消息过长，请精简到 4000 字以内')
    if body.get('project_id') is not None and (
            not isinstance(body['project_id'], int) or isinstance(body['project_id'], bool)
            or body['project_id'] <= 0):
        raise store_errors.BadRequest('项目编号无效')
    if body.get('thread_id') is None:
        body.setdefault('title', message.strip()[:80])
    thread = await run_in_threadpool(
        _chat_thread, body, create=True, include_messages=True)
    if body.get('project_id') is not None and body['project_id'] != int(thread['project_id']):
        raise store_errors.BadRequest('会话不属于所选项目')
    chat = _load('store.catalog.chat')
    await run_in_threadpool(chat.add_message, thread['id'], 'user', message.strip())
    result = await run_in_threadpool(
        _load('agent.chat_assistant').reply, message.strip(), thread.get('messages'),
        thread.get('project_name'), use_model=not config.SMART_STUB)
    await run_in_threadpool(
        chat.add_message, thread['id'], 'assistant', result['reply'])
    logger.info('event=chat_message thread_id=%s mode=%s elapsed_ms=%d',
                thread['id'], result['mode'],
                int((time.perf_counter() - started) * 1000))
    return {'ok': True, 'thread': thread, 'reply': result['reply'], 'mode': result['mode']}


def _chat_context(file_id, selected_result_id=None):
    catalog = _load('store.catalog')
    doc = catalog.get_file(file_id)
    if doc is None:
        raise store_errors.NotFound('资料不存在')
    results = catalog.list_extract_results(file_id)
    ids = {item['id'] for item in results}
    selected = selected_result_id if selected_result_id in ids else None
    plan = None
    if selected is not None:
        plan = _load('store.load_planner').get_plan(selected)
    return {
        'file_id': file_id, 'file_name': doc.get('name'), 'state': doc.get('state'),
        'selected_result_id': selected,
        'results': [{'id': item['id'], 'rule_id': item['rule_id'],
                     'rule_name': item.get('rule_name'),
                     'status': item.get('status'),
                     'record_count': item.get('record_count')} for item in results],
        'plan': plan or {},
    }


def _live_result_id(file_id, result_id):
    """复核 result_id 是否仍属于当前资料。

    一次请求内若先清除了旧结果（如聊天里发自然语言抽取需求），请求开始时
    缓存的 selected_result_id 会变成失效引用。回写会话前重新核对当前结果集，
    失效则交回 None，由 update_thread 清空引用，避免抛「抽取结果不属于当前资料」。
    """
    if result_id is None:
        return None
    ids = {item['id'] for item in
           _load('store.catalog').list_extract_results(file_id)}
    return result_id if result_id in ids else None


def _chat_plan(file_id, result_id, action):
    planner = _load('store.load_planner')
    intent = planner.get_intent(file_id)
    saved = planner.get_plan(result_id) or {}
    old_mapping = saved.get('mapping') or {}
    if action['action'] == 'set_target':
        updates = {'target_table': action['target_table'], 'table_code': None,
                   'field_map': None, 'field_aliases': None}
        if action.get('datasource_code'):
            updates.update(datasource_code=action['datasource_code'],
                           datasource_id=None)
        intent.update(updates)
    elif action['action'] == 'update_mapping':
        field_map = dict(old_mapping.get('field_map') or intent.get('field_map') or {})
        field_map.update(action.get('field_map') or {})
        intent['field_map'] = field_map
        if action.get('write_mode'):
            intent['write_mode'] = action['write_mode']
    planner.save_intent(file_id, intent)
    return planner.plan_for_extract_result(
        result_id, datasource_code=intent.get('datasource_code'), table_intent=intent)


def _execute_chat_action(action, context, confirmed, chat_thread_id=None):
    name = action['action']
    file_id = context['file_id']
    result_id = action.get('result_id') or context.get('selected_result_id')
    if result_id is None and len(context.get('results') or []) == 1:
        result_id = context['results'][0]['id']
    if name in ('reparse', 'reextract', 'load') and not confirmed:
        return {'ok': True, 'requires_confirmation': True, 'action': action,
                'confirmation': _load('agent.chat_commands').confirmation(action, context)}
    if name == 'extract_natural':
        prompt = str(action.get('prompt') or '').strip()
        if not prompt:
            raise store_errors.BadRequest('请描述需要抽取的内容')
        data = _load('auto_service').launch_existing(
            file_id, {'description': prompt}, chat_thread_id=chat_thread_id)
        return {'ok': True, 'action': action, 'data': data, 'background': True,
                'message': '已复用当前资料的解析产物，正在生成规则并抽取。'}
    if name == 'show_results':
        return {'ok': True, 'action': action, 'message': '已刷新当前资料的抽取结果。',
                'refresh': {'source': True}}
    if name == 'show_parse':
        return {'ok': True, 'action': action, 'message': '已刷新当前资料的解析结果。',
                'refresh': {'parse': True}}
    if name == 'open_preview':
        return {'ok': True, 'action': action,
                'message': '已打开当前结果的完整数据预览。',
                'result_id': result_id}
    if name == 'select_result':
        return {'ok': True, 'action': action, 'result_id': result_id,
                'message': '已选择结果 #{}。'.format(result_id),
                'refresh': {'plan': True}}
    if name == 'reparse':
        data = _load('service').reparse(file_id, test_mode=action.get('test_mode') is True)
        return {'ok': True, 'action': action, 'data': data, 'background': True,
                'message': '重新解析已启动，请等待处理完成。'}
    if name == 'reextract':
        data = _load('service').run_extract(file_id, force=True, extract_result_id=result_id)
        return {'ok': True, 'action': action, 'result_id': result_id, 'data': data,
                'message': '结果 #{} 已重新抽取，共 {} 条记录。'.format(
                    result_id, data.get('records_n', 0)),
                'refresh': {'source': True, 'plan': True}}
    if name in ('plan', 'set_target', 'update_mapping'):
        plan = _chat_plan(file_id, result_id, action)
        return {'ok': True, 'action': action, 'result_id': result_id, 'plan': plan,
                'message': plan.get('message') or '入库规划已更新。',
                'refresh': {'source': True, 'plan': True}}
    if name == 'preview':
        planner = _load('store.load_planner')
        catalog = _load('store.catalog')
        binding = catalog.get_binding(extract_result_id=result_id)
        draft = None
        if binding is None:
            plan = planner.get_plan(result_id) or {}
            target, mapping = plan.get('target') or {}, plan.get('mapping') or {}
            if not target.get('table'):
                raise store_errors.BadRequest('请先推荐或选择目标表，再预览入库')
            draft = {'datasource_code': target.get('datasource_code'),
                     'target_table': target.get('table'),
                     'field_map': mapping.get('field_map') or {},
                     'write_mode': mapping.get('write_mode') or 'upsert',
                     'business_keys': mapping.get('business_key') or []}
        data = _load('service').preview_load(result_id, draft=draft)
        return {'ok': True, 'action': action, 'result_id': result_id, 'data': data,
                'message': '预览完成，本次不会写入业务数据库。',
                'refresh': {'plan': True}}
    if name == 'load':
        planner = _load('store.load_planner')
        intent = dict(planner.get_intent(file_id) or {})
        plan = planner.get_plan(result_id) or {}
        target = plan.get('target') or {}
        mapping = plan.get('mapping') or {}
        intent.setdefault('datasource_code', target.get('datasource_code'))
        intent.setdefault('datasource_id', target.get('datasource_id'))
        intent.setdefault('table_code', target.get('table_code'))
        intent.setdefault('target_table', target.get('table'))
        if not intent.get('field_map'):
            intent['field_map'] = mapping.get('field_map') or {}
        intent.setdefault('write_mode', mapping.get('write_mode') or 'insert')
        intent.setdefault('business_keys', mapping.get('business_key') or [])
        intent['confirmed'] = True
        data = _load('auto_service').apply_plan(result_id, intent)
        action = dict(action, confirmed=True)
        return {'ok': True, 'action': action, 'result_id': result_id, 'data': data,
                'message': '入库完成，已刷新入库回执。',
                'refresh': {'source': True, 'receipts': True}}
    if name == 'show_receipts':
        data = _load('store.catalog').list_receipts(doc_id=file_id)
        return {'ok': True, 'action': action, 'data': {'items': data},
                'message': '已读取资料 #{} 的入库回执。'.format(file_id)}
    raise store_errors.BadRequest('不支持的操作')


@app.post('/api/chat/interpret')
async def api_chat_interpret(request: Request):
    started = time.perf_counter()
    body = await _json_body(request)
    logger.info('event=chat_interpret_start thread_id=%s file_id=%s',
                body.get('thread_id'), body.get('file_id'))
    file_id = body.get('file_id')
    if not isinstance(file_id, int) or isinstance(file_id, bool) or file_id <= 0:
        raise store_errors.BadRequest('请先选择资料')
    message = body.get('message')
    if not isinstance(message, str) or not message.strip():
        raise store_errors.BadRequest('请输入操作指令')
    thread = await run_in_threadpool(_chat_thread, body)
    await _save_chat_message_async(thread, 'user', message.strip(), doc_id=file_id)
    context = await run_in_threadpool(
        _chat_context, file_id, body.get('selected_result_id'))
    action = await run_in_threadpool(
        _load('agent.chat_commands').interpret, message.strip(), context,
        use_model=not config.SMART_STUB)
    logger.info('event=chat_interpret file_id=%s action=%s elapsed_ms=%d',
                file_id, action.get('action'),
                int((time.perf_counter() - started) * 1000))
    if action.get('action') == 'clarify':
        await _save_chat_message_async(thread, 'assistant', action.get('message') or '请补充操作信息。',
                           doc_id=file_id)
    if thread:
        await run_in_threadpool(_load('store.catalog.chat').update_thread,
                                thread['id'], file_id,
                                _live_result_id(file_id, context['selected_result_id']))
    return {'ok': True, 'action': action, 'context': context, 'thread': thread}


@app.post('/api/chat/execute')
async def api_chat_execute(request: Request):
    started = time.perf_counter()
    body = await _json_body(request)
    logger.info('event=chat_execute_start file_id=%s action=%s',
                body.get('file_id'), (body.get('action') or {}).get('action')
                if isinstance(body.get('action'), dict) else None)
    file_id = body.get('file_id')
    if not isinstance(file_id, int) or isinstance(file_id, bool) or file_id <= 0:
        raise store_errors.BadRequest('请先选择资料')
    action = body.get('action')
    if not isinstance(action, dict):
        raise store_errors.BadRequest('缺少操作动作')
    thread = await run_in_threadpool(_chat_thread, body)
    preliminary = await run_in_threadpool(_chat_context, file_id)
    try:
        action = _load('agent.chat_commands').validate_action(action, preliminary)
    except ValueError as exc:
        raise store_errors.BadRequest(str(exc))
    context = await run_in_threadpool(
        _chat_context, file_id, action.get('result_id') or body.get('selected_result_id'))
    result = await run_in_threadpool(
        _execute_chat_action, action, context, body.get('confirmed') is True,
        thread['id'] if thread else None)
    logger.info('event=chat_execute file_id=%s result_id=%s action=%s confirmed=%s elapsed_ms=%d',
                file_id, action.get('result_id'), action.get('action'),
                body.get('confirmed') is True,
                int((time.perf_counter() - started) * 1000))
    if result.get('requires_confirmation'):
        info = result.get('confirmation') or {}
        await _save_chat_message_async(thread, 'assistant', info.get('summary') or '请确认操作。',
                           'confirmation', result, file_id)
    else:
        await _save_chat_message_async(thread, 'assistant', result.get('message') or '操作已完成。',
                           'result', {key: result.get(key) for key in
                                      ('action', 'plan', 'data', 'result_id')},
                           file_id)
    if thread:
        # 旧结果可能在本请求内被抽取流程清除，回写前复核，避免把失效 id 传给 update_thread。
        selected = _live_result_id(
            file_id, result.get('result_id') or context['selected_result_id'])
        await run_in_threadpool(_load('store.catalog.chat').update_thread,
                                thread['id'], file_id, selected)
    result['thread'] = thread
    return result
# 只产草稿、不写库；保存由前端提交单行规则，由用户确认后用于抽取。


@app.post('/api/agent/generate-rule')
async def api_agent_generate_rule(request: Request):
    """参考一份或多份已解析附件，生成一条或多条中文逻辑字段规则草稿。"""
    body = await _json_body(request)
    file_id = body.get('file_id')
    if not isinstance(file_id, int) or isinstance(file_id, bool) or file_id <= 0:
        raise store_errors.BadRequest('file_id 须为正整数（主参考文件）')
    raw_refs = body.get('reference_doc_ids')
    if raw_refs is None:
        raw_refs = []
    if not isinstance(raw_refs, list) or len(raw_refs) > 10:
        raise store_errors.BadRequest('reference_doc_ids 须为最多 10 个附件 ID')
    doc_ids = []
    for value in [file_id] + raw_refs:
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise store_errors.BadRequest('参考附件 ID 须为正整数')
        if value not in doc_ids:
            doc_ids.append(value)
    fields = body.get('fields')
    user_prompt = body.get('prompt')
    has_fields = isinstance(fields, list) and bool(fields)
    has_prompt = bool(str(user_prompt or '').strip())
    if has_fields == has_prompt:
        raise store_errors.BadRequest(
            'fields（精确模式）与 prompt（自然语言模式）须且只须提供一个')
    selected_ref = body.get('selected_ref')
    if selected_ref is not None:
        if not has_prompt or not isinstance(selected_ref, str) or not selected_ref.strip():
            raise store_errors.BadRequest('selected_ref 须与自然语言 prompt 一起提供')
        selected_ref = selected_ref.strip()
    content = _load('store.content')
    catalog = _load('store.catalog')
    references = []
    primary = None
    for doc_id in doc_ids:
        f = catalog.get_file(doc_id)
        if f is None:
            raise store_errors.NotFound('参考文件不存在')
        doc = content.get_extract(doc_id)
        if doc is None:
            raise store_errors.Conflict('参考文件尚无解析产物，请先解析')
        item = {'file_id': doc_id, 'name': f['name'],
                'doc_type': f.get('doc_type'), 'doc': doc}
        if doc_id == file_id:
            primary = item
        else:
            references.append(item)
    sample_result_id = body.get('sample_extract_result_id')
    if sample_result_id is not None:
        if not isinstance(sample_result_id, int) or isinstance(sample_result_id, bool) \
                or sample_result_id <= 0:
            raise store_errors.BadRequest('sample_extract_result_id 须为正整数')
        if catalog.get_extract_result(sample_result_id) is None:
            raise store_errors.NotFound('标准答案抽取结果不存在')

    from fastapi.concurrency import run_in_threadpool
    agent = _load('agent.rule_author')
    refs = {'file_id': file_id, 'reference_doc_ids': doc_ids}
    tasklog_mod = _load('tasklog')
    log = tasklog_mod.TaskLog('agent_{}'.format(file_id))
    result = await run_in_threadpool(
        logging_setup.run_with_task_log, log, agent.generate_rule,
        primary['doc'], fields if has_fields else None, refs,
        doc_type=primary.get('doc_type'), generation=body.get('generation'),
        targets=body.get('targets'),
        sample_extract_result_id=sample_result_id,
        user_prompt=user_prompt if has_prompt else None,
        reference_docs=references,
        multiple_rules=body.get('multiple_rules') is True,
        selected_ref=selected_ref)
    out_fields = (result.schema or {}).get('fields') or []
    field_names = [str(f.get('name')) for f in out_fields
                   if isinstance(f, dict) and f.get('name')]
    if result.diagnostics.get('needs_clarification'):
        log.emit('warn', 'agent', '规则需要澄清：{}；候选 {}'.format(
            result.diagnostics.get('question') or '（无问题描述）',
            result.diagnostics.get('candidates') or []))
    else:
        log.emit('info', 'agent', '生成规则草稿（{}模式，{}条）：目标字段 {}（{}）'.format(
            (result.meta or {}).get('mode', 'precise'),
            (result.meta or {}).get('rules_n', 1), len(out_fields),
            '、'.join(field_names) if field_names else '—'))
        if result.rules is None:
            log.emit('ok', 'agent', '静态校验通过；干跑 {} 条；置信度 {}'.format(
                result.diagnostics.get('records_n', 0), result.confidence))
            if result.diagnostics.get('warning'):
                log.emit('warn', 'agent', result.diagnostics['warning'])
    out = result.as_dict()
    out['reference_doc_ids_json'] = doc_ids
    out['validation_report_json'] = result.diagnostics
    return out


# ---- P2b 入库：数据源 / 映射绑定 / introspection ----
# 数据源密码明文存库、API 明文返回（2026-11-21 裁决，页面可见可编辑）；
# 但日志永不打印凭据，测试连接回显仅 host:port/库名。

# ---- 计算层 API：index / rule / frame（定义 CRUD + run）----
# 三类前缀完全隔离；编排在 compute/orchestrate.py，本层只做请求校验。

@app.get('/api/compute/definitions')
def api_compute_definitions():
    return {'ok': True,
            'index': _load('store.index_repo').list_defs(),
            'rule': _load('store.rule_repo').list_defs(),
            'frame': _load('store.frame_repo').list_defs()}


@app.get('/api/compute/layout')
def api_compute_layout_list():
    return _load('store.compute_layout_repo').list_layout()


@app.put('/api/compute/layout')
async def api_compute_layout_save(request: Request):
    body = await _json_body(request)
    return {'ok': True, **_load('store.compute_layout_repo').save_layout(
        body.get('items'))}


@app.get('/api/compute/source-documents')
def api_compute_source_documents():
    definitions = _load('store.index_repo').list_defs()
    loader = _load('store.loader')
    catalog_load = _load('store.catalog.load')
    tables, errors, seen_tables = [], [], set()
    docs_by_table = {}
    for loaded in catalog_load.list_loaded_results():
        doc = loaded
        key = (doc['datasource_id'], doc['target_table'])
        docs_by_table.setdefault(key, []).append(doc)
    comments = {}
    datasource_ids = list(dict.fromkeys(
        definition['datasource_id'] for definition in definitions))
    for datasource_id in datasource_ids:
        names = list(dict.fromkeys(
            definition['source_table'] for definition in definitions
            if definition['datasource_id'] == datasource_id))
        ds = catalog_load.get_datasource(datasource_id)
        try:
            values = loader.table_comments(ds, names) if ds else {}
        except Exception:
            values = {}
            errors.append({'datasource_id': datasource_id,
                           'error': '表注释读取失败'})
        for name in names:
            comments[(datasource_id, name)] = values.get(name, '')
    for definition in definitions:
        table_key = (definition['datasource_id'], definition['source_table'])
        if table_key not in seen_tables:
            tables.append({'datasource_id': definition['datasource_id'],
                           'source_table': definition['source_table'],
                           'table_comment': comments.get(table_key, '')})
            seen_tables.add(table_key)
    items = []
    for definition in definitions:
        key = (definition['datasource_id'], definition['source_table'])
        for doc in docs_by_table.get(key, []):
            items.append({'index_id': definition['id'],
                          'source_table': definition['source_table'],
                          'doc_id': doc['doc_id'],
                          'file_name': doc.get('name') or (
                              '资料 #' + str(doc['doc_id'])),
                          'row_count': int(doc['row_count'])})
    return {'ok': True, 'items': items, 'tables': tables, 'errors': errors}


@app.get('/api/index')
def api_index_list():
    return {'items': _load('store.index_repo').list_defs()}


@app.post('/api/index')
async def api_index_add(request: Request):
    body = await _json_body(request)
    did = _load('store.index_repo').save_def(
        body.get('name'), body.get('datasource_id'),
        body.get('source_table'), body.get('source_column'),
        body.get('aggregate'), body.get('filter_json'),
        index_id=body.get('id'))
    return {'ok': True, 'id': did}


@app.get('/api/index/{index_id}')
def api_index_get(index_id: int):
    d = _load('store.index_repo').get_def(index_id=index_id)
    if d is None:
        raise _load('store.errors').NotFound('指标定义不存在')
    return d


@app.delete('/api/index/{index_id}')
def api_index_del(index_id: int):
    _load('store.index_repo').delete_def(index_id)
    return {'ok': True}


@app.post('/api/index/{index_id}/run')
def api_index_run(index_id: int):
    return {'ok': True, **_load('compute').execute_index(index_id)}


@app.get('/api/index/{index_id}/values')
def api_index_values(index_id: int, limit: int = 200):
    return {'items': _load('store.index_repo').list_values(
        index_id=index_id, limit=limit)}


@app.get('/api/index/{index_id}/source-preview')
def api_index_source_preview(index_id: int, limit: int = 50):
    d = _load('store.index_repo').get_def(index_id=index_id)
    if d is None:
        raise _load('store.errors').NotFound('指标定义不存在')
    result = _load('compute').source_preview(d, limit=limit)
    ds = _load('store.catalog.load').get_datasource(d['datasource_id'])
    result['source']['table_comment'] = (
        _load('store.loader').table_comment(ds, d['source_table']) if ds else '')
    return {'ok': True, **result}


@app.get('/api/index/value/{value_id}/lineage')
def api_index_lineage(value_id: int):
    return {'ok': True, **_load('compute').parse_lineage('index', value_id)}


@app.get('/api/index/value/{value_id}/replay')
def api_index_replay(value_id: int):
    return {'ok': True, **_load('compute').replay_value('index', value_id)}


@app.get('/api/rule')
def api_rule_list():
    return {'items': _load('store.rule_repo').list_defs()}


@app.post('/api/rule')
async def api_rule_add(request: Request):
    body = await _json_body(request)
    did = _load('store.rule_repo').save_def(
        body.get('name'), body.get('index_refs'),
        body.get('conditions'), body.get('combine') or 'all',
        rule_id=body.get('id'))
    return {'ok': True, 'id': did}


@app.get('/api/rule/{rule_id}')
def api_rule_get(rule_id: int):
    d = _load('store.rule_repo').get_def(rule_id=rule_id)
    if d is None:
        raise _load('store.errors').NotFound('规则定义不存在')
    return d


@app.delete('/api/rule/{rule_id}')
def api_rule_del(rule_id: int):
    _load('store.rule_repo').delete_def(rule_id)
    return {'ok': True}


@app.post('/api/rule/{rule_id}/run')
def api_rule_run(rule_id: int):
    return {'ok': True, **_load('compute').execute_rule(rule_id)}


@app.get('/api/rule/{rule_id}/values')
def api_rule_values(rule_id: int, limit: int = 200):
    return {'items': _load('store.rule_repo').list_values(
        rule_id=rule_id, limit=limit)}


@app.get('/api/rule/value/{value_id}/lineage')
def api_rule_lineage(value_id: int):
    return {'ok': True, **_load('compute').parse_lineage('rule', value_id)}


@app.get('/api/rule/value/{value_id}/replay')
def api_rule_replay(value_id: int):
    return {'ok': True, **_load('compute').replay_value('rule', value_id)}


@app.get('/api/frame')
def api_frame_list():
    return {'items': _load('store.frame_repo').list_defs()}


@app.post('/api/frame')
async def api_frame_add(request: Request):
    body = await _json_body(request)
    did = _load('store.frame_repo').save_def(
        body.get('name'), body.get('rule_refs'),
        body.get('combine') or 'weighted', body.get('threshold'),
        frame_id=body.get('id'))
    return {'ok': True, 'id': did}


@app.get('/api/frame/{frame_id}')
def api_frame_get(frame_id: int):
    d = _load('store.frame_repo').get_def(frame_id=frame_id)
    if d is None:
        raise _load('store.errors').NotFound('框架定义不存在')
    return d


@app.delete('/api/frame/{frame_id}')
def api_frame_del(frame_id: int):
    _load('store.frame_repo').delete_def(frame_id)
    return {'ok': True}


@app.post('/api/frame/{frame_id}/run')
def api_frame_run(frame_id: int):
    return {'ok': True, **_load('compute').execute_frame(frame_id)}


@app.get('/api/frame/{frame_id}/values')
def api_frame_values(frame_id: int, limit: int = 200):
    return {'items': _load('store.frame_repo').list_values(
        frame_id=frame_id, limit=limit)}


@app.get('/api/frame/value/{value_id}/lineage')
def api_frame_lineage(value_id: int):
    return {'ok': True, **_load('compute').parse_lineage('frame', value_id)}


@app.get('/api/frame/value/{value_id}/replay')
def api_frame_replay(value_id: int):
    return {'ok': True, **_load('compute').replay_value('frame', value_id)}


@app.get('/api/load/datasources')
def api_load_datasources():
    return {'items': _load('store.catalog').list_datasources()}


@app.post('/api/load/datasources')
async def api_load_datasource_add(request: Request):
    body = await _json_body(request)
    did = _load('store.catalog').create_datasource(
        body.get('name'), body.get('host'), body.get('port'),
        body.get('user'), body.get('password'), body.get('db_name'),
        body.get('db_type') or 'mysql', code=body.get('code'))
    return {'ok': True, 'id': did}


@app.patch('/api/load/datasources/{ds_id}')
async def api_load_datasource_patch(ds_id: int, request: Request):
    body = await _json_body(request)
    _load('store.catalog').update_datasource(
        ds_id, name=body.get('name'), host=body.get('host'),
        port=body.get('port'), user=body.get('user'),
        password=body.get('password'), db_name=body.get('db_name'),
        code=body.get('code'))
    return {'ok': True}


@app.delete('/api/load/datasources/{ds_id}')
def api_load_datasource_del(ds_id: int):
    _load('store.catalog').delete_datasource(ds_id)
    return {'ok': True}


def _ds_or_404(ds_id):
    ds = _load('store.catalog').get_datasource(ds_id)
    if ds is None:
        raise store_errors.NotFound('业务库不存在')
    return ds


@app.post('/api/load/datasources/{ds_id}/test')
def api_load_datasource_test(ds_id: int):
    """测试连接：只回 host:port/库名，永不回显凭据。"""
    ds = _ds_or_404(ds_id)
    detail = '{}:{}/{}'.format(ds['host'], ds['port'], ds['db_name'])
    try:
        conn = _load('store.loader').connect_datasource(ds)
    except Exception as e:
        return JSONResponse(
            {'ok': False,
             'error': '目标库连接失败（{}）'.format(type(e).__name__)},
            status_code=503)
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT 1')
    except Exception as e:
        return JSONResponse(
            {'ok': False,
             'error': '目标库连接失败（{}）'.format(type(e).__name__)},
            status_code=503)
    finally:
        conn.close()
    return {'ok': True, 'detail': detail}


@app.get('/api/load/datasources/{ds_id}/tables')
def api_load_datasource_tables(ds_id: int, include_comment: bool = False):
    ds = _ds_or_404(ds_id)
    loader = _load('store.loader')
    tables = loader.list_tables(ds)
    if include_comment:
        return {'items': [
            {'name': table, 'table_comment': loader.table_comment(ds, table)}
            for table in tables]}
    return {'items': tables}


@app.get('/api/load/datasources/{ds_id}/columns')
def api_load_datasource_columns(ds_id: int, table: str = None):
    ds = _ds_or_404(ds_id)
    if not table:
        raise store_errors.BadRequest('table 参数必填')
    return {'items': _load('store.loader').list_columns(ds, table)}


@app.get('/api/load/datasources/{ds_id}/rows')
def api_load_datasource_rows(ds_id: int, table: str = None,
                             page: int = 1, per_page: int = 100,
                             file_id: str = None, extract_result_id: int = None):
    """数据看板：只读分页查询业务表（表名白名单＋列白名单＋参数化）。"""
    ds = _ds_or_404(ds_id)
    if not table:
        raise store_errors.BadRequest('table 参数必填')
    record_ids = None
    if extract_result_id is not None:
        _result_or_404(extract_result_id)
        mapping = _load('store.content_db').record_id_map(extract_result_id)
        record_ids = list(mapping.values())
    return {'ok': True, **_load('store.loader').query_rows(
        ds, table, page=page, per_page=per_page, file_id=file_id,
        record_ids=record_ids)}


@app.get('/api/load/tables')
def api_load_tables(datasource_code: str = None):
    return {'items': _load('store.catalog').list_load_tables(datasource_code)}


@app.get('/api/load/business-table-options')
def api_load_business_table_options():
    """聊天选择其他目标表：只返回业务表，排除 c1_ 平台产品配置表。"""
    catalog = _load('store.catalog')
    loader = _load('store.loader')
    datasources, tables, warnings = [], [], []
    for ds in catalog.list_datasources():
        datasources.append({'id': ds['id'], 'code': ds.get('code'),
                            'db_name': ds.get('db_name'), 'name': ds.get('name')})
        try:
            names = loader.list_business_tables(ds)
        except Exception as exc:
            warnings.append('数据源 {} 暂不可用，已跳过'.format(
                ds.get('name') or ds.get('code') or ds['id']))
            logger.warning('可选业务表读取失败：datasource_code=%s error=%s',
                           ds.get('code') or ds['id'], type(exc).__name__)
            continue
        tables.extend({'datasource_id': ds['id'],
                       'datasource_code': ds.get('code'),
                       'datasource_name': ds.get('name'),
                       'db_name': ds.get('db_name'),
                       'table': name,
                       'table_code': '{}.{}'.format(ds.get('code') or ds.get('db_name'), name)}
                      for name in names)
    logger.info('可选业务表读取完成：datasources=%s tables=%s skipped=%s',
                len(datasources), len(tables), len(warnings))
    return {'ok': True, 'datasources': datasources, 'tables': tables,
            'warnings': warnings}


@app.post('/api/load/tables')
async def api_load_table_add(request: Request):
    body = await _json_body(request)
    ds_code = str(body.get('datasource_code') or '').strip()
    if not ds_code:
        raise store_errors.BadRequest('须选择业务库编码')
    fields = body.get('fields')
    if isinstance(fields, list):
        fields = [dict(field, field_name=field.get('field_name') or field.get('name'))
                  for field in fields]
    lt_id = _load('store.catalog').create_load_table(
        ds_code, body.get('target_table'), fields)
    return {'ok': True, 'id': lt_id}


@app.get('/api/load/tables/{lt_id}')
def api_load_table_get(lt_id: int):
    lt = _load('store.catalog').get_load_table(lt_id)
    if lt is None:
        raise store_errors.NotFound('入库表配置不存在')
    return lt


@app.patch('/api/load/tables/{lt_id}')
async def api_load_table_patch(lt_id: int, request: Request):
    body = await _json_body(request)
    fields = body.get('fields')
    if isinstance(fields, list):
        fields = [dict(field, field_name=field.get('field_name') or field.get('name'))
                  for field in fields]
    _load('store.catalog').update_load_table(
        lt_id, target_table=body.get('target_table'), fields=fields)
    return {'ok': True}


@app.delete('/api/load/tables/{lt_id}')
def api_load_table_del(lt_id: int):
    _load('store.catalog').delete_load_table(lt_id)
    return {'ok': True}


@app.get('/api/load/bindings')
def api_load_bindings(doc_id: int = None, extract_result_id: int = None):
    return {'items': _load('store.catalog').list_bindings(
        doc_id=doc_id, extract_result_id=extract_result_id)}


@app.get('/api/load/bindings/{binding_id}')
def api_load_binding_get(binding_id: int):
    binding = _load('store.catalog').get_binding(binding_id=binding_id)
    if binding is None:
        raise store_errors.NotFound('入库绑定不存在')
    return binding


@app.post('/api/load/bindings')
async def api_load_binding_add(request: Request):
    body = await _json_body(request)
    try:
        result_id = int(body.get('extract_result_id'))
    except (TypeError, ValueError):
        raise store_errors.BadRequest('须选择抽取结果与入库表配置')
    table_code = str(body.get('table_code') or '').strip()
    if result_id <= 0 or not table_code:
        raise store_errors.BadRequest('须选择抽取结果与业务表')
    business_keys = body.get('business_keys')
    if business_keys is None:
        business_keys = body.get('business_key')
    if isinstance(business_keys, str) and business_keys.strip():
        business_keys = [business_keys.strip()]
    binding_id = _load('store.catalog').create_binding(
        result_id, table_code, body.get('field_map') or {},
        body.get('write_mode') or 'insert', business_keys)
    return {'ok': True, 'load_binding_id': binding_id}


@app.patch('/api/load/bindings/{binding_id}')
async def api_load_binding_patch(binding_id: int, request: Request):
    body = await _json_body(request)
    if body.get('confirmed') is True:
        _load('store.catalog').confirm_binding(binding_id)
    else:
        business_keys = body.get('business_keys')
        if business_keys is None:
            business_keys = body.get('business_key')
        if isinstance(business_keys, str) and business_keys.strip():
            business_keys = [business_keys.strip()]
        _load('store.catalog').update_binding(
            binding_id, table_code=body.get('table_code'),
            field_map=body.get('field_map'), write_mode=body.get('write_mode'),
            business_keys=business_keys)
    return {'ok': True}


# ---- 资料流程 API：全部以 file_id 为键，一条资料 = 一次运行 ----

def _file_or_404(file_id):
    f = _load('store.catalog').get_file(file_id)
    if f is None:
        raise store_errors.NotFound('资料不存在')
    return f


@app.get('/api/sources/state')
def api_sources_state(state: str = None, project_id: int = None):
    """工作台/筛选：资料带运行状态列表（替代原 /api/tasks）。"""
    return {'items': _load('store.catalog').list_files(
        state=state, per_page=200, project_id=project_id)['items']}


@app.get('/api/sources/ledger')
def api_sources_ledger():
    """校验台账：按资料聚合记录数与校验进度。"""
    return {'ok': True, 'items': _load('store.content_db').ledger()}


@app.get('/api/sources/{file_id}')
def api_sources_get(file_id: int):
    return {'ok': True, 'file': _file_or_404(file_id)}


@app.get('/api/sources/{file_id}/config')
def api_file_config_get(file_id: int):
    """资料解析配置与可选规则/入库表；规则和入库绑定按结果单独管理。"""
    catalog = _load('store.catalog')
    f = _file_or_404(file_id)
    return {
        'ok': True, 'file_id': file_id, 'doc_id': file_id,
        'params': f.get('params_json') or {},
        'schema': params_mod.public_schema(),
        'rules': catalog.list_rules(),
        'datasources': catalog.list_datasources(),
        'load_tables': catalog.list_load_tables(),
    }


@app.post('/api/sources/{file_id}/config')
async def api_file_config_set(file_id: int, request: Request):
    """只更新解析参数；抽取规则与入库目标在对应结果上配置。"""
    catalog = _load('store.catalog')
    f = _file_or_404(file_id)
    if f['state'] in ('parsing', 'loading'):
        raise store_errors.Conflict('资料处理中，配置只读')
    body = await _json_body(request)
    changed = []
    if 'params' in body:
        params, _warns = params_mod.normalize(body.get('params'))
        catalog.set_params(file_id, params)
        changed.append('params')
    return {'ok': True, 'file_id': file_id, 'changed': changed}


def _result_or_404(extract_result_id):
    result = _load('store.catalog').get_extract_result(extract_result_id)
    if result is None:
        raise store_errors.NotFound('抽取结果不存在')
    return result


def _binding_or_empty(binding_id):
    binding = _load('store.catalog').get_binding(binding_id=binding_id)
    return binding or {}


@app.get('/api/sources/{file_id}/extract-results')
def api_file_extract_results(file_id: int):
    _file_or_404(file_id)
    catalog = _load('store.catalog')
    bindings = {b['extract_result_id']: b for b in
                catalog.list_bindings(doc_id=file_id)}
    return {'ok': True, 'items': [dict(r, load_binding=bindings.get(r['id']))
                                  for r in catalog.list_extract_results(file_id)]}


@app.get('/api/extract-results/{extract_result_id}')
def api_extract_result_detail(extract_result_id: int):
    result = _result_or_404(extract_result_id)
    binding = _load('store.catalog').get_binding(
        extract_result_id=extract_result_id)
    records = _load('store.content_db').get_records(extract_result_id) or {}
    return {'ok': True, 'result': result, 'load_binding': binding,
            'output': records.get('output') or {},
            'records': records.get('records') or [],
            'gate_result': records.get('gate_result') or result.get('gate_result')}


@app.delete('/api/extract-results/{extract_result_id}')
def api_extract_result_delete(extract_result_id: int):
    result = _result_or_404(extract_result_id)
    binding = _load('store.catalog').get_binding(
        extract_result_id=extract_result_id)
    if binding and binding['status'] in ('confirmed', 'running', 'ready'):
        raise store_errors.Conflict('已确认或已入库的抽取结果不可删除')
    _load('store.catalog').purge_extract_result(extract_result_id)
    remaining = _load('store.catalog').list_extract_results(result['doc_id'])
    if remaining:
        service.derive_review_state(remaining[0]['id'])
    else:
        _load('store.catalog').set_state(result['doc_id'], 'to_extract', None)
    return {'ok': True, 'doc_id': result['doc_id']}


def _run_extract_logged(*args, **kwargs):
    log = tasklog_mod.TaskLog('extract_{}'.format(kwargs.get('extract_result_id')
                                                or args[0]))
    return logging_setup.run_with_task_log(
        log, service.run_extract, *args, **kwargs)


@app.post('/api/extract-results/{extract_result_id}/rerun')
async def api_extract_result_rerun(extract_result_id: int, request: Request):
    raw = await request.body()
    body = await _json_body(request) if raw else {}
    return await run_in_threadpool(
        _run_extract_logged, _result_or_404(extract_result_id)['doc_id'],
        force=body.get('force') is True,
        extract_result_id=extract_result_id, prompt=body.get('prompt'),
        selected_source_id=body.get('selected_source_id'))


@app.post('/api/sources/{file_id}/route-preview')
async def api_file_route_preview(file_id: int, request: Request):
    raw = await request.body()
    body = await _json_body(request) if raw else {}
    return await run_in_threadpool(
        service.preview_extraction, file_id, rule_id=body.get('rule_id'),
        prompt=body.get('prompt'), selected_source_id=body.get('selected_source_id'))


@app.post('/api/sources/{file_id}/extraction-plan/preview')
async def api_file_extraction_plan_preview(file_id: int, request: Request):
    raw = await request.body()
    body = await _json_body(request) if raw else {}
    return await run_in_threadpool(
        service.preview_extraction, file_id, rule_id=body.get('rule_id'),
        prompt=body.get('prompt'), selected_source_id=body.get('selected_source_id'),
        execute=body.get('execute') is True)


@app.post('/api/sources/{file_id}/extract')
async def api_file_run_extract(file_id: int, request: Request):
    """按单条规则抽取；同资料同规则覆盖该结果，其他规则结果不变。"""
    _file_or_404(file_id)
    raw = await request.body()
    body = await _json_body(request) if raw else {}
    rule_id = body.get('rule_id')
    if not isinstance(rule_id, int) or isinstance(rule_id, bool) or rule_id <= 0:
        raise store_errors.BadRequest('请选择抽取规则')
    return await run_in_threadpool(
        _run_extract_logged, file_id, force=body.get('force') is True,
        rule_id=rule_id, prompt=body.get('prompt'),
        selected_source_id=body.get('selected_source_id'))


@app.get('/api/extract-results/{extract_result_id}/gate')
def api_extract_result_gate(extract_result_id: int):
    result = _result_or_404(extract_result_id)
    return dict(result.get('gate_result') or _load('store.content_db').gate_counts(
        extract_result_id), ok=True)


@app.post('/api/extract-results/{extract_result_id}/approve-all')
def api_extract_result_approve_all(extract_result_id: int):
    _result_or_404(extract_result_id)
    return service.approve_all(extract_result_id)


@app.get('/api/extract-results/{extract_result_id}/load-log')
def api_extract_result_load_log(extract_result_id: int):
    _result_or_404(extract_result_id)
    binding = _load('store.catalog').get_binding(
        extract_result_id=extract_result_id)
    items = (_load('store.catalog').list_receipts(
        load_binding_id=binding['id']) if binding else [])
    return {'ok': True, 'items': items}


@app.get('/api/sources/{file_id}/load-log')
def api_file_load_log(file_id: int):
    _file_or_404(file_id)
    return {'ok': True, 'items': _load('store.catalog').list_receipts(doc_id=file_id)}


@app.get('/api/extract-results/{extract_result_id}/load-plan')
def api_extract_result_load_plan_get(extract_result_id: int):
    _result_or_404(extract_result_id)
    plan = _load('store.load_planner').get_plan(extract_result_id)
    if plan is None:
        return JSONResponse({'ok': False, 'error': '尚无入库规划'}, status_code=404)
    return dict(plan, ok=True)


@app.post('/api/extract-results/{extract_result_id}/load-plan')
async def api_extract_result_load_plan(extract_result_id: int, request: Request):
    """推荐业务表与字段映射；只读业务库，不写业务数据。"""
    _result_or_404(extract_result_id)
    raw = await request.body()
    body = await _json_body(request) if raw else {}
    intent = body.get('intent') or body
    if not isinstance(intent, dict):
        raise store_errors.BadRequest('入库规划须为 JSON 对象')
    plan = await run_in_threadpool(
        _load('store.load_planner').plan_for_extract_result,
        extract_result_id, datasource_code=intent.get('datasource_code'),
        table_intent=intent)
    return dict(plan, ok=True)


@app.post('/api/extract-results/{extract_result_id}/load-plan/apply')
async def api_extract_result_load_plan_apply(extract_result_id: int,
                                             request: Request):
    _result_or_404(extract_result_id)
    body = await _json_body(request)
    intent = body.get('intent') or body
    if not isinstance(intent, dict):
        raise store_errors.BadRequest('入库规划须为 JSON 对象')
    return await run_in_threadpool(
        _load('auto_service').apply_plan, extract_result_id, intent)


@app.post('/api/extract-results/{extract_result_id}/load')
async def api_extract_result_load(extract_result_id: int):
    _result_or_404(extract_result_id)
    return await run_in_threadpool(service.launch_load, extract_result_id)


@app.post('/api/sources/{file_id}/reparse')
async def api_file_reparse(file_id: int, request: Request):
    """重放解析；已入库资料须显式 test_mode，正式数据和状态保持不变。"""
    body = await _json_body(request)
    if not isinstance(body, dict):
        raise store_errors.BadRequest('请求体须为 JSON 对象')
    return await run_in_threadpool(service.reparse, file_id,
                                   test_mode=body.get('test_mode') is True)


@app.post('/api/extract-results/{extract_result_id}/load-preview')
async def api_extract_result_load_preview(extract_result_id: int,
                                          request: Request):
    """入库 dry-run；只读目标业务表，不创建绑定、不写记录。"""
    _result_or_404(extract_result_id)
    body = await _json_body(request)
    draft = body.get('draft')
    if not isinstance(draft, dict):
        keys = ('datasource_id', 'datasource_code', 'table_code',
                'target_table', 'field_map', 'write_mode', 'business_keys',
                'business_key')
        draft = ({key: body[key] for key in keys if key in body}
                 if any(key in body for key in keys) else None)
    return service.preview_load(extract_result_id, draft=draft)


@app.get('/api/extract-results/{extract_result_id}/quarantine')
def api_extract_result_quarantine(extract_result_id: int):
    _result_or_404(extract_result_id)
    return {'ok': True,
            'items': _load('store.catalog').list_quarantine(
                extract_result_id=extract_result_id)}


@app.get('/api/sources/{file_id}/quarantine')
def api_file_quarantine(file_id: int):
    """隔离区只读展示：该资料全部抽取结果的隔离条目。"""
    _file_or_404(file_id)
    return {'ok': True,
            'items': _load('store.catalog').list_quarantine(doc_id=file_id)}


@app.get('/api/sources/{file_id}/parse')
def api_file_extract(file_id: int):
    doc = _load('store.content').get_extract(file_id)
    if doc is None:
        return JSONResponse({'ok': False, 'error': 'parse.json 不存在'},
                            status_code=404)
    return doc


@app.get('/api/extract-results/{extract_result_id}/staging')
def api_extract_result_staging(extract_result_id: int):
    doc = _load('store.content_db').get_records(extract_result_id)
    if doc is None:
        return JSONResponse({'ok': False, 'error': '暂存记录不存在'},
                            status_code=404)
    return doc


@app.get('/api/staging/query')
def api_staging_query(field: str = None, q: str = None,
                      task: str = None, state: str = None,
                      extract_result_id: int = None, doc_id: int = None):
    """跨结果暂存查询；task 保留为 doc_id 别名。"""
    rows = _load('store.content_db').query_fields(
        field, q, task, state, extract_result_id=extract_result_id,
        doc_id=doc_id)
    return {'ok': True, 'items': rows}


@app.get('/api/extract-results/{extract_result_id}/record-ids')
def api_extract_result_record_ids(extract_result_id: int):
    _result_or_404(extract_result_id)
    mapping = _load('store.content_db').record_id_map(extract_result_id)
    return {'ok': True, 'items': [
        {'index': key[1], 'record_id': rid}
        for key, rid in sorted(mapping.items(), key=lambda item: item[0][1])]}


@app.get('/api/sources/{file_id}/record-ids')
def api_source_record_ids(file_id: int):
    _file_or_404(file_id)
    items = []
    for result in _load('store.catalog').list_extract_results(file_id):
        mapping = _load('store.content_db').record_id_map(result['id'])
        items.extend({'extract_result_id': key[0], 'index': key[1],
                      'record_id': rid}
                     for key, rid in sorted(mapping.items(),
                                            key=lambda item: item[0][1]))
    return {'ok': True, 'items': items}


@app.post('/api/staging/trace-batch')
async def api_staging_trace_batch(request: Request):
    """当前页批量溯源状态：一次请求判断 record_id→资料/字段/图像锚点。"""
    body = await _json_body(request)
    if not isinstance(body, dict):
        raise store_errors.BadRequest('请求体须为 JSON 对象')
    items = _load('store.content_db').trace_records(
        body.get('record_ids'), body.get('columns'))
    return {'ok': True, 'items': items}


@app.get('/api/staging/locate/{record_id}')
def api_staging_locate(record_id: int, key: str = None):
    """按 record_id 反查 file_id，用于数据看板血缘跳转。
    key=业务表列名时附带 field（暂存字段名）与完整 field_map，
    供单元格级回溯与「原图→表格」反向定位。"""
    catalog = _load('store.catalog')
    hit = _load('store.content_db').locate_record(record_id)
    if hit is None:
        return JSONResponse({'ok': False, 'error': '暂存记录不存在'},
                            status_code=404)
    binding = catalog.get_binding(extract_result_id=hit['extract_result_id'])
    field_map = (binding or {}).get('field_map_json') or {}
    out = {'ok': True, **hit, 'field_map': field_map}
    if key is not None:
        reverse_map = {column: name for name, column in field_map.items()}
        out['field'] = reverse_map.get(key, key)
    return out


def _review_guard(extract_result_id):
    """已执行入库的结果只读；其他结果仍可独立复核。"""
    result = _result_or_404(extract_result_id)
    if result['status'] != 'ready':
        raise store_errors.Conflict('抽取结果尚未完成，记录只读')
    binding = _load('store.catalog').get_binding(
        extract_result_id=extract_result_id)
    if binding and binding['status'] in ('confirmed', 'running', 'ready'):
        raise store_errors.Conflict('已确认或已入库的记录只读')


@app.patch('/api/extract-results/{extract_result_id}/staging/{index}')
async def api_staging_patch(extract_result_id: int, index: int,
                            request: Request):
    """校验改值：values 差量合并，original 与血缘不变。"""
    _review_guard(extract_result_id)
    body = await _json_body(request)
    values = body.get('values')
    if not isinstance(values, dict) or not values:
        return JSONResponse({'ok': False, 'error': 'values 须为非空对象'},
                            status_code=400)
    rec = _load('store.content_db').patch_record(
        extract_result_id, index, values)
    logging_setup.emit_event(
        'info', 'review', 'review_patch', '记录 {} 已修改'.format(index),
        extract_result_id=extract_result_id, record_index=index,
        fields=len(values), field_names=sorted(values))
    return {'ok': True, 'record': rec,
            'doc_state': service.derive_review_state(extract_result_id)}


@app.post('/api/extract-results/{extract_result_id}/staging/review')
async def api_staging_review(extract_result_id: int, request: Request):
    """批量确认/拒绝单个抽取结果的记录。"""
    _review_guard(extract_result_id)
    body = await _json_body(request)
    indexes = body.get('indexes')
    state = body.get('state')
    if not isinstance(indexes, list) or not indexes \
            or not all(isinstance(i, int) and not isinstance(i, bool)
                       for i in indexes):
        return JSONResponse(
            {'ok': False, 'error': 'indexes 须为非空整数数组'},
            status_code=400)
    if state not in ('confirmed', 'rejected'):
        return JSONResponse(
            {'ok': False, 'error': 'state 仅支持 confirmed/rejected'},
            status_code=400)
    n = _load('store.content_db').set_review(
        extract_result_id, indexes, state)
    doc_state = service.derive_review_state(extract_result_id)
    logging_setup.emit_event(
        'info', 'review', 'review_transition', '批量{} {} 条记录'.format(
            '确认' if state == 'confirmed' else '拒绝', n),
        extract_result_id=extract_result_id, transition=state, updated=n,
        doc_state=doc_state)
    return {'ok': True, 'updated': n,
            'doc_state': doc_state}


@app.post('/api/sources/{file_id}/parse')
async def api_sources_parse(file_id: int, request: Request):
    """从资料库选一条资料发起解析（字节直读 c1_doc_file.content）。"""
    if service.STATE['running']:
        return JSONResponse({'ok': False, 'error': '已有资料正在解析'},
                            status_code=409)
    body = await _json_body(request)
    _reject_retired_load_keys(body)
    catalog = _load('store.catalog')
    row = catalog.get_file(file_id)
    if row is None:
        raise store_errors.NotFound('资料不存在')
    s = catalog.get_file_content(file_id)
    if s is None:
        return JSONResponse({'ok': False, 'error': '原件内容缺失'},
                            status_code=409)
    params, warns = params_mod.normalize(body.get('params'))
    in_dir = tempfile.mkdtemp(prefix='in_', dir=config.TMP_INPUT)
    launched = False
    try:
        name = service.safe_name(row['name'])
        path = os.path.join(in_dir, name)
        with open(path, 'wb') as fo:
            fo.write(s['data'])
        ctx = [{'name': name, 'path': path, 'file_id': file_id,
                'sha256': row['sha256'], 'dedup': False}]
        result = service.launch([path], params, warns, ctx)
        launched = True
        return result
    finally:
        if not launched:
            service.rmtree_retry(in_dir)


if __name__ == '__main__':
    import uvicorn

    logger.info('event=app_listen address=http://%s:%s', config.HOST, config.PORT)
    logger.info('event=storage_config detail=%s', _load('store.db').safe_detail(config.PLATFORM_DB))
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level='info',
                log_config=_load('logging_config').uvicorn_log_config())
