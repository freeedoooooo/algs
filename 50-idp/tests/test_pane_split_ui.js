const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor(width = 1000, children = 3) {
    this.clientWidth = width;
    this.children = Array.from({length: children}, () => new Element(1000, 0));
    this.hidden = false;
    this.attrs = {};
    this.events = {};
    this.classes = new Set();
    this.styleValues = {};
    this.style = {setProperty: (name, value) => { this.styleValues[name] = value; }};
    this.classList = {
      toggle: (name, on) => on ? this.classes.add(name) : this.classes.delete(name),
      add: name => this.classes.add(name),
      remove: name => this.classes.delete(name),
    };
  }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  addEventListener(name, fn) { this.events[name] = fn; }
  getBoundingClientRect() { return {left: 100}; }
  fire(name, event = {}) { this.events[name](event); }
}

function createSplit(saved = null, width = 1000, children = 3) {
  const root = new Element(width, children);
  const handle = new Element();
  const docEvents = {};
  const storage = new Map();
  if (saved != null) storage.set('split', String(saved));
  const document = {
    addEventListener: (name, fn) => { docEvents[name] = fn; },
    removeEventListener: (name, fn) => { if (docEvents[name] === fn) delete docEvents[name]; },
  };
  const context = {
    window: {addEventListener() {}},
    document,
    localStorage: {getItem: key => storage.get(key) ?? null,
      setItem: (key, value) => storage.set(key, value)},
  };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'web', 'pane-split.js'), 'utf8'), context);
  const split = context.window.bindPaneSplit(root, handle, 'split');
  return {root, handle, split, storage, docEvents};
}

test('双栏默认等宽并记忆合法比例', () => {
  const first = createSplit();
  assert.equal(first.root.styleValues['--split-left'], '50%');
  assert.equal(first.handle.attrs['aria-valuenow'], '50');
  first.handle.fire('keydown', {key: 'ArrowRight', preventDefault() {}});
  assert.equal(first.root.styleValues['--split-left'], '52%');
  assert.equal(first.storage.get('split'), '52');
  assert.equal(createSplit(62).root.styleValues['--split-left'], '62%');
  assert.equal(createSplit(99).root.styleValues['--split-left'], '50%');
});

test('拖拽、键盘与双击遵循比例边界', () => {
  const {root, handle, split, docEvents} = createSplit();
  handle.fire('pointerdown', {button: 0, preventDefault() {}});
  assert.equal(split.isDragging(), true);
  docEvents.pointermove({clientX: 910});
  assert.equal(root.styleValues['--split-left'], '75%');
  assert.equal(handle.attrs['aria-valuenow'], '75');
  docEvents.pointermove({clientX: 90});
  assert.equal(root.styleValues['--split-left'], '25%');
  docEvents.pointerup();
  assert.equal(split.isDragging(), false);
  assert.equal(docEvents.pointermove, undefined);
  handle.fire('keydown', {key: 'End', preventDefault() {}});
  assert.equal(root.styleValues['--split-left'], '75%');
  handle.fire('dblclick', {preventDefault() {}});
  assert.equal(root.styleValues['--split-left'], '50%');
  split.reset();
  assert.equal(root.styleValues['--split-left'], '50%');
});

test('窄容器自动堆叠，单面板隐藏分隔条', () => {
  const narrow = createSplit(null, 700);
  assert.equal(narrow.root.classes.has('split-stacked'), true);
  assert.equal(narrow.handle.hidden, true);
  narrow.root.clientWidth = 900;
  narrow.split.layout();
  assert.equal(narrow.root.classes.has('split-stacked'), false);
  assert.equal(narrow.handle.hidden, false);
  assert.equal(createSplit(null, 1000, 2).handle.hidden, true);
  const hidden = createSplit();
  hidden.root.children[2].hidden = true;
  hidden.split.layout();
  assert.equal(hidden.root.classes.has('split-single'), true);
  assert.equal(hidden.handle.hidden, true);
  hidden.root.children[2].hidden = false;
  hidden.split.layout();
  assert.equal(hidden.root.classes.has('split-single'), false);
  assert.equal(hidden.handle.hidden, false);
});
