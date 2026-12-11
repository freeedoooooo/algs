'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const WEB = path.join(__dirname, '..', 'web');

function element(extra = {}) {
  return Object.assign({
    hidden: false, textContent: '', innerHTML: '', value: '',
    attributes: {}, events: {},
    classList: {toggle() {}},
    setAttribute(name, value) { this.attributes[name] = value; },
    getAttribute(name) { return this.attributes[name] ?? this[name] ?? null; },
    addEventListener(name, fn) { (this.events[name] ||= []).push(fn); },
    focus() { this.focused = true; },
    render() {},
  }, extra);
}

function read(name) { return fs.readFileSync(path.join(WEB, name), 'utf8'); }
function flush() { return new Promise(resolve => setImmediate(resolve)); }

function tabsContext(query = '') {
  const ids = ['rules', 'results', 'ruleTab', 'resultTab'];
  const elements = Object.fromEntries(ids.map(id => [id, element()]));
  elements.ruleTab.setAttribute('data-stage-tab', 'rules');
  elements.resultTab.setAttribute('data-stage-tab', 'results');
  const panels = [element(), element()];
  panels[0].setAttribute('data-stage-panel', 'rules');
  panels[1].setAttribute('data-stage-panel', 'results');
  const root = element({querySelectorAll: () => [elements.ruleTab, elements.resultTab]});
  const events = [];
  const document = {
    body: element(), activeElement: elements.resultTab,
    querySelector: () => root, querySelectorAll: () => panels,
    dispatchEvent: event => events.push(event),
  };
  const window = {addEventListener() {}, history: {replaceState() {}}};
  const context = {document, window, URL, history: window.history,
    location: {href: 'http://local/extract' + query},
    CustomEvent: function(name, options) { this.type = name; this.detail = options.detail; }};
  vm.runInNewContext(read('stage-tabs.js'), context);
  return {elements, panels, events, root};
}

test('stage tabs select defaults and URL tab with correct visibility and ARIA', () => {
  let env = tabsContext();
  assert.equal(env.panels[0].hidden, false);
  assert.equal(env.panels[1].hidden, true);
  assert.equal(env.elements.ruleTab.attributes['aria-selected'], 'true');
  env = tabsContext('?tab=results');
  assert.equal(env.panels[0].hidden, true);
  assert.equal(env.panels[1].hidden, false);
  assert.equal(env.elements.resultTab.attributes['aria-selected'], 'true');
});

test('stage tabs support click, keyboard navigation and unknown URL fallback', () => {
  const env = tabsContext('?tab=missing');
  env.root.events.click[0]({target: {closest: () => env.elements.resultTab}});
  assert.equal(env.panels[1].hidden, false);
  assert.equal(env.events.at(-1).detail.tab, 'results');
  env.root.events.keydown[0]({key: 'ArrowLeft', preventDefault() {}});
  assert.equal(env.elements.ruleTab.focused, true);
  assert.equal(env.panels[0].hidden, false);
});

function resultContext(kind, items) {
  const ids = ['resultRows', 'resultTable', 'resultEmpty', 'resultPager', 'resultRefresh'];
  const elements = Object.fromEntries(ids.map(id => [id, element()]));
  const document = {body: element({'data-result-kind': kind}), getElementById: id => elements[id]};
  const context = {
    document, window: {}, console, escHtml: value => String(value ?? ''),
    getListPer: () => 20,
    bindPager: () => ({render() {}}), pageSlice: (rows, page) => ({page, rows}),
    seqNo: (info, index) => (info.page - 1) * 20 + index + 1,
    fetch: async () => ({json: async () => ({ok: true, items})}),
  };
  vm.runInNewContext(read('result-list.js'), context);
  return elements;
}

