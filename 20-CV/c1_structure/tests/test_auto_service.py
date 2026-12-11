import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from c1_structure import auto_service
from c1_structure.store import loader


class AutoServiceTests(unittest.TestCase):
    def setUp(self):
        self.doc = {'pages': []}
        self.intent = {'description': '设备巡检表', 'target_table': 'inspection'}
        self.spec = {'spec_version': 2, 'fields': [
            {'target': '设备名称', 'pipeline': []}]}
        self.schema = {'fields': [{'name': '设备名称', 'type': 'text'}]}
        self.result = SimpleNamespace(spec=self.spec, schema=self.schema)
        self.recs = [{'index': 1, 'values': {'设备名称': '泵机'}}]
        self.tpl = {'name': '自动规则', 'rule_id': 7,
                    'output_schema_json': self.schema,
                    'extraction_spec_json': self.spec, 'transform_json': None}
        self.task_ctx = {'file_id': 1, 'files': [{'file_id': 1, 'name': 'a.pdf'}]}
        self.log = Mock()
        self.state = patch.dict(auto_service.service.STATE,
                                {'running': False, 'started': 1, 'extract_results': []})
        self.state.start()
        self.addCleanup(self.state.stop)

    def _patches(self, plan, *, rules=None, result_ids=None):
        resolved = rules or [self.tpl]
        return [
            patch.object(auto_service.service, 'task_batch'),
            patch.object(auto_service.catalog, 'get_file', return_value={
                'id': 1, 'state': 'to_extract', 'name': 'a.pdf'}),
            patch.object(auto_service.content, 'get_extract', return_value=self.doc),
            patch.object(auto_service.service, 'resolve_rule',
                         side_effect=lambda rule_id: next(
                             t for t in resolved if t['rule_id'] == rule_id)),
            patch.object(auto_service.service, 'run_extract',
                         side_effect=lambda doc_id, rule_id, **kwargs: {
                             'ok': True, 'doc_id': doc_id, 'rule_id': rule_id,
                             'extract_result_id': (result_ids or [31])[resolved.index(
                                 next(t for t in resolved if t['rule_id'] == rule_id))],
                             'records_n': len(self.recs)}),
            patch.object(auto_service.catalog, 'create_rule',
                         side_effect=[t['rule_id'] for t in resolved]),
            patch.object(auto_service.catalog, 'get_extract_result',
                         return_value={'gate_result': {'status': 'passed'}}),
            patch.object(auto_service.catalog, 'ensure_extract_result',
                         side_effect=list(result_ids or [31])),
            patch.object(auto_service.content_db, 'save_records'),
            patch.object(auto_service.catalog, 'finish_extract_result'),
            patch.object(auto_service.catalog, 'list_rules', return_value=[]),
            patch.object(auto_service.catalog, 'set_state'),
            (patch.object(auto_service.load_planner, 'plan_for_extract_result',
                          side_effect=plan) if isinstance(plan, list) else
             patch.object(auto_service.load_planner, 'plan_for_extract_result',
                          return_value=plan)),
            patch.object(auto_service.load_planner, 'save_intent'),
            patch.object(auto_service.service, 'launch_load'),
            patch.object(auto_service.catalog, 'create_binding'),
            patch.object(auto_service, '_finish'),
        ]

    def _run(self, plan, generator=None, intent=None, extractor=None, **kwargs):
        patches = self._patches(plan, **kwargs)
        for p in patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in reversed(patches)])
        if extractor is not None:
            resolved = kwargs.get('rules') or [self.tpl]
            ids = iter(kwargs.get('result_ids') or [31])
            def extract(doc_id, rule_id, **kwargs):
                records = extractor({'file_id': doc_id},
                                    next(t for t in resolved if t['rule_id'] == rule_id))
                return {'ok': True, 'doc_id': doc_id, 'rule_id': rule_id,
                        'extract_result_id': next(ids), 'records_n': len(records)}
            auto_service.service.run_extract.side_effect = extract
        auto_service._run(['a.pdf'], {}, self.log, self.task_ctx,
                          intent or self.intent,
                          generator or (lambda _doc, _intent: self.result))

    def test_ready_plan_never_writes_automatically(self):
        self._run({'status': 'ready', 'message': 'ready'})
        auto_service.service.launch_load.assert_not_called()
        auto_service.catalog.create_binding.assert_not_called()
        auto_service.catalog.create_rule.assert_called_once()
        self.assertEqual(
            '自动规则-资料1-a.pdf',
            auto_service.catalog.create_rule.call_args.kwargs['name'])
        auto_service.service.run_extract.assert_called_once_with(
            1, force=True, rule_id=7, prompt='设备巡检表', check_running=False)
        auto_service.load_planner.plan_for_extract_result.assert_called_once_with(
            31, datasource_code=None, table_intent=self.intent)
        auto_service.catalog.set_state.assert_called_with(1, 'to_review', None)
        self.assertEqual([31], [r['extract_result_id']
                                for r in auto_service.service.STATE['extract_results']])
        auto_service._finish.assert_called_once_with(
            'ready', None, '已生成1个抽取结果；聊天写库须逐条显式确认')

    def test_automatic_flow_produces_independent_results_and_plans(self):
        second = SimpleNamespace(
            spec={'spec_version': 2, 'fields': [
                {'target': '巡检日期', 'pipeline': []}]},
            schema={'fields': [{'name': '巡检日期', 'type': 'date'}]})
        plans = [{'status': 'ready', 'message': '设备表就绪'},
                 {'status': 'waiting_target', 'message': '日期待选表'}]
        rules = [self.tpl, dict(self.tpl, name='日期规则', rule_id=8,
                                extraction_spec_json=second.spec,
                                output_schema_json=second.schema)]
        intent = dict(self.intent, targets=[
            {'target_table': 'equipment'}, {'target_table': 'inspection_log'}])
        equipment_records = [{'index': 1, 'values': {'设备名称': '泵机'}}]
        date_records = [{'index': 1, 'values': {'巡检日期': '2026-11-28'}}]
        self._run(
            plans, generator=lambda _doc, _intent: [self.result, second],
            intent=intent, result_ids=[31, 32], rules=rules,
            extractor=lambda _doc, tpl: (
                equipment_records if tpl['rule_id'] == 7 else date_records))
        planner = auto_service.load_planner.plan_for_extract_result
        self.assertEqual(2, auto_service.service.run_extract.call_count)
        self.assertEqual([7, 8], [c.kwargs['rule_id']
                                   for c in auto_service.service.run_extract.call_args_list])
        self.assertEqual([31, 32], [c.args[0]
                                   for c in planner.call_args_list])
        self.assertEqual('equipment', planner.call_args_list[0].kwargs['table_intent']['target_table'])
        self.assertEqual('inspection_log', planner.call_args_list[1].kwargs['table_intent']['target_table'])
        summaries = auto_service.service.STATE['extract_results']
        self.assertEqual([31, 32], [s['extract_result_id'] for s in summaries])
        self.assertEqual([7, 8], [s['rule_id'] for s in summaries])
        auto_service.service.launch_load.assert_not_called()
        auto_service.catalog.create_binding.assert_not_called()
        self.assertEqual('results_ready', auto_service._finish.call_args.args[0])

    def test_existing_parse_artifact_skips_reparse(self):
        patches = self._patches({'status': 'waiting_target', 'message': 'choose table'})
        for p in patches:
            p.start()
        try:
            auto_service.catalog.get_file.return_value = {
                'id': 1, 'state': 'to_review', 'name': 'a.pdf'}
            with patch.object(auto_service, '_find_reusable_rule',
                              return_value=self.tpl):
                auto_service._run([], {}, self.log, self.task_ctx,
                                  self.intent, None, parsed=True)
            auto_service.service.task_batch.assert_not_called()
            auto_service.service.run_extract.assert_called_once_with(
                1, force=True, rule_id=7, prompt='设备巡检表', check_running=False)
            self.assertTrue(any(c.kwargs.get('event') == 'parse_reused'
                                for c in self.log.info.call_args_list))
        finally:
            for p in reversed(patches):
                p.stop()

    def test_rule_reuse_rejects_candidate_without_resolving(self):
        with patch('c1_structure.agent.rule_reuse.best_candidate', return_value=None), \
                patch.object(auto_service.catalog, 'list_rules', return_value=[]), \
                patch.object(auto_service.service, 'resolve_rule') as resolve:
            self.assertIsNone(auto_service._find_reusable_rule(
                self.doc, self.intent, self.log))
            resolve.assert_not_called()

    def test_rule_reuse_resolves_single_rule_row(self):
        candidate = {'id': 7, 'name': '自动规则', 'reuse_score': 0.9}
        with patch('c1_structure.agent.rule_reuse.best_candidate',
                   return_value=candidate), \
                patch.object(auto_service.catalog, 'list_rules', return_value=[]), \
                patch.object(auto_service.service, 'resolve_rule',
                             return_value=self.tpl) as resolve:
            self.assertIs(auto_service._find_reusable_rule(
                self.doc, self.intent, self.log), self.tpl)
        resolve.assert_called_once_with(7)

    def test_reusable_rule_skips_generation_and_version_creation(self):
        patches = self._patches({'status': 'waiting_target', 'message': 'choose table'})
        for p in patches:
            p.start()
        try:
            generator = Mock()
            with patch.object(auto_service, '_find_reusable_rule',
                              return_value=self.tpl):
                auto_service._run(['a.pdf'], {}, self.log, self.task_ctx,
                                  self.intent, generator)
            generator.assert_not_called()
            auto_service.catalog.create_rule.assert_not_called()
            auto_service.service.run_extract.assert_called_once_with(
                1, force=True, rule_id=7, prompt='设备巡检表', check_running=False)
            auto_service.service.run_extract.assert_called_once()
            events = [c.kwargs.get('event') for c in self.log.stage.call_args_list
                      + self.log.ok.call_args_list]
            self.assertIn('parse_complete', events)
            self.assertIn('rule_extract_complete', events)
        finally:
            for p in reversed(patches):
                p.stop()

    def test_auto_processing_never_runs_unconfirmed_row_fallback(self):
        patches = self._patches({'status': 'waiting_target', 'message': 'choose'})
        for p in patches:
            p.start()
        try:
            auto_service._run(['a.pdf'], {}, self.log, self.task_ctx,
                              self.intent, lambda _doc, _intent: self.result)
            auto_service.service.run_extract.assert_called_once()
        finally:
            for p in reversed(patches):
                p.stop()

    def test_v3_rule_does_not_run_row_fallback_again(self):
        self.tpl['extraction_spec_json'] = {'spec_version': 3, 'fields': []}
        patches = self._patches({'status': 'waiting_target', 'message': 'choose'})
        for p in patches:
            p.start()
        try:
            auto_service._run(['a.pdf'], {}, self.log, self.task_ctx,
                              self.intent, lambda _doc, _intent: self.result)
            auto_service.service.run_extract.assert_called_once()
        finally:
            for p in reversed(patches):
                p.stop()

    def test_single_generation_result_is_not_dropped_as_zero_candidates(self):
        """回归：自然语言单规则返回 GenerationResult(rules=None) 时必须继续落库。"""
        from c1_structure.agent.rule_author import GenerationResult
        single = GenerationResult(
            spec=self.spec, schema=self.schema, confidence=0.5,
            diagnostics={'records_n': 1}, meta={}, name='自动规则')
        self._run({'status': 'ready', 'message': 'ready'},
                  generator=lambda _doc, _intent: single)
        auto_service.catalog.create_rule.assert_called_once()
        auto_service.service.run_extract.assert_called_once()
        auto_service._finish.assert_called_once_with(
            'ready', None, '已生成1个抽取结果；聊天写库须逐条显式确认')

    def test_stub_rule_stops_before_result_creation(self):
        patches = self._patches({'status': 'ready'})
        for p in patches:
            p.start()
        try:
            empty = SimpleNamespace(
                spec={'spec_version': 2, 'fields': [], '_stub': True},
                schema={'fields': []})
            auto_service._run(['a.pdf'], {}, self.log, self.task_ctx,
                              self.intent, lambda _doc, _intent: empty)
            auto_service.catalog.create_rule.assert_not_called()
            auto_service.catalog.ensure_extract_result.assert_not_called()
            auto_service.service.run_extract.assert_not_called()
            auto_service.service.launch_load.assert_not_called()
            self.assertEqual('rule_empty', auto_service._finish.call_args.args[0])
            auto_service.catalog.set_state.assert_called_once_with(
                1, 'to_review', '自动规则未生成有效字段')
        finally:
            for p in reversed(patches):
                p.stop()

    def test_extract_failure_marks_result_failed_and_stops_flow(self):
        self._run({'status': 'ready', 'message': 'ready'},
                  extractor=lambda *_: (_ for _ in ()).throw(RuntimeError('抽取中断')))
        auto_service.catalog.finish_extract_result.assert_not_called()
        auto_service.service.run_extract.assert_called_once()
        auto_service.load_planner.plan_for_extract_result.assert_not_called()
        auto_service.catalog.set_state.assert_called_once_with(
            1, 'failed', '抽取中断')
        self.assertEqual(('error', '抽取中断', '抽取中断'),
                         auto_service._finish.call_args.args)

    def test_result_creation_failure_does_not_finish_missing_result(self):
        with patch.object(auto_service.service, 'run_extract',
                          side_effect=RuntimeError('结果创建失败')) as extract, \
                patch.object(auto_service.catalog, 'finish_extract_result') as finish:
            with self.assertRaisesRegex(RuntimeError, '结果创建失败'):
                auto_service._extract_one(1, self.doc, self.tpl, self.log)
        extract.assert_called_once()
        finish.assert_not_called()

    def test_apply_plan_requires_literal_explicit_confirmation_before_any_write(self):
        for value in (None, False, 1, 'true', {}, []):
            with self.subTest(confirmed=value), \
                    patch.object(auto_service.load_planner,
                                 'plan_for_extract_result') as planner, \
                    patch.object(auto_service.catalog, 'create_binding') as create, \
                    patch.object(auto_service.content_db, 'set_review') as review, \
                    patch.object(auto_service.service, 'launch_load') as launch:
                with self.assertRaises(auto_service.Conflict):
                    auto_service.apply_plan(31, {'confirmed': value})
                planner.assert_not_called()
                create.assert_not_called()
                review.assert_not_called()
                launch.assert_not_called()

    def test_apply_plan_preserves_partial_mapping_and_confirms_only_result(self):
        ready = {'status': 'ready', 'message': 'ready',
                 'target': {'datasource_id': 2, 'datasource_code': 'biz',
                            'table': 'inspection',
                            'table_code': 'biz.inspection'},
                 'mapping': {'complete': True, 'write_mode': 'upsert',
                             'business_key': ['equipment_code'],
                             'field_map': {'设备编号': 'equipment_code',
                                           '设备名称': 'equipment_name'},
                             'available_columns': [
                                 {'name': 'equipment_code', 'type': 'varchar'},
                                 {'name': 'equipment_name', 'type': 'varchar'},
                                 {'name': 'ignored_note', 'type': 'text'}]}}
        records = [{'index': i, 'values': {}, 'review': {'state': state}}
                   for i, state in enumerate(('pending', 'edited', 'confirmed'))]
        intent = {'confirmed': True, 'target_table': 'inspection',
                  'datasource_id': 2, 'datasource_code': 'biz',
                  'field_map': ready['mapping']['field_map'],
                  'write_mode': 'upsert', 'business_keys': ['equipment_code']}
        with patch.object(auto_service.load_planner, 'plan_for_extract_result',
                          return_value=ready) as planner, \
                patch.object(auto_service.catalog, 'get_extract_result',
                             return_value={'id': 31, 'doc_id': 1}), \
                patch.object(auto_service.catalog, 'get_binding',
                             return_value=None), \
                patch.object(auto_service.catalog, 'list_load_tables',
                             return_value=[{'id': 55, 'code': 'biz.inspection',
                                            'datasource_id': 2,
                                            'datasource_code': 'biz',
                                            'target_table': 'inspection',
                                            'fields': ready['mapping']['available_columns']}]), \
                patch.object(auto_service.catalog, 'create_binding',
                             return_value=55) as create, \
                patch.object(auto_service.content_db, 'get_records',
                             return_value={'records': records}), \
                patch.object(auto_service.content_db, 'set_review') as review, \
                patch.object(auto_service.catalog, 'confirm_binding') as confirm, \
                patch.object(auto_service.service, 'launch_load',
                             return_value={'ok': True}) as launch:
            self.assertEqual({'ok': True}, auto_service.apply_plan(31, intent))
        planner.assert_called_once_with(31, datasource_code='biz', table_intent=intent)
        create.assert_called_once_with(
            31, 'biz.inspection', {'设备编号': 'equipment_code', '设备名称': 'equipment_name'},
            'upsert', ['equipment_code'])
        review.assert_called_once_with(31, [0, 1], 'confirmed')
        confirm.assert_called_once_with(55)
        launch.assert_called_once_with(31, background=True)

    def test_apply_plan_blocks_incomplete_or_empty_mapping_before_writes(self):
        for plan in (
            {'status': 'mapping_incomplete', 'message': 'bad'},
            {'status': 'ready', 'message': 'ready',
             'target': {'datasource_id': 2, 'datasource_code': 'biz',
                        'table': 'inspection'},
             'mapping': {'field_map': {}}},
        ):
            with self.subTest(plan=plan), \
                    patch.object(auto_service.load_planner,
                                 'plan_for_extract_result', return_value=plan), \
                    patch.object(auto_service.catalog, 'create_binding') as create, \
                    patch.object(auto_service.service, 'launch_load') as launch:
                with self.assertRaises(auto_service.Conflict):
                    auto_service.apply_plan(31, {'confirmed': True})
                create.assert_not_called()
                launch.assert_not_called()

    def test_apply_plan_cannot_retarget_confirmed_binding(self):
        plan = {'status': 'ready', 'message': 'ready',
                'target': {'datasource_id': 2, 'datasource_code': 'biz',
                           'table': 'other'},
                'mapping': {'field_map': {'设备名称': 'device_name'}}}
        binding = {'id': 55, 'status': 'confirmed'}
        with patch.object(auto_service.load_planner, 'plan_for_extract_result',
                          return_value=plan), \
                patch.object(auto_service.catalog, 'get_extract_result',
                             return_value={'id': 31, 'doc_id': 1}), \
                patch.object(auto_service.catalog, 'get_binding', return_value=binding), \
                patch.object(auto_service, '_target_table', return_value={'id': 55}), \
                patch.object(auto_service.catalog, 'update_binding') as update, \
                patch.object(auto_service.service, 'launch_load') as launch:
            with self.assertRaises(auto_service.Conflict):
                auto_service.apply_plan(31, {'confirmed': True})
            update.assert_not_called()
            launch.assert_not_called()


