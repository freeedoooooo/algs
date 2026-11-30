import time
import unittest
from unittest.mock import Mock, patch

from c1_structure import logging_config, tasklog
from c1_structure.store import content_db


class TaskEventContextTests(unittest.TestCase):
    def test_events_are_routed_to_current_task_with_diagnostics(self):
        log = tasklog.TaskLog('focused')
        with logging_config.task_log_context(log):
            logging_config.emit_event(
                'info', 'extract', 'extract_complete', '抽取完成',
                started=time.perf_counter(), doc_id=7, records=2)
        rows = log.rows()
        self.assertEqual(1, len(rows))
        self.assertEqual('extract_complete', rows[0]['event'])
        self.assertEqual(7, rows[0]['doc_id'])
        self.assertEqual(2, rows[0]['records'])
        self.assertGreaterEqual(rows[0]['elapsed_ms'], 0)
        self.assertGreaterEqual(rows[0]['ms'], 0)

    def test_worker_thread_keeps_context_and_does_not_leak_to_caller(self):
        log = tasklog.TaskLog('worker')
        seen = []

        def work(value):
            logging_config.emit_event('warning', 'load', 'worker_event', '后台事件',
                                      extract_result_id=value)
            seen.append(logging_config._task_log.get())

        logging_config.run_with_task_log(log, work, 31)
        self.assertEqual([log], seen)
        self.assertIsNone(logging_config._task_log.get())

    def test_fallback_logs_event_name_and_fields(self):
        with patch.object(logging_config.logging, 'getLogger') as get_logger:
            logging_config.emit_event('error', 'llm', 'llm_call_failed', '调用失败',
                                      error_type='TimeoutError')
        get_logger.return_value.log.assert_called_once()
        args = get_logger.return_value.log.call_args.args
        self.assertEqual('llm_call_failed', args[2])
        self.assertIn('error_type=TimeoutError', args[5])


class LedgerZeroRecordTests(unittest.TestCase):
    def test_zero_record_result_is_retained_with_status_and_rule(self):
        row = {
            'extract_result_id': 9, 'doc_id': 4, 'name': 'empty.pdf', 'state': 'to_extract',
            'created_at': '2026-11-30 10:00:00', 'status': 'ready', 'error': None,
            'rule_id': 3, 'rule_name': '空结果规则', 'records_n': 0,
            'pending_n': 0, 'edited_n': 0, 'confirmed_n': 0, 'rejected_n': 0,
        }
        cursor = Mock()
        cursor.__enter__ = Mock(return_value=cursor)
        cursor.__exit__ = Mock(return_value=False)
        cursor.fetchall.return_value = [row]
        conn = Mock()
        conn.cursor.return_value = cursor
        with patch.object(content_db.db, 'connect', return_value=conn), \
                patch.object(content_db, '_rows', return_value=[row]):
            items = content_db.ledger()
        self.assertEqual(1, len(items))
        self.assertEqual(0, items[0]['records_n'])
        self.assertEqual('ready', items[0]['status'])
        self.assertEqual({'id': 3, 'name': '空结果规则'}, items[0]['rule'])
        self.assertIn('LEFT JOIN c1_extract_record', cursor.execute.call_args.args[0])
        conn.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
