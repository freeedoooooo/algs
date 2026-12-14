import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from c1_structure import app, logging_config, stage_summary, tasklog
from c1_structure.store import loader


class StageSummaryTests(unittest.TestCase):
    def test_parse_summary_counts_lightweight_metadata(self):
        doc = {
            'file': {'name': 'sample.csv', 'kind': 'csv', 'page_count': 1},
            'pages': [{'texts': [{'text': 'abc'}, {'text': 'de'}],
                       'blocks': [{'text': 'abc'}],
                       'tables': [{'headers': ['日期'], 'rows': []}]}],
            'stitched_tables': [{'headers': ['日期']}],
        }
        result = stage_summary.parse_summary(doc, ['parse.json', '解析报告.html'])
        self.assertEqual(1, result['page_count'])
        self.assertEqual(2, result['text_fragments'])
        self.assertEqual(2, result['table_count'])
        self.assertEqual(5, result['text_chars'])
        self.assertTrue(result['report_available'])

    def test_extract_summary_caps_samples_and_counts_lineage(self):
        records = {'files': [{'records': [
            {'index': i, 'values': {'金额': i, '编码': '001'},
             'lineage': {'金额': {'page': 1}} if i == 0 else {},
             'review': {'state': 'confirmed'}}
            for i in range(5)]}]}
        result = stage_summary.extract_summary(records)
        self.assertEqual(5, result['record_count'])
        self.assertEqual(['金额', '编码'], result['fields'])
        self.assertEqual(3, len(result['samples']))
        self.assertEqual(1, result['anchored_records'])
        self.assertEqual({'confirmed': 5}, result['review_counts'])

    def test_missing_stage_results_are_explicit(self):
        self.assertEqual('missing', stage_summary.parse_summary(None)['status'])
        self.assertEqual('empty', stage_summary.extract_summary(
            {'files': [{'records': []}]})['status'])


class BusinessTableTests(unittest.TestCase):
    def test_platform_tables_are_excluded(self):
        with patch.object(loader, 'list_tables', return_value=[
                'biz_order', 'c1_doc_file', 'C1_RULE_INFO', 'biz_customer']):
            self.assertEqual(['biz_order', 'biz_customer'],
                             loader.list_business_tables({'id': 1}))

    def test_explicit_schema_list_also_excludes_platform_tables(self):
        with patch.object(loader, 'connect_datasource') as connect:
            self.assertEqual([], loader.list_table_schemas(
                {'id': 1, 'db_name': 'platform'}, ['c1_doc_file']))
        connect.assert_not_called()


