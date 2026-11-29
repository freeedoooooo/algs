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
    this.classList = {add() {}, remove() {}, toggle() {}};
  }
  set innerHTML(value) {
    this._innerHTML = value;
    this.children = [];
    if (!String(value).includes('data-result=')) return;
    const pattern = /data-result="(\d+)"/g;
    for (const match of String(value).matchAll(pattern)) {
      const button = new Element('button');
      button.attrs['data-result'] = match[1];
      this.appendChild(button);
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
  querySelector() { return null; }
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
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, new Element('div'));
      return elements.get(id);
    },
    createElement(tag) { return new Element(tag); },
    querySelectorAll() { return []; },
    addEventListener() {},
  };
  const posts = [];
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
    escHtml(value) { return String(value ?? ''); },
    fmtSize(value) { return String(value); },
    fetch(url, options = {}) {
      if (url === '/api/sources/27/stage-results') {
        return Promise.resolve(response({ok: true, parse: {
          status: 'ready', file_name: '21_two_tables_1page.pdf',
          page_count: 1, table_count: 2,
        }}));
      }
      if (url === '/api/sources/27') return Promise.resolve(response(detail));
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
    'globalThis.__chatTest={finishPlan:finishPlan};' + source.slice(index);
  vm.runInNewContext(source, context, {filename});
  return {context, posts, pending, messages: document.getElementById('messages')};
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
