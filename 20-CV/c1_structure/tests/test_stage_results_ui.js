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
  assert.match(dashboard, /\/api\/extract-results\/'\+encodeURIComponent\(resultId\)\+'\/record-ids/);
  assert.match(dashboard, /&extract_result_id='\+encodeURIComponent\(resultId\)/);
  assert.match(dashboard, /&result='\+encodeURIComponent\(o\.j\.extract_result_id\)/);
  assert.match(dashboard, /resultId=''; page=1/);
  const preview = read('preview.js');
  assert.match(preview, /resultDoc\.status==='failed'\|\|resultDoc\.error/);
  assert.match(preview, /escHtml\(resultDoc\.error\|\|'未提供错误详情'\)/);
  assert.match(preview, /return r\.ok\?r\.json\(\):null/);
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
