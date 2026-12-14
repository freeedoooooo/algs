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
    this.className = '';
    this.files = [];
    this.events = {};
    this.classList = {toggle() {}, add() {}, remove() {}};
  }
  addEventListener(name, handler) { this.events[name] = handler; }
}

function response(body) { return {json: async () => body}; }
function flush() { return new Promise(resolve => setImmediate(resolve)); }

function createHome() {
  const elements = {};
  const document = {
    hidden: false,
    getElementById(id) { return elements[id] || (elements[id] = new Element()); },
    addEventListener() {},
  };
  const storage = new Map([['c1_project_id', '2']]);
  const requests = [];
  const drawers = [];
  const context = {
    document, console, URLSearchParams,
    localStorage: {getItem: key => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value),
      removeItem: key => storage.delete(key)},
    getListPer: () => 20,
    bindPager: () => ({render() {}}),
    pageSlice: (rows, page) => ({rows, page}),
    seqNo: (_info, index) => index + 1,
    escHtml: value => String(value ?? ''),
    b64: async () => 'ZmlsZQ==',
    openFrameDrawer: (title, url, options) => drawers.push({title, url, options}),
    setInterval() { return 1; },
    clearInterval() {},
    setTimeout() { return 1; },
    clearTimeout() {},
    fetch: async (url, options = {}) => {
      requests.push({url, options});
      if (url === '/api/projects') return response({ok: true, items: [
        {id: 1, name: '默认项目'}, {id: 2, name: '设备巡检'},
      ]});
      if (url === '/api/sources/state') return response({ok: true, items: [
        {id: 9, name: '失败.pdf', state: 'failed', created_at: '2026-11-30'},
      ]});
      if (url === '/api/sources/ledger') return response({ok: true, items: [
        {doc_id: 8, extract_result_id: 7, name: '待入库.pdf', file_state: 'to_load',
          pending_n: 0, edited_n: 0, created_at: '2026-11-29'},
        {doc_id: 28, extract_result_id: 8, name: '待校验.pdf', file_state: 'to_review',
          pending_n: 2, edited_n: 0, created_at: '2026-11-30'},
      ]});
      if (url === '/api/upload') return response({ok: true});
      if (url === '/api/status') return response({ready: true, file_id: 9});
      throw new Error('Unexpected request: ' + url);
    },
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'web', 'home.js'), 'utf8'),
    context, {filename: 'home.js'});
  return {elements, requests, drawers};
}

test('工作台快速解析携带所选项目，完成后进入资料查看而非缺参预览', async () => {
  const {elements, requests} = createHome();
  await flush();
  assert.equal(elements.hproject.value, '2');
  elements.hpick.files = [{name: '台账.pdf', size: 1024}];
  elements.hpick.onchange();
  assert.equal(elements.hgo.disabled, false);
  elements.hgo.onclick();
  await flush();
  await flush();
  await flush();
  const upload = requests.find(item => item.url === '/api/upload');
  assert.deepEqual(JSON.parse(upload.options.body), {
    files: [{name: '台账.pdf', data: 'ZmlsZQ=='}], project_id: 2,
  });
  assert.match(elements.hmsg.innerHTML, /\/sources\?focus=9/);
  assert.doesNotMatch(elements.hmsg.innerHTML, /\/preview\?file=/);
});

test('工作台入库卡使用抽屉，失败待办定位到具体资料', async () => {
  const {elements, drawers} = createHome();
  await flush();
  await flush();
  assert.match(elements.l4.href, /file=8&node=load&result=7&embed=drawer/);
  assert.doesNotMatch(elements.todorows.innerHTML, /undefined/);
  assert.match(elements.todorows.innerHTML, /#28/);
  assert.match(elements.todorows.innerHTML, /preview\?file=28&result=8&view=review/);
  elements.l4.onclick({preventDefault() {}});
  assert.equal(drawers[0].title, '入库 · 待入库.pdf');
  assert.equal(drawers[0].url, elements.l4.href);
  assert.equal(drawers[0].options.width, 'xl');
  assert.match(elements.todorows.innerHTML, /\/sources\?focus=9/);
  assert.match(fs.readFileSync(path.join(__dirname, '..', 'web', 'home.html'), 'utf8'), /id="hproject"/);
});
