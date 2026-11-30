const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor() {
    this.hidden = false;
    this.disabled = false;
    this.value = '';
    this.textContent = '';
    this.innerHTML = '';
    this.events = {};
    this.classList = {toggle() {}, add() {}, remove() {}};
  }
  setAttribute() {}
  getAttribute() { return null; }
  addEventListener(name, fn) { this.events[name] = fn; }
}

function response(body) { return new Response(JSON.stringify(body), {status: 200}); }
function flush() { return new Promise(resolve => setImmediate(resolve)); }

function createRules(bindings = []) {
  const elements = {};
  const document = {
    getElementById(id) { return elements[id] || (elements[id] = new Element()); },
    addEventListener() {},
  };
  const ledger = [
    {extract_result_id: 8, doc_id: 28, name: '巡检.pdf', rule_id: 3, rule: {name: '设备巡检'},
      records_n: 5, pending_n: 2, edited_n: 0, confirmed_n: 3, rejected_n: 0},
    {extract_result_id: 7, doc_id: 27, name: '发票.pdf', rule_id: 2, rule: {name: '发票'},
      records_n: 5, pending_n: 0, edited_n: 0, confirmed_n: 5, rejected_n: 0},
    {extract_result_id: 6, doc_id: 26, name: '合同.pdf', rule_id: 1, rule: {name: '合同'},
      records_n: 0, pending_n: 0, edited_n: 0, confirmed_n: 0, rejected_n: 0},
  ];
  const calls = [];
  const requests = [];
  const context = {
    document, console, URLSearchParams,
    localStorage: {getItem: () => null, setItem() {}},
    getListPer: () => 20,
    bindPager: () => ({render() {}}),
    pageSlice: (rows, page, size) => ({rows, page, pages: 1, total: rows.length, per: size}),
    seqNo: (_info, index) => index + 1,
    escHtml: value => String(value ?? ''),
    modeLabel: value => ({upsert: '覆盖或新增', insert: '仅新增', update: '仅更新'}[value] || value),
    openLoadWizard: opts => calls.push({type: 'wizard', opts}),
    openReceiptDrawer: (...args) => calls.push({type: 'receipt', args}),
    openFrameDrawer: (title, url, options) => calls.push({type: 'drawer', title, url, options}),
    confirm: () => true,
    fetch(url) {
      requests.push({url});
      if (url === '/api/load/datasources') return Promise.resolve(response({items: [
        {id: 1, name: '业务库', code: 'biz', host: 'localhost', port: 3306, db_name: 'biz', table_count: 1}]}));
      if (url === '/api/load/tables') return Promise.resolve(response({items: [
        {id: 3, datasource_id: 1, datasource_code: 'biz', code: 'biz.records', target_table: 'records', fields: [{name: 'id'}], binding_refs: []}]}));
      if (url === '/api/load/bindings') return Promise.resolve(response({items: bindings}));
      if (url === '/api/sources/ledger') return Promise.resolve(response({items: ledger}));
      if (url.startsWith('/api/load/datasources/1/columns')) return Promise.resolve(response({items: [{name: 'id', type: 'int'}]}));
      throw new Error('Unexpected request: ' + url);
    },
  };
  const source = fs.readFileSync(path.join(__dirname, '..', 'web', 'rules.js'), 'utf8');
  vm.runInNewContext(source, context, {filename: 'rules.js'});
  return {elements, calls, requests};
}

function click(attribute, value) {
  return {closest(selector) {
    return selector === '[' + attribute + ']' ? {getAttribute: () => String(value)} : null;
  }};
}