class PartialWriteTests(unittest.TestCase):
    def test_write_record_excludes_unmapped_fields(self):
        class Cursor:
            lastrowid = 7

            def __init__(self):
                self.sql = None
                self.params = None

            def execute(self, sql, params):
                self.sql, self.params = sql, params

        cur = Cursor()
        action, pk = loader.write_record(
            cur, 'inspection', {'设备名称': 'device_name'},
            {'设备名称': '泵机', '忽略字段': '不写入'}, 'insert', [],
            extra_values={'file_id': 1, 'record_id': 2})
        self.assertEqual('insert', action)
        self.assertEqual('7', pk)
        self.assertIn('`device_name`,`file_id`,`record_id`', cur.sql)
        self.assertNotIn('忽略字段', cur.sql)
        self.assertEqual(['泵机', 1, 2], cur.params)

    def test_preflight_accepts_partial_mapping_with_all_source_fields(self):
        from c1_structure.store import loader as loader_mod
        fields = ['设备名称', '设备编号', '备注']
        mapping = {'设备名称': 'device_name'}
        with patch.object(loader_mod, 'list_columns', return_value=[
                {'name': 'device_name'}, {'name': 'equipment_code'},
                {'name': 'note'}, {'name': 'file_id'}, {'name': 'record_id'}]):
            self.assertEqual(
                ['device_name', 'equipment_code', 'note', 'file_id', 'record_id'],
                loader_mod.preflight({'id': 2}, 'inspection', mapping,
                                     'insert', fields))
            with self.assertRaises(loader_mod.BadRequest):
                loader_mod.preflight({'id': 2}, 'inspection',
                                     {'设备名称': 'device_name',
                                      '设备编号': 'equipment_code'},
                                     'upsert', fields)


