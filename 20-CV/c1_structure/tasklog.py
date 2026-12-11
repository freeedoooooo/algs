"""结构化运行日志；页面状态与统一滚动日志共用标准 logging。"""
import logging
import time
import threading

from .logging_config import log_level

logger = logging.getLogger(__name__)

LEVEL_ORDER = {'debug': -1, 'info': 0, 'ok': 1, 'stage': 2,
               'warn': 3, 'error': 4}
_WRAP_CHARS = 180  # 超过该长度的结构化日志按字段换行
_LEVEL_TAG = {'debug': 'DEBUG', 'info': 'INFO', 'ok': ' OK ',
              'stage': 'STAGE', 'warn': 'WARN', 'error': 'ERROR'}


class TaskLog:
    """一次任务的日志收集器；线程安全（后台线程写、主线程读状态）。"""

    def __init__(self, label, on_emit=None):
        self.label = label
        self.t0 = time.time()
        self._last = self.t0
        self._lock = threading.Lock()
        self._rows = []
        self._on_emit = on_emit

    def emit(self, level, stage, msg, **extra):
        now = time.time()
        with self._lock:
            row = {
                't': round(now - self.t0, 2),
                'ms': int((now - self._last) * 1000),
                'level': level if level in LEVEL_ORDER else 'info',
                'stage': stage or '-',
                'msg': str(msg),
            }
            row.update(extra)
            self._rows.append(row)
            self._last = now
            line = '[{:>7}s +{:>5}ms] [{:<5}] [{:<9}] {}'.format(
                row['t'], row['ms'], _LEVEL_TAG.get(row['level'], 'INFO'),
                row['stage'], row['msg'])
            if extra:
                detail = ' '.join('{}={}'.format(key, extra[key])
                                  for key in sorted(extra))
                if len(line) + len(detail) + 1 > _WRAP_CHARS:
                    # 长事件按字段逐行缩进，避免日志被压成不可读的一整行。
                    line += '\n' + '\n'.join(
                        '    {}={}'.format(key, extra[key])
                        for key in sorted(extra))
                else:
                    line += ' ' + detail
            logger.log(log_level(row['level']), '[%s] %s', self.label, line)
        if self._on_emit:
            self._on_emit(row)
        return row

    # 语义化快捷方法，调用点更直观
    def debug(self, stage, msg, **kw):
        return self.emit('debug', stage, msg, **kw)

    def info(self, stage, msg, **kw):
        return self.emit('info', stage, msg, **kw)

    def ok(self, stage, msg, **kw):
        return self.emit('ok', stage, msg, **kw)

    def stage(self, stage, msg, **kw):
        return self.emit('stage', stage, msg, **kw)

    def warn(self, stage, msg, **kw):
        return self.emit('warn', stage, msg, **kw)

    def error(self, stage, msg, **kw):
        return self.emit('error', stage, msg, **kw)

    def rows(self):
        with self._lock:
            return list(self._rows)

    def make_emit(self):
        """返回给 pipeline 用的回调（只暴露 emit，避免解析层拿到整个对象）。"""
        return self.emit

    def timing(self, stage, label, started, **extra):
        """打印环节耗时：正文可读 + 结构化 elapsed_ms，供日志分析。

        started 为 time.perf_counter() 的起点；label 如「解析/报告生成/抽取」。
        统一 [TIMING] 前缀，event=stage_timing，不改动业务流程。
        """
        ms = int((time.perf_counter() - started) * 1000)
        kw = {'event': 'stage_timing', 'label': label, 'elapsed_ms': ms}
        kw.update(extra)
        return self.info(stage, '[TIMING] {} {} ms'.format(label, ms), **kw)


def timing(log, stage, label, started, **extra):
    """模块级快捷函数：log 可为 TaskLog 或任意有 .info 的对象。"""
    ms = int((time.perf_counter() - started) * 1000)
    kw = {'event': 'stage_timing', 'label': label, 'elapsed_ms': ms}
    kw.update(extra)
    log.info(stage, '[TIMING] {} {} ms'.format(label, ms), **kw)
    return ms
