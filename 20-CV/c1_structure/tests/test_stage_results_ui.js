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
  assert.equal(elements.resultEmpty.hidden, true);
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
    'review_home.html': ['data-stage-panel="results"', 'result-list.js', 'hint.js'],
    'rules.html': ['data-stage-panel="target"', 'data-stage-panel="results"', 'stage-tabs.js'],
  };
  for (const [file, needles] of Object.entries(expectations)) {
    const html = read(file);
    for (const needle of needles) assert.ok(html.includes(needle), `${file}: ${needle}`);
  }
  assert.ok(read('extract.html').includes('data-result-kind="extract"'));
  assert.ok(read('review_home.html').includes('data-result-kind="review"'));
});
