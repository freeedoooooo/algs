"""应用与 uvicorn 共用控制台和按大小滚动的日志文件。"""
import logging
import os
from logging.handlers import RotatingFileHandler

from . import config

_FORMAT = '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s'
_DATEFMT = '%Y-%m-%d %H:%M:%S'
_HANDLER_NAME = 'c1-structure-console'
_FILE_HANDLER_NAME = 'c1-structure-file'
_UVICORN_LOGGERS = ('uvicorn', 'uvicorn.error', 'uvicorn.access')


def _file_handler():
    handler = RotatingFileHandler(
        config.LOG_FILE, maxBytes=config.LOG_MAX_BYTES,
        backupCount=config.LOG_BACKUP_COUNT, encoding='utf-8')
    handler.name = _FILE_HANDLER_NAME
    handler.setFormatter(logging.Formatter(_FORMAT, _DATEFMT))
    return handler


def configure_logging():
    logger = logging.getLogger('c1_structure')
    logger.setLevel(os.getenv('C1_LOG_LEVEL', 'INFO').upper())
    logger.propagate = False
    if not any(h.name == _HANDLER_NAME for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.name = _HANDLER_NAME
        handler.setFormatter(logging.Formatter(_FORMAT, _DATEFMT))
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
    return logger


def uvicorn_log_config():
    return {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {'standard': {'format': _FORMAT, 'datefmt': _DATEFMT}},
        'handlers': {
            'default': {
                'class': 'logging.StreamHandler', 'formatter': 'standard',
                'stream': 'ext://sys.stdout'},
            'file': {
                'class': 'logging.handlers.RotatingFileHandler',
                'filename': config.LOG_FILE, 'encoding': 'utf-8',
                'maxBytes': config.LOG_MAX_BYTES,
                'backupCount': config.LOG_BACKUP_COUNT,
                'formatter': 'standard'},
        },
        'loggers': {
            'c1_structure': {'handlers': ['default', 'file'],
                             'level': os.getenv('C1_LOG_LEVEL', 'INFO').upper(),
                             'propagate': False},
            'uvicorn': {'handlers': ['default', 'file'], 'level': 'INFO',
                        'propagate': False},
            'uvicorn.error': {'handlers': ['default', 'file'], 'level': 'INFO',
                              'propagate': False},
            'uvicorn.access': {'handlers': ['default', 'file'], 'level': 'INFO',
                               'propagate': False},
        },
    }


def log_level(level):
    return {'ok': logging.INFO, 'stage': logging.INFO,
            'info': logging.INFO, 'warn': logging.WARNING,
            'error': logging.ERROR}.get(level, logging.INFO)
