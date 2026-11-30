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
    {extract_result_id: 8, doc_id: 28, name: '巡检.pdf', rule: {name: '设备巡检'},
      records_n: 5, pending_n: 2, edited_n: 0, confirmed_n: 3, rejected_n: 0},
    {extract_result_id: 7, doc_id: 27, name: '发票.pdf', rule: {name: '发票'},
      records_n: 5, pending_n: 0, edited_n: 0, confirmed_n: 5, rejected_n: 0},
    {extract_result_id: 6, doc_id: 26, name: '合同.pdf', rule: {name: '合同'},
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
  assert.match(elements.workrows.innerHTML, /结果 #8/);
  assert.match(elements.workrows.innerHTML, /去校验/);
  assert.match(elements.workrows.innerHTML, /配置入库/);
  assert.match(elements.workrows.innerHTML, /未配置/);
  assert.match(elements.workrows.innerHTML, /ledger-actions/);
  assert.match(elements.workrows.innerHTML, /embed=drawer/);
  assert.doesNotMatch(elements.workrows.innerHTML, /cellsub/);
  assert.doesNotMatch(elements.workrows.innerHTML, /data-configure="6"/);
});

test('待确认结果复用四步向导并携带门禁与单结果绑定', async () => {
  const binding = {id: 4, extract_result_id: 7, status: 'pending', datasource_code: 'biz',
    target_table: 'records', write_mode: 'upsert', business_keys_json: ['id']};
  const {elements, calls} = createRules([binding]);
  await flush();
  assert.match(elements.workrows.innerHTML, /待确认/);
  assert.match(elements.workrows.innerHTML, /继续配置/);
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
  assert.match(elements.workrows.innerHTML, /执行入库/);
  assert.match(elements.workrows.innerHTML, /查看进度/);
  assert.match(elements.workrows.innerHTML, /重新规划/);
  assert.ok((elements.workrows.innerHTML.match(/node=load/g) || []).length >= 2);
  elements.workrows.events.click({preventDefault() {}, target: {closest(selector) {
    return selector === '.ledger-actions a' ? {
      getAttribute: () => '/process?file=27&node=load&result=7&embed=drawer',
      textContent: '执行入库',
    } : null;
  }}});
  assert.equal(calls[0].type, 'drawer');
  assert.equal(calls[0].title, '执行入库');
  assert.equal(calls[0].url, '/process?file=27&node=load&result=7&embed=drawer');
  assert.equal(calls[0].options.width, 'xl');
  elements.workrows.events.click({target: click('data-receipt', 8)});
  assert.deepEqual(calls[1], {type: 'receipt', args: [28, 8]});
  elements.workrows.events.click({target: click('data-retry', 6)});
  assert.equal(calls[2].type, 'wizard');
  assert.equal(calls[2].opts.result.load_binding.status, 'failed');
});

test('业务表操作改为只读查看，不再提供映射编辑抽屉', async () => {
  const {elements, requests} = createRules();
  await flush();
  assert.match(elements.maprows.innerHTML, />查看<\/button>/);
  assert.doesNotMatch(elements.maprows.innerHTML, /编辑元数据/);
  elements.maprows.events.click({target: click('data-viewmap', 3)});
  await flush();
  assert.equal(elements.mptitle.textContent, '查看业务表');
  assert.equal(elements.mpfoot.hidden, true);
  assert.ok(requests.some(item => item.url.includes('/columns?table=records')));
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