test('入库工作台合并全部抽取结果，无需先选业务库', async () => {
  const {elements, requests} = createRules();
  await flush();
  assert.equal(elements.worktable.hidden, false);
  assert.match(elements.workrows.innerHTML, /<td class="mono">8<\/td>/);
  assert.match(elements.workrows.innerHTML, /抽取规则 #3 · 设备巡检/);
  assert.ok(elements.workrows.innerHTML.indexOf('巡检.pdf') < elements.workrows.innerHTML.indexOf('设备巡检'));
  assert.ok(elements.workrows.innerHTML.indexOf('设备巡检') < elements.workrows.innerHTML.indexOf('<td class="mono">8</td>'));
  assert.match(elements.workrows.innerHTML, />校验<\/a>/);
  assert.match(elements.workrows.innerHTML, />配置<\/button>/);
  assert.match(elements.workrows.innerHTML, />查看<\/a>/);
  assert.match(elements.workrows.innerHTML, /未配置/);
  assert.match(elements.workrows.innerHTML, /title="待确认 2 条">5<span class="cell-meta"> · 待 2<\/span>/);
  assert.doesNotMatch(elements.workrows.innerHTML, /NaN/);
  assert.match(elements.workrows.innerHTML, /ledger-actions/);
  assert.match(elements.workrows.innerHTML, /embed=drawer/);
  assert.doesNotMatch(elements.workrows.innerHTML, /cellsub/);
  assert.doesNotMatch(elements.workrows.innerHTML, /data-configure="6"/);
  const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'rules.html'), 'utf8');
  assert.match(html, /<th>所属资料<\/th><th>抽取规则<\/th><th>结果 ID<\/th>/);
  assert.doesNotMatch(html, /校验 → 映射 → 预检 → 写入/);
  const css = fs.readFileSync(path.join(__dirname, '..', 'web', 'rules.css'), 'utf8');
  assert.match(css, /#worktable\{width:100%;min-width:1080px\}/);
  assert.doesNotMatch(css, /#worktable th,#worktable td\{height:38px\}/);
  assert.doesNotMatch(css, /#worktable \.ledger-actions\{[^}]*gap:6px/);
});

test('待确认结果复用四步向导并携带门禁与单结果绑定', async () => {
  const binding = {id: 4, extract_result_id: 7, status: 'pending', datasource_code: 'biz',
    target_table: 'records', write_mode: 'upsert', business_keys_json: ['id']};
  const {elements, calls} = createRules([binding]);
  await flush();
  assert.match(elements.workrows.innerHTML, /待确认/);
  assert.match(elements.workrows.innerHTML, />继续<\/button>/);
  elements.workrows.events.click({target: click('data-configure', 7)});
  assert.equal(calls[0].type, 'wizard');
  assert.equal(calls[0].opts.extractResultId, 7);
  assert.equal(calls[0].opts.fileId, 27);
  assert.equal(calls[0].opts.gate.confirmed, 5);
  assert.equal(calls[0].opts.result.load_binding.id, 4);
});

test('执行中、完成与失败结果分别进入进度、回执和重新规划', async () => {
  const base = {extract_result_id: 7, datasource_code: 'biz', target_table: 'records', write_mode: 'insert'};
  const {elements, calls} = createRules([
    Object.assign({id: 1}, base, {status: 'confirmed'}),
    Object.assign({id: 2}, base, {extract_result_id: 8, status: 'running'}),
    Object.assign({id: 3}, base, {extract_result_id: 6, status: 'failed'}),
  ]);
  await flush();
  assert.match(elements.workrows.innerHTML, />执行<\/a>/);
  assert.match(elements.workrows.innerHTML, />进度<\/a>/);
  assert.match(elements.workrows.innerHTML, />重试<\/button>/);
  assert.ok((elements.workrows.innerHTML.match(/node=load/g) || []).length >= 2);
  const failedRow = elements.workrows.innerHTML.split('</tr>').find(item => item.includes('data-retry="6"'));
  assert.ok(failedRow.indexOf('data-retry="6"') < failedRow.indexOf('data-receipt="6"'));
  elements.workrows.events.click({preventDefault() {}, target: {closest(selector) {
    return selector === '.ledger-actions a' ? {
      getAttribute: name => name === 'href' ? '/process?file=27&node=load&result=7&embed=drawer' : '执行入库 · 结果 #7',
      textContent: '执行',
    } : null;
  }}});
  assert.equal(calls[0].type, 'drawer');
  assert.equal(calls[0].title, '执行入库 · 结果 #7');
  assert.equal(calls[0].url, '/process?file=27&node=load&result=7&embed=drawer');
  assert.equal(calls[0].options.width, 'xl');
  elements.workrows.events.click({target: click('data-receipt', 8)});
  assert.deepEqual(calls[1], {type: 'receipt', args: [28, 8]});
  elements.workrows.events.click({target: click('data-retry', 6)});
  assert.equal(calls[2].type, 'wizard');
  assert.equal(calls[2].opts.result.load_binding.status, 'failed');
});

test('查看按钮在各状态下固定为第一个操作，已入库只打开数据预览', async () => {
  const binding = {id: 5, extract_result_id: 7, status: 'ready', datasource_code: 'biz',
    target_table: 'records', write_mode: 'insert'};
  const {elements} = createRules([binding]);
  await flush();
  const rows = elements.workrows.innerHTML.split('</tr>');
  for (const id of ['7', '8']) {
    const row = rows.find(item => item.includes('<td class="mono">' + id + '</td>'));
    assert.match(row, /<div class="ledger-actions"><a class="btn mini"[^>]*>查看<\/a>/);
  }
  const row = rows.find(item => item.includes('<td class="mono">7</td>'));
  assert.match(row, /<a class="btn mini"[^>]*data-drawer-title="查看抽取数据 · 结果 #7"/);
  assert.match(row, /<button type="button" class="btn mini ghost"[^>]*data-receipt="7">回执<\/button>/);
  assert.ok(row.indexOf('data-drawer-title="查看抽取数据 · 结果 #7"') < row.indexOf('data-receipt="7"'));
  assert.match(row, /data-drawer-title="查看抽取数据 · 结果 #7" href="\/preview\?file=27&result=7&embed=drawer">查看<\/a>/);
  assert.doesNotMatch(row, /node=load/);
});

test('业务表表名打开数据看板抽屉，查看按钮打开只读元数据', async () => {
  const {elements, requests, calls} = createRules();
  await flush();
  assert.match(elements.maprows.innerHTML, /<button type="button" class="linkbtn" data-dashboard="\/dashboard\?ds=1&table=records&lt=biz\.records&embed=drawer" data-dashboard-title="records">records<\/button>/);
  assert.match(elements.maprows.innerHTML, />查看<\/button>/);
  assert.match(elements.maprows.innerHTML, /<button type="button" class="btn mini" data-viewmap="3">查看<\/button>/);
  assert.match(elements.maprows.innerHTML, /<button type="button" class="linkbtn danger" data-delmap="3"/);
  assert.match(elements.maprows.innerHTML, /<td class="col-act"><div class="ledger-actions">/);
  assert.doesNotMatch(elements.maprows.innerHTML, /编辑元数据/);
  const dashboardUrl = '/dashboard?ds=1&table=records&lt=biz.records&embed=drawer';
  elements.dmap.hidden = true;
  elements.maprows.events.click({target: {closest(selector) {
    return selector === '[data-dashboard]' ? {getAttribute(name) {
      return name === 'data-dashboard' ? dashboardUrl : 'records';
    }} : null;
  }}});
  assert.equal(calls.length, 1);
  assert.equal(calls[0].type, 'drawer');
  assert.equal(calls[0].title, '数据看板 · records');
  assert.equal(calls[0].url, dashboardUrl);
  assert.equal(calls[0].options.width, 'xl');
  assert.equal(elements.dmap.hidden, true);
  elements.maprows.events.click({target: click('data-viewmap', 3)});
  await flush();
  assert.equal(elements.dmap.hidden, false);
  assert.equal(elements.mptitle.textContent, '查看业务表');
  assert.equal(elements.mpfoot.hidden, true);
  assert.ok(requests.some(item => item.url.includes('/columns?table=records')));
  assert.equal(calls.length, 1);
  const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'rules.html'), 'utf8');
  assert.doesNotMatch(html, /id="bdrawer"|id="newbinding"/);
  assert.match(html, /wizard\.js/);
  assert.match(html, /id="receipt"/);
});

test('工作台待办直达携带结果 ID 的入库节点，不再调用缺参向导', () => {
  const home = fs.readFileSync(path.join(__dirname, '..', 'web', 'home.js'), 'utf8');
  const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'home.html'), 'utf8');
  assert.doesNotMatch(home, /startLoad\(|openLoadWizard\(/);
  assert.match(home, /node=load'\+\(task\.extract_result_id/);
  assert.match(home, /node=load'\+\(t\.extract_result_id/);
  assert.doesNotMatch(html, /wizard\.js/);
});