class LaunchExistingCleanupTests(unittest.TestCase):
    """验证清理由 catalog 层执行、且不触碰入库绑定。"""

    def test_purge_only_touches_extract_tables(self):
        from c1_structure.store.catalog import results as results_mod
        cur = Mock()
        cur.fetchall.return_value = [(11,), (12,)]
        conn = Mock()
        conn.cursor.return_value.__enter__ = Mock(return_value=cur)
        conn.cursor.return_value.__exit__ = Mock(return_value=False)
        with patch.object(results_mod.db, 'connect', return_value=conn):
            n = results_mod.purge_extract_results_only(5)
        self.assertEqual(n, 2)
        sql = ' '.join(str(c) for c in cur.execute.call_args_list)
        self.assertIn('c1_extract_result', sql)
        self.assertIn('c1_extract_record', sql)
        # 同步断开聊天会话对已删结果的选中引用，防失效 result_id
        self.assertIn('c1_chat_thread_doc', sql)
        self.assertIn('selected_result_id=NULL', sql)
        self.assertNotIn('c1_load_binding', sql)
        self.assertNotIn('c1_load_receipt', sql)
        conn.commit.assert_called_once()

    def test_launch_source_references_purge(self):
        import inspect
        src = inspect.getsource(auto_service.launch_existing)
        self.assertIn('purge_extract_results_only', src)

    def test_launch_existing_with_prior_results_does_not_deadlock(self):
        # 真实回调会再次获取 service.LOCK；若日志仍在锁内发射，第二次抽取会卡死请求线程。
        state = patch.dict(auto_service.service.STATE, {
            'running': False, 'logs': [], 'stage': 'ready',
            'error': None, 'extract_results': []})

        def on_log(row):
            with auto_service.service.LOCK:
                auto_service.service.STATE['logs'].append(row)

        box = {}
        done = threading.Event()

        def call():
            try:
                box['result'] = auto_service.launch_existing(
                    35, {'description': '抽取社会信用编码'})
            except Exception as exc:  # 让断言显示具体异常而非空白超时
                box['error'] = exc
            finally:
                done.set()

        patches = [
            state,
            patch.object(auto_service.catalog, 'get_file', return_value={
                'id': 35, 'name': '证照.pdf', 'doc_type': 'pdf'}),
            patch.object(auto_service.content, 'get_extract', return_value={'pages': []}),
            patch.object(auto_service.catalog, 'purge_extract_results_only',
                         return_value=2),
            patch.object(auto_service.load_planner, 'save_intent'),
            patch.object(auto_service.service, '_on_log', side_effect=on_log),
            patch.object(auto_service, 'threading',
                         SimpleNamespace(Thread=Mock())),
        ]
        for p in patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in reversed(patches)])
        worker = threading.Thread(target=call, daemon=True)
        worker.start()
        self.assertTrue(done.wait(3), 'launch_existing 在清除旧结果后发生死锁')
        self.assertIn('result', box, box.get('error'))
        self.assertTrue(box['result']['ok'])
        events = [row.get('event') for row in auto_service.service.STATE['logs']]
        self.assertIn('prior_results_cleared', events)
        self.assertIn('existing_extract_start', events)
        auto_service.threading.Thread.assert_called_once()

    def test_launch_existing_resets_running_state_if_start_fails(self):
        state = patch.dict(auto_service.service.STATE, {
            'running': False, 'logs': [], 'stage': 'ready',
            'error': None, 'extract_results': []})
        patches = [
            state,
            patch.object(auto_service.catalog, 'get_file', return_value={
                'id': 35, 'name': '证照.pdf', 'doc_type': 'pdf'}),
            patch.object(auto_service.content, 'get_extract', return_value={'pages': []}),
            patch.object(auto_service.catalog, 'purge_extract_results_only',
                         return_value=1),
            patch.object(auto_service.load_planner, 'save_intent',
                         side_effect=RuntimeError('意图保存失败')),
        ]
        for p in patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in reversed(patches)])
        with self.assertRaisesRegex(RuntimeError, '意图保存失败'):
            auto_service.launch_existing(35, {'description': '抽取社会信用编码'})
        self.assertFalse(auto_service.service.STATE['running'])
        self.assertEqual('error', auto_service.service.STATE['stage'])
        self.assertIn('意图保存失败', auto_service.service.STATE['error'])


