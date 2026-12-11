"""自然语言自动处理编排：解析 → 规则复用/生成 → 多结果抽取 → 单结果入库规划。"""
import os
import logging
import threading
import time
import traceback

from . import service, collect
from .store import catalog, content, content_db, load_planner
from . import tasklog
from .logging_config import emit_event, run_with_task_log, text_fingerprint
from .store.errors import BadRequest, Conflict

logger = logging.getLogger(__name__)


def launch(paths, params, warns, ctx, intent, *, rule_generator=None):
    """登记资料并启动单文档自动处理线程。"""
    intent = load_planner.normalize_intent(intent)
    description = str(intent.get('description') or intent.get('prompt') or '').strip()
    if not description:
        raise BadRequest('自动处理需要自然语言描述')
    for f in ctx:
        fid = f['file_id']
        catalog.set_state(fid, 'pending', '')
        catalog.set_params(fid, params)
        load_planner.save_intent(fid, intent)
        f['state'] = 'pending'
    doc_id = ctx[0]['file_id']
    label = 'doc_{}'.format(doc_id)
    log = tasklog.TaskLog(label, on_emit=service._on_log)
    task_ctx = {'file_id': doc_id, 'files': ctx, 'created_at': service._now(),
                'in_scratch': os.path.dirname(paths[0])}
    with service.LOCK:
        service.STATE.update(
            running=True, ready=False, error=None, steps=[], cases=[],
            started=time.time(), elapsed=0,
            params={k: v for k, v in params.items() if not k.startswith('_')},
            warnings=warns, logs=[], progress=0, stage='auto',
            rule=None, file_id=doc_id,
            task_id=doc_id, test_mode=False, extract_results=[], clarification=None,
            chat_thread_id=None)
    log.stage('auto', '资料 {} · 自动处理开始（需求：{}）'.format(
        doc_id, description[:80]),
              event='auto_start', file_id=doc_id, files=len(paths),
              references=len(ctx) - 1, description=description[:200],
              output_fields=intent.get('output_fields') or [],
              targets=intent.get('targets') or [])
    threading.Thread(target=run_with_task_log,
                     args=(log, _run, paths, params, log, task_ctx,
                           intent, rule_generator),
                     daemon=True).start()
    return {'ok': True, 'count': len(paths), 'file_id': doc_id,
            'task_id': doc_id, 'warnings': warns}


def launch_existing(file_id, intent, *, chat_thread_id=None):
    """复用已有解析产物，按自然语言需求生成规则并抽取。"""
    intent = load_planner.normalize_intent(intent)
    description = str(intent.get('description') or intent.get('prompt') or '').strip()
    if not description:
        raise BadRequest('自动抽取需要自然语言描述')
    f = catalog.get_file(file_id)
    if f is None:
        raise BadRequest('资料不存在')
    doc = content.get_extract(file_id)
    if doc is None:
        raise Conflict('资料尚未完成解析，请先等待解析完成')
    doc_id = f['id']
    label = 'doc_{}'.format(doc_id)
    log = tasklog.TaskLog(label, on_emit=service._on_log)
    task_ctx = {'file_id': doc_id, 'files': [{
        'file_id': doc_id, 'name': f.get('name'), 'doc_type': f.get('doc_type')}],
        'created_at': service._now(), 'in_scratch': None}
    with service.LOCK:
        if service.STATE.get('running'):
            raise Conflict('已有任务正在处理，请等待其完成')
        # 聊天里每次发送抽取需求：先清除该资料之前的全部抽取结果与逐格记录，
        # 保留解析产物、规则库和入库绑定/业务数据，从解析结果重新走全过程。
        cleared = catalog.purge_extract_results_only(doc_id)
        service.STATE.update(
            running=True, ready=False, error=None, steps=[], cases=[],
            started=time.time(), elapsed=0, params={}, warnings=[], logs=[],
            progress=5, stage='extract', rule=None, file_id=doc_id,
            task_id=doc_id, test_mode=False, extract_results=[], clarification=None,
            chat_thread_id=chat_thread_id)
    # TaskLog 的回调 service._on_log 会再次获取 service.LOCK（普通 Lock 不可重入），
    # 因此所有日志发射必须在锁外，否则第二次抽取清旧结果时请求线程会死锁。
    try:
        if cleared:
            log.warn('extract',
                     '已清除该资料之前的 {} 条抽取结果，从解析产物重新开始'.format(cleared),
                     event='prior_results_cleared', file_id=doc_id, cleared=cleared)
        load_planner.save_intent(doc_id, intent)
        log.stage('extract', '资料 {} · 使用已有解析产物开始抽取（需求：{}）'.format(
            doc_id, description[:80]),
                  event='existing_extract_start', file_id=doc_id,
                  description=description[:200],
                  output_fields=intent.get('output_fields') or [],
                  targets=intent.get('targets') or [])
        logger.info('event=existing_extract_launch file_id=%s intent_%s',
                    doc_id, text_fingerprint(description))
        threading.Thread(target=run_with_task_log,
                         args=(log, _run, [], {}, log, task_ctx, intent, None, True),
                         daemon=True).start()
    except Exception as exc:
        # 状态已在锁内置为 running，启动失败必须复位，避免页面永远卡在“处理中”。
        with service.LOCK:
            service.STATE.update(running=False, ready=False, stage='error',
                                 error=str(exc), chat_thread_id=None)
        logger.exception('event=existing_extract_launch_failed file_id=%s', doc_id)
        raise
    return {'ok': True, 'count': 1, 'file_id': doc_id,
            'task_id': doc_id, 'warnings': []}


