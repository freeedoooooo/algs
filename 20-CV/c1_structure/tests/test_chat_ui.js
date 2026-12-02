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
    this.listeners = {};
    this.styleValues = new Map();
    this.style = {
      setProperty: (name, value) => this.styleValues.set(name, String(value)),
      getPropertyValue: name => this.styleValues.get(name) || '',
      removeProperty: name => { this.styleValues.delete(name); },
    };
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
    this.select = function() {};
  }
  insertAdjacentHTML(position, value) {
    const wrapper = new Element('div');
    parseHtml(String(value), wrapper);
    wrapper.children.slice().forEach(child => this.appendChild(child));
    this._innerHTML = (this._innerHTML || '') + String(value);
  }
  set innerHTML(value) {
    this._innerHTML = value;
    this.children = [];
    parseHtml(String(value), this);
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
  cloneNode(deep = false) {
    const node = new Element(this.tagName);
    node.className = this.className;
    node.textContent = this.textContent;
    node.hidden = this.hidden;
    node.disabled = this.disabled;
    node.value = this.value;
    node.attrs = {...this.attrs};
    if (deep) this.children.forEach(child => node.appendChild(child.cloneNode(true)));
    return node;
  }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return this.attrs[name] ?? null; }
  removeAttribute(name) { delete this.attrs[name]; }
  addEventListener(type, callback) {
    (this.listeners[type] ||= []).push(callback);
  }
  dispatchEvent(event) {
    event.target ||= this;
    event.preventDefault ||= function() {};
    event.stopPropagation ||= function() {};
    (this.listeners[event.type] || []).forEach(callback => callback(event));
  }
  closest(selector) {
    if (selector === '[type=submit]' && this.tagName === 'button' &&
        this.attrs.type === 'submit') return this;
    let node = this;
    while (node) {
      if (selector.startsWith('[') && node.getAttribute(selector.slice(1, -1)) != null) return node;
      node = node.parentNode;
    }
    return null;
  }
  querySelectorAll(selector) {
    return nodeDescendants(this).filter(node => matches(node, selector));
  }
  querySelector(selector) {
    return nodeDescendants(this).find(node => matches(node, selector)) || null;
  }
}

function parseHtml(html, parent) {
  const stack = [parent];
  const voidTags = new Set(['input', 'img', 'br', 'hr', 'meta', 'link']);
  for (const match of html.matchAll(/<\/?[a-zA-Z][^>]*>|[^<]+/g)) {
    const token = match[0];
    if (token.startsWith('</')) {
      if (stack.length > 1) stack.pop();
      continue;
    }
    if (!token.startsWith('<')) {
      const text = new Element('#text');
      text.textContent = token;
      stack.at(-1).appendChild(text);
      continue;
    }
    const tag = token.match(/^<([a-zA-Z0-9]+)/)?.[1].toLowerCase();
    if (!tag) continue;
    const node = new Element(tag);
    for (const attr of token.matchAll(/([^\s=/>]+)(?:="([^"]*)")?/g)) {
      const name = attr[1].toLowerCase();
      if (['<', tag, '/', '>'].includes(name)) continue;
      node.setAttribute(name, attr[2] ?? '');
      if (name === 'class') node.className = attr[2] ?? '';
      if (name === 'value') node.value = attr[2] ?? '';
    }
    stack.at(-1).appendChild(node);
    if (!voidTags.has(tag) && !token.endsWith('/>')) stack.push(node);
  }
}

function nodeDescendants(node) {
  return (node.children || []).flatMap(child => [child, ...nodeDescendants(child)]);
}