test('extraction result list shows empty and failed results with correct actions', async () => {
  const elements = resultContext('extract', [
    {extract_result_id: 2, doc_id: 5, status: 'ready', records_n: 3, confirmed_n: 3,
      pending_n: 0, edited_n: 0, rejected_n: 0, rule_id: 8, rule: {name: '巡检规则'}},
    {extract_result_id: 1, doc_id: 5, status: 'failed', records_n: 0, rule_id: 8},
  ]);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.match(elements.resultRows.innerHTML, /抽取失败/);
  assert.match(elements.resultRows.innerHTML, /data-result-drawer="\/process\?file=5&node=extract&result=2&embed=drawer"/);
  assert.doesNotMatch(elements.resultRows.innerHTML, /查看校验/);
  const loaded = resultContext('extract', [
    {extract_result_id: 2, doc_id: 5, file_state: 'loaded', status: 'ready', records_n: 3, rule_id: 8},
  ]);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.doesNotMatch(loaded.resultRows.innerHTML, /配置 \/ 重新抽取/);
  assert.match(loaded.resultRows.innerHTML, /查看数据/);
  assert.equal(elements.resultEmpty.hidden, true);
});

test('抽取与校验结果均按资料、抽取规则、结果排列', async () => {
  const item = {extract_result_id: 2, doc_id: 5, name: '银行流水', status: 'ready',
    records_n: 1, confirmed_n: 1, pending_n: 0, edited_n: 0, rejected_n: 0,
    rule_id: 8, rule: {name: '流水规则'}};
  for (const kind of ['extract', 'review']) {
    const elements = resultContext(kind, [item]);
    await new Promise(resolve => setTimeout(resolve, 0));
    const html = elements.resultRows.innerHTML;
    assert.ok(html.indexOf('银行流水') < html.indexOf('流水规则'));
    assert.ok(html.indexOf('流水规则') < html.indexOf('抽取结果 #2'));
  }
  assert.ok(read('extract.html').includes('<th>所属资料</th><th>抽取规则</th><th>抽取结果</th>'));
  assert.ok(read('review_home.html').includes('<th>所属资料</th><th>抽取规则</th><th>抽取结果</th>'));
});

test('review result list distinguishes empty, rejected and pending results', async () => {
  const elements = resultContext('review', [
    {extract_result_id: 1, doc_id: 5, records_n: 0, status: 'ready'},
    {extract_result_id: 2, doc_id: 5, records_n: 2, rejected_n: 1, status: 'ready'},
    {extract_result_id: 3, doc_id: 5, records_n: 2, pending_n: 1, edited_n: 0, status: 'ready'},
    {extract_result_id: 4, doc_id: 5, records_n: 2, confirmed_n: 2, status: 'ready'},
  ]);
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.match(elements.resultRows.innerHTML, /暂无记录/);
  assert.match(elements.resultRows.innerHTML, /有拒绝记录/);
  assert.match(elements.resultRows.innerHTML, /待校验/);
  assert.match(elements.resultRows.innerHTML, /已通过/);
  assert.match(elements.resultRows.innerHTML, /view=review/);
  assert.match(elements.resultRows.innerHTML, /ledger-actions/);
  assert.doesNotMatch(elements.resultRows.innerHTML, /cellsub/);
});

test('空结果列表保持简洁，不注入长说明', async () => {
  for (const kind of ['extract', 'review']) {
    const elements = resultContext(kind, []);
    await new Promise(resolve => setTimeout(resolve, 0));
    assert.equal(elements.resultEmpty.innerHTML, '<b>暂无结果</b>');
    assert.equal(elements.resultEmpty.hidden, false);
  }
});

test('all stage pages load tab scripts and preserve tab state in HTML', () => {
  const expectations = {
    'extract.html': ['data-stage-panel="rules"', 'data-stage-panel="results"', 'stage-tabs.js', 'result-list.js'],
    'review_home.html': ['data-stage-panel="rules"', 'data-stage-panel="results"', 'stage-tabs.js', 'result-list.js', 'hint.js'],
    'rules.html': ['data-stage-panel="target"', 'data-stage-panel="results"', 'stage-tabs.js'],
  };
  for (const [file, needles] of Object.entries(expectations)) {
    const html = read(file);
    for (const needle of needles) assert.ok(html.includes(needle), `${file}: ${needle}`);
  }
  const extract = read('extract.html');
  const review = read('review_home.html');
  assert.ok(extract.includes('>抽取规则<span'));
  assert.ok(extract.includes('>抽取结果</button>'));
  assert.ok(review.includes('>校验规则</button>'));
  assert.ok(review.includes('>校验结果</button>'));
  assert.ok(read('extract.html').includes('data-result-kind="extract"'));
  assert.ok(read('review_home.html').includes('data-result-kind="review"'));
});

