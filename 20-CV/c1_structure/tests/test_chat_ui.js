const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor(tag) {
    this.tagName = tag;
    this.children = [];
    this.parentNode = null;
    this.className = '';
    this.textContent = '';
    this.hidden = false;
    this.disabled = false;
    this.value = '';
    this.attrs = {};
    this.isConnected = false;
    const classNames = () => new Set(this.className.split(/\s+/).filter(Boolean));
    this.classList = {
      add: (value) => {
        const names = classNames();
        names.add(value);
        this.className = [...names].join(' ');
      },
      remove: (value) => {
        const names = classNames();
        names.delete(value);
        this.className = [...names].join(' ');
      },
      toggle: (value, force) => {
        const names = classNames();
        const enabled = force === undefined ? !names.has(value) : !!force;
        if (enabled) names.add(value); else names.delete(value);
        this.className = [...names].join(' ');
        return enabled;
      },
      contains: (value) => classNames().has(value),
    };
    this.focus = function() {};
  }
  set innerHTML(value) {
    this._innerHTML = value;
    this.children = [];
    if (!String(value).includes('data-result=') &&
        !String(value).includes('data-command-confirm')) return;
    const pattern = /data-result="(\d+)"/g;
    for (const match of String(value).matchAll(pattern)) {
      const button = new Element('button');
      button.attrs['data-result'] = match[1];
      this.appendChild(button);
    }
    for (const name of ['data-command-confirm', 'data-command-cancel']) {
      if (String(value).includes(name)) {
        const button = new Element('button');
        button.attrs[name] = '';
        this.appendChild(button);
      }
    }
  }
  get innerHTML() { return this._innerHTML || ''; }
  appendChild(child) {
    child.parentNode = this;
    child.isConnected = true;
    this.children.push(child);
    return child;
  }
  remove() {
    if (this.parentNode) {
      this.parentNode.children = this.parentNode.children.filter(child => child !== this);
    }
    this.parentNode = null;
    this.isConnected = false;
  }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return this.attrs[name] ?? null; }
  addEventListener() {}
  querySelectorAll(selector) {
    if (selector === '[data-result]') {
      return this.children.filter(child => child.attrs['data-result'] != null);
    }
    if (selector === '.msg') {
      return this.children.filter(child => child.className.split(' ').includes('msg'));
    }
    return [];
  }
  querySelector(selector) {
    if (selector === '[data-result]') {
      return this.children.find(child => child.attrs['data-result'] != null) || null;
    }
    if (selector === '[data-command-confirm]') {
      return this.children.find(child => child.attrs['data-command-confirm'] != null) || null;
    }
    if (selector === '[data-command-cancel]') {
      return this.children.find(child => child.attrs['data-command-cancel'] != null) || null;
    }
    return null;
  }
}

function response(body) {
  return new Response(JSON.stringify(body), {
    status: 200, headers: {'Content-Type': 'application/json'},
  });
}

function flush() {
  return new Promise(resolve => setImmediate(resolve));
}

function descendants(node, className) {
  return node.children.flatMap(child => [
    ...(child.className.split(' ').includes(className) ? [child] : []),
    ...descendants(child, className),
  ]);
}