function matches(node, selector) {
  if (selector.startsWith('.')) return node.className.split(/\s+/).includes(selector.slice(1));
  if (selector.startsWith('[')) {
    const [name, value] = selector.slice(1, -1).split('=');
    return node.getAttribute(name) != null && (value === undefined || node.getAttribute(name) === value.replace(/["']/g, ''));
  }
  return node.tagName.toLowerCase() === selector.toLowerCase();
}

function response(body) {
  return new Response(JSON.stringify(body), {
    status: 200, headers: {'Content-Type': 'application/json'},
  });
}

function streamResponse(body, requestId) {
  const bytes = new TextEncoder().encode(body);
  return new Response(new ReadableStream({
    start(controller) {
      controller.enqueue(bytes);
      controller.close();
    },
  }), {status: 200, headers: {
    'Content-Type': 'text/event-stream', 'X-Request-ID': requestId,
  }});
}

function flush() {
  return new Promise(resolve => setImmediate(resolve));
}

function descendants(node, className) {
  return (Array.isArray(node) ? node : node.children || []).flatMap(child => [
    ...(child.className.split(' ').includes(className) ? [child] : []),
    ...descendants(child.children || [], className),
  ]);
}

function createChat(threadMessages = [], config = {}) {
  const elements = new Map();
  const document = {
    body: new Element('body'),
    listeners: {},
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
      if (selector === '[data-command]') return [commandButton];
      if (selector === '[data-example]') return [sceneButton];
      if (selector === '[data-command],[data-example]') return [sceneButton, commandButton];
      if (selector === '[data-flow]') return [];
      return [];
    },
    addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); },
    dispatchEvent(event) {
      event.target ||= this;
      event.preventDefault ||= function() {};
      event.stopPropagation ||= function() {};
      (this.listeners[event.type] || []).forEach(callback => callback(event));
    },
    removeEventListener(type, callback) {
      this.listeners[type] = (this.listeners[type] || []).filter(item => item !== callback);
    },
  };
  document.activeElement = document.body;
  document.getElementById('chatLinkDrawer').hidden = true;
  document.getElementById('receipt').hidden = true;
  document.getElementById('docSwitcherMenu').hidden = true;
  document.getElementById('docPicker').hidden = true;
  const renameSubmit = new Element('button');
  renameSubmit.attrs.type = 'submit';
  document.getElementById('renameForm').appendChild(renameSubmit);
  const sceneButton = document.getElementById('sceneButton');
  sceneButton.attrs['data-example'] = '提取设备名称';
  const commandButton = document.getElementById('commandButton');
  commandButton.attrs['data-command'] = '查看抽取结果';
  const posts = [];
  const requests = [];
  const commands = [];
  const messageRequests = [];
  const mutations = [];
  const storage = new Map();
  const pending = new Map();
  const detail = {ok: true, file: {id: 27, results: [
    {id: 55, rule_name: '第二张表全部字段提取', status: 'ready', record_count: 3},
    {id: 56, rule_name: '另一张表字段提取', status: 'ready', record_count: 2},
  ]}};
  const window = {
    confirm() { return true; },
    matchMedia() { return {matches: !!config.mobile}; },
    listeners: {},
    addEventListener(type, callback) { (this.listeners[type] ||= []).push(callback); },
    removeEventListener(type, callback) {
      this.listeners[type] = (this.listeners[type] || []).filter(item => item !== callback);
    },
  };
  const context = {
    document, console, Response, URLSearchParams, AbortController, window,
    TextEncoder, TextDecoder, ReadableStream,
    confirm() { return true; }, alert() {},
    setTimeout, clearTimeout, setInterval, clearInterval,
    requestAnimationFrame(callback) { callback(); },
    location: {search: config.search ?? '?file=27', pathname: '/chat'},
    history: {replaceState() {}},
    localStorage: {getItem(key) { return storage.get(key) ?? config.storage?.[key] ?? null; }, setItem(key, value) { storage.set(key, value); }},
    animDrawerOpen(element) { element.hidden = false; element.classList.add('open'); },
    animDrawerClose(element) { element.hidden = true; element.classList.remove('open'); },
    escHtml(value) { return String(value ?? ''); },
    fmtSize(value) { return String(value); },
    fmtTime(value) { return String(value || '—'); },
    b64() { return Promise.resolve('data:text/plain;base64,ZmlsZQ=='); },
    fetch(url, options = {}) {
      requests.push(url);
      if (options.method && options.method !== 'GET') {
        mutations.push({url, method: options.method,
          body: options.body ? JSON.parse(options.body) : null});
      }
      if (/^\/api\/projects\/\d+$/.test(url)) {
        return Promise.resolve(response({ok: true, project: {id: Number(url.split('/').pop()), name: '已更新'}}));
      }
      if (url === '/api/projects') {
        return Promise.resolve(response({items: [
          {id: 1, name: '默认项目', is_default: true, doc_count: 12},
          {id: 2, name: '巡检专项', is_default: false, doc_count: 0},
        ]}));
      }
      if (/^\/api\/chat\/threads\?limit=200&offset=\d+$/.test(url)) {
        const offset = Number(new URLSearchParams(url.split('?')[1]).get('offset'));
        const sourceItems = config.historyItems || [
          {id: 27, project_id: 1, name: '21_two_tables_1page.pdf', updated_at: '2026-11-29 10:00:00'},
          {id: 28, project_id: 1, name: 'inspection.pdf', updated_at: '2026-11-28 09:00:00'},
          ...Array.from({length: 10}, (_, index) => ({
            id: 29 + index, project_id: 1,
            name: 'history-' + (index + 1) + '.pdf',
            updated_at: '2026-11-27 09:00:00',
          })),
        ];
        return Promise.resolve(response({ok: true, items: sourceItems.slice(offset, offset + 200).map((item, index) => ({
          id: item.thread_id || 100 + offset + index, project_id: item.project_id, doc_id: item.id,
          title: item.name, file_name: item.name,
          project_name: item.project_id === 1 ? '默认项目' : '巡检专项',
          updated_at: item.updated_at, document_count: 1,
          documents: [{doc_id: item.id, file_name: item.name, selected_result_id: null,
            result_count: 0, is_active: true}],
        }))}));
      }
      if (url === '/api/chat/threads' && options.method === 'POST') {
        return Promise.resolve(response({ok: true, id: 101, project_id: 1, doc_id: 27}));
      }
      if (url === '/api/chat/message/stream') {
        const body = JSON.parse(options.body);
        messageRequests.push(body);
        if (config.deferMessages) return new Promise(() => {});
        const requestId = options.headers['X-Request-ID'];
        const reply = '已收到，请继续描述需求。';
        const payload = [
          'event: meta\ndata: ' + JSON.stringify({request_id: requestId,
            thread: {id: 201, project_id: body.project_id, doc_id: null, title: body.message}}),
          'event: delta\ndata: ' + JSON.stringify({text: '已收到，'}),
          'event: delta\ndata: ' + JSON.stringify({text: '请继续描述需求。'}),
          'event: done\ndata: ' + JSON.stringify({reply, request_id: requestId}),
        ].join('\n\n') + '\n\n';
        return Promise.resolve(streamResponse(payload, requestId));
      }
      if (url === '/api/auto/process' && config.processResult) {
        return Promise.resolve(response({ok: true, file_id: config.processResult}));
      }
      if (url === '/api/auto/process') return new Promise(() => {});
      if (/^\/api\/chat\/threads\/\d+$/.test(url)) {
        const id = Number(url.split('/').pop());
        const method = options.method || 'GET';
        if (method === 'DELETE') return Promise.resolve(response({ok: true}));
        const docId = method === 'PATCH'
          ? Number(JSON.parse(options.body).file_id)
          : (config.docId === undefined ? 27 : config.docId);
        const documents = (config.threadDocuments || (docId === null ? [] : [
          {doc_id: docId, file_name: docId === 27 ? '21_two_tables_1page.pdf' : 'inspection.pdf',
            selected_result_id: null, result_count: docId === 27 ? 2 : 0},
        ])).map(doc => ({...doc,
          selected_result_id: config.selectedResultId ?? doc.selected_result_id ?? null,
          is_active: doc.is_active ?? (config.legacyThread ? undefined : doc.doc_id === docId)}));
        const payload = {ok: true, id, project_id: 1,
          doc_id: docId, title: '纯文本需求',
          file_name: docId === null ? null : (documents.find(doc => doc.doc_id === docId)?.file_name || '资料'),
          selected_result_id: config.selectedResultId ?? null, messages: threadMessages, documents, document_count: documents.length};
        return Promise.resolve(response(method === 'PATCH' ? {ok: true, thread: payload} : payload));
      }
      if (/^\/api\/chat\/threads\/\d+\/documents$/.test(url)) {
        const body = JSON.parse(options.body);
        const documents = (config.threadDocuments || [{doc_id: 27,
          file_name: '21_two_tables_1page.pdf', selected_result_id: null, result_count: 2}]).slice();
        if (!documents.some(doc => doc.doc_id === body.file_id)) documents.push({
          doc_id: body.file_id, file_name: body.file_id === 28 ? 'inspection.pdf' : 'history.pdf',
          selected_result_id: null, result_count: 0});
        config.threadDocuments = documents;
        return Promise.resolve(response({ok: true, thread: {documents, document_count: documents.length}}));
      }
      if (/^\/api\/chat\/threads\/\d+\/messages$/.test(url)) {
        return Promise.resolve(response({ok: true, id: 1}));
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
      if (url === '/api/sources/28/stage-results') {        return Promise.resolve(response({ok: true, parse: {
          status: 'ready', file_name: 'inspection.pdf', page_count: 2, table_count: 0,
        }}));
      }
      if (url === '/api/sources/28') return Promise.resolve(response({ok: true,
        file: {id: 28, name: 'inspection.pdf', results: []}}));
      if (/^\/api\/sources\/28\/extract-results$/.test(url)) {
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
      if (/^\/api\/chat\/threads\/\d+\/messages$/.test(url) && options.method === 'POST') {
        return Promise.resolve(response({ok: true, id: 301}));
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
    'globalThis.__chatTest={api:api,poll:poll,finishPlan:finishPlan,openChatDrawer:openChatDrawer,closeChatDrawer:closeChatDrawer,send:send,sendCommand:sendCommand,chooseFiles:chooseFiles,getPending:function(){return pendingAction;},switchDocument:switchDocument,openDocPicker:openDocPicker,setSidebarWidth:setSidebarWidth,renderSidebar:renderSidebar,getTaskState:function(){return {fileId:fileId,threadId:threadId,localFile:file?file.name:null,uploadCount:uploads.length,selectedResultId:selectedResultId,resultCount:results.length,plan:currentPlan,pendingAction:pendingAction};}};' + source.slice(index);
  vm.runInNewContext(source, context, {filename});
  return {context, posts, pending, requests, mutations, commands, messageRequests, messages: document.getElementById('messages')};
}

test('抽取完成后自动打开最新结果预览，但不自动执行入库', async () => {
  const chat = createChat();
  await flush();
  await flush();
  assert.equal(descendants(chat.messages, 'stage-card').length, 2, chat.messages.innerHTML);
  chat.context.__chatTest.finishPlan({error: null});
  await flush();
  await flush();
  assert.equal(descendants(chat.messages, 'stage-card').length, 2);
  assert.deepEqual(chat.posts, [56], '应自动读取最新结果的方案用于预览');
  const bubbles = descendants(chat.messages, 'bubble');
  assert.ok(bubbles.some(node => node.innerHTML.includes('打开结果 #56')),
    '助理回复应带可点结果链接');
  assert.ok(!bubbles.some(node => node.innerHTML.includes('重新打开结果')),
    '按钮文案不应带“重新”');
  chat.pending.get(56)(response({ok: true, status: 'ready', message: '方案 ready',
    target: {}, mapping: {record_count: 2, fields: [
      {name: '字段', samples: ['值1', '值2']},
    ]}, recommendations: [], warnings: []}));
  await flush();
  await flush();
  const plan = descendants(chat.messages, 'plan-card')[0];
  assert.match(plan.innerHTML, /结果 #56/);
  assert.match(plan.innerHTML, /数据预览（前 2 条）/);
  assert.equal(chat.mutations.some(item => item.url.includes('/load-plan/apply')), false,
    '只允许读取方案，不得触发入库写操作');
});

test('抽取失败时不自动打开结果预览', async () => {
  const chat = createChat();
  await flush();
  await flush();
  chat.context.__chatTest.finishPlan({error: '门禁未通过', extract_results: []});
  await flush();
  await flush();
  assert.deepEqual(chat.posts, []);
  assert.equal(descendants(chat.messages, 'plan-card').length, 0);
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
  assert.ok(chat.requests.includes('/api/chat/threads?limit=200&offset=0'));
  const recent = chat.context.document.getElementById('recentTasks');
  assert.equal(descendants(recent, 'history-group').length, 2);
  assert.match(descendants(descendants(recent, 'history-group-title')[0], 'history-group-name')[0].textContent, /默认项目/);
  const items = descendants(recent, 'recent-item');
  assert.equal(items[0].title, '21_two_tables_1page.pdf · 会话 #100 · 21_two_tables_1page.pdf #27');
  assert.equal(items.length, 10, recent.innerHTML);
  assert.equal(items[0].disabled, false);
  const historyRequests = chat.requests.filter(url => url === '/api/projects' ||
    /^\/api\/chat\/threads\?/.test(url)).length;
  const stageRequests = chat.requests.filter(url => url === '/api/sources/27/stage-results').length;
  items[0].onclick();
  await flush();
  await flush();
  await flush();
  assert.equal(chat.requests.filter(url => url === '/api/sources/27/stage-results').length, stageRequests);
  assert.equal(chat.requests.filter(url => url === '/api/projects' ||
    /^\/api\/chat\/threads\?/.test(url)).length, historyRequests);
  assert.deepEqual(chat.posts, []);
  assert.equal(descendants(chat.messages, 'stage-card').length, 1);
  assert.equal(descendants(chat.context.document.getElementById('recentTasks'), 'recent-item')
    .filter(node => node.classList.contains('on')).length, 1);
  assert.equal(descendants(chat.messages, 'msg').filter(node => node.className.includes('user')).length, 0);
  assert.equal(chat.context.document.getElementById('headTaskName').textContent,
    '21_two_tables_1page.pdf');
});

test('恢复会话仅恢复所选结果，不提前请求入库规划', async () => {
  const chat = createChat([], {search: '?thread=100', selectedResultId: 55});
  for (let i = 0; i < 5; i++) await flush();
  assert.deepEqual(chat.posts, []);
  assert.equal(chat.requests.filter(url => url === '/api/sources/27/stage-results').length, 0);
  const state = chat.context.__chatTest.getTaskState();
  assert.equal(state.selectedResultId, 55);
  assert.equal(state.resultCount, 2);
  assert.equal(state.plan, null);
  assert.equal(chat.mutations.filter(item => item.method === 'PATCH').length, 0);
  const button = descendants(chat.messages, 'stage-card')
    .find(node => node.querySelectorAll('[data-result]').length)
    .querySelector('[data-result="55"]');
  button.onclick();
  assert.deepEqual(chat.posts, [55]);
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
    'inspection.pdf');
  search.value = '27';
  search.oninput();
  assert.equal(descendants(recent, 'recent-item').length, 1);
  assert.equal(descendants(descendants(recent, 'recent-item')[0], 'recent-copy')[0].children[0].textContent,
    '21_two_tables_1page.pdf');
  search.value = '';
  search.oninput();
  assert.equal(descendants(recent, 'recent-item').length, 10);
});

test('会话历史分页加载全部记录，旧会话仍可搜索', async () => {
  const historyItems = Array.from({length: 201}, (_, index) => ({
    id: index + 1, thread_id: 1000 + index, project_id: 1,
    name: index === 200 ? '最旧会话.pdf' : '会话-' + index + '.pdf',
    updated_at: '2026-11-01 09:00:00',
  }));
  const chat = createChat([], {search: '', historyItems});
  for (let i = 0; i < 5; i++) await flush();
  assert.ok(chat.requests.includes('/api/chat/threads?limit=200&offset=200'));
  const search = chat.context.document.getElementById('historySearch');
  search.value = '最旧会话';
  search.oninput();
  const items = descendants(chat.context.document.getElementById('recentTasks'), 'recent-item');
  assert.equal(items.length, 1);
  assert.match(descendants(items[0], 'recent-copy')[0].children[0].textContent, /最旧会话/);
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
  assert.match(descendants(title, 'history-chevron')[0].innerHTML, /<svg/);
  assert.equal(descendants(title, 'history-chevron')[0].classList.contains('open'), true);
  title.onclick();
  const collapsedGroup = descendants(chat.context.document.getElementById('recentTasks'), 'history-group')[0];
  assert.equal(descendants(collapsedGroup, 'history-group-items')[0].hidden, true);
  assert.equal(descendants(collapsedGroup, 'history-group-title')[0].getAttribute('aria-expanded'), 'false');
  const collapsedTitle = descendants(collapsedGroup, 'history-group-title')[0];
  collapsedTitle.onclick();
  assert.equal(descendants(chat.context.document.getElementById('recentTasks'), 'recent-item').length, 10);
});

test('新会话默认项目可在空白会话切换，已有会话锁定项目', async () => {
  const chat = createChat();
  await flush();
  await flush();
  await flush();
  const project = chat.context.document.getElementById('chatProject');
  const panel = chat.context.document.getElementById('newChatProject');
  assert.equal(panel.hidden, true);
  assert.equal(project.disabled, true);
  chat.context.document.getElementById('newChat').onclick();
  assert.equal(panel.hidden, false);
  assert.equal(project.disabled, false);
  assert.equal(project.value, '1');
  project.value = '2';
  project.onchange();
  assert.equal(chat.context.localStorage.getItem('c1_project_id'), '2');
  chat.context.document.getElementById('newChat').onclick();
  assert.equal(project.value, '1');
});

test('空白会话选择项目后同步发送按钮状态', async () => {
  const chat = createChat([], {search: ''});
  await flush();
  await flush();
  const project = chat.context.document.getElementById('chatProject');
  const prompt = chat.context.document.getElementById('prompt');
  prompt.value = '提取设备名称';
  prompt.oninput();
  project.value = '';
  project.onchange();
  assert.equal(chat.context.document.getElementById('send').disabled, true);
  project.value = '1';
  project.onchange();
  assert.equal(chat.context.document.getElementById('send').disabled, false);
  project.value = '';
  project.onchange();
  assert.equal(chat.context.document.getElementById('send').disabled, true);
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

test('恢复会话时展示历史消息，但历史确认不可直接执行', async () => {
  const chat = createChat([
    {role: 'user', kind: 'text', content_text: '重新抽取'},
    {role: 'assistant', kind: 'confirmation', content_text: '确认重新抽取？'},
  ]);
  await flush();
  await flush();
  await flush();
  await flush();
  const messages = descendants(chat.messages, 'msg');
  assert.equal(messages.length, 4);
  assert.equal(messages.filter(node => node.className.includes('user')).length, 1);
  assert.match(descendants(chat.messages, 'command-card')[0].innerHTML, /历史确认提示/);
  assert.equal(descendants(chat.messages, 'command-card')[0]
    .querySelector('[data-command-confirm]'), null);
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

test('无附件可发送文字并创建持久化会话，不重复保存消息', async () => {
  const chat = createChat([], {search: ''});
  await flush();
  await flush();
  const prompt = chat.context.document.getElementById('prompt');
  assert.equal(chat.context.document.getElementById('send').disabled, true);
  prompt.value = '我想提取设备巡检记录';
  prompt.oninput();
  assert.equal(chat.context.document.getElementById('send').disabled, false);
  chat.context.__chatTest.send();
  await flush();
  await flush();
  assert.deepEqual(chat.messageRequests, [{thread_id: null, project_id: 1,
    message: '我想提取设备巡检记录'}]);
  assert.equal(descendants(chat.messages, 'msg').length, 2);
  assert.equal(descendants(chat.messages, 'bubble').length, 2);
  assert.equal(chat.requests.includes('/api/chat/threads'), false);
  assert.equal(chat.requests.some(url => url.endsWith('/messages')), false);
  assert.equal(chat.context.document.getElementById('headTaskName').textContent, '需求交流');
  assert.equal(chat.context.document.getElementById('taskName').textContent, '我想提取设备巡检记录');
  assert.equal(chat.context.document.getElementById('idpFlow').hidden, true);
  prompt.value = '需要设备名称和异常描述';
  chat.context.__chatTest.send();
  await flush();
  assert.equal(chat.messageRequests[1].thread_id, 201);
  assert.equal(chat.messageRequests[1].project_id, 1);
});

test('无附件文档命令走文字接口，不调用资料操作接口', async () => {
  const chat = createChat([], {search: ''});
  await flush();
  await flush();
  const prompt = chat.context.document.getElementById('prompt');
  prompt.value = '重新解析';
  chat.context.__chatTest.send();
  await flush();
  assert.equal(chat.messageRequests.length, 1);
  assert.equal(chat.commands.length, 0);
});

test('纯文本会话恢复后显示交流上下文并支持继续发送', async () => {
  const chat = createChat([
    {role: 'user', kind: 'text', content_text: '先帮我梳理字段'},
    {role: 'assistant', kind: 'text', content_text: '请补充文档类型'},
  ], {search: '?thread=201', docId: null});
  await flush();
  await flush();
  await flush();
  const document = chat.context.document;
  assert.equal(document.getElementById('headTaskName').textContent, '需求交流');
  assert.equal(document.getElementById('taskName').textContent, '纯文本需求');
  assert.equal(document.getElementById('taskContext').hidden, false);
  assert.equal(document.getElementById('idpFlow').hidden, true);
  const prompt = document.getElementById('prompt');
  prompt.value = '这是一份巡检表';
  chat.context.__chatTest.send();
  await flush();
  assert.equal(chat.messageRequests[0].thread_id, 201);
});

test('文字会话可添加附件并沿用同一会话', async () => {
  const chat = createChat([], {search: ''});
  await flush();
  await flush();
  const prompt = chat.context.document.getElementById('prompt');
  prompt.value = '先聊聊需求';
  chat.context.__chatTest.send();
  await flush();
  await flush();
  chat.context.__chatTest.chooseFiles([{name: 'inspection.pdf', size: 1024, type: 'application/pdf'}]);
  prompt.value = '提取设备名称';
  chat.context.__chatTest.send();
  await flush();
  await flush();
  const index = chat.requests.indexOf('/api/auto/process');
  assert.ok(index >= 0);
  assert.equal(chat.requests.filter(url => url === '/api/chat/threads').length, 0);
  assert.equal(descendants(chat.messages, 'msg').some(node =>
    node.className.includes('user') && node.children.some(child =>
      String(child.innerHTML).includes('inspection.pdf'))), true);
  assert.equal(chat.messageRequests.length, 1);
});

test('消息处理中禁用附件、场景模板、移除和展开编辑', async () => {
  const chat = createChat([], {search: '', deferMessages: true});
  await flush();
  await flush();
  const document = chat.context.document;
  const prompt = document.getElementById('prompt');
  document.getElementById('expandComposer').onclick();
  assert.equal(document.getElementById('expandComposer').getAttribute('aria-expanded'), 'true');
  assert.match(document.getElementById('expandComposer').innerHTML, /<svg/);
  prompt.value = '你好';
  chat.context.__chatTest.send();
  await flush();
  for (const id of ['docSwitcher', 'removeFile', 'welcomeUpload', 'expandComposer',
    'sceneButton', 'commandButton']) {
    assert.equal(document.getElementById(id).disabled, true, id);
  }
  assert.equal(document.getElementById('send').disabled, true);
});

test('切换资料会清空当前方案并保留完整聊天记录', async () => {
  const documents = [
    {doc_id: 27, file_name: '21_two_tables_1page.pdf', selected_result_id: 55, result_count: 2},
    {doc_id: 28, file_name: 'inspection.pdf', selected_result_id: null, result_count: 0},
  ];
  const chat = createChat([
    {role: 'user', kind: 'text', content_text: '处理第一份资料', doc_id: 27},
    {role: 'assistant', kind: 'text', content_text: '第一份资料已就绪', doc_id: 27},
    {role: 'user', kind: 'text', content_text: '也看看巡检表', doc_id: 28},
  ], {threadDocuments: documents});
  for (let i = 0; i < 5; i++) await flush();
  assert.equal(chat.context.__chatTest.getTaskState().selectedResultId, 55);
  descendants(chat.messages, 'stage-card')
    .find(node => node.querySelectorAll('[data-result]').length)
    .querySelector('[data-result="55"]').onclick();
  chat.pending.get(55)(response({ok: true, status: 'waiting_target',
    message: '资料 27 的方案', target: {}, mapping: {}, recommendations: [], warnings: []}));
  for (let i = 0; i < 3; i++) await flush();
  const historicalMessages = () => descendants(chat.messages, 'msg')
    .filter(node => node.children.some(child => child.className === 'bubble'));
  const messageCount = historicalMessages().length;
  chat.context.__chatTest.switchDocument(28);
  for (let i = 0; i < 5; i++) await flush();
  const state = chat.context.__chatTest.getTaskState();
  assert.equal(state.fileId, 28);
  assert.equal(state.selectedResultId, null);
  assert.equal(state.plan, null);
  assert.equal(state.resultCount, 0);
  assert.equal(historicalMessages().length, messageCount);
  assert.equal(descendants(chat.messages, 'message-doc').length, 3);
  assert.ok(chat.mutations.some(item => item.method === 'PATCH' &&
    item.url === '/api/chat/threads/101' && item.body.file_id === 28));
});

test('空白会话可从统一入口上传文件', async () => {
  const chat = createChat([], {search: ''});
  for (let i = 0; i < 3; i++) await flush();
  const document = chat.context.document;
  const trigger = document.getElementById('docSwitcher');
  const menu = document.getElementById('docSwitcherMenu');
  let clicks = 0;
  document.getElementById('fileInput').click = () => { clicks++; };
  assert.equal(document.getElementById('taskContext').hidden, false);
  assert.equal(document.getElementById('taskContext').classList.contains('is-empty'), true);
  assert.equal(document.getElementById('docSwitcherLabel').textContent, '添加资料');
  trigger.onclick();
  assert.equal(menu.hidden, false);
  assert.deepEqual(Array.from(menu.querySelectorAll('[data-doc-action]'),
    button => button.getAttribute('data-doc-action')), ['upload', 'existing']);
  menu.querySelector('[data-doc-action=upload]').onclick();
  assert.equal(clicks, 1);
  assert.equal(menu.hidden, true);
});

test('本地文档使用单文档文案并可在资料栏内移除', async () => {
  const chat = createChat([], {search: ''});
  for (let i = 0; i < 3; i++) await flush();
  const document = chat.context.document;
  chat.context.__chatTest.chooseFiles([{name: 'inspection.pdf', size: 1024, type: 'application/pdf'}]);
  assert.equal(document.getElementById('taskName').textContent, 'inspection.pdf');
  assert.equal(document.getElementById('taskMeta').textContent, '文档已就绪 · 填写处理要求后发送');
  assert.equal(document.getElementById('removeFile').hidden, false);
  assert.equal(document.getElementById('docSwitchControl').hidden, false);
  assert.equal(document.getElementById('docSwitcherLabel').textContent, '更换资料');
  document.getElementById('docSwitcher').onclick();
  assert.deepEqual(Array.from(document.getElementById('docSwitcherMenu')
    .querySelectorAll('[data-doc-action]'), button => button.getAttribute('data-doc-action')),
  ['upload', 'existing']);
  document.getElementById('removeFile').onclick();
  const state = chat.context.__chatTest.getTaskState();
  assert.equal(state.fileId, null);
  assert.equal(state.threadId, null);
  assert.equal(state.localFile, null);
  assert.equal(state.uploadCount, 0);
  assert.equal(state.selectedResultId, null);
  assert.equal(state.resultCount, 0);
  assert.equal(state.plan, null);
  assert.equal(state.pendingAction, null);
  assert.equal(document.getElementById('removeFile').hidden, true);
  assert.equal(document.getElementById('docSwitcherLabel').textContent, '添加资料');
});

test('每次只能选择一份文档且不会替换已有本地文档', async () => {
  const chat = createChat([], {search: ''});
  for (let i = 0; i < 3; i++) await flush();
  chat.context.__chatTest.chooseFiles([{name: 'first.pdf', size: 1024, type: 'application/pdf'}]);
  chat.context.__chatTest.chooseFiles([
    {name: 'second.pdf', size: 1024, type: 'application/pdf'},
    {name: 'third.pdf', size: 1024, type: 'application/pdf'},
  ]);
  assert.equal(chat.context.__chatTest.getTaskState().localFile, 'first.pdf');
  assert.equal(chat.context.__chatTest.getTaskState().uploadCount, 1);
  const error = descendants(chat.messages, 'result-box')
    .find(node => node.classList.contains('err'));
  assert.ok(error);
  assert.match(nodeDescendants(error).map(node => node.textContent).join(''), /每次只能上传 1 份文档。/);
});

test('空白会话本地文档可更换为已有资料并保留需求草稿', async () => {
  const chat = createChat([], {search: '', docId: 28});
  for (let i = 0; i < 3; i++) await flush();
  const document = chat.context.document;
  chat.context.__chatTest.chooseFiles([{name: 'inspection.pdf', size: 1024, type: 'application/pdf'}]);
  document.getElementById('prompt').value = '提取设备名称和异常描述';
  document.getElementById('docSwitcher').onclick();
  document.getElementById('docSwitcherMenu').querySelector('[data-doc-action=existing]').onclick();
  for (let i = 0; i < 3; i++) await flush();
  const item = descendants(document.getElementById('docPickerList'), 'doc-pick-item')[1];
  item.onclick();
  for (let i = 0; i < 7; i++) await flush();
  const state = chat.context.__chatTest.getTaskState();
  assert.equal(state.localFile, null);
  assert.equal(state.uploadCount, 0);
  assert.equal(state.fileId, 28);
  assert.equal(state.threadId, 101);
  assert.equal(document.getElementById('prompt').value, '提取设备名称和异常描述');
});

test('已有会话本地文档可通过统一入口切换为已有资料', async () => {
  const chat = createChat([], {search: '?thread=201', docId: 27, threadDocuments: [
    {doc_id: 27, file_name: '21_two_tables_1page.pdf', selected_result_id: null, result_count: 2},
    {doc_id: 28, file_name: 'inspection.pdf', selected_result_id: null, result_count: 0},
  ]});
  for (let i = 0; i < 4; i++) await flush();
  const document = chat.context.document;
  chat.context.__chatTest.chooseFiles([{name: 'inspection.pdf', size: 1024, type: 'application/pdf'}]);
  document.getElementById('prompt').value = '继续处理这份巡检表';
  document.getElementById('docSwitcher').onclick();
  const item = descendants(document.getElementById('docSwitcherMenu'), 'doc-switch-item')[1];
  assert.equal(item.children[1].textContent, 'inspection.pdf');
  item.onclick();
  for (let i = 0; i < 7; i++) await flush();
  const state = chat.context.__chatTest.getTaskState();
  assert.equal(state.localFile, null);
  assert.equal(state.uploadCount, 0);
  assert.equal(state.fileId, 28);
  assert.equal(state.threadId, 201);
  assert.equal(document.getElementById('prompt').value, '继续处理这份巡检表');
  assert.ok(chat.mutations.some(item => item.method === 'PATCH' &&
    item.url === '/api/chat/threads/201' && item.body.file_id === 28));
});

test('空白会话可从统一入口选择已有资料并创建会话', async () => {
  const chat = createChat([], {search: '', docId: 28});
  for (let i = 0; i < 3; i++) await flush();
  const document = chat.context.document;
  document.getElementById('docSwitcher').onclick();
  document.getElementById('docSwitcherMenu').querySelector('[data-doc-action=existing]').onclick();
  for (let i = 0; i < 3; i++) await flush();
  const item = descendants(document.getElementById('docPickerList'), 'doc-pick-item')[1];
  item.onclick();
  for (let i = 0; i < 7; i++) await flush();
  assert.equal(chat.context.__chatTest.getTaskState().fileId, 28);
  assert.equal(chat.context.__chatTest.getTaskState().threadId, 101);
  assert.ok(chat.mutations.some(item => item.method === 'POST' &&
    item.url === '/api/chat/threads' && item.body.file_id === 28));
});

test('会话可添加同项目已有资料并设为当前资料', async () => {
  const chat = createChat();
  for (let i = 0; i < 4; i++) await flush();
  chat.context.__chatTest.openDocPicker();
  for (let i = 0; i < 3; i++) await flush();
  const picker = chat.context.document.getElementById('docPickerList');
  const item = descendants(picker, 'doc-pick-item')[0];
  assert.match(item.children[0].textContent, /inspection.pdf/);
  item.onclick();
  for (let i = 0; i < 6; i++) await flush();
  assert.equal(chat.context.__chatTest.getTaskState().fileId, 28);
  assert.ok(chat.mutations.some(item => item.method === 'POST' &&
    item.url === '/api/chat/threads/101/documents' && item.body.file_id === 28));
});

test('已有会话上传新资料不会另建会话且消息归属新资料', async () => {
  const chat = createChat([], {search: '?thread=201', docId: null, processResult: 28});
  for (let i = 0; i < 4; i++) await flush();
  chat.context.__chatTest.chooseFiles([{name: 'inspection.pdf', size: 1024, type: 'application/pdf'}]);
  const prompt = chat.context.document.getElementById('prompt');
  prompt.value = '提取设备名称';
  chat.context.__chatTest.send();
  for (let i = 0; i < 6; i++) await flush();
  const upload = chat.mutations.find(item => item.url === '/api/auto/process');
  assert.equal(upload.body.thread_id, 201);
  assert.equal(chat.mutations.filter(item => item.url === '/api/chat/threads').length, 0);
  const saved = chat.mutations.find(item => item.url === '/api/chat/threads/201/messages');
  assert.equal(saved.body.doc_id, 28);
  assert.equal(chat.context.__chatTest.getTaskState().fileId, 28);
});

test('桌面侧栏可折叠、展开、拖宽并支持键盘和双击重置', async () => {
  const chat = createChat([], {storage: {c1_chat_side_collapsed: 'true', c1_chat_side_width: '300'}});
  for (let i = 0; i < 3; i++) await flush();
  const document = chat.context.document;
  const layout = document.getElementById('chatLayout');
  assert.equal(layout.classList.contains('side-collapsed'), true);
  assert.equal(layout.style.getPropertyValue('--chat-side-width'), '');
  document.getElementById('sidebarExpand').onclick();
  assert.equal(layout.classList.contains('side-collapsed'), false);
  assert.equal(layout.style.getPropertyValue('--chat-side-width'), '300px');
  document.getElementById('sidebarCollapse').onclick();
  assert.equal(layout.classList.contains('side-collapsed'), true);
  assert.equal(layout.style.getPropertyValue('--chat-side-width'), '');
  assert.equal(chat.context.localStorage.getItem('c1_chat_side_collapsed'), 'true');
  document.getElementById('sidebarExpand').onclick();
  chat.context.__chatTest.setSidebarWidth(999);
  assert.equal(layout.style.getPropertyValue('--chat-side-width'), '380px');
  document.getElementById('sideResize').dispatchEvent({type: 'keydown', key: 'ArrowLeft'});
  assert.equal(layout.style.getPropertyValue('--chat-side-width'), '368px');
  document.getElementById('sideResize').dispatchEvent({type: 'keydown', key: 'Home'});
  assert.equal(layout.style.getPropertyValue('--chat-side-width'), '220px');
  document.getElementById('sideResize').dispatchEvent({type: 'dblclick'});
  assert.equal(layout.style.getPropertyValue('--chat-side-width'), '264px');
  document.getElementById('sideResize').dispatchEvent({type: 'pointerdown', clientX: 300, preventDefault() {}});
  document.dispatchEvent({type: 'pointermove', clientX: 430});
  assert.equal(layout.style.getPropertyValue('--chat-side-width'), '380px');
  document.dispatchEvent({type: 'pointerup'});
  assert.equal(layout.classList.contains('side-resizing'), false);
  assert.equal(chat.context.localStorage.getItem('c1_chat_side_width'), '380');
});

test('聊天页仅保留 PC 侧栏交互并清理移动端控件', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'chat.html'), 'utf8');
  const js = fs.readFileSync(path.join(__dirname, '..', 'web', 'chat.js'), 'utf8');
  const css = fs.readFileSync(path.join(__dirname, '..', 'web', 'chat.css'), 'utf8');
  assert.doesNotMatch(html, /id="(?:sideBackdrop|mobileSidebarToggle)"/);
  assert.doesNotMatch(js, /openMobileSidebar|closeMobileSidebar|side-mobile-open/);
  assert.doesNotMatch(css, /side-backdrop|mobile-sidebar-toggle/);
  assert.match(html, /id="sidebarCollapse"/);
  assert.match(html, /id="sidebarExpand"/);
});

test('多资料会话使用自定义切换菜单并标记当前资料', async () => {
  const chat = createChat([], {search: '?thread=101', threadDocuments: [
    {doc_id: 27, file_name: '21_two_tables_1page.pdf', selected_result_id: null,
      result_count: 2, is_active: true},
    {doc_id: 28, file_name: 'inspection.pdf', selected_result_id: null,
      result_count: 0, is_active: false},
  ]});
  for (let i = 0; i < 9; i++) await flush();
  const document = chat.context.document;
  const trigger = document.getElementById('docSwitcher');
  const menu = document.getElementById('docSwitcherMenu');
  assert.equal(document.getElementById('docSwitchControl').hidden, false);
  trigger.onclick();
  assert.equal(menu.hidden, false);
  assert.equal(trigger.getAttribute('aria-expanded'), 'true');
  let items = menu.querySelectorAll('[role=menuitemradio]');
  assert.equal(items.length, 2);
  assert.deepEqual(items.map(item => item.getAttribute('aria-checked')), ['true', 'false']);
  menu.dispatchEvent({type: 'keydown', key: 'End'});
  menu.dispatchEvent({type: 'keydown', key: 'Escape'});
  assert.equal(menu.hidden, true);
  trigger.onclick();
  items = menu.querySelectorAll('[role=menuitemradio]');
  items[1].onclick();
  for (let i = 0; i < 4; i++) await flush();
  assert.equal(chat.context.__chatTest.getTaskState().fileId, 28);
  assert.equal(document.getElementById('taskName').textContent, 'inspection.pdf');
});

test('恢复会话优先采用关联表当前资料，并兼容旧版 thread.doc_id', async () => {
  const documents = [
    {doc_id: 27, file_name: '21_two_tables_1page.pdf', selected_result_id: 55,
      result_count: 2, is_active: false},
    {doc_id: 28, file_name: 'inspection.pdf', selected_result_id: null,
      result_count: 0, is_active: true},
  ];
  const current = createChat([], {search: '?thread=101', threadDocuments: documents});
  for (let i = 0; i < 5; i++) await flush();
  assert.equal(current.context.__chatTest.getTaskState().fileId, 28);
  const legacy = createChat([], {search: '?thread=101', legacyThread: true,
    threadDocuments: documents.map(doc => ({...doc, is_active: undefined}))});
  for (let i = 0; i < 5; i++) await flush();
  assert.equal(legacy.context.__chatTest.getTaskState().fileId, 27);
});

test('会话管理保留在历史列表，聊天头部不显示重命名和删除', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'chat.html'), 'utf8');
  const js = fs.readFileSync(path.join(__dirname, '..', 'web', 'chat.js'), 'utf8');
  assert.doesNotMatch(html, /id="(?:renameThread|deleteThread)"/);
  assert.doesNotMatch(js, /\$\('(?:renameThread|deleteThread)'\)/);
  assert.match(js, /openRename\('thread',item\)/);
  assert.match(js, /deleteThread\(item\)/);
});

test('聊天请求超时会解除等待并给出可重试错误', async () => {
  const chat = createChat([], {search: ''});
  for (let i = 0; i < 3; i++) await flush();
  chat.context.fetch = (_url, options) => new Promise((_resolve, reject) => {
    options.signal.addEventListener('abort', () => reject(new Error('aborted')));
  });
  await assert.rejects(chat.context.__chatTest.api('/api/sources/27', {timeout: 5}),
    /请求等待超时/);
});

test('启动后台处理的请求不设客户端超时', async () => {
  const chat = createChat([], {search: ''});
  for (let i = 0; i < 3; i++) await flush();
  const delays = [];
  chat.context.setTimeout = (_fn, delay) => {
    delays.push(delay);
    return {unref() {}};
  };
  chat.context.fetch = () => new Promise(() => {});
  chat.context.__chatTest.api('/api/auto/process');
  assert.deepEqual(delays, []);
});

test('聊天页已清理重复说明并使用居中人物头像', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'web', 'chat.html'), 'utf8');
  const js = fs.readFileSync(path.join(__dirname, '..', 'web', 'chat.js'), 'utf8');
  const css = fs.readFileSync(path.join(__dirname, '..', 'web', 'chat.css'), 'utf8');
  assert.doesNotMatch(html, /管理业务表与入库映射|抽取规则的说明|composer-note|chat-foot/);
  assert.match(html, /xiaowen-avatar-corporate-classic-v9\.png/);
  assert.match(css, /--chat-side-width/);
  assert.match(css, /\.side-resize/);
  assert.match(html, /需要处理什么文档？/);
  assert.match(html, /上传文档，或直接描述需要抽取的数据。/);
  assert.doesNotMatch(html, /id="(?:welcomeDescribe|addExistingDoc|pickFile|composerHint)"/);
  assert.doesNotMatch(html, /描述需求<\/button>|添加附件/);
  assert.doesNotMatch(js, /\$\('(?:welcomeDescribe|addExistingDoc|pickFile|composerHint)'\)/);
  assert.doesNotMatch(css, /composer-left|composerHint/);
  assert.match(html, /id="welcomeUpload"/);
  assert.doesNotMatch(html, /会话所属项目|我是小文|从一份文档开始|每一步都可确认|<select[^>]+id="docSwitcher"/);
  assert.match(html, /<label for="chatProject">项目<\/label>/);
  assert.match(html, /id="docSwitcher"[\s\S]*?role="menu"/);
  assert.match(html, /id="fileInput"[^>]*hidden/);
  assert.doesNotMatch(html, /id="fileInput"[^>]*\bmultiple/);
  assert.doesNotMatch(html, /file-chip|id="fileName"|id="fileSize"|份附件/);
  assert.doesNotMatch(js, /\$\('(?:fileChip|fileName|fileSize)'\)/);
  assert.doesNotMatch(css, /file-chip/);
  assert.match(html, /id="taskContext"[\s\S]*id="removeFile"[\s\S]*id="docSwitchControl"/);
  assert.match(css, /\.task-context \.task-remove/);
  assert.match(css, /\.doc-switch-action/);
  assert.match(html, /id="sidebarExpand"/);
  assert.doesNotMatch(html, /id="mobileSidebarToggle"/);
});
