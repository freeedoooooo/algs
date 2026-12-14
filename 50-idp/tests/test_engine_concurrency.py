"""模型单例并发安全：后台预热与请求构造互斥，只构造一次，后来者阻塞等待。"""
import sys
import threading
import time
import types
import unittest
from unittest.mock import patch

from c1_structure.pipeline import engines


def _fake_paddleocr(counters, gate=None, entered=None, delay=0.0):
    """构造一个可控的假 paddleocr 模块，替代函数内的 from paddleocr import。"""
    mod = types.ModuleType('paddleocr')

    def built():
        if entered is not None:
            entered.set()
        if gate is not None:
            gate.wait(5)          # 预热持锁期间阻塞，超时兜底防挂死
        if delay:
            time.sleep(delay)

    class PaddleOCR:
        def __init__(self, **kw):
            counters['ocr'] += 1
            built()
            self.kw = kw

    class PPStructureV3:
        def __init__(self, **kw):
            counters['struct_%s' % kw.get('use_doc_unwarping')] += 1
            built()
            self.kw = kw

    mod.PaddleOCR = PaddleOCR
    mod.PPStructureV3 = PPStructureV3
    return mod


class EngineConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self._orig_ocr = engines._OCR
        self._orig_struct = engines._STRUCT
        engines._OCR = None
        engines._STRUCT = {}

    def tearDown(self):
        engines._OCR = self._orig_ocr
        engines._STRUCT = self._orig_struct

    def test_ocr_concurrent_calls_construct_once(self):
        counters = {'ocr': 0}
        mod = _fake_paddleocr(counters)
        results = []
        barrier = threading.Barrier(8)

        def worker():
            barrier.wait()
            results.append(engines.ocr())

        with patch.dict(sys.modules, {'paddleocr': mod}):
            threads = [threading.Thread(target=worker) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(5)

        self.assertEqual(1, counters['ocr'])
        self.assertEqual(8, len(results))
        self.assertTrue(all(r is results[0] for r in results))

    def test_structure_two_slots_construct_once_each(self):
        counters = {'struct_True': 0, 'struct_False': 0}
        mod = _fake_paddleocr(counters)
        results = {'True': [], 'False': []}
        barrier = threading.Barrier(8)

        def worker(use_unwarp):
            barrier.wait()
            results[str(use_unwarp)].append(engines.structure(use_unwarp))

        with patch.dict(sys.modules, {'paddleocr': mod}):
            threads = [threading.Thread(target=worker, args=(i % 2 == 0,))
                       for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(5)

        self.assertEqual(1, counters['struct_True'])
        self.assertEqual(1, counters['struct_False'])
        self.assertEqual(4, len(results['True']))
        self.assertEqual(4, len(results['False']))
        self.assertTrue(all(r is results['True'][0] for r in results['True']))
        self.assertTrue(all(r is results['False'][0] for r in results['False']))
        self.assertIsNot(results['True'][0], results['False'][0])

    def test_caller_blocks_until_warmup_complete(self):
        """预热线程持锁构造期间，后来者阻塞等待，醒来直接复用、不重复构造。"""
        counters = {'ocr': 0}
        gate = threading.Event()
        entered = threading.Event()
        mod = _fake_paddleocr(counters, gate=gate, entered=entered)
        got = []

        def warmup():
            engines.ocr()

        def caller():
            got.append(engines.ocr())        # 会在 _LOCK 上阻塞

        with patch.dict(sys.modules, {'paddleocr': mod}):
            tw = threading.Thread(target=warmup)
            tw.start()
            entered.wait(5)                  # 预热已进构造、持锁
            self.assertEqual(1, counters['ocr'])

            tc = threading.Thread(target=caller)
            tc.start()
            tc.join(0.3)                     # 给足调度时间
            self.assertTrue(tc.is_alive(), '预热未完成时调用方不应返回')
            self.assertEqual([], got)
            self.assertEqual(1, counters['ocr'])

            gate.set()                       # 预热构造完成，释放锁
            tw.join(5)
            tc.join(5)

        self.assertEqual(1, counters['ocr'])
        self.assertEqual(1, len(got))
        self.assertIs(got[0], engines._OCR)


if __name__ == '__main__':
    unittest.main()