function createChat() {
  const elements = new Map();
  const document = {
    body: new Element('body'),
    activeElement: null,
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, new Element('div'));
      return elements.get(id);
    },
    createElement(tag) { return new Element(tag); },
    querySelectorAll(selector) {
      if (selector === '.command-card') {
        return descendants(elements.get('messages'), 'command-card');
      }
      return [];
    },
    addEventListener() {},
  };
  document.activeElement = document.body;
  document.getElementById('chatLinkDrawer').hidden = true;
  document.getElementById('receipt').hidden = true;
  const posts = [];
  const requests = [];
  const commands = [];
  const storage = new Map();
  const pending = new Map();
  const detail = {ok: true, file: {id: 27, results: [
    {id: 55, rule_name: '第二张表全部字段提取', status: 'ready', record_count: 3},
    {id: 56, rule_name: '另一张表字段提取', status: 'ready', record_count: 2},
  ]}};
  const context = {
    document, console, Response, URLSearchParams,
    setTimeout, clearTimeout, setInterval, clearInterval,
    requestAnimationFrame(callback) { callback(); },
    location: {search: '?file=27', pathname: '/chat'},
    history: {replaceState() {}},
    window: {confirm() { return true; }},
    localStorage: {getItem(key) { return storage.get(key) ?? null; }, setItem(key, value) { storage.set(key, value); }},
    animDrawerOpen(element) { element.hidden = false; element.classList.add('open'); },
    animDrawerClose(element) { element.hidden = true; element.classList.remove('open'); },
    escHtml(value) { return String(value ?? ''); },
    fmtSize(value) { return String(value); },
    fmtTime(value) { return String(value || '—'); },
    fetch(url, options = {}) {
      requests.push(url);
      if (url === '/api/projects') {
        return Promise.resolve(response({items: [
          {id: 1, name: '默认项目', is_default: true, doc_count: 12},
          {id: 2, name: '巡检专项', is_default: false, doc_count: 0},
        ]}));
      }
      if (url === '/api/sources?size=200&project_id=1') {
        return Promise.resolve(response({ok: true, items: [
          {id: 27, project_id: 1, name: '21_two_tables_1page.pdf', state: 'to_load', updated_at: '2026-11-29 10:00:00', extract_results: [{id: 55}, {id: 56}]},
          {id: 28, project_id: 1, name: 'inspection.pdf', state: 'ready', updated_at: '2026-11-28 09:00:00', extract_results: []},
          ...Array.from({length: 10}, (_, index) => ({
            id: 29 + index, project_id: 1,
            name: 'history-' + (index + 1) + '.pdf',
            state: index % 2 ? 'to_review' : 'pending',
            updated_at: '2026-11-27 09:00:00',
            extract_results: [],
          })),
        ]}));
      }
      if (url === '/api/sources?size=200&project_id=2') {
        return Promise.resolve(response({ok: true, items: []}));
      }
      if (url === '/api/sources/27/stage-results') {
        return Promise.resolve(response({ok: true, parse: {
          status: 'ready', file_name: '21_two_tables_1page.pdf',
          page_count: 1, table_count: 2,
        }}));
      }
      if (url === '/api/sources/27') return Promise.resolve(response(detail));
      if (url === '/api/chat/interpret') {
        const body = JSON.parse(options.body);
        commands.push({kind: 'interpret', body});
        const action = body.message.includes('重新解析')
          ? {action: 'reparse', test_mode: false}
          : body.message.includes('解析结果')
            ? {action: 'show_parse'}
            : body.message.includes('完整预览')
              ? {action: 'open_preview'}
              : {action: 'show_results'};
        return Promise.resolve(response({ok: true, action, context: {file_id: 27}}));
      }
      if (url === '/api/chat/execute') {
        const body = JSON.parse(options.body);
        commands.push({kind: 'execute', body});
        if (body.action.action === 'reparse' && !body.confirmed) {
          return Promise.resolve(response({ok: true, requires_confirmation: true,
            action: body.action, confirmation: {title: '确认重新解析？', summary: '会清空现有结果'}}));
        }
        const refresh = body.action.action === 'show_parse' ? {parse: true} : {};
        const resultId = body.action.action === 'open_preview'
          ? (body.selected_result_id || 55) : null;
        return Promise.resolve(response({ok: true, action: body.action,
          message: '操作完成', refresh, result_id: resultId}));
      }
      if (url.endsWith('/load-plan') && options.method === 'POST') {
        const id = Number(url.split('/')[3]);
        posts.push(id);
        return new Promise(resolve => pending.set(id, resolve));
      }
      throw new Error('Unexpected request: ' + url);
    },
  };
  const filename = path.join(__dirname, '..', 'web', 'chat.js');
  let source = fs.readFileSync(filename, 'utf8');
  const marker = '})();';
  const index = source.lastIndexOf(marker);
  source = source.slice(0, index) +
    'globalThis.__chatTest={finishPlan:finishPlan,openChatDrawer:openChatDrawer,closeChatDrawer:closeChatDrawer,send:send,sendCommand:sendCommand,getPending:function(){return pendingAction;}};' + source.slice(index);
  vm.runInNewContext(source, context, {filename});
  return {context, posts, pending, requests, commands, messages: document.getElementById('messages')};
}