def _find_reusable_rule(doc, intent, log):
    from .agent import rule_reuse
    description = str(intent.get('description') or intent.get('prompt') or '')
    try:
        rules_pool = catalog.list_rules()
        candidate = rule_reuse.best_candidate(
            description, rules_pool, doc,
            output_fields=intent.get('output_fields'))
        if not candidate:
            log.info('rule', '未找到可复用规则（现有 {} 条），将生成新规则'.format(
                len(rules_pool)), event='rule_reuse_miss',
                rules_pool=len(rules_pool),
                output_fields=intent.get('output_fields') or [])
            return None
        resolved = service.resolve_rule(candidate['id'])
    except Exception as exc:
        log.warn('rule', '规则复用检查失败，改为生成新规则：{}'.format(exc),
                 event='rule_reuse_failed', error_type=type(exc).__name__)
        return None
    log.info('rule', '复用规则 {}（相似度 {}%）'.format(
        resolved.get('name') or candidate.get('id'),
        round(candidate['reuse_score'] * 100)), event='rule_reused',
        rule_id=resolved.get('rule_id') or resolved.get('id'),
        reuse_score=round(candidate['reuse_score'] * 100))
    return resolved


def _wants_multiple_rules(intent):
    """一次自然语言抽取默认只生成一条规则、一个结果。

    只有显式给出多个目标（intent.targets）时才允许多规则并行；想从同一
    文档得到多个结果，应为不同目标分别建规则、分别执行。
    """
    targets = (intent or {}).get('targets')
    return isinstance(targets, list) and len(targets) > 1


def _generated_rules(result):
    """把生成产物归一为规则列表。

    单规则模式下 GenerationResult.rules=None、spec 在顶层；不能因为有
    rules 属性就当成多规则容器，否则已生成并通过校验的规则会被丢弃。
    显式空 rules（多规则零候选）仍保持零候选语义。
    """
    if isinstance(result, list):
        return result
    if isinstance(result, dict):
        rules = result.get('rules')
        if rules is not None:
            return list(rules) if isinstance(rules, list) else []
        return [result]
    rules = getattr(result, 'rules', None)
    if rules is not None:
        return list(rules)
    return [result]


def _rule_parts(item, index, doc_id, description, reference_doc_ids=None,
                used_names=None, file_name=None):
    spec = item.spec if hasattr(item, 'spec') else item.get('spec') if isinstance(item, dict) else item
    schema = item.schema if hasattr(item, 'schema') else item.get('schema') if isinstance(item, dict) else None
    if not schema:
        schema = {'fields': [
            {'name': f.get('target'), 'type': f.get('type') or 'text'}
            for f in (spec or {}).get('fields') or []
            if isinstance(f, dict) and f.get('target')]}
    name = item.get('name') if isinstance(item, dict) else getattr(item, 'name', None)
    item_description = item.get('description') if isinstance(item, dict) \
        else getattr(item, 'description', None)
    # 自动生成的规则名要能看出来源：模型没给名字时用「自动规则-资料ID-资料名」。
    # 不用时间戳——同一资料重新抽取时靠递增后缀去重，语义仍可读。
    name = str(name or '').strip()
    if not name:
        name = '自动规则-资料{}'.format(doc_id)
        doc_name = str(file_name or '').strip()
        if doc_name:
            name += '-' + doc_name
    name = name[:128]
    used_names = used_names if used_names is not None else set()
    base, suffix = name[:120], 2  # name 列 varchar(128)，留位给重名后缀
    while name in used_names:
        name = '{}-{}'.format(base, suffix)
        suffix += 1
    used_names.add(name)
    return {'name': name,
            'description': str(item_description or description)[:200],
            'output_schema_json': schema,
            'extraction_spec_json': spec,
            'reference_doc_ids_json': reference_doc_ids or [doc_id],
            'validation_report_json': item.get('diagnostics')
            if isinstance(item, dict) else getattr(item, 'diagnostics', None)}


