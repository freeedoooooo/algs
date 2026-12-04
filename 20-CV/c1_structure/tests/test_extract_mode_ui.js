const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const read = (name) => fs.readFileSync(path.join(root, 'web', name), 'utf8');

test('抽取规则页移除模式选项卡，仅保留 AI 生成入口与统一抽取定义', () => {
  const html = read('extract.html');
  assert.doesNotMatch(html, /抽取模式|简单抽取|复杂抽取|智能抽取|spec_version/);
  assert.doesNotMatch(html, /id="modeSimple"|id="modeJson"|id="modeSmart"|id="smartSec"|id="simpleSec"/);
  assert.match(html, /id="aiSec"/);
  assert.match(html, /id="aiModeNatural"/);
  assert.match(html, /id="aiModePrecise"/);
  assert.match(html, /<div class="fsec" id="jsonsec">/);
  assert.match(html, /抽取定义/);
  assert.doesNotMatch(html, /placeholder='\{"extraction_mode"/);
});

test('抽取规则脚本统一走 JSON 配置，不注入也不剥离模式键', () => {
  const js = read('extract.js');
  assert.doesNotMatch(js, /extraction_mode|spec_version|setMode\(|smartRows|frows|tblsel/);
  assert.match(js, /var spec=parsed;/);
  assert.match(js, /jsonspec\.value=JSON\.stringify\(mp,null,2\)/);
  assert.match(js, /jsonspec\.value=JSON\.stringify\(j\.spec\|\|\{\},null,2\)/);
  assert.match(js, /aiModeNatural\.onclick/);
  assert.match(js, /aiModePrecise\.onclick/);
});

test('模式相关样式已清理', () => {
  const css = read('extract.css');
  assert.doesNotMatch(css, /\.modetabs|\.smartform|#smartPage|#smartPrompt|#simpleSec/);
  assert.match(css, /\.ai-block/);
});

test('抽取规则台账对齐统一按钮、空状态与说明列', () => {
  const html = read('extract.html');
  const js = read('extract.js');
  const css = read('extract.css');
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
  const html = read('extract.html');
  const js = read('extract.js');
  assert.match(html, /id="generalizeBtn"/);
  assert.match(js, /generalizeBtn\.onclick/);
  assert.match(js, /\/api\/extract-rules\/generalize/);
  assert.match(js, /source_id\|\|t\.source_ids/);
});

test('处理页不再展示抽取模式，历史规则仍可读其他字段', () => {
  const js = read('process.js');
  assert.doesNotMatch(js, /pfExtractionMode|抽取模式|extraction_mode|spec_version/);
  assert.match(js, /row\('规则名称'/);
  assert.match(js, /row\('参考文件'/);
  assert.match(js, /row\('字段执行步骤'/);
});