test('资料结果只渲染一张卡片，完成后不自动发起规划', async () => {
  const chat = createChat();
  await flush();
  await flush();
  assert.equal(descendants(chat.messages, 'stage-card').length, 2);
  chat.context.__chatTest.finishPlan({error: null});
  await flush();
  await flush();
  assert.equal(descendants(chat.messages, 'stage-card').length, 2);
  assert.deepEqual(chat.posts, []);
  assert.equal(chat.context.document.getElementById('chatState').textContent,
    '抽取完成，请选择结果');
});

test('规划请求未完成时可切换结果，旧响应不会覆盖新方案', async () => {
  const chat = createChat();
  await flush();
  await flush();
  const card = descendants(chat.messages, 'stage-card')
    .find(node => node.querySelectorAll('[data-result]').length);
  const buttons = card.querySelectorAll('[data-result]');
  buttons.find(button => button.getAttribute('data-result') === '55').onclick();
  buttons.find(button => button.getAttribute('data-result') === '56').onclick();
  assert.deepEqual(chat.posts, [55, 56]);
  chat.pending.get(56)(response({ok: true, status: 'waiting_target',
    message: '结果 56 方案', target: {}, mapping: {}, recommendations: [], warnings: []}));
  await flush();
  await flush();
  chat.pending.get(55)(response({ok: true, status: 'waiting_target',
    message: '结果 55 方案', target: {}, mapping: {}, recommendations: [], warnings: []}));
  await flush();
  await flush();
  const plans = descendants(chat.messages, 'plan-card');
  assert.equal(plans.length, 1);
  assert.match(plans[0].innerHTML, /结果 #56/);
  assert.doesNotMatch(plans[0].innerHTML, /结果 #55/);
  assert.equal(chat.context.document.getElementById('chatState').textContent,
    '等待选择目标表');
});

test('会话历史在当前页恢复资料且不混入上一任务消息', async () => {
  const chat = createChat();
  await flush();
  await flush();
  await flush();
  await flush();
  assert.ok(chat.requests.includes('/api/sources?size=200&project_id=1'));
  assert.ok(chat.requests.includes('/api/sources?size=200&project_id=2'));
  const recent = chat.context.document.getElementById('recentTasks');
  assert.equal(descendants(recent, 'history-group').length, 2);
  assert.match(descendants(descendants(recent, 'history-group-title')[0], 'history-group-name')[0].textContent, /默认项目/);
  const items = descendants(recent, 'recent-item');
  assert.match(descendants(items[0], 'recent-copy')[0].children[0].textContent, /资料 #27/);
  assert.equal(items.length, 10, recent.innerHTML);
  assert.equal(items[0].disabled, false);
  assert.equal(descendants(items[0], 'history-state')[0].textContent, '待入库');
  items[0].onclick();
  await flush();
  await flush();
  await flush();
  assert.equal(chat.requests.filter(url => url === '/api/sources/27/stage-results').length, 2);
  assert.equal(descendants(chat.messages, 'stage-card').length, 2);
  assert.equal(descendants(chat.messages, 'msg').filter(node => node.className.includes('user')).length, 0);
  assert.equal(chat.context.document.getElementById('headTaskName').textContent,
    '21_two_tables_1page.pdf');
});

test('会话历史默认 10 条，可显示更多并按名称或编号搜索', async () => {
  const chat = createChat();
  await flush();
  await flush();
  await flush();
  await flush();
  const recent = chat.context.document.getElementById('recentTasks');
  const more = chat.context.document.getElementById('showMoreHistory');
  const search = chat.context.document.getElementById('historySearch');
  assert.equal(descendants(recent, 'recent-item').length, 10);
  assert.equal(more.hidden, false);
  assert.match(more.textContent, /还有 2 条/);
  more.onclick();
  assert.equal(descendants(recent, 'recent-item').length, 12);
  assert.equal(more.hidden, true);
  search.value = 'inspection';
  search.oninput();
  assert.equal(descendants(recent, 'recent-item').length, 1);
  assert.equal(descendants(descendants(recent, 'recent-item')[0], 'recent-copy')[0].children[0].textContent,
    '资料 #28 · inspection.pdf');
  search.value = '27';
  search.oninput();
  assert.equal(descendants(recent, 'recent-item').length, 1);
  assert.equal(descendants(descendants(recent, 'recent-item')[0], 'recent-copy')[0].children[0].textContent,
    '资料 #27 · 21_two_tables_1page.pdf');
  search.value = '';
  search.oninput();
  assert.equal(descendants(recent, 'recent-item').length, 10);
});

test('会话历史按项目分组，项目标题可折叠和展开', async () => {
  const chat = createChat();
  await flush();
  await flush();
  await flush();
  const recent = chat.context.document.getElementById('recentTasks');
  const groups = descendants(recent, 'history-group');
  assert.equal(groups.length, 2);
  assert.equal(descendants(groups[0], 'history-group-name')[0].textContent, '默认项目');
  assert.equal(descendants(groups[1], 'history-group-name')[0].textContent, '巡检专项');
  assert.equal(descendants(recent, 'recent-item').length, 10);
  const title = descendants(groups[0], 'history-group-title')[0];
  assert.equal(title.getAttribute('aria-expanded'), 'true');
  title.onclick();
  const collapsedGroup = descendants(chat.context.document.getElementById('recentTasks'), 'history-group')[0];
  assert.equal(descendants(collapsedGroup, 'history-group-items')[0].hidden, true);
  assert.equal(descendants(collapsedGroup, 'history-group-title')[0].getAttribute('aria-expanded'), 'false');
  const collapsedTitle = descendants(collapsedGroup, 'history-group-title')[0];
  collapsedTitle.onclick();
  assert.equal(descendants(chat.context.document.getElementById('recentTasks'), 'recent-item').length, 10);
});

test('已有资料无需附件即可发送自然语言命令', async () => {
  const chat = createChat();
  await flush();
  await flush();
  const prompt = chat.context.document.getElementById('prompt');
  prompt.value = '查看抽取结果';
  prompt.oninput();
  assert.equal(chat.context.document.getElementById('send').disabled, false);
  chat.context.__chatTest.send();
  await flush();
  await flush();
  await flush();
  assert.equal(chat.commands[0].kind, 'interpret');
  assert.equal(chat.commands[0].body.file_id, 27);
  assert.equal(chat.commands[0].body.message, '查看抽取结果');
  assert.equal(chat.commands[1].kind, 'execute');
  assert.equal(chat.commands[1].body.action.action, 'show_results');
});

test('重新解析必须经过结构化确认，文字确认后才执行', async () => {
  const chat = createChat();
  await flush();
  await flush();
  const prompt = chat.context.document.getElementById('prompt');
  prompt.value = '重新解析当前资料';
  chat.context.__chatTest.send();
  await flush();
  await flush();
  await flush();
  assert.equal(chat.commands[1].body.confirmed, false);
  assert.equal(descendants(chat.messages, 'command-card').length, 1);
  assert.match(descendants(chat.messages, 'command-card')[0].innerHTML, /会清空现有结果/);
  assert.equal(chat.context.__chatTest.getPending().action, 'reparse');
  prompt.value = '确认';
  chat.context.__chatTest.send();
  await flush();
  await flush();
  assert.equal(chat.commands[2].body.confirmed, true);
  assert.equal(chat.commands[2].body.action.action, 'reparse');
});

test('取消确认后不会再用文字确认执行旧动作', async () => {
  const chat = createChat();
  await flush();
  await flush();
  const prompt = chat.context.document.getElementById('prompt');
  prompt.value = '重新解析当前资料';
  chat.context.__chatTest.send();
  await flush();
  await flush();
  await flush();
  prompt.value = '取消';
  chat.context.__chatTest.send();
  await flush();
  assert.equal(chat.context.document.getElementById('chatState').textContent, '已取消');
  assert.equal(descendants(chat.messages, 'command-card').length, 0);
  prompt.value = '确认';
  chat.context.__chatTest.send();
  await flush();
  await flush();
  await flush();
  const confirmedReparses = chat.commands.filter(item => item.kind === 'execute' &&
    item.body.action.action === 'reparse' && item.body.confirmed);
  if (confirmedReparses.length) throw new Error(JSON.stringify(chat.commands));
});

test('聊天数据预览默认展示前 5 条样本', async () => {
  const chat = createChat();
  await flush();
  await flush();
  const card = descendants(chat.messages, 'stage-card')
    .find(node => node.querySelectorAll('[data-result]').length);
  card.querySelectorAll('[data-result]')[0].onclick();
  chat.pending.get(55)(response({ok: true, status: 'ready', message: '方案 ready',
    target: {table: 'inspection_record', table_code: 'business.inspection_record'},
    mapping: {record_count: 9, fields: [
      {name: '项目', samples: ['项目1', '项目2', '项目3', '项目4', '项目5', '项目6', '项目7']},
      {name: '金额', samples: [0, '20', '30', '40', '50', '60', '70']},
    ]}, recommendations: [], warnings: []}));
  await flush();
  await flush();
  const plan = descendants(chat.messages, 'plan-card')[0];
  assert.match(plan.innerHTML, /数据预览（前 5 条）/);
  assert.equal(plan.innerHTML.match(/<tr>/g).length, 6);
  assert.match(plan.innerHTML, /项目5/);
  assert.match(plan.innerHTML, /<td>0<\/td>/);
  assert.doesNotMatch(plan.innerHTML, /项目6/);
  assert.match(plan.innerHTML, /data-chat-drawer="\/preview\?file=27&result=55&embed=drawer"/);
});

test('自然语言可刷新解析结果并打开完整预览', async () => {
  const chat = createChat();
  await flush();
  await flush();
  const prompt = chat.context.document.getElementById('prompt');
  prompt.value = '查看解析结果';
  chat.context.__chatTest.send();
  await flush();
  await flush();
  await flush();
  assert.equal(chat.requests.filter(url => url === '/api/sources/27/stage-results').length, 2);
  prompt.value = '打开完整预览';
  chat.context.__chatTest.send();
  await flush();
  await flush();
  await flush();
  const drawer = chat.context.document.getElementById('chatLinkDrawer');
  assert.equal(drawer.hidden, false);
  assert.equal(chat.context.document.getElementById('chatLinkTitle').textContent, '完整数据预览');
  assert.equal(chat.context.document.getElementById('chatLinkFrame').src,
    '/preview?file=27&result=55&embed=drawer');
});

test('聊天链接在右侧抽屉打开并可关闭', async () => {
  const chat = createChat();
  await flush();
  await flush();
  chat.context.__chatTest.openChatDrawer('/preview?file=27&result=55&embed=drawer', '完整预览与血缘');
  const drawer = chat.context.document.getElementById('chatLinkDrawer');
  assert.equal(drawer.hidden, false);
  assert.equal(chat.context.document.getElementById('chatLinkTitle').textContent, '完整预览与血缘');
  assert.equal(chat.context.document.getElementById('chatLinkFrame').src,
    '/preview?file=27&result=55&embed=drawer');
  chat.context.__chatTest.closeChatDrawer();
  assert.equal(drawer.hidden, true);
});