def _extract_one(doc_id, doc, tpl, log, prompt=None):
    started = time.perf_counter()
    data = service.run_extract(
        doc_id, force=True, rule_id=tpl['rule_id'], prompt=prompt,
        check_running=False)
    result_id = data['extract_result_id']
    records_n = int(data.get('records_n') or 0)
    gate = catalog.get_extract_result(result_id).get('gate_result') or {}
    out_fields = (tpl.get('output_schema_json') or {}).get('fields') or []
    field_names = [str(f.get('name')) for f in out_fields if isinstance(f, dict) and f.get('name')]
    metrics = gate.get('metrics') or {}
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    log.ok('extract', '规则抽取完成：{} 条记录，门禁 {}，字段 {}，耗时 {}ms'.format(
        records_n, gate.get('status') or 'passed',
        '、'.join(field_names) if field_names else '—', elapsed_ms),
           event='rule_extract_complete', file_id=doc_id,
           rule_id=tpl['rule_id'], rule_name=tpl.get('name'),
           extract_result_id=result_id,
           records=records_n, gate_status=gate.get('status') or 'passed',
           gate_issues=(gate.get('blocking_errors') or []) + (gate.get('warnings') or []),
           anchored=metrics.get('anchored_value_count'),
           nonempty=metrics.get('nonempty_value_count'),
           fields=field_names,
           elapsed_ms=elapsed_ms)
    return result_id, records_n


def _intent_for_rule(intent, index):
    targets = intent.get('targets')
    if isinstance(targets, list) and index < len(targets) and isinstance(targets[index], dict):
        return load_planner.normalize_intent(dict(intent, **targets[index]))
    return intent