test('台账行渲染器统一使用单行摘要与操作组', () => {
  for (const file of ['result-list.js', 'rules.js', 'extract.js', 'home.js', 'sources.js']) {
    const source = read(file);
    assert.doesNotMatch(source, /cellsub/, `${file} 不应生成双行单元格`);
  }
  assert.ok(read('result-list.js').includes('ledger-actions'));
  assert.ok(read('rules.js').includes('ledger-actions'));
  assert.ok(read('shell.css').includes('white-space:nowrap}'));
});

test('数据看板血缘保留抽取结果，失败预览展示后端错误', () => {
  const dashboard = read('dashboard.js');
  assert.match(dashboard, /resultId=qs\.get\('result'\)/);
  assert.match(dashboard, /c1TraceKey:\{key:key,record_id:o\.j\.record_id\}/);
  assert.match(dashboard, /&extract_result_id='\+encodeURIComponent\(resultId\)/);
  assert.match(dashboard, /&result='\+encodeURIComponent\(o\.j\.extract_result_id\)/);
  assert.match(dashboard, /resultId=''; page=1/);
  const preview = read('preview.js');
  assert.match(preview, /resultDoc\.status==='failed'\|\|resultDoc\.error/);
  assert.match(preview, /escHtml\(resultDoc\.error\|\|'未提供错误详情'\)/);
  assert.match(preview, /return r\.ok\?r\.json\(\):null/);
});

test('血缘双向定位统一使用稳定 record_id 契约', () => {
  const compute = read('compute.js');
  assert.match(compute, /function documentFrameSrc\(fileId,resultId,recordId,key\)/);
  assert.match(compute, /&record_id='\+encodeURIComponent\(recordId\)/);
  assert.match(compute, /var trace=\{key:key,record_id:recordId\}/);
  assert.match(compute, /pin\.record_id==null/);
  assert.doesNotMatch(compute, /record_index/);
  assert.doesNotMatch(compute, /loadLineageRecordMap/);

  const preview = read('preview.js');
  assert.match(preview, /c1PinField:\{key:key,record_id:\(records\[i\]\|\|\{\}\)\.record_id\}/);
  assert.match(preview, /c1TraceKey\.record_id==null/);
  assert.match(preview, /String\(r\.record_id\)===String\(pendingTrace\.record_id\)/);
  assert.doesNotMatch(preview, /x\.record_index/);

  const dashboard = read('dashboard.js');
  assert.match(dashboard, /c1TraceKey:\{key:key,record_id:o\.j\.record_id\}/);
  assert.match(dashboard, /var rid=e\.data\.c1PinField\.record_id/);
  assert.doesNotMatch(dashboard, /record-ids/);

  const process = read('process.js');
  assert.match(process, /pfLinPending=\{key:key,record_id:recordId\}/);
  assert.match(process, /pfLinHighlight\(pin\.key,pin\.record_id\)/);
  assert.doesNotMatch(process, /pfLinRidByIndex/);
  assert.doesNotMatch(process, /data-key=|data-col=/);
  assert.doesNotMatch(compute, /record_id\|\|rid/);
});

test('资料流程两类表格统一以 data-field 承载暂存字段名，双向定位命中同一格', () => {
  const source = read('process.js');
  const renderStart = source.indexOf('function pfRecordsHtml(');
  const renderEnd = source.indexOf('\nfunction pfActionHtml(', renderStart);
  const rowsStart = source.indexOf('function pfRowsHtml(');
  const rowsEnd = source.indexOf('\nfunction pfRunPreflight(', rowsStart);
  const context = {pfRecords: [{index: 0, record_id: 121,
                                values: {account_1: '1.00'}}],
                   pfNode: 'extract', escHtml: s => String(s), PF_STATE: {},
                   pfRows: {columns: ['id', 'account_1'], total: 1,
                            items: [{record_id: 121, id: 1, account_1: '1.00'}]},
                   pfLinColumnFields: {account_1: 'account_1'}};
  vm.runInNewContext(source.slice(renderStart, renderEnd) +
                     source.slice(rowsStart, rowsEnd), context);
  assert.match(context.pfRecordsHtml(), /data-field="account_1"/);
  assert.match(context.pfRowsHtml(), /data-field="account_1"/);

  const highlightStart = source.indexOf('function pfLinHighlight(');
  const highlightEnd = source.indexOf('\nfunction pfLinSelect(', highlightStart);
  function el(attrs, cls){
    const o = {attrs, cls: cls || [], getAttribute(k){ return this.attrs[k] ?? null; }};
    o.classList = {add(x){ o.cls.push(x); }, remove(x){}};
    return o;
  }
  const cell = el({'data-field': 'account_1'}, ['cell']);
  const row = el({'data-rid': '121'}, []);
  row.querySelectorAll = () => [cell];
  const doc = {querySelectorAll(sel){
    if (sel.includes('tr.pf-sel') || sel.includes('td.cell.pf-pin')) return [];
    return sel.includes('tr[data-rid]') ? [row] : [];
  }};
  const hl = {document: doc, Array, console, pfLinClear(){}};
  vm.runInNewContext(source.slice(highlightStart, highlightEnd), hl);
  hl.pfLinHighlight('account_1', 121);
  assert.ok(row.cls.includes('pf-sel'));
  assert.ok(cell.cls.includes('pf-pin'));
});

test('处理节点把当前待处理环节标蓝，已完成标绿，未来环节保持灰色', () => {
  const source = read('process.js');
  const start = source.indexOf('function pfNodeState(');
  const end = source.indexOf('\nfunction pfNodeDesc(', start);
  const context = {};
  vm.runInNewContext(source.slice(start, end), context);
  const expected = {
    to_extract: ['done', 'doing', '', ''],
    to_review: ['done', 'done', 'doing', ''],
    to_load: ['done', 'done', 'done', 'doing'],
    loaded: ['done', 'done', 'done', 'done'],
    pending: ['doing', '', '', ''],
  };
  const nodes = ['parse', 'extract', 'review', 'load'];
  for (const [state, values] of Object.entries(expected)) {
    assert.deepEqual(nodes.map(node => context.pfNodeState(state, node)), values, state);
  }
  assert.match(read('process.js'), /dis=busy\|\|st==='loaded'/);
  assert.match(read('home.css'), /#todorows \.desc\{[^}]*white-space:nowrap/);
});

test('追溯定位激活资料卡时自动滚入可见区', () => {
  const source = read('compute.js');
  const start = source.indexOf('function setActiveLineageCard(');
  const end = source.indexOf('\n  function findRelatedLineageCard(', start);
  const calls = [];
  const previous = {classList: {remove: name => calls.push(['remove', name])}};
  const card = {
    classList: {add: name => calls.push(['add', name])},
    scrollIntoView: options => calls.push(['scroll', options]),
  };
  const context = {
    lineageState: {activeCard: previous},
    document: {querySelectorAll: selector => {
      assert.equal(selector, '#lineage-upstream .lineage-upstream-card.is-active');
      return [previous];
    }},
  };
  vm.runInNewContext(source.slice(start, end), context);
  context.setActiveLineageCard(card);
  assert.equal(context.lineageState.activeCard, card);
  assert.deepEqual(calls.map(call => call[0]), ['remove', 'add', 'scroll']);
  assert.equal(calls[0][1], 'is-active');
  assert.equal(calls[1][1], 'is-active');
  assert.equal(calls[2][1].block, 'nearest');
  assert.equal(calls[2][1].inline, 'nearest');
  context.setActiveLineageCard(null);
  assert.equal(context.lineageState.activeCard, null);
  assert.equal(calls.filter(call => call[0] === 'scroll').length, 1);
});

test('批量追溯按资料与抽取结果分组，消息使用稳定 record_id', () => {
  const source = read('compute.js');
  const start = source.indexOf('function traceGroups(');
  const end = source.indexOf('\n  function dispatchTraceGroups(', start);
  const context = {};
  vm.runInNewContext(source.slice(start, end), context);
  const rows = [
    {doc_id: 34, extract_result_id: 59, record_id: 101,
      fields: {名称: {traceable: true, field: '名称'}}},
    {doc_id: 34, extract_result_id: 60, record_id: 202,
      fields: {名称: {traceable: true, field: '名称'}}},
  ];
  const groups = context.traceGroups(rows, ['名称']);
  assert.equal(Object.keys(groups).length, 2);
  assert.equal(groups['34:59'].doc_id, 34);
  assert.equal(groups['34:59'].items[0].record_id, 101);
  assert.equal(groups['34:60'].items[0].record_id, 202);
});

test('血缘预览 iframe 与追踪消息保留稳定 record_id', () => {
  const source = read('compute.js');
  const frameStart = source.indexOf('function documentFrameSrc(');
  const frameEnd = source.indexOf('\n  function lineageFrameByWindow(', frameStart);
  const frameContext = {};
  vm.runInNewContext(source.slice(frameStart, frameEnd), frameContext);
  assert.equal(frameContext.documentFrameSrc(34, 59, 101, '名称'),
    '/preview?embed=1&file=34&result=59&record_id=101&key=%E5%90%8D%E7%A7%B0');

  const attributes = {};
  const frame = {
    dataset: {ready: '1'},
    setAttribute(name, value) { attributes[name] = value; },
    getAttribute(name) { return attributes[name] ?? null; },
  };
  frameContext.ensureLineageDocumentFrame(frame, 34, 59);
  assert.equal(frame.src, '/preview?embed=1&file=34&result=59');
  frameContext.ensureLineageDocumentFrame(frame, 34, 60);
  assert.equal(frame.src, '/preview?embed=1&file=34&result=60');
  assert.equal(frame.dataset.ready, '0');

  const traceStart = source.indexOf('function traceDocumentFrame(');
  const traceEnd = source.indexOf('\n  function handleTableCellClick(', traceStart);
  const messages = [];
  const traceContext = {
    ensureLineageDocumentFrame() {},
    sendLineageTrace(target, message) { messages.push(message); },
  };
  vm.runInNewContext(source.slice(traceStart, traceEnd), traceContext);
  frame.dataset.ready = '1';
  frame.contentWindow = {};
  traceContext.traceDocumentFrame(frame, 34, 101, '名称', 59);
  assert.equal(messages[0].record_id, 101);
  assert.equal(messages[0].key, '名称');
  assert.equal(messages[0].extract_result_id, undefined);
  assert.equal(messages[0].index, undefined);
});

test('原图反向定位直接按稳定 record_id 查询，不再映射结果内序号', async () => {
  const source = read('compute.js');
  const start = source.indexOf('function handleSourcePin(');
  const end = source.indexOf('\n  function documentPreviewHtml(', start);
  const calls = [];
  const statuses = [];
  const ctx = {host: {}, card: null};
  const context = {
    lineageState: {linkSeq: 0, activeCard: null},
    api: async url => {
      calls.push(url);
      return {field_map: {名称: 'name'}};
    },
    setLineageTab() {},
    targetTableContexts: () => [ctx],
    findRowInTable: async () => true,
    highlightLineageCell() {},
    setActiveLineageCard() {},
    setLineageLinkStatus: (_text, kind) => statuses.push(kind),
  };
  vm.runInNewContext(source.slice(start, end), context);
  await context.handleSourcePin({}, '34', {key: '名称', record_id: 101});
  await flush();
  assert.deepEqual(calls, ['/api/staging/locate/101']);
  assert.deepEqual(statuses.filter(Boolean), ['ok']);
});

test('抽取/校验记录列表取消末列冻结，其他台账末列保持 sticky', () => {
  const css = read('process.css');
  assert.match(css, /table\.list\.proc-records>thead>tr>th:last-child,[\s\S]*?position:static;right:auto;z-index:auto;box-shadow:none;background:transparent/);
  // 覆盖选择器须带 table.list 前缀，特异度高过 shell.css 的 table.list>:last-child
  assert.match(css, /table\.list\.proc-records>thead>tr>th:last-child/);
  const shell = read('shell.css');
  assert.match(shell, /table\.list>thead>tr>th:last-child[\s\S]*?position:sticky;right:0/);
});

test('处理抽屉无显式 node 时按最新进度定位节点，显式 node 保持原样', () => {
  const source = read('process.js');
  const start = source.indexOf('function pfLatestNode(');
  const end = source.indexOf('\nfunction pfNodeDesc(', start);
  const context = {};
  vm.runInNewContext(source.slice(start, end), context);
  const expected = {
    pending: 'parse', parsing: 'parse', to_extract: 'extract',
    to_review: 'review', to_load: 'load', loading: 'load', loaded: 'load',
  };
  for (const [state, node] of Object.entries(expected)) {
    assert.equal(context.pfLatestNode(state), node, state);
  }
  assert.equal(context.pfLatestNode(''), 'parse');
  // 仅首次进入、且未显式指定 node 时自动定位；显式入口不覆盖
  assert.match(source, /pfNodeExplicit=\['parse','extract','review','load'\]\.indexOf\(n\)>=0/);
  assert.match(source, /if\(!pfNodeExplicit&&!pfAutoLocated\)\{[\s\S]*?pfNode=pfLatestNode\(pfData\.state\)/);
  assert.match(source, /nodeUrl\.searchParams\.set\('node',pfNode\)/);
});

test('解析报告按需加载：进入解析节点不请求报告，点击后才注入 iframe', () => {
  const source = read('process.js');
  const start = source.indexOf('function pfRenderResult(');
  const end = source.indexOf('\nfunction pfLoadRows(', start);
  const reportUrl = '/files/16/%E8%A7%A3%E6%9E%90%E6%8A%A5%E5%91%8A.html';
  const els = {};
  const el = id => {
    if (!els[id]) els[id] = {
      id, innerHTML: '', textContent: '', disabled: false, attrs: {},
      getAttribute(k) { return this.attrs[k]; },
      setAttribute(k, v) { this.attrs[k] = v; },
      querySelector() { return {}; },
    };
    return els[id];
  };
  const context = {
    pfData: {state: 'parsing', parse_artifacts: ['解析报告.html']},
    pfNode: 'parse', pfId: 16, pfResultId: null, pfLineageOpen: false,
    PF_RES_TIP: {},
    escHtml: s => String(s),
    pfTip: () => '',
    pfActionHtml: () => '',
    pfBindLinCells() {},
    document: {getElementById: el},
    window: {},
  };
  vm.runInNewContext(source.slice(start, end), context);
  context.pfRenderResult();
  const html = els.procResult.innerHTML;
  // 渲染阶段：只有占位与按钮，不外链之外的报告请求
  assert.match(html, /id="pfReportPlaceholder"/);
  assert.match(html, /id="pfReportLoad"/);
  assert.match(html, /data-report-url="\/files\/16\//);
  assert.match(html, /打开解析报告/);
  assert.doesNotMatch(html, /<iframe id="pfReport"/);
  assert.equal(els.pfReport, undefined, '进入解析节点不应创建报告 iframe');
  // 点击后：才注入 iframe 并设置 src
  els.pfReportLoad.setAttribute('data-report-url', reportUrl);
  els.pfReportLoad.onclick();
  assert.match(els.pfReportPlaceholder.innerHTML, /<iframe id="pfReport"/);
  assert.equal(els.pfReport.src, reportUrl);
  assert.equal(els.pfReportLoad.disabled, true);
});

test('处理页抽取/校验列表展示全部字段，不再硬截断为 8 列', () => {
  const source = read('process.js');
  const start = source.indexOf('function pfRecordsHtml(');
  const end = source.indexOf('\nfunction pfActionHtml(', start);
  assert.doesNotMatch(source, /allKeys\.slice\(0,\s*8\)/);
  assert.match(source, /recs=recs\.slice\(0,20\)/, '20 条行样本限制应保留');
  const values = {};
  for (let i = 1; i <= 10; i++) values['字段' + i] = '值' + i;
  const context = {
    pfRecords: [{index: 0, record_id: 1, values, review: {state: 'pending'}}],
    pfNode: 'extract',
    PF_STATE: {pending: '待校验'},
    escHtml: s => String(s),
  };
  vm.runInNewContext(source.slice(start, end), context);
  const html = context.pfRecordsHtml();
  for (let i = 1; i <= 10; i++) assert.match(html, new RegExp('<th>字段' + i + '</th>'));
  assert.doesNotMatch(html, /显示 \d+ \/ \d+ 字段/);
  assert.match(html, /<table class="list proc-records">/);
  // 与数据预览 collectKeys() 得到同一字段集合
  const preview = read('preview.js');
  const pStart = preview.indexOf('function collectKeys(');
  const pEnd = preview.indexOf('\nfunction readOnly(', pStart);
  const pctx = {records: context.pfRecords};
  vm.runInNewContext(preview.slice(pStart, pEnd), pctx);
  assert.deepEqual(Array.from(pctx.collectKeys()), Object.keys(values));
});
