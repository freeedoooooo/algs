"""应用与 uvicorn 共用控制台和按天滚动、按级别分流的日志文件。

日志分三级累积分流（行业通用 log4j/logback appender 阈值做法）：
  info.log  —— INFO 及以上（含 WARN、ERROR），完整流水
  warn.log  —— WARN 及以上（含 ERROR）
  error.log —— 仅 ERROR
三者均按天零点滚动，文件名带 YYYY-MM-DD 后缀，保留 config.LOG_ROTATE_DAYS 天。
"""
import hashlib
import logging
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from logging.handlers import TimedRotatingFileHandler

from . import config

_FORMAT = ('%(asctime)s | %(levelname)-8s | %(request_id)s | '
           '%(name)s | %(message)s')
_DATEFMT = '%Y-%m-%d %H:%M:%S'
_HANDLER_NAME = 'c1-structure-console'
# 级别 -> (日志路径常量名, handler 名)。累积分流：级别阈值即 handler.level。
_LEVEL_FILES = (
    ('info', 'LOG_INFO_FILE', 'c1-structure-file-info'),
    ('warn', 'LOG_WARN_FILE', 'c1-structure-file-warn'),
    ('error', 'LOG_ERROR_FILE', 'c1-structure-file-error'),
)
_FILE_HANDLER_NAME = _LEVEL_FILES[0][2]  # 兼容历史引用：默认文件 handler = info
_UVICORN_LOGGERS = ('uvicorn', 'uvicorn.error')
_request_id = ContextVar('c1_structure_request_id', default='-')
_task_log = ContextVar('c1_structure_task_log', default=None)


@contextmanager
def task_log_context(log):
    token = _task_log.set(log)
    try:
        yield
    finally:
        _task_log.reset(token)


def emit_event(level, stage, event, msg, *, started=None, **fields):
    log = _task_log.get()
    if started is not None:
        fields['elapsed_ms'] = int((time.perf_counter() - started) * 1000)
    if log is not None:
        return log.emit(level, stage, msg, event=event, **fields)
    detail = ' '.join('{}={}'.format(key, fields[key]) for key in sorted(fields))
    logging.getLogger(__name__).log(log_level(level), 'event=%s %s %s %s',
                                    event, stage, msg, detail)


def run_with_task_log(log, target, *args, **kwargs):
    def run():
        with task_log_context(log):
            return target(*args, **kwargs)
    return copy_context().run(run)


class RequestContextFilter(logging.Filter):
    def filter(self, record):
        if not getattr(record, 'request_id', None):
            record.request_id = _request_id.get() or '-'
        return True


def _attach_context_filter(handler):
    if not any(isinstance(f, RequestContextFilter) for f in handler.filters):
        handler.addFilter(RequestContextFilter())


def _threshold(level_name):
    return {'info': logging.INFO, 'warn': logging.WARNING,
            'error': logging.ERROR}[level_name]


def _file_handler(level_name):
    """按天零点滚动的级别文件 handler；level 即累积分流阈值。"""
    path = getattr(config, dict((n, p) for n, p, _ in _LEVEL_FILES)[level_name])
    handler = TimedRotatingFileHandler(
        path, when='midnight', interval=1, backupCount=config.LOG_ROTATE_DAYS,
        encoding='utf-8')
    handler.name = dict((n, h) for n, _, h in _LEVEL_FILES)[level_name]
    handler.setLevel(_threshold(level_name))
    handler.setFormatter(logging.Formatter(_FORMAT, _DATEFMT))
    _attach_context_filter(handler)
    return handler


def configure_logging():
    logger = logging.getLogger('c1_structure')
    logger.setLevel(os.getenv('C1_LOG_LEVEL', 'INFO').upper())
    logger.propagate = False
    if not any(h.name == _HANDLER_NAME for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.name = _HANDLER_NAME
        handler.setFormatter(logging.Formatter(_FORMAT, _DATEFMT))
        _attach_context_filter(handler)
        logger.addHandler(handler)
    file_handlers = []
    for level_name, _, handler_name in _LEVEL_FILES:
        file_handler = next(
            (h for h in logger.handlers if h.name == handler_name), None)
        if file_handler is None:
            file_handler = _file_handler(level_name)
            logger.addHandler(file_handler)
        file_handlers.append(file_handler)
    for name in _UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.propagate = False
        for file_handler in file_handlers:
            if file_handler not in uvicorn_logger.handlers:
                uvicorn_logger.addHandler(file_handler)
    access_logger = logging.getLogger('uvicorn.access')
    access_logger.handlers.clear()
    access_logger.propagate = False
    return logger


def uvicorn_log_config():
    """uvicorn 启动路径的 dictConfig：同样按天滚动、按级别分流。"""
    handlers = {
        'default': {
            'class': 'logging.StreamHandler', 'formatter': 'standard',
            'filters': ['request_context'],
            'stream': 'ext://sys.stdout'},
    }
    for level_name, path_const, _ in _LEVEL_FILES:
        handlers['file_' + level_name] = {
            'class': 'logging.handlers.TimedRotatingFileHandler',
            'filename': getattr(config, path_const), 'encoding': 'utf-8',
            'when': 'midnight', 'interval': 1,
            'backupCount': config.LOG_ROTATE_DAYS,
            'formatter': 'standard', 'filters': ['request_context'],
            'level': logging.getLevelName(_threshold(level_name)),
        }
    file_handler_names = ['file_' + n for n, _, _ in _LEVEL_FILES]
    return {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {'standard': {'format': _FORMAT, 'datefmt': _DATEFMT}},
        'filters': {
            'request_context': {
                '()': __name__ + '.RequestContextFilter'},
        },
        'handlers': handlers,
        'loggers': {
            'c1_structure': {'handlers': ['default'] + file_handler_names,
                             'level': os.getenv('C1_LOG_LEVEL', 'INFO').upper(),
                             'propagate': False},
            'uvicorn': {'handlers': ['default'] + file_handler_names,
                        'level': 'INFO', 'propagate': False},
            'uvicorn.error': {'handlers': ['default'] + file_handler_names,
                              'level': 'INFO', 'propagate': False},
            'uvicorn.access': {'handlers': [], 'level': 'INFO',
                               'propagate': False},
        },
    }


def bind_request_id(value):
    return _request_id.set(value or '-')


def reset_request_id(token):
    _request_id.reset(token)


def log_level(level):
    return {'ok': logging.INFO, 'stage': logging.INFO,
            'info': logging.INFO, 'debug': logging.DEBUG,
            'warn': logging.WARNING, 'error': logging.ERROR}.get(
                level, logging.INFO)


def text_fingerprint(value):
    text = str(value or '')
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]
    return 'chars={} sha256={}'.format(len(text), digest)