def _run(paths, params, log, task_ctx, intent, rule_generator, parsed=False):
    doc_id = task_ctx['file_id']
    started = time.perf_counter()
    try:
        t_parse_stage = time.perf_counter()
        if parsed:
            log.info('parse', '复用已有解析产物，跳过重新解析',
                     event='parse_reused', file_id=doc_id)
        else:
            service.task_batch(paths, params, log, task_ctx, finalize=False)
        tasklog.timing(log, 'parse', '解析阶段', t_parse_stage, file_id=doc_id)
        f = catalog.get_file(doc_id)
        if f is None or (not parsed and f['state'] != 'to_extract'):
            raise RuntimeError('解析未完成，自动处理停止')
        doc = content.get_extract(doc_id)
        if doc is None:
            raise RuntimeError('解析产物缺失，自动处理停止')
        with service.LOCK:
            service.STATE['progress'] = 20 if parsed else 45
        if not parsed:
            log.stage('parse', '解析完成，已生成页面、文本与表格产物',
                      event='parse_complete')

        t_rule_stage = time.perf_counter()
        reused = _find_reusable_rule(doc, intent, log)
        if reused is not None:
            rules = [reused]
        else:
            reference_docs = []
            reference_ids = []
            for item in task_ctx.get('files') or []:
                ref_id = item.get('file_id')
                if ref_id is None:
                    continue
                ref_doc = content.get_extract(ref_id)
                if ref_doc is None:
                    log.warn('rule', '参考附件 {} 无解析产物，已跳过'.format(ref_id))
                    continue
                reference_ids.append(ref_id)
                if ref_id != doc_id:
                    reference_docs.append({
                        'file_id': ref_id, 'name': item.get('name'),
                        'doc_type': item.get('doc_type'), 'doc': ref_doc})
            if rule_generator is None:
                from .agent import rule_author
                multiple = _wants_multiple_rules(intent)
                log.stage('rule', '开始根据自然语言生成抽取规则（需求：{}）'.format(
                    str(intent.get('description') or intent.get('prompt') or '')[:80]),
                          event='rule_generate_start', file_id=doc_id,
                          references=len(reference_ids), multiple_rules=multiple,
                          description=str(intent.get('description') or intent.get('prompt') or '')[:200],
                          output_fields=intent.get('output_fields') or [],
                          targets=intent.get('targets') or [])
                generated = rule_author.generate_rule(
                    doc,
                    user_prompt=intent.get('description') or intent.get('prompt'),
                    refs={'file_id': doc_id,
                          'reference_doc_ids': reference_ids},
                    doc_type=f.get('doc_type'), reference_docs=reference_docs,
                    multiple_rules=multiple)
            else:
                generated = rule_generator(doc, intent)
            used_names = {r['name'] for r in catalog.list_rules()}
            rules = []
            diagnostics = (getattr(generated, 'diagnostics', None)
                           if hasattr(generated, 'diagnostics') else
                           generated.get('diagnostics') if isinstance(generated, dict) else None)
            if isinstance(diagnostics, dict) and diagnostics.get('needs_clarification'):
                plan = {
                    'status': 'needs_clarification',
                    'message': diagnostics.get('question') or '请确认目标表范围',
                    'candidates': diagnostics.get('candidates') or [],
                    'semantic_plan': diagnostics.get('semantic_plan') or {},
                    'target': None, 'mapping': None,
                    'recommendations': [], 'warnings': [],
                }
                load_planner.save_intent(doc_id, plan)
                catalog.set_state(doc_id, 'to_review', plan['message'])
                with service.LOCK:
                    service.STATE['clarification'] = plan
                _finish('clarification', None, plan['message'])
                return
            generated_items = _generated_rules(generated)
            log.info('rule', '规则生成返回 {} 个候选：{}'.format(
                len(generated_items),
                '、'.join(str((getattr(it, 'name', None) or
                               (it.get('name') if isinstance(it, dict) else None)
                               or '未命名')[:30]) for it in generated_items)),
                event='rule_generate_complete', file_id=doc_id,
                candidates=len(generated_items),
                candidate_names=[str((getattr(it, 'name', None) or
                                      (it.get('name') if isinstance(it, dict) else None)
                                      or '未命名')[:30]) for it in generated_items])
            for index, item in enumerate(generated_items):
                parts = _rule_parts(
                    item, index, doc_id,
                    intent.get('description') or intent.get('prompt') or '',
                    reference_ids or None, used_names,
                    file_name=f.get('name') if f else None)
                spec = parts['extraction_spec_json'] or {}
                if not spec or spec.get('_stub') or not (spec.get('fields') or []):
                    log.warn('rule', '第{}条规则为空，已跳过'.format(index + 1),
                             event='rule_skipped', file_id=doc_id,
                             candidate_index=index + 1)
                    continue
                rule_id = catalog.create_rule(**parts)
                rules.append(service.resolve_rule(rule_id))
                log.info('rule', '规则已保存：{}（{}，{} 个字段）'.format(
                    parts['name'], spec.get('extraction_mode') or 'simple',
                    len(spec.get('fields') or [])),
                         event='rule_saved', file_id=doc_id, rule_id=rule_id,
                         rule_name=parts['name'],
                         extraction_mode=spec.get('extraction_mode') or 'simple',
                         fields=len(spec.get('fields') or []))
        tasklog.timing(log, 'rule', '规则阶段', t_rule_stage, file_id=doc_id,
                       reused=bool(reused), rules=len(rules))
        if not rules:
            plan = {'status': 'rule_empty',
                    'message': '规则生成为空占位；自动处理需要 live 模式或有效规则',
                    'target': None, 'mapping': None,
                    'recommendations': [], 'warnings': []}
            load_planner.save_intent(doc_id, plan)
            catalog.set_state(doc_id, 'to_review', '自动规则未生成有效字段')
            _finish(plan['status'], None, plan['message'])
            return

        summaries = []
        t_extract_stage = time.perf_counter()
        for index, tpl in enumerate(rules, 1):
            log.stage('extract', '开始按规则 {} 抽取中文字段'.format(tpl['name']),
                      event='extract_start', file_id=doc_id,
                      rule_id=tpl['rule_id'], rule_index=index,
                      rules=len(rules))
            result_id, records_n = _extract_one(
                doc_id, doc, tpl, log,
                _intent_for_rule(intent, index - 1).get('description') or
                _intent_for_rule(intent, index - 1).get('prompt'))
            t_plan = time.perf_counter()
            plan = load_planner.plan_for_extract_result(
                result_id,
                datasource_code=_intent_for_rule(intent, index - 1).get('datasource_code'),
                table_intent=_intent_for_rule(intent, index - 1))
            tasklog.timing(log, 'load', '入库规划', t_plan, file_id=doc_id,
                           extract_result_id=result_id)
            summaries.append({'extract_result_id': result_id,
                              'rule_id': tpl['rule_id'], 'rule_name': tpl['name'],
                              'records_n': records_n, 'plan': plan})
            plan_target = plan.get('target') or {}
            log.ok('extract', '抽取完成：{} 条记录，规则 {}；入库规划 {}（目标 {}，字段 {}）'.format(
                records_n, tpl['name'], plan['status'],
                plan_target.get('table') or '未确定',
                len((plan.get('mapping') or {}).get('field_map') or {})),
                event='extract_complete', file_id=doc_id,
                rule_id=tpl['rule_id'], extract_result_id=result_id,
                records=records_n, plan_status=plan['status'],
                plan_target=plan_target.get('table'),
                plan_mapped_fields=len((plan.get('mapping') or {}).get('field_map') or {}),
                plan_recommendations=[r.get('table') for r in (plan.get('recommendations') or [])
                                      if isinstance(r, dict)],
                plan_warnings=plan.get('warnings') or [])
        tasklog.timing(log, 'extract', '抽取与规划阶段', t_extract_stage,
                       file_id=doc_id, rules=len(rules))
        catalog.set_state(doc_id, 'to_review', None)
        with service.LOCK:
            service.STATE['progress'] = 90
            service.STATE['extract_results'] = summaries
        ready = sum(1 for item in summaries if item['plan']['status'] == 'ready')
        stage = 'ready' if ready == len(summaries) else 'results_ready'
        message = ('已生成{}个抽取结果；聊天写库须逐条显式确认'.format(len(summaries))
                   if ready == len(summaries) else
                   '已生成{}个抽取结果；请先选择目标表或补齐字段映射'.format(len(summaries)))
        tasklog.timing(log, 'auto', '自动处理总耗时', started, file_id=doc_id,
                       results=len(summaries))
        log.info('auto', '自动处理汇总：{} 个结果，{} 个可直接入库，阶段 {}'.format(
            len(summaries), ready, stage),
            event='auto_summary', file_id=doc_id,
            result_count=len(summaries), ready_count=ready,
            result_ids=[s['extract_result_id'] for s in summaries],
            record_counts=[s['records_n'] for s in summaries],
            plan_statuses=[s['plan']['status'] for s in summaries])
        _finish(stage, None, message)
    except Exception as exc:
        log.error('error', '自动处理失败：{}'.format(exc),
                  event='auto_failed', file_id=doc_id,
                  error_type=type(exc).__name__,
                  elapsed_ms=int((time.perf_counter() - started) * 1000))
        log.error('error', traceback.format_exc(limit=3).strip())
        try:
            catalog.set_state(doc_id, 'failed', str(exc))
        except Exception as store_exc:
            log.warn('store', '资料状态写入失败：{}'.format(store_exc))
        _finish('error', str(exc), str(exc))