class LoggingTests(unittest.TestCase):
    def test_configuration_is_idempotent_and_standard(self):
        logger = logging_config.configure_logging()
        again = logging_config.configure_logging()
        handlers = [h for h in logger.handlers
                    if h.name == logging_config._HANDLER_NAME]
        self.assertIs(logger, again)
        self.assertEqual(1, len(handlers))
        self.assertEqual(logging_config._CONSOLE_FORMAT,
                         handlers[0].formatter._fmt)
        self.assertIn('%(request_id)', logging_config._CONSOLE_FORMAT)
        self.assertEqual([], logging.getLogger('uvicorn.access').handlers)
        # 三级累积分流：info/warn/error 各一个按天滚动 handler
        by_name = {h.name: h for h in logger.handlers}
        for level, path_const, handler_name in logging_config._LEVEL_FILES:
            handler = by_name[handler_name]
            self.assertEqual(getattr(logging_config.config, path_const),
                             handler.baseFilename)
            self.assertEqual('MIDNIGHT', handler.when)
            self.assertEqual(logging_config.config.LOG_ROTATE_DAYS,
                             handler.backupCount)
            self.assertEqual(logging_config._threshold(level), handler.level)
        self.assertLess(logging_config._threshold('info'),
                        logging_config._threshold('warn'))
        self.assertLess(logging_config._threshold('warn'),
                        logging_config._threshold('error'))
        uvicorn_config = logging_config.uvicorn_log_config()
        uvh = uvicorn_config['handlers']
        for level, path_const, _ in logging_config._LEVEL_FILES:
            conf = uvh['file_' + level]
            self.assertEqual(getattr(logging_config.config, path_const),
                             conf['filename'])
            self.assertEqual('midnight', conf['when'])
            self.assertEqual(logging_config.config.LOG_ROTATE_DAYS,
                             conf['backupCount'])
        self.assertEqual([], uvicorn_config['loggers']['uvicorn.access']['handlers'])
        self.assertTrue(uvicorn_config['filters']['request_context']['()'].endswith(
            '.RequestContextFilter'))

    def test_request_context_is_attached_to_log_records(self):
        token = logging_config.bind_request_id('req-test-1')
        try:
            with self.assertLogs('c1_structure.tasklog', level='INFO') as logs:
                tasklog.TaskLog('ctx').info('parse', '上下文测试')
                logging_config.RequestContextFilter().filter(logs.records[0])
        finally:
            logging_config.reset_request_id(token)
        self.assertEqual('req-test-1', logs.records[0].request_id)

    def test_http_logging_skips_static_and_maps_status_levels(self):
        client = TestClient(app.app)
        with patch.object(app.logger, 'log') as log:
            response = client.get('/static/chat.css')
        self.assertEqual(200, response.status_code)
        self.assertFalse(any('event=http_request' in str(call)
                             for call in log.call_args_list))

        with self.assertLogs(app.logger.name, level='INFO') as logs:
            response = client.get('/healthz',
                                  headers={'X-Request-ID': 'req-health'})
        self.assertEqual(200, response.status_code)
        self.assertEqual('req-health', response.headers['x-request-id'])
        self.assertEqual(logging.INFO, logs.records[0].levelno)
        self.assertIn('event=http_request', logs.records[0].getMessage())

        with self.assertLogs(app.logger.name, level='WARNING') as logs:
            response = client.get('/__missing_logging_test__')
        self.assertEqual(404, response.status_code)
        self.assertEqual(logging.WARNING, logs.records[0].levelno)
        self.assertIn('status=404', logs.records[0].getMessage())

    def test_task_log_keeps_rows_and_uses_standard_logger(self):
        log = tasklog.TaskLog('test')
        with self.assertLogs('c1_structure.tasklog', level='INFO') as logs:
            row = log.ok('extract', '抽取完成', event='extract_complete')
        self.assertEqual('extract_complete', row['event'])
        self.assertEqual([row], log.rows())
        self.assertIn('c1_structure.tasklog', logs.output[0])
        self.assertIn('[test]', logs.output[0])
        self.assertIn('抽取完成', logs.output[0])
        self.assertIn('event=extract_complete', logs.output[0])

    def test_task_logs_split_by_level_into_daily_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            info_path = Path(tmp) / 'info.log'
            warn_path = Path(tmp) / 'warn.log'
            error_path = Path(tmp) / 'error.log'
            with patch.object(logging_config.config, 'LOG_INFO_FILE', str(info_path)), \
                    patch.object(logging_config.config, 'LOG_WARN_FILE', str(warn_path)), \
                    patch.object(logging_config.config, 'LOG_ERROR_FILE', str(error_path)), \
                    patch.object(logging_config.config, 'LOG_ROTATE_DAYS', 7), \
                    patch.object(logging_config, '_LEVEL_FILES',
                                 (('info', 'LOG_INFO_FILE', 'c1-test-info'),
                                  ('warn', 'LOG_WARN_FILE', 'c1-test-warn'),
                                  ('error', 'LOG_ERROR_FILE', 'c1-test-error'))):
                logger = logging_config.configure_logging()
                names = ('c1-test-info', 'c1-test-warn', 'c1-test-error')
                handlers = [next((x for x in logger.handlers if x.name == name), None)
                            for name in names]
                handlers = [h for h in handlers if h is not None]
                self.assertEqual(3, len(handlers))
                try:
                    probe = logging.getLogger('c1_structure.test_levels')
                    probe.log(logging.INFO, 'info-line')
                    probe.log(logging.WARNING, 'warn-line')
                    probe.log(logging.ERROR, 'error-line')
                    for h in handlers:
                        h.flush()
                    info_text = info_path.read_text(encoding='utf-8')
                    warn_text = warn_path.read_text(encoding='utf-8')
                    error_text = error_path.read_text(encoding='utf-8')
                    # 累积分流：info 含三行，warn 含两行，error 仅一行
                    self.assertTrue(all(x in info_text for x in
                                        ('info-line', 'warn-line', 'error-line')))
                    self.assertIn('warn-line', warn_text)
                    self.assertIn('error-line', warn_text)
                    self.assertNotIn('info-line', warn_text)
                    self.assertIn('error-line', error_text)
                    self.assertNotIn('warn-line', error_text)
                    self.assertNotIn('info-line', error_text)
                    self.assertEqual(7, handlers[0].backupCount)
                    self.assertEqual('MIDNIGHT', handlers[0].when)
                finally:
                    for h in handlers:
                        for name in ('c1_structure',) + logging_config._UVICORN_LOGGERS:
                            logging.getLogger(name).removeHandler(h)
                        h.close()
            self.assertEqual({'info.log', 'warn.log', 'error.log'},
                             {p.name for p in Path(tmp).iterdir()})


class LogApiTests(unittest.TestCase):
    def test_download_defaults_to_info_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'info.log'
            path.write_bytes(b'info log\n')
            with patch.object(app.config, 'LOG_INFO_FILE', str(path)):
                response = TestClient(app.app).get('/api/logs')
            self.assertEqual(200, response.status_code)
            self.assertEqual('info log\n', response.text)
            self.assertIn('info.log', response.headers['content-disposition'])

    def test_download_selected_level(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'error.log'
            path.write_bytes(b'error log\n')
            with patch.object(app.config, 'LOG_ERROR_FILE', str(path)):
                response = TestClient(app.app).get('/api/logs?level=error')
            self.assertEqual(200, response.status_code)
            self.assertEqual('error log\n', response.text)
            self.assertIn('error.log', response.headers['content-disposition'])

    def test_unknown_level_returns_400(self):
        response = TestClient(app.app).get('/api/logs?level=bogus')
        self.assertEqual(400, response.status_code)
        self.assertFalse(response.json()['ok'])

    def test_missing_log_returns_404(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(app.config, 'LOG_INFO_FILE',
                              str(Path(tmp) / 'missing.log')):
                response = TestClient(app.app).get('/api/logs')
            self.assertEqual(404, response.status_code)
            self.assertFalse(response.json()['ok'])


if __name__ == '__main__':
    unittest.main()