class AutoRuleNameTests(unittest.TestCase):
    """自动规则名要能看出来源，且满足 name varchar(128) 唯一约束。"""

    def setUp(self):
        self.item = SimpleNamespace(
            spec={'fields': [{'target': '字段'}]},
            schema={'fields': [{'name': '字段'}]})

    def _name(self, **kwargs):
        return auto_service._rule_parts(
            self.item, 0, 36, '抽取股东投入资本', **kwargs)['name']

    def test_name_contains_doc_id_and_file_name(self):
        self.assertEqual('自动规则-资料36-报表.pdf',
                         self._name(file_name='报表.pdf'))

    def test_name_without_file_name_still_has_doc_id(self):
        self.assertEqual('自动规则-资料36', self._name())

    def test_duplicate_name_gets_increment_suffix(self):
        used = {'自动规则-资料36-报表.pdf'}
        self.assertEqual('自动规则-资料36-报表.pdf-2',
                         self._name(file_name='报表.pdf', used_names=used))
        used.add('自动规则-资料36-报表.pdf-2')
        self.assertEqual('自动规则-资料36-报表.pdf-3',
                         self._name(file_name='报表.pdf', used_names=used))

    def test_long_file_name_is_truncated_to_fit_column(self):
        name = self._name(file_name=('很长的资料名称' * 30) + '.pdf')
        self.assertLessEqual(len(name), 128)
        self.assertTrue(name.startswith('自动规则-资料36-'))

    def test_model_provided_name_is_preserved(self):
        named = SimpleNamespace(name='公司股东权益变动表上半年数据',
                                spec=self.item.spec, schema=self.item.schema)
        parts = auto_service._rule_parts(
            named, 0, 36, '抽取股东投入资本', file_name='报表.pdf')
        self.assertEqual('公司股东权益变动表上半年数据', parts['name'])
        self.assertEqual('抽取股东投入资本', parts['description'])