def _target_table(datasource_code, target_table, fields):
    metadata = [dict(field, field_name=field.get('field_name') or field.get('name'))
                for field in fields or []]
    existing = next((t for t in catalog.list_load_tables(datasource_code)
                     if t['target_table'] == target_table), None)
    if existing:
        if not existing.get('fields') and metadata:
            catalog.update_load_table(existing['id'], fields=metadata)
            existing = catalog.get_load_table(existing['id'])
        return existing
    return catalog.get_load_table(catalog.create_load_table(
        datasource_code, target_table, metadata))


def apply_plan(extract_result_id, intent):
    """用户在聊天中明确确认后，创建/更新绑定并执行单结果入库。"""
    if not isinstance(intent, dict) or intent.get('confirmed') is not True:
        raise Conflict('请明确确认入库规划和字段映射')
    plan = load_planner.plan_for_extract_result(
        extract_result_id, datasource_code=intent.get('datasource_code'),
        table_intent=intent)
    if plan['status'] != 'ready':
        raise Conflict(plan['message'])
    mapping = plan['mapping']
    target = plan['target']
    field_map = mapping.get('field_map') or {}
    if not field_map:
        raise Conflict('请至少为一个中文字段选择数据库列后再入库')
    result = catalog.get_extract_result(extract_result_id)
    if result is None:
        raise Conflict('抽取结果不存在')
    lt = _target_table(target['datasource_code'], target['table'],
                       mapping.get('available_columns') or [])
    write_mode = mapping.get('write_mode') or 'insert'
    business_keys = mapping.get('business_key') or []
    binding = catalog.get_binding(extract_result_id=extract_result_id)
    if binding is None:
        binding_id = catalog.create_binding(
            extract_result_id, lt['code'], field_map, write_mode, business_keys)
    else:
        if binding['status'] in ('confirmed', 'running', 'ready'):
            raise Conflict('该结果已有确认或执行中的入库绑定')
        catalog.update_binding(binding['id'], table_code=lt['code'],
                               field_map=field_map, write_mode=write_mode,
                               business_keys=business_keys)
        binding_id = binding['id']
    records = (content_db.get_records(extract_result_id) or {}).get('records') or []
    indexes = [r['index'] for r in records
               if (r.get('review') or {}).get('state') in ('pending', 'edited')]
    if indexes:
        content_db.set_review(extract_result_id, indexes, 'confirmed')
    catalog.confirm_binding(binding_id)
    emit_event('info', 'load', 'load_confirmed', '入库规划已显式确认',
               file_id=result['doc_id'], extract_result_id=extract_result_id,
               load_binding_id=binding_id, target_table=target['table'],
               fields=len(field_map), confirmed_records=len(indexes),
               write_mode=write_mode)
    logger.info('event=load_confirmed file_id=%s extract_result_id=%s load_binding_id=%s target_table=%s fields=%s',
                result['doc_id'], extract_result_id, binding_id,
                target['table'], len(field_map))
    return service.launch_load(extract_result_id, background=True)


