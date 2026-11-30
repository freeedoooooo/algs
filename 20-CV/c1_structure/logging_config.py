"""应用与 uvicorn 共用控制台和按大小滚动的日志文件。"""
import hashlib
import logging
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from logging.handlers import RotatingFileHandler

from . import config

_FORMAT = ('%(asctime)s | %(levelname)-8s | %(request_id)s | '
           '%(name)s | %(message)s')
_DATEFMT = '%Y-%m-%d %H:%M:%S'
_HANDLER_NAME = 'c1-structure-console'
_FILE_HANDLER_NAME = 'c1-structure-file'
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


def _file_handler():
    handler = RotatingFileHandler(
        config.LOG_FILE, maxBytes=config.LOG_MAX_BYTES,
        backupCount=config.LOG_BACKUP_COUNT, encoding='utf-8')
    handler.name = _FILE_HANDLER_NAME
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
    file_handler = next(
        (h for h in logger.handlers if h.name == _FILE_HANDLER_NAME), None)
    if file_handler is None:
        file_handler = _file_handler()
        logger.addHandler(file_handler)
    for name in _UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.propagate = False
        if file_handler not in uvicorn_logger.handlers:
            uvicorn_logger.addHandler(file_handler)
    access_logger = logging.getLogger('uvicorn.access')
    access_logger.handlers.clear()
    access_logger.propagate = False
    return logger


def uvicorn_log_config():
    return {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {'standard': {'format': _FORMAT, 'datefmt': _DATEFMT}},
        'filters': {
            'request_context': {
                '()': __name__ + '.RequestContextFilter'},
        },
        'handlers': {
            'default': {
                'class': 'logging.StreamHandler', 'formatter': 'standard',
                'filters': ['request_context'],
                'stream': 'ext://sys.stdout'},
            'file': {
                'class': 'logging.handlers.RotatingFileHandler',
                'filename': config.LOG_FILE, 'encoding': 'utf-8',
                'maxBytes': config.LOG_MAX_BYTES,
                'backupCount': config.LOG_BACKUP_COUNT,
                'formatter': 'standard', 'filters': ['request_context']},
        },
        'loggers': {
            'c1_structure': {'handlers': ['default', 'file'],
                             'level': os.getenv('C1_LOG_LEVEL', 'INFO').upper(),
                             'propagate': False},
            'uvicorn': {'handlers': ['default', 'file'], 'level': 'INFO',
                        'propagate': False},
            'uvicorn.error': {'handlers': ['default', 'file'], 'level': 'INFO',
                              'propagate': False},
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
