const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');

test('跨页表内容全报告只渲染一份 template，页卡片面板留空待克隆', () => {
  const cards = fs.readFileSync(path.join(root, 'parse_report', 'cards.py'), 'utf8');
  const filecard = fs.readFileSync(path.join(root, 'parse_report', 'templates', 'filecard.html'), 'utf8');
  const card = fs.readFileSync(path.join(root, 'parse_report', 'templates', 'card.html'), 'utf8');
  const reportJs = fs.readFileSync(path.join(root, 'web', 'report.js'), 'utf8');

  // 页卡片不再逐页内联 stitch 内容
  assert.match(cards, /stitch_html=''/);
  assert.match(cards, /stitch_content\(file_rec, config\.STITCH_CARD_PLACEHOLDER\)/);
  // filecard 级唯一 template
  assert.match(filecard, /<template class="stitch-tpl">/);
  // 页卡片仍有空面板与 tab 入口
  assert.match(card, /data-tab="stitch" hidden>\s*\{\{ stitch_html \}\}/);
  // 前端有克隆钩子与占位符替换
  assert.match(reportJs, /function ensureStitch\(card\)/);
  assert.match(reportJs, /split\('__STITCH_CARD__'\)\.join\(cardNo\)/);
  assert.match(reportJs, /setAttribute\('data-stitch-ready','1'\)/);
  assert.match(reportJs, /function bindStitchTabs\(root\)/);
  // activateTab 的编程式切换 + .ctab 的直接点击都要触发克隆，缺一就会空白。
  const ensureCalls = reportJs.match(/if\(t==='stitch'\)\s*ensureStitch\(card\)/g) || [];
  assert.equal(ensureCalls.length, 2);
});