def _finish(stage, error, message):
    with service.LOCK:
        service.STATE.update(running=False, ready=error is None, error=error,
                             elapsed=round(time.time()
                                           - (service.STATE['started']
                                              or time.time()), 1),
                             progress=100, stage=stage)
        # 终态快照：回写会话要读 chat_thread_id，必须在锁内取样，避免并发任务覆盖。
        terminal = {
            'chat_thread_id': service.STATE.get('chat_thread_id'),
            'file_id': service.STATE.get('file_id'),
        }
    if message:
        service.step(message, level='info' if error is None else 'error',
                     stage=stage)
    level = logging.INFO if error is None else logging.ERROR
    logger.log(level,
               'event=auto_finish file_id=%s stage=%s elapsed_ms=%d error_type=%s',
               terminal['file_id'], stage,
               int((time.time() - (service.STATE.get('started') or time.time())) * 1000),
               type(error).__name__ if isinstance(error, Exception) else '-')
    # 聊天触发的抽取：把「没有结果 / 失败 / 需澄清」的终态显式写回会话，
    # 否则聊天里只有一句“正在生成规则并抽取”，前端轮询结束也不弹提示 → 看起来像卡住。
    if terminal['chat_thread_id'] and stage in _TERMINAL_CHAT_STAGES:
        _post_terminal_chat(terminal['chat_thread_id'], terminal['file_id'],
                            stage, error, message)


# 这些终态对用户而言都是「没拿到数据」，需要在会话里给出明确回执；
# ready / results_ready 已有结果卡片，不重复刷消息。
_TERMINAL_CHAT_STAGES = ('rule_empty', 'error', 'clarification')


def _post_terminal_chat(thread_id, doc_id, stage, error, message):
    """把后台抽取终态写成一条助手消息；失败不影响主流程。"""
    text = {
        'rule_empty': '本次抽取未能产出数据：规则生成为空，请检查需求描述或改用 live 模式后重试。',
        'error': '本次抽取失败：{}'.format(message or error or '未知错误'),
        'clarification': message or '需要您确认抽取目标后再继续。',
    }.get(stage, message or '抽取已完成，但没有可展示的结果。')
    try:
        catalog.chat.add_message(
            thread_id, 'assistant', text, 'result',
            {'stage': stage, 'file_id': doc_id}, doc_id=doc_id)
        logger.info('event=chat_terminal_posted thread_id=%s file_id=%s stage=%s',
                    thread_id, doc_id, stage)
    except Exception as exc:
        # 会话回执是体验增强，不能反过来让后台抽取报失败。
        logger.warning('event=chat_terminal_post_failed thread_id=%s stage=%s '
                       'error_type=%s', thread_id, stage, type(exc).__name__)
