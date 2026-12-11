"""P1：两阶段生成（plan → build）——规划先行、注入阶段2、失败可降级。"""
import logging
import re
import unittest
from unittest import mock

from c1_structure import logging_config, tasklog
from c1_structure.agent import context, rule_author
from c1_structure.agent.prompts import rule_plan_author


def _doc():
    return {'file': {'name': 't.csv', 'kind': 'csv'},
            'pages': [{'index': 1, 'space': 'source',
                       'texts': [{'text': '公司股东权益变动表',
                                  'box': [[0, 0], [200, 10]]}],
                       'tables': [{'headers': ['项目', '股本', '资本公积'],
                                   'rows': [['本年', '100', '200']],
                                   'cells': [[[0, 100, 100, 110],
                                              [100, 100, 200, 110],
                                              [200, 100, 300, 110]]],
                                   'page': 1,
                                   'coord': {'space': 'source'}}]}],
            'stitched_tables': []}


def _plan(source='p1:t1'):
    # 旧契约形状（仅 source_table），验证向后兼容
    return {'source_table': source, 'task_shape': 'table_records',
            'strategy': 'row', 'row_filter': None,
            'fields': [{'target': '股本', 'description': '本年股本'},
                       {'target': '资本公积', 'description': '本年资本公积'}]}


def _multi_plan():
    return {'source_tables': ['p1:t1', 'p2:t1'], 'source_table': 'p1:t1',
            'task_shape': 'table_records', 'strategy': 'row', 'row_filter': None,
            'fields': [{'target': '股本', 'description': '本年股本'},
                       {'target': '资本公积', 'description': '本年资本公积'}]}


def _period_filter():
    return {'kind': 'period_block',
            'period': {'start': '2025-01-01', 'end': '2025-06-30'},
            'label_column': {'index': 1}}


def _header_period_doc():
    """期间写在表头、行标签列是项目名称的合并权益表（会话17 badcase）。"""
    return {'file': {'name': 'equity.csv', 'kind': 'csv'},
            'pages': [{'index': 1, 'space': 'source', 'texts': [], 'tables': []}],
            'stitched_tables': [{
                'source_id': 's1',
                'headers': ['项目', '2025年半年度/实收资本(或股本)', '资本公积'],
                'rows': [['一、上年期末余额', '100', '200'],
                         ['二、本年增减变动', '', '']],
                'parts': [{'page': 1, 'tbl': 0}],
                'coord': {'space': 'source'}}]}


def _row_period_doc():
    """期间写在行标签列、同一张表内按行堆叠期间的表。"""
    return {'file': {'name': 'period.csv', 'kind': 'csv'},
            'pages': [{'index': 1, 'space': 'source',
                       'texts': [], 'tables': [{
                           'source_id': 'p1:t1',
                           'headers': ['期间', '金额'],
                           'rows': [['2025-01-01', '100'], ['2025-06-30', '200']],
                           'coord': {'space': 'source'}}]}],
            'stitched_tables': []}


def _header_period_spec():
    return {'tables': [{'ref': 't0', 'role': 'record_source',
                        'source_id': 's1', 'unique': True}],
            'records': {'strategy': 'row', 'source_ref': 't0'},
            'fields': [
                {'target': '项目', 'type': 'string',
                 'pipeline': [{'op': 'cell', 'source': 't0',
                               'column': {'index': 1}}, {'op': 'trim'}]},
                {'target': '实收资本', 'type': 'number',
                 'pipeline': [{'op': 'cell', 'source': 't0',
                               'column': {'index': 2}}, {'op': 'number'}]}],
            'task_shape': 'table_records'}


def _spec():
    items = []
    for name in ('股本', '资本公积'):
        items.append({'target': name, 'type': 'number',
                      'pipeline': [{'op': 'cell', 'source': 't0',
                                    'column': {'name': name}}]})
    return {'extraction_mode': 'complex',
            'tables': [{'ref': 't0', 'role': 'record_source', 'index': 1}],
            'records': {'strategy': 'row', 'source_ref': 't0'},
            'fields': items}


