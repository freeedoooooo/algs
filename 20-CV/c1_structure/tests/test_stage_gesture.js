'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function read(name) {
  return fs.readFileSync(path.join(__dirname, '..', 'web', name), 'utf8');
}

function matchesSimple(node, selector) {
  const pattern = /([a-zA-Z][\w-]*)|\.([\w-]+)|\[([\w-]+)(?:([~^$*|]?=)"?([^"\]]*)"?)?\]/g;
  let match;
  let tag = null;
  const classes = [];
  const attrs = [];
  while ((match = pattern.exec(selector))) {
    if (match[1]) tag = match[1].toLowerCase();
    else if (match[2]) classes.push(match[2]);
    else attrs.push([match[3], match[4] === '=' ? match[5] : undefined]);
  }
  return (!tag || node.tag.toLowerCase() === tag)
    && classes.every(name => node.classes.has(name))
    && attrs.every(([name, expected]) => expected === undefined
      ? node.attrs[name] != null
      : String(node.attrs[name] ?? '') === expected);
}

function node(tag, classes, parent, attrs = {}) {
  const names = new Set(classes.split(' ').filter(Boolean));
  return {
    tag, parent, attrs, classes: names,
    style: {}, textContent: '', offsetWidth: 100,
    classList: {add() {}, remove() {}},
    getAttribute(name) { return this.attrs[name] ?? null; },
    closest(selector) {
      let current = this;
      while (current) {
        if (selector.split(',').some(part => matchesSimple(current, part.trim()))) return current;
        current = current.parent;
      }
      return null;
    },
    querySelector(selector) {
      if (selector === 'img') return this.image || null;
      if (selector === 'svg') return null;
      return null;
    },
  };
}

function previewGestures() {
  const source = read('preview.js');
  const start = source.indexOf('var views=document.getElementById(\'views\'),viewClickTimer');
  const end = source.indexOf('\nfunction sourceMapOf', start);
  const view = node('div', 'view', null, {'data-view': 'orig', 'data-space': 'source'});
  const image = node('img', '', view);
  view.image = image;
  const box = node('rect', 'cellbox', view, {'data-key': '设备名称', 'data-i': '2'});
  const toggle = node('button', 'boxtoggle', view);
  const views = node('div', 'views', null);
  const listeners = {};
  views.addEventListener = (type, handler) => { (listeners[type] ||= []).push(handler); };
  const timers = new Map();
  let timerId = 0;
  const pins = [], rows = [], opens = [];
  const context = {
    document: {getElementById: () => views},
    window: {innerWidth: 1200},
    setTimeout(callback) { const id = ++timerId; timers.set(id, callback); return id; },
    clearTimeout(id) { timers.delete(id); },
    hideCursorHint() {}, hitCell: () => null, hitRow: () => -1,
    crossView: () => false, visibleView: () => view,
    pinField: (...args) => pins.push(args), selectRecord: index => rows.push(index),
    stagingLb: {open: img => opens.push(img)},
  };
  vm.runInNewContext(source.slice(start, end), context);
  function dispatch(type, target, detail = 1) {
    const event = {target, detail, clientX: 0, clientY: 0,
      preventDefault() {}, stopPropagation() {}};
    (listeners[type] || []).forEach(handler => handler(event));
  }
  return {view, image, box, toggle, pins, rows, opens, timers,
    dispatch, runTimers() { [...timers.values()].forEach(callback => callback()); timers.clear(); }};
}

test('原图单元格单击延迟定位，双击只放大', () => {
  const env = previewGestures();
  env.dispatch('click', env.box);
  assert.deepEqual(env.pins, []);
  assert.equal(env.timers.size, 1);
  env.runTimers();
  assert.deepEqual(env.pins, [['设备名称', 2]]);
  assert.deepEqual(env.opens, []);

  env.dispatch('click', env.box);
  env.dispatch('click', env.box, 2);
  env.dispatch('dblclick', env.box, 2);
  assert.equal(env.timers.size, 0);
  assert.deepEqual(env.pins, [['设备名称', 2]]);
  assert.deepEqual(env.opens, [env.image]);
});

test('原图空白单击不定位也不放大，双击仍可放大', () => {
  const env = previewGestures();
  env.dispatch('click', env.image);
  env.runTimers();
  assert.deepEqual(env.pins, []);
  assert.deepEqual(env.rows, []);
  assert.deepEqual(env.opens, []);
  env.dispatch('dblclick', env.image, 2);
  assert.deepEqual(env.opens, [env.image]);
});

test('视图容器的 data-view 不屏蔽追溯定位与放大手势', () => {
  const env = previewGestures();
  env.dispatch('click', env.box);
  env.runTimers();
  assert.deepEqual(env.pins, [['设备名称', 2]]);

  env.dispatch('dblclick', env.image, 2);
  assert.deepEqual(env.opens, [env.image]);

  env.dispatch('click', env.toggle);
  env.dispatch('dblclick', env.toggle, 2);
  assert.equal(env.timers.size, 0);
  assert.deepEqual(env.pins, [['设备名称', 2]]);
  assert.deepEqual(env.opens, [env.image]);
});

test('iframe 全局放大浮层采用居中变换并与叠加框共享坐标空间', () => {
  const css = read('shell.css');
  const js = read('shell.js');
  assert.ok(css.includes('.gl-stage{position:relative;flex:1;min-height:0;overflow:hidden;cursor:grab;display:flex;align-items:center;justify-content:center'));
  assert.ok(css.includes('.gl-content{position:relative;flex:none;line-height:0;transform-origin:center center'));
  assert.ok(css.includes('.gl-content .cellbox,.gl-content .stitchbox{display:none'));
  assert.ok(css.includes('.gl-content>#glSvg{position:absolute;inset:0;pointer-events:none}'));
  assert.ok(js.includes('function setScale(v,mx,my)'));
  assert.ok(js.includes('mx-(mx-s.tx)*(s.scale/old)'));
  assert.ok(js.includes('e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2'));
});

test('解析报告叠加框与 OCR 文字不阻断双击事件', () => {
  const report = read('report.js');
  const start = report.indexOf('function bindBoxGesture');
  const end = report.indexOf('/* 反向定位', start);
  const listeners = {};
  const box = {addEventListener(type, handler) { listeners[type] = handler; },
    closest: () => ({querySelector: () => 'image'})};
  const timers = new Map();
  let nextId = 0;
  const opens = [];
  const context = {
    setTimeout(callback) { const id = ++nextId; timers.set(id, callback); return id; },
    clearTimeout(id) { timers.delete(id); },
    hideCursorHint() {}, reportLb: {open: image => opens.push(image)},
    locate() { located++; },
  };
  context.box = box;
  vm.runInNewContext(report.slice(start, end) + '\nbindBoxGesture(box, locate);', context);
  let located = 0;
  listeners.click({detail: 1, stopPropagation() {}});
  assert.equal(located, 0);
  timers.forEach(callback => callback());
  timers.clear();
  assert.equal(located, 1);
  listeners.click({detail: 1, stopPropagation() {}});
  listeners.click({detail: 2, stopPropagation() {}});
  listeners.dblclick({preventDefault() {}, stopPropagation() {}});
  assert.equal(timers.size, 0);
  assert.equal(located, 1);
  assert.deepEqual(opens, ['image']);
  assert.match(read('report.css'), /\.stage:not\(\.noboxes\) \.box\{pointer-events:none\}/);
});