class GeneratedRulesNormalizationTests(unittest.TestCase):
    """生成产物 → 规则列表：单规则不能被 rules 属性误判为零候选。"""

    def setUp(self):
        self.spec = {'spec_version': 2, 'fields': [{'target': '字段'}]}
        self.schema = {'fields': [{'name': '字段', 'type': 'text'}]}

    def _result(self, rules=None):
        from c1_structure.agent.rule_author import GenerationResult
        return GenerationResult(self.spec, self.schema, 0.5, {}, {}, rules=rules)

    def test_single_result_with_rules_none_yields_one(self):
        single = self._result()
        self.assertEqual([single], auto_service._generated_rules(single))

    def test_multi_result_yields_all_rules(self):
        first, second = self._result(), self._result()
        self.assertEqual([first, second],
                         auto_service._generated_rules(self._result([first, second])))

    def test_explicit_empty_rules_stays_zero(self):
        self.assertEqual([], auto_service._generated_rules(self._result([])))

    def test_list_is_passthrough(self):
        items = [self._result(), self._result()]
        self.assertIs(items, auto_service._generated_rules(items))

    def test_dict_with_rules_prefers_rules(self):
        items = [self._result()]
        self.assertEqual(items,
                         auto_service._generated_rules({'rules': items, 'spec': self.spec}))

    def test_dict_without_rules_is_single_candidate(self):
        item = {'spec': self.spec, 'schema': self.schema}
        self.assertEqual([item], auto_service._generated_rules(item))

    def test_plain_object_without_rules_attribute_is_single_candidate(self):
        item = SimpleNamespace(spec=self.spec, schema=self.schema)
        self.assertEqual([item], auto_service._generated_rules(item))


