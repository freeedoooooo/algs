"""tasklog.timing 环节耗时日志：正文可读 + 结构化字段。"""
import time
import unittest

from c1_structure import tasklog


class TimingTests(unittest.TestCase):
    def test_module_timing_emits_readable_and_structured(self):
        log = tasklog.TaskLog('timing_unit')
        t0 = time.perf_counter()
        time.sleep(0.02)
        ms = tasklog.timing(log, 'parse', '解析引擎', t0, case='demo.pdf')
        rows = log.rows()
        self.assertEqual(1, len(rows))
        row = rows[0]
        self.assertIn('[TIMING] 解析引擎', row['msg'])
        self.assertIn('ms', row['msg'])
        self.assertEqual('stage_timing', row['event'])
        self.assertEqual('parse', row['stage'])
        self.assertEqual('demo.pdf', row['case'])
        self.assertGreaterEqual(ms, 15)
        self.assertEqual(ms, row['elapsed_ms'])

    def test_method_timing_same_contract(self):
        log = tasklog.TaskLog('timing_unit2')
        t0 = time.perf_counter()
        time.sleep(0.01)
        log.timing('report', '报告生成', t0)
        row = log.rows()[0]
        self.assertIn('[TIMING] 报告生成', row['msg'])
        self.assertEqual('stage_timing', row['event'])
        self.assertGreaterEqual(row['elapsed_ms'], 5)


if __name__ == '__main__':
    unittest.main()
