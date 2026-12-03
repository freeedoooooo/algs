const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');

test('抽取规则页使用三种模式并生成无版本号的新配置', () => {
  const html = fs.readFileSync(path.join(root, 'web', 'extract.html'), 'utf8');
  const js = fs.readFileSync(path.join(root, 'web', 'extract.js'), 'utf8');
  assert.match(html, /抽取模式/);
  assert.doesNotMatch(html, /规则模式|spec_version/);
  assert.match(js, /extraction_mode:'simple'/);
  assert.match(js, /extraction_mode:'complex'/);
  assert.match(js, /extraction_mode:'intelligent'/);
  assert.doesNotMatch(js, /spec_version:\s*[123]/);
  assert.match(js, /setMode\('legacySimple'\)/);
});

test('抽取规则台账对齐统一按钮、空状态与说明列', () => {
  const html = fs.readFileSync(path.join(root, 'web', 'extract.html'), 'utf8');
  const js = fs.readFileSync(path.join(root, 'web', 'extract.js'), 'utf8');
  const css = fs.readFileSync(path.join(root, 'web', 'extract.css'), 'utf8');
  assert.match(html, /id="rulesTable"/);
  assert.match(html, /id="ruleEmpty"[^>]*><b>暂无规则<\/b>/);
  assert.match(html, /<th class="col-act">操作<\/th>/);
  assert.match(js, /class="btn mini" data-edit=/);
  assert.match(js, /class="linkbtn danger" data-del=/);
  assert.match(js, /rulesTable'\)\.hidden=!list\.length/);
  assert.match(js, /q\?'未找到匹配规则':'暂无规则'/);
  assert.match(css, /#rows \.desc\{display:block;max-width:100%;min-width:0/);
});

test('规则编辑器提供物理地址转语义匹配的泛化入口', () => {
  const html = fs.readFileSync(path.join(root, 'web', 'extract.html'), 'utf8');
  const js = fs.readFileSync(path.join(root, 'web', 'extract.js'), 'utf8');
  assert.match(html, /id="generalizeBtn"/);
  assert.match(js, /generalizeBtn\.onclick/);
  assert.match(js, /\/api\/extract-rules\/generalize/);
  assert.match(js, /source_id\|\|t\.source_ids/);
});

test('处理页按抽取模式展示中文名称并兼容历史规则', () => {
  const js = fs.readFileSync(path.join(root, 'web', 'process.js'), 'utf8');
  assert.match(js, /row\('抽取模式',pfExtractionMode\(mapping\)\)/);
  assert.match(js, /simple:'简单抽取',complex:'复杂抽取',intelligent:'智能抽取'/);
  assert.match(js, /mapping\.spec_version===3/);
  assert.doesNotMatch(js, /row\('抽取规格'/);
});
