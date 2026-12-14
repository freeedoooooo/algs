"""预热日志：逐模型清单、逐项耗时、单项失败不中断；耗时行用 warning。"""
import unittest

from c1_structure import app as app_mod
from c1_structure import config as config_mod


class _RecordingLog:
    def __init__(self):
        self.lines = []

    def info(self, fmt, *args):
        self.lines.append(('info', fmt % args if args else fmt))

    def warning(self, fmt, *args):
        self.lines.append(('warning', fmt % args if args else fmt))


class _FakeEngines:
    def __init__(self, failures=()):
        self.calls = []
        self.failures = failures

    def _build(self, name):
        self.calls.append(name)
        if name in self.failures:
            raise RuntimeError(name + ' boom')

    def ocr(self):
        self._build('ocr')

    def structure(self, use_unwarp=True):
        self._build('structure(%s)' % use_unwarp)


NAMES = ['OCR', 'PPStructureV3_unwarp_on', 'PPStructureV3_unwarp_off']
MODELS = '{}+{}'.format(config_mod.DET_MODEL, config_mod.REC_MODEL)


class WarmupLoggingTests(unittest.TestCase):
    def test_manifest_each_model_on_its_own_line(self):
        engines = _FakeEngines()
        log = _RecordingLog()
        app_mod._do_warmup(engines, log=log)

        self.assertEqual(['ocr', 'structure(True)', 'structure(False)'],
                         engines.calls)
        self.assertEqual(8, len(log.lines))   # start + 3 plan + 3 item + complete

        self.assertEqual(('info', 'event=model_warmup_start count=3'),
                         log.lines[0])

        for idx, (lvl, line), name in zip(range(1, 4), log.lines[1:4], NAMES):
            self.assertEqual('info', lvl)
            self.assertIn('event=model_warmup_plan', line)
            self.assertIn('index=%d' % idx, line)
            self.assertIn('name=%s' % name, line)
            self.assertIn('models=%s' % MODELS, line)
            self.assertIn('role=', line)

        for (lvl, line), name in zip(log.lines[4:7], NAMES):
            self.assertEqual('warning', lvl, '耗时行应为 warning')
            self.assertIn('event=model_warmup_item', line)
            self.assertIn('name=%s' % name, line)
            self.assertIn('status=ok', line)
            self.assertRegex(line, r'elapsed_ms=\d+')

        lvl, done = log.lines[7]
        self.assertEqual('warning', lvl, '汇总耗时行应为 warning')
        self.assertIn('event=model_warmup_complete', done)
        self.assertIn('items=3', done)
        self.assertIn('failed=0', done)
        self.assertRegex(done, r'total_ms=\d+')

    def test_single_failure_does_not_stop_others(self):
        engines = _FakeEngines(failures=('structure(True)',))
        log = _RecordingLog()
        app_mod._do_warmup(engines, log=log)

        self.assertEqual(['ocr', 'structure(True)', 'structure(False)'],
                         engines.calls)                # 三项全跑，未中断
        items = log.lines[4:7]
        self.assertEqual(['warning', 'warning', 'warning'],
                         [lvl for lvl, _ in items])
        self.assertIn('status=ok', items[0][1])
        self.assertIn('status=failed', items[1][1])
        self.assertIn('name=%s' % NAMES[1], items[1][1])
        self.assertIn('error_type=RuntimeError', items[1][1])
        self.assertIn('status=ok', items[2][1])

        lvl, done = log.lines[7]
        self.assertEqual('warning', lvl)
        self.assertIn('failed=1', done)
        self.assertIn('items=3', done)


if __name__ == '__main__':
    unittest.main()