class SingleRulePerExtractionTest(unittest.TestCase):
    def test_single_intent_uses_one_rule(self):
        self.assertFalse(auto_service._wants_multiple_rules(
            {'description': '抽取股东权益变动表25年上半年的数据'}))
        self.assertFalse(auto_service._wants_multiple_rules(
            {'description': '抽取多个表', 'targets': [{'name': 'A'}]}))

    def test_explicit_multiple_targets_allow_multiple_rules(self):
        self.assertTrue(auto_service._wants_multiple_rules(
            {'description': '分别抽取A表和B表',
             'targets': [{'name': 'A'}, {'name': 'B'}]}))


class TerminalChatReceiptTests(unittest.TestCase):
    """后台抽取的失败/空结果终态要显式回写会话，避免聊天端看起来卡住。"""

    def setUp(self):
        self.state = patch.dict(auto_service.service.STATE, {
            'running': True, 'started': 1, 'file_id': 42,
            'chat_thread_id': 18, 'extract_results': []})
        self.state.start()
        self.addCleanup(self.state.stop)

    def test_rule_empty_posts_assistant_message(self):
        with patch.object(auto_service.catalog.chat, 'add_message') as add:
            auto_service._finish('rule_empty', None,
                                 '规则生成为空占位；自动处理需要 live 模式或有效规则')
        add.assert_called_once()
        args, kwargs = add.call_args
        self.assertEqual((18, 'assistant'), args[:2])
        self.assertIn('未能产出数据', args[2])
        self.assertEqual('rule_empty', args[4]['stage'])
        self.assertEqual(42, kwargs['doc_id'])

    def test_error_posts_failure_reason(self):
        with patch.object(auto_service.catalog.chat, 'add_message') as add:
            auto_service._finish('error', RuntimeError('boom'), '抽取失败：boom')
        add.assert_called_once()
        self.assertIn('抽取失败', add.call_args[0][2])

    def test_ready_stage_does_not_post_duplicate(self):
        with patch.object(auto_service.catalog.chat, 'add_message') as add:
            auto_service._finish('ready', None, '已生成1个抽取结果')
        add.assert_not_called()

    def test_non_chat_launch_does_not_post(self):
        with patch.dict(auto_service.service.STATE, {'chat_thread_id': None}):
            with patch.object(auto_service.catalog.chat, 'add_message') as add:
                auto_service._finish('rule_empty', None, '占位')
        add.assert_not_called()

    def test_chat_write_failure_does_not_break_finish(self):
        with patch.object(auto_service.catalog.chat, 'add_message',
                          side_effect=RuntimeError('db down')):
            auto_service._finish('rule_empty', None, '占位')
        self.assertFalse(auto_service.service.STATE['running'])
        self.assertEqual('rule_empty', auto_service.service.STATE['stage'])


if __name__ == '__main__':
    unittest.main()
