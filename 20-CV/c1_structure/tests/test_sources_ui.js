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

function createSources(responses = []) {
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
  const drawers = [];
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
    modeLabel: value => value || '覆盖或新增',
    thumbHtml: () => '',
    KIND_LABEL: {pdf: 'PDF'},
    openPipe() {},
    openFrameDrawer(title, url, options) { drawers.push({title, url, options}); },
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
        return Promise.resolve(response(responses.shift() || {ok: true, total: 0, items: []}));
      }
      if (/^\/api\/sources\/\d+\/pipeline$/.test(url)) {
        return Promise.resolve(response(responses.shift()));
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
  return {elements, requests, drawers};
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

test('资料详情展示规则、抽取结果和入库目标的完整链路', async () => {
  const {elements} = createSources([
    {ok: true, total: 1, items: [{id: 7, name: '设备台账.pdf', kind: 'pdf', size: 100,
      state: 'to_review', created_at: '2026-11-30', projects: [{id: 1, name: '巡检项目'}]}]},
    {ok: true, pipeline: {state: 'to_review', file_id: 7,
      parse_params: {'page': 'all', 'table_strategy': 'text', 'dpi': 180},
      parse_schema: [{key: 'page', label: 'PDF 页码'}, {key: 'table_strategy', label: '表格识别策略'},
        {key: 'dpi', label: 'PDF 渲染 DPI'}],
      parse_artifacts: ['解析报告.html'],
      results: [{id: 8, extract_result_id: 8, doc_id: 7, rule_id: 2, rule_name: '巡检抽取',
        rule_snapshot_json: {output_schema: {fields: [{name: '设备名称'}, {name: '巡检日期'}]},
          extraction_spec: {description: '读取设备台账'}},
        status: 'ready', record_count: 3, review_counts: {confirmed: 2, pending: 1},
        load_binding: {id: 9, extract_result_id: 8, datasource_code: 'biz',
          target_table: 'inspection_record', status: 'confirmed', field_map_json: {
            '设备名称': 'device_name', '巡检日期': 'inspection_date', '巡检人员': 'inspector',
            '设备编号': 'device_code', '备注': 'remark'}}}]}},
  ]);
  await flush();
  await flush();
  assert.equal(elements.rows.innerHTML.includes('data-detail'), false);
  assert.match(elements.rows.innerHTML, /data-pipe="7"/);
  assert.match(elements.rows.innerHTML, />查看<\/button>/);
  assert.match(elements.rows.innerHTML, /data-process="7"/);
  elements.rows.events.click({target: {closest: selector => selector === '[data-pipe]' ?
    {getAttribute: name => name === 'data-name' ? '设备台账.pdf' : '7'} : null}});
  await flush();
  assert.equal(elements.pipe.hidden, false);
  assert.match(elements.pipeTitle.textContent, /查看 · 设备台账\.pdf/);
  assert.match(elements.pipeBody.innerHTML, /解析参数与产物/);
  assert.match(elements.pipeBody.innerHTML, /PDF 页码/);
  assert.match(elements.pipeBody.innerHTML, /全部页/);
  assert.match(elements.pipeBody.innerHTML, /text/);
  assert.match(elements.pipeBody.innerHTML, /180/);
  assert.match(elements.pipeBody.innerHTML, /查看规则定义/);
  assert.match(elements.pipeBody.innerHTML, /pipe-result-grid/);
  assert.match(elements.pipeBody.innerHTML, /设备名称/);
  assert.match(elements.pipeBody.innerHTML, /结果 #8/);
  assert.match(elements.pipeBody.innerHTML, /inspection_record/);
  assert.match(elements.pipeBody.innerHTML, /device_name/);
  assert.match(elements.pipeBody.innerHTML, /inspector/);
  assert.match(elements.pipeBody.innerHTML, /device_code/);
  assert.match(elements.pipeBody.innerHTML, /remark/);
  assert.match(elements.pipeBody.innerHTML, /\/preview\?file=7&result=8&embed=drawer/);
  assert.match(elements.pipeBody.innerHTML, /\/dashboard\?ds=&table=inspection_record&file=7&result=8&embed=drawer/);
  assert.match(elements.rows.innerHTML, /ledger-actions/);
  const css = fs.readFileSync(path.join(__dirname, '..', 'web', 'sources.css'), 'utf8');
  assert.match(css, /\.drawer \.pipe-panel\{width:min\(1440px,97vw\)\}/);
  elements.pipeClose.onclick();
  assert.equal(elements.pipe.hidden, true);
});

test('资料处理入口在右侧抽屉打开原流程页', async () => {
  const {elements, drawers} = createSources([
    {ok: true, total: 1, items: [{id: 7, name: '设备台账.pdf', kind: 'pdf', size: 100,
      state: 'to_review', created_at: '2026-11-30', projects: []}]},
  ]);
  await flush();
  await flush();
  elements.rows.events.click({target: {closest: selector => selector === '[data-process]' ?
    {getAttribute: name => name === 'data-name' ? '设备台账.pdf' : '7'} : null}});
  assert.equal(drawers.length, 1);
  assert.equal(drawers[0].title, '处理 · 设备台账.pdf');
  assert.equal(drawers[0].url, '/process?file=7&embed=drawer');
  assert.equal(drawers[0].options.width, 'xl');
  const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'sources.html'), 'utf8');
  assert.match(html, /id="pipeProcess"[^>]*>处理流程<\/button>/);
});
