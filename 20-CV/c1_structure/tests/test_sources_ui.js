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
    this.attrs = {};
    this.events = {};
    this.classList = {toggle() {}, add() {}, remove() {}};
  }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return this.attrs[name] ?? null; }
  addEventListener(name, handler) { this.events[name] = handler; }
  focus() {}
}

function response(body) {
  return new Response(JSON.stringify(body), {status: 200});
}

function flush() {
  return new Promise(resolve => setImmediate(resolve));
}

function createSources() {
  const ids = ['rows', 'empty', 'pager', 'q', 'kind', 'fstate', 'degraded', 'upmsg',
    'upbtn', 'picker', 'projectList', 'projectAll', 'projectAllCount', 'projectTitle',
    'projectSummary', 'projectSearch', 'projectSortToggle', 'projectSortBar',
    'projectSortDone', 'projectAdd', 'projectCreate', 'projectName',
    'projectCreateCancel', 'projectCreateError'];
  const elements = Object.fromEntries(ids.map(id => [id, new Element()]));
  elements.projectCreate.hidden = true;
  elements.projectSortBar.hidden = true;
  const document = {
    getElementById(id) {
      if (!elements[id]) elements[id] = new Element();
      return elements[id];
    },
    querySelectorAll() { return []; },
    addEventListener() {},
  };
  const requests = [];
  let projects = [
    {id: 1, name: '默认项目', doc_count: 12},
    {id: 2, name: '设备巡检', doc_count: 5},
    {id: 3, name: '发票治理', doc_count: 2},
  ];
  const storage = new Map();
  const context = {
    document, console, URLSearchParams, setTimeout, clearTimeout,
    location: {search: ''},
    localStorage: {getItem: key => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value), removeItem: key => storage.delete(key)},
    getListPer: () => 20,
    bindPager: () => ({render() {}}),
    escHtml: value => String(value ?? ''),
    fmtTime: value => String(value || '—'),
    fmtSize: value => String(value),
    stateBadge: () => '状态',
    thumbHtml: () => '',
    KIND_LABEL: {pdf: 'PDF'},
    openPipe() {},
    bindLightbox() {},
    prompt() { throw new Error('不应使用原生项目弹窗'); },
    alert() {},
    confirm: () => true,
    fetch(url, options = {}) {
      requests.push({url, options});
      if (url === '/api/projects' && (!options.method || options.method === 'GET')) {
        return Promise.resolve(response({ok: true, items: projects}));
      }
      if (url === '/api/projects' && options.method === 'POST') {
        const name = JSON.parse(options.body).name;
        projects = [...projects, {id: 4, name, doc_count: 0}];
        return Promise.resolve(response({ok: true, id: 4}));
      }
      if (url === '/api/projects/order') return Promise.resolve(response({ok: true}));
      if (url.startsWith('/api/sources?')) {
        return Promise.resolve(response({ok: true, total: 0, items: []}));
      }
      throw new Error('Unexpected request: ' + url);
    },
  };
  let source = fs.readFileSync(path.join(__dirname, '..', 'web', 'sources.js'), 'utf8');
  const index = source.lastIndexOf('loadProjects();');
  source = source.slice(0, index) +
    'globalThis.__sourceTest={renderProjects:renderProjects,getProjectId:function(){return projectId;}};' +
    source.slice(index);
  vm.runInNewContext(source, context, {filename: 'sources.js'});
  return {elements, requests};
}

function clickTarget(attribute, value) {
  return {closest(selector) {
    return selector === '[' + attribute + ']' ? {getAttribute: () => String(value)} : null;
  }};
}

test('项目侧栏默认显示全部，排序按钮按需出现', async () => {
  const {elements, requests} = createSources();
  await flush();
  await flush();
  assert.equal(elements.projectTitle.textContent, '全部资料');
  assert.equal(elements.projectAllCount.textContent, 19);
  assert.equal(elements.upbtn.disabled, true);
  assert.doesNotMatch(elements.projectList.innerHTML, /data-project-up/);
  elements.projectSortToggle.onclick();
  assert.equal(elements.projectSortToggle.getAttribute('aria-pressed'), 'true');
  assert.equal(elements.projectSortBar.hidden, false);
  assert.match(elements.projectList.innerHTML, /data-project-up/);
  assert.equal(requests.filter(item => item.url === '/api/projects/order').length, 0);
});

test('项目搜索过滤列表，再次点击项目返回全部', async () => {
  const {elements, requests} = createSources();
  await flush();
  await flush();
  elements.projectSearch.value = '巡检';
  elements.projectSearch.oninput();
  assert.match(elements.projectList.innerHTML, /设备巡检/);
  assert.doesNotMatch(elements.projectList.innerHTML, /发票治理/);
  assert.equal(elements.projectSortToggle.disabled, true);
  elements.projectSearch.value = '';
  elements.projectSearch.oninput();
  elements.projectList.events.click({target: clickTarget('data-project-select', 2)});
  await flush();
  assert.equal(elements.projectTitle.textContent, '设备巡检');
  assert.equal(elements.upbtn.disabled, false);
  assert.equal(elements.upbtn.title, '上传到「设备巡检」');
  assert.ok(requests.some(item => item.url.includes('project_id=2')));
  elements.projectAll.onclick();
  await flush();
  assert.equal(elements.projectTitle.textContent, '全部资料');
  assert.equal(elements.upbtn.disabled, true);
});

test('新建项目使用侧栏内联表单并选中新项目', async () => {
  const {elements, requests} = createSources();
  await flush();
  await flush();
  elements.projectAdd.onclick();
  assert.equal(elements.projectCreate.hidden, false);
  elements.projectName.value = '合同抽取';
  elements.projectCreate.events.submit({preventDefault() {}});
  await flush();
  await flush();
  await flush();
  await flush();
  assert.equal(elements.projectCreate.hidden, true);
  assert.equal(elements.projectTitle.textContent, '合同抽取');
  assert.match(elements.projectList.innerHTML, /合同抽取/);
  assert.ok(requests.some(item => item.url === '/api/projects' && item.options.method === 'POST'));
});

test('退出排序或开始搜索后隐藏移动控件', async () => {
  const {elements} = createSources();
  await flush();
  await flush();
  elements.projectSortToggle.onclick();
  elements.projectSortDone.onclick();
  assert.equal(elements.projectSortBar.hidden, true);
  assert.doesNotMatch(elements.projectList.innerHTML, /data-project-down/);
  elements.projectSortToggle.onclick();
  elements.projectSearch.value = '巡检';
  elements.projectSearch.oninput();
  assert.equal(elements.projectSortToggle.getAttribute('aria-pressed'), 'false');
  assert.doesNotMatch(elements.projectList.innerHTML, /data-project-down/);
  assert.doesNotMatch(elements.projectList.innerHTML, /project-count/);
});