class PlanStageTest(unittest.TestCase):
    def test_render_has_tables_and_query_without_pipeline(self):
        ctx = context.doc_to_context(_doc(), query='公司股东权益变动表')
        text = rule_plan_author.render(ctx, '抽取公司股东权益变动表股本')
        self.assertIn('公司股东权益变动表股本', text)
        self.assertIn('p1:t1', text)
        self.assertIn('source_tables', text)
        self.assertIn('不要 pipeline', text)
        self.assertIn('JSON 契约', text)

    def test_render_plan_v2_requires_all_cross_page_tables(self):
        ctx = context.doc_to_context(_doc(), query='公司股东权益变动表')
        text = rule_plan_author.render(ctx, '抽取所有行+列')
        self.assertIn('续表', text)
        self.assertIn('不能只选第一张', text)

    def test_parse_plan_valid_and_invalid(self):
        self.assertIsNotNone(rule_plan_author.parse_plan(_plan()))
        self.assertIsNone(rule_plan_author.parse_plan({'fields': []}))
        self.assertIsNone(rule_plan_author.parse_plan(
            dict(_plan(), task_shape='unknown')))
        self.assertIsNone(rule_plan_author.parse_plan('not a dict'))

    def test_plan_fields_keep_target_only(self):
        plan = rule_plan_author.parse_plan(
            dict(_plan(), fields=[{'target': '股本', 'pipeline': []}, '资本公积']))
        self.assertEqual([f['target'] for f in plan['fields']],
                         ['股本', '资本公积'])

    def test_parse_plan_legacy_single_becomes_one_element_list(self):
        plan = rule_plan_author.parse_plan(_plan())
        self.assertEqual(plan['source_tables'], ['p1:t1'])
        self.assertEqual(plan['source_table'], 'p1:t1')
        self.assertEqual(plan['prompt_version'], 'plan-v2.1')

    def test_parse_plan_multi_tables_dedup_and_order(self):
        plan = rule_plan_author.parse_plan(_multi_plan())
        self.assertEqual(plan['source_tables'], ['p1:t1', 'p2:t1'])
        self.assertEqual(plan['source_table'], 'p1:t1')

    def test_parse_plan_dedups_and_rejects_blank(self):
        plan = rule_plan_author.parse_plan(dict(
            _multi_plan(),
            source_tables=['p2:t1', '', 'p1:t1', 'p2:t1', 123, None]))
        self.assertEqual(plan['source_tables'], ['p2:t1', 'p1:t1'])
        self.assertEqual(plan['source_table'], 'p2:t1')
        self.assertIsNone(rule_plan_author.parse_plan(dict(
            _multi_plan(), source_tables=[])))


class TwoStageFlowTest(unittest.TestCase):
    def test_two_llm_calls_and_plan_injected_into_stage2(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            if isinstance(spec, dict) and spec.get('schema') == rule_plan_author.PLAN_SCHEMA:
                return _plan()
            return _spec()

        result = rule_author.generate_rule(
            _doc(), user_prompt='抽取公司股东权益变动表股本', llm_fn=llm_fn)
        self.assertEqual(len(calls), 2)
        self.assertIn('p1:t1', calls[1][0])
        self.assertIn('已完成的规划', calls[1][0])
        self.assertTrue(result.meta.get('two_stage'))
        self.assertEqual(result.meta['plan']['source_table'], 'p1:t1')

    def test_invalid_plan_falls_back_to_single_stage(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            if isinstance(spec, dict) and spec.get('schema') == rule_plan_author.PLAN_SCHEMA:
                return {'fields': []}  # 非法 plan
            return _spec()

        result = rule_author.generate_rule(
            _doc(), user_prompt='抽取股本', llm_fn=llm_fn)
        self.assertEqual(len(calls), 2)  # 仍旧两次（规划调用失败后退回）
        self.assertFalse(result.meta.get('two_stage'))

    def test_multiple_rules_skips_plan(self):
        payload = {'rules': [{'name': 'r1', 'spec': _spec()}]}
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            return payload

        rule_author.generate_rule(
            _doc(), user_prompt='抽取股本', llm_fn=llm_fn, multiple_rules=True)
        self.assertEqual(len(calls), 1, '多规则模式不应触发阶段1')
        for _prompt, spec in calls:
            self.assertNotEqual(
                (spec or {}).get('schema'), rule_plan_author.PLAN_SCHEMA)

    def test_precise_mode_skips_plan(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            return _spec()

        rule_author.generate_rule(
            _doc(), fields=[{'target': '股本'}], llm_fn=llm_fn)
        self.assertEqual(len(calls), 1)

    def test_multi_table_plan_injects_source_ids_and_bans_unique(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            if isinstance(spec, dict) and spec.get('schema') == rule_plan_author.PLAN_SCHEMA:
                return _multi_plan()
            return _spec()

        result = rule_author.generate_rule(
            _doc(), user_prompt='抽取合并所有者权益变动表所有行+列', llm_fn=llm_fn)
        self.assertEqual(len(calls), 2)
        injected = calls[1][0]
        self.assertIn('共 2 张', injected)
        self.assertIn('p2:t1', injected)
        self.assertIn('禁止写 unique:true', injected)
        self.assertIn('source_ids', injected)
        self.assertIn('column 一律用 name', injected)
        self.assertTrue(result.meta.get('two_stage'))
        self.assertEqual(result.meta['plan']['source_tables'], ['p1:t1', 'p2:t1'])

    def test_single_table_plan_keeps_legacy_injection(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            if isinstance(spec, dict) and spec.get('schema') == rule_plan_author.PLAN_SCHEMA:
                return _plan()
            return _spec()

        rule_author.generate_rule(
            _doc(), user_prompt='抽取股本', llm_fn=llm_fn)
        injected = calls[1][0]
        self.assertIn('source_id 填上面目标表 id', injected)
        self.assertNotIn('禁止写 unique:true', injected)

    def test_period_filter_dropped_when_period_is_in_header(self):
        plan = rule_plan_author.parse_plan(dict(
            _plan(source='s1'), row_filter=_period_filter()))
        repairs = rule_author._plan_filter_repairs(plan, _header_period_doc())
        self.assertIsNone(plan['row_filter'])
        self.assertTrue(repairs)
        self.assertIn('行过滤：无', rule_author._plan_injection(plan))

    def test_period_filter_kept_when_rows_have_date_markers(self):
        plan = rule_plan_author.parse_plan(dict(
            _plan(), row_filter=_period_filter()))
        repairs = rule_author._plan_filter_repairs(plan, _row_period_doc())
        self.assertEqual([], repairs)
        self.assertEqual(_period_filter(), plan['row_filter'])

    def test_selected_table_brief_has_human_id_scale_and_recall(self):
        doc = _header_period_doc()
        ctx = context.doc_to_context(doc, query='抽取2025年半年度的合并所有者权益变动表')
        briefs = rule_author._selected_table_briefs(['s1'], doc, ctx)
        self.assertEqual(1, len(briefs))
        self.assertIn('跨页表1(s1, 表头p1:t1)', briefs[0])
        self.assertIn('表头p1:t1', briefs[0])
        self.assertIn('2行×3列', briefs[0])
        self.assertIn('召回', briefs[0])

    def test_recall_ranking_labels_stitched_table_with_head_ref(self):
        doc = _header_period_doc()
        ctx = context.doc_to_context(
            doc, query='抽取2025年半年度的合并所有者权益变动表')
        emitted = []

        def capture(level, stage, event, msg, **fields):
            emitted.append(msg)

        with mock.patch.object(rule_author, 'emit_event', side_effect=capture):
            rule_author._emit_table_recall_ranking(ctx, doc)
        self.assertTrue(emitted)
        self.assertIn('跨页表1(s1, 表头p1:t1)', emitted[0])

    def test_plan_and_final_selected_table_events_emitted(self):
        emitted = []

        def capture(level, stage, event, msg, **fields):
            emitted.append((event, msg, fields))

        def llm_fn(prompt, spec):
            if (spec or {}).get('schema') == rule_plan_author.PLAN_SCHEMA:
                return dict(_plan(source='s1'), row_filter=_period_filter())
            return _header_period_spec()

        with mock.patch.object(rule_author, 'emit_event', side_effect=capture):
            rule_author.generate_rule(
                _header_period_doc(),
                user_prompt='抽取2025年半年度的合并所有者权益变动表',
                llm_fn=llm_fn)

        events = {event: (msg, fields) for event, msg, fields in emitted}
        self.assertIn('rule_plan_selected_tables', events)
        self.assertIn('rule_final_selected_tables', events)
        plan_msg, plan_fields = events['rule_plan_selected_tables']
        final_msg, final_fields = events['rule_final_selected_tables']
        self.assertIn('跨页表1(s1, 表头p1:t1)', plan_msg)
        self.assertEqual('s1', plan_fields['source_ids'])
        self.assertIn('跨页表1(s1, 表头p1:t1)', final_msg)
        self.assertEqual('s1', final_fields['source_ids'])
        self.assertEqual(2, final_fields['records_n'])

    def test_header_period_plan_generates_nonempty_rule(self):
        calls = []

        def llm_fn(prompt, spec):
            calls.append((prompt, spec))
            if (spec or {}).get('schema') == rule_plan_author.PLAN_SCHEMA:
                return dict(_plan(source='s1'), row_filter=_period_filter())
            return _header_period_spec()

        result = rule_author.generate_rule(
            _header_period_doc(),
            user_prompt='抽取2025年半年度的合并所有者权益变动表',
            llm_fn=llm_fn)
        self.assertEqual(len(calls), 2)
        self.assertIsNone(result.meta['plan']['row_filter'])
        self.assertIn('行过滤：无', calls[1][0])
        self.assertGreater(result.diagnostics.get('records_n') or 0, 0)
        self.assertEqual([], result.diagnostics.get('empty_fields') or [])


class LogLevelAndColorTest(unittest.TestCase):
    def test_key_selection_events_are_warn(self):
        doc = _header_period_doc()
        ctx = context.doc_to_context(
            doc, query='抽取2025年半年度的合并所有者权益变动表')
        levels = {}

        def capture(level, stage, event, msg, **fields):
            levels[event] = level

        with mock.patch.object(rule_author, 'emit_event', side_effect=capture):
            rule_author._emit_table_recall_ranking(ctx, doc)
            rule_author._emit_selected_tables(
                'rule_final_selected_tables', '最终选表', ['s1'], doc, ctx)
        self.assertEqual('warn', levels['table_recall_ranking'])
        self.assertEqual('warn', levels['rule_final_selected_tables'])

    def test_uvicorn_dict_config_keeps_console_formatter(self):
        cfg = logging_config.uvicorn_log_config()
        default_handler = cfg['handlers']['default']
        console = cfg['formatters'].get('console') or {}
        self.assertEqual('console', default_handler['formatter'])
        self.assertIn('ConsoleFormatter', console.get('()', ''))
        for name in ('file_info', 'file_warn', 'file_error'):
            self.assertEqual('standard', cfg['handlers'][name]['formatter'])

    def test_console_formatter_colors_only_level_and_task_tag(self):
        formatter = logging_config.ConsoleFormatter(
            logging_config._CONSOLE_FORMAT, logging_config._DATEFMT)
        record = logging.LogRecord(
            'c1_structure.tasklog', logging.INFO, __file__, 1,
            '[doc_41] [WARN ] [rule] 最终选表 s2', (), None)
        text = formatter.format(record)
        self.assertIn('\033[90m', text)  # 时间戳/来源淡色
        self.assertIn('\033[32m INFO\033[0m', text)  # 级别 token 绿色
        self.assertIn('\033[33m[WARN ]\033[0m', text)  # 只有标签 token 黄色
        self.assertTrue(text.endswith('[WARN ]\033[0m [rule] 最终选表 s2'))

    def test_console_formatter_aligns_message_start(self):
        formatter = logging_config.ConsoleFormatter(
            logging_config._CONSOLE_FORMAT, logging_config._DATEFMT)
        rec = logging.LogRecord(
            'c1_structure.app', logging.WARNING, __file__, 1, '第一条', (), None)
        rec.request_id = 'a' * 24
        long_line = formatter.format(rec)
        rec.request_id = '-'
        rec.name = 'c1_structure.a.very.long.logger.name.that.exceeds.width.limit'
        short_line = formatter.format(rec)
        for line in (long_line, short_line):
            plain = re.sub(r'\033\[[0-9;]*m', '', line)
            self.assertIn('WARN --- ', plain)
            self.assertIn(' : ', plain)
        # 消息起点都落在同一个 ' : ' 分隔处（定宽列长度一致）。
        self.assertEqual(long_line.index(' : '), short_line.index(' : '))

    def test_console_formatter_abbreviates_warning_and_critical(self):
        formatter = logging_config.ConsoleFormatter(
            logging_config._CONSOLE_FORMAT, logging_config._DATEFMT)
        for level, abbr in ((logging.WARNING, 'WARN'),
                            (logging.CRITICAL, 'FATAL')):
            rec = logging.LogRecord('x', level, __file__, 1, 'm', (), None)
            plain = re.sub(r'\033\[[0-9;]*m', '', formatter.format(rec))
            self.assertIn(' {} --- '.format(abbr), plain)
            self.assertNotIn(' {} --- '.format(logging.getLevelName(level)), plain)


class TaskLogWrapTest(unittest.TestCase):
    def test_long_event_wraps_fields_to_indented_lines(self):
        captured = []

        def capture(level, fmt, *args):
            captured.append(args[-1])

        with mock.patch.object(tasklog.logger, 'log', side_effect=capture):
            tasklog.TaskLog('doc_41').emit(
                'info', 'rule', '生成规则最终选表：跨页表2(s2)',
                event='rule_final_selected_tables', selected_tables='区域描述' * 40,
                source_ids='s2', records_n=29)
        self.assertEqual(1, len(captured))
        self.assertIn('\n    ', captured[0])
        self.assertIn('event=rule_final_selected_tables', captured[0])
        self.assertIn('records_n=29', captured[0])

    def test_short_event_stays_on_one_line(self):
        captured = []

        def capture(level, fmt, *args):
            captured.append(args[-1])

        with mock.patch.object(tasklog.logger, 'log', side_effect=capture):
            tasklog.TaskLog('doc_41').emit('info', 'rule', '开始', event='x')
        self.assertNotIn('\n', captured[0])
        self.assertIn('event=x', captured[0])


if __name__ == '__main__':
    unittest.main()
