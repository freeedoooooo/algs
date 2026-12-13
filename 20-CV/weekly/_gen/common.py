# -*- coding: utf-8 -*-
"""周学习材料生成器 · 公共模板与组件。
数据见 data.py；入口 build.py。所有 HTML 自包含、深浅主题、无外部依赖。
"""
import os

CSS = r"""
:root{
  --bg:#f7f8fa;--card:#fff;--ink:#1f2430;--ink2:#5b6474;--line:#e3e7ee;
  --accent:#2563eb;--accent-bg:#eaf1ff;--ok:#0f9d58;--ok-bg:#e6f6ed;--warn:#c77700;--warn-bg:#fff3e0;--err:#d93025;--err-bg:#fdecea;
  --code:#f2f4f8;--shadow:0 1px 3px rgba(16,24,40,.06),0 6px 20px rgba(16,24,40,.04);
  --border:#dde2ea;--muted:#eceff4;--muted-foreground:#6b7484;--viz-series-1:#3b82f6;--viz-series-7:#16a34a;--viz-series-8:#ef4444;
  --mono:'SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace;
}
@media(prefers-color-scheme:dark){:root{--bg:#0f1218;--card:#181d26;--ink:#e6eaf2;--ink2:#9aa6b8;--line:#2b3340;
  --accent:#6ea8fe;--accent-bg:#1b2b45;--ok:#5bd6a0;--ok-bg:#14362a;--warn:#f0b35a;--warn-bg:#3a2c14;--err:#ff8a80;--err-bg:#3d1f1c;--code:#111620;--shadow:0 1px 2px rgba(0,0,0,.4);
  --border:#2b3340;--muted:#232a35;--muted-foreground:#9aa6b8;--viz-series-1:#6ea8fe;--viz-series-7:#5bd6a0;--viz-series-8:#ff8a80}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.75 -apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif}
.wrap{max-width:1400px;margin:0 auto;padding:0 32px 80px;display:grid;grid-template-columns:230px minmax(0,1fr);gap:44px;align-items:start}
header{grid-column:1/-1;padding:44px 0 26px;border-bottom:1px solid var(--line);margin-bottom:30px}
@media(max-width:820px){.wrap{display:block;padding:0 20px 60px}header{margin-bottom:20px}}
.kicker{color:var(--accent);font-weight:600;font-size:13px;letter-spacing:.06em}
h1{font-size:30px;margin:8px 0 6px;line-height:1.3}.sub{color:var(--ink2);font-size:16px}
.chips{margin-top:16px;display:flex;flex-wrap:wrap;gap:8px}
.chip{font-size:12px;padding:4px 11px;border-radius:20px;background:var(--code);border:1px solid var(--line);color:var(--ink2)}
.chip.ok{background:var(--ok-bg);color:var(--ok);border-color:transparent}.chip.warn{background:var(--warn-bg);color:var(--warn);border-color:transparent}
.toc{position:sticky;top:24px;border:1px solid var(--line);border-radius:14px;background:var(--card);padding:14px 10px;box-shadow:var(--shadow)}
.toc .cap{font-size:12px;color:var(--ink2);padding:0 10px 8px;margin:0;border-bottom:1px solid var(--line)}
nav{display:flex;flex-direction:column;gap:2px;margin-top:8px;max-height:calc(100vh - 140px);overflow-y:auto}
nav a{display:block;color:var(--ink2);text-decoration:none;font-size:13px;padding:8px 11px;border-radius:8px;line-height:1.45}
nav a:hover{background:var(--code);color:var(--accent)}
.main{min-width:0}@media(max-width:820px){.toc{position:static;margin-bottom:24px}nav{flex-direction:row;flex-wrap:wrap;max-height:none}nav a{white-space:nowrap}}
h2{font-size:22px;margin:44px 0 4px;padding-top:8px;scroll-margin-top:60px}h2 .num{color:var(--accent);font-weight:700;margin-right:10px}
h3{font-size:17px;margin:26px 0 8px}.lead{color:var(--ink2);margin:6px 0 18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px;margin:16px 0;box-shadow:var(--shadow)}
.note{border-left:3px solid var(--accent);background:var(--accent-bg);border-radius:0 10px 10px 0;padding:12px 18px;margin:14px 0}
.note.ok{border-color:var(--ok);background:var(--ok-bg)}.note.warn{border-color:var(--warn);background:var(--warn-bg)}.note.err{border-color:var(--err);background:var(--err-bg)}
code{font-family:var(--mono);font-size:.9em;background:var(--code);padding:2px 6px;border-radius:5px}
pre{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:16px 18px;overflow:auto;font:13px/1.6 var(--mono);margin:12px 0}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:14px}th,td{border:1px solid var(--line);padding:8px 11px;text-align:left}th{background:var(--code);font-weight:600}
.figure{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px;margin:18px 0;overflow:auto}.figure svg{display:block;width:100%;height:auto}
.cap{color:var(--ink2);font-size:13px;text-align:center;margin-top:10px}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}button{font:inherit;font-size:13px;padding:7px 14px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:9px;cursor:pointer}
button:hover{border-color:var(--accent);color:var(--accent)}button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
input[type=range]{width:100%;accent-color:var(--accent)}
.readout{background:var(--code);border-radius:10px;padding:12px 16px;font-size:14px;line-height:1.9;margin-top:14px}
details{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 18px;margin:12px 0}summary{cursor:pointer;font-weight:600;color:var(--accent)}
.back{display:inline-block;margin-top:40px;color:var(--accent);text-decoration:none;font-size:14px}
.slider-row{display:flex;align-items:center;gap:14px;margin:12px 0}.slider-row span{min-width:130px;font-variant-numeric:tabular-nums}
.ck{list-style:none;padding:0}.ck li{padding:6px 0 6px 28px;position:relative}.ck li:before{content:'\2610';position:absolute;left:0;color:var(--ink2)}
.stepdot{display:inline-flex;width:24px;height:24px;border-radius:50%;background:var(--accent);color:#fff;align-items:center;justify-content:center;font-size:13px;font-weight:700;margin-right:8px}
"""

def esc(s):
    return (s or '').replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')

def flow_svg(nodes):
    """纵向流程/结构图。nodes: [(title, sub, tone)] tone in {accent,ok,warn,plain}"""
    tone_map={'accent':'var(--accent-bg)','ok':'var(--ok-bg)','warn':'var(--warn-bg)','plain':'var(--card)'}
    stroke_map={'accent':'var(--accent)','ok':'var(--ok)','warn':'var(--warn)','plain':'var(--line)'}
    h=[]; y=20; H=len(nodes)*78+40
    h.append(f'<svg viewBox="0 0 680 {H}" role="img" aria-label="本周流程图">')
    h.append('<defs><marker id="ar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M2 1L8 5L2 9" fill="none" stroke="context-stroke" stroke-width="1.5"/></marker></defs>')
    for i,(t,sub,tone) in enumerate(nodes):
        tone=tone or 'plain'; fill=tone_map[tone]; stroke=stroke_map[tone]
        h.append(f'<g><rect x="70" y="{y}" width="540" height="56" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
        h.append(f'<text x="92" y="{y+24}" fill="var(--ink)" font-size="14" font-weight="600">{esc(t)}</text>')
        h.append(f'<text x="92" y="{y+44}" fill="var(--ink2)" font-size="12">{esc(sub)}</text></g>')
        if i<len(nodes)-1:
            h.append(f'<line x1="340" y1="{y+56}" x2="340" y2="{y+74}" stroke="var(--ink2)" stroke-width="1.5" marker-end="url(#ar)"/>')
        y+=78
    h.append('</svg>')
    return ''.join(h)

def table_html(headers, rows, note=None):
    h=['<table><tr>'+''.join(f'<th>{esc(x)}</th>' for x in headers)+'</tr>']
    for r in rows:
        h.append('<tr>'+''.join(f'<td>{c}</td>' for c in r)+'</tr>')
    h.append('</table>')
    if note: h.append(f'<div class="note">{note}</div>')
    return ''.join(h)

def concept_cards(items):
    h=['<div class="card">']
    for q,a in items:
        h.append(f'<details><summary>{esc(q)}</summary><div class="mdesc" style="line-height:1.85">{a}</div></details>')
    h.append('</div>')
    return ''.join(h)

def quiz_html(items):
    return concept_cards(items)

def slider_formula(cfg):
    """数值滑块交互。cfg: dict(label, sliders=[(id,label,min,max,val)], compute=JS函数名, expr, note)
       生成 HTML + 配套 JS 由 build 注入（这里只产 HTML 容器与内联 JS）。
    """
    sl=''.join(f'<div class="slider-row"><span>{esc(lb)}：</span><input type="range" id="{sid}" min="{mn}" max="{mx}" value="{val}"><span id="{sid}_v"></span></div>' for sid,lb,mn,mx,val in cfg['sliders'])
    sid0=cfg['sliders'][0][0]
    js=f"""
(function(){{const ids={[s[0] for s in cfg['sliders']]!r};
function rec(){{{cfg['compute_js']}
  document.getElementById('{sid0}_v').textContent=document.getElementById('{sid0}').value;
}}
ids.forEach(id=>{{var el=document.getElementById(id);var v=document.getElementById(id+'_v');if(v)v.textContent=el.value;el.addEventListener('input',rec);}});rec();}})();
"""
    return (f'<div class="card">{sl}<div class="readout" id="{cfg["out_id"]}"></div>'
            + (f'<div class="note">{cfg["note"]}</div>' if cfg.get('note') else '')
            + f'</div><script>{js}</script>')

def steps_html(title, steps):
    """点步骤看内容。steps:[(label, code_or_text, note)]"""
    btns=''.join(f'<button data-i="{i}" class="{"on" if i==0 else ""}"><span class="stepdot">{i+1}</span>{esc(s[0])}</button>' for i,s in enumerate(steps))
    first=steps[0][1]
    js=f"""
(function(){{var st={[ [s[0],s[1],s[2]] for s in steps ]!r};var box=document.getElementById('stepsBox');var note=document.getElementById('stepsNote');
document.querySelectorAll('[data-i]').forEach(function(b){{b.onclick=function(){{document.querySelectorAll('[data-i]').forEach(function(x){{x.classList.remove('on')}});b.classList.add('on');var s=st[+b.dataset.i];box.textContent=s[1];note.textContent=s[2];}}}});}})();
"""
    return (f'<div class="card"><div class="btns">{btns}</div><pre id="stepsBox">{esc(first)}</pre>'
            f'<div class="note warn" id="stepsNote">{esc(steps[0][2])}</div></div><script>{js}</script>')

def build_html(w):
    """w: week data dict。生成完整自包含 HTML 字符串。"""
    num=w['num']; title=w['title']; stage=w['stage']
    secs=w['sections']  # [(anchor, heading, html)]
    nav=''.join(f'<a href="#{a}">{esc(h)}</a>' for a,h,_ in secs)
    body=''
    for i,(a,h,inner) in enumerate(secs,1):
        body+=f'<h2 id="{a}"><span class="num">{i:02d}</span>{esc(h)}</h2>{inner}'
    derived=w.get('derived_note','由本 MD 派生、2026-12-13 生成。<b>知识以 MD 为准</b>；随演示变化的数字由 JS 实时算，不在正文写死。')
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>第{num}周 · {esc(title)} · CV 学习笔记</title><style>{CSS}</style></head><body>
<div class="wrap"><header>
<div class="kicker">CV 学习笔记 · {esc(stage)}</div>
<h1>第 {num} 周 · {esc(title)}</h1>
<div class="sub">{esc(w['sub'])}</div>
<div class="chips"><span class="chip ok">真相源 weekly/week-{num:02d}/notes.md</span><span class="chip ok">{esc(stage)}</span><span class="chip warn">预习视图 · 实测待回填</span></div>
<div class="note" style="margin-bottom:0"><b>派生视图</b>　源自 <code>../../weekly/week-{num:02d}/notes.md</code>，{derived} 规则见 <a href="../README.md" style="color:var(--accent)">weekly-notes/README.md</a>。</div>
</header>
<aside class="toc"><div class="cap">目录</div><nav>{nav}</nav></aside>
<main class="main">{body}
<a class="back" href="../index.html">← 返回笔记总入口</a>
</main></div></body></html>"""

def build_notes_md(w):
    num=w['num']
    body=w['notes_body']
    return f"""# 第 {num} 周笔记（{esc(w['stage'])} · {esc(w['title'])}）

> 📄 **派生练习视图**：[`weekly-notes/week-{num:02d}/index.html`](../../weekly-notes/week-{num:02d}/index.html) —— 由本 MD 派生的完整网页版，含主题流程图、核心概念交互与自测，离线可开。
> **本 MD 是真相源**：所有知识点以这里为准；网页是派生视图，内容变更后按 `weekly-notes/README.md` 规则重新生成，不手工双份维护。
>
> ⚠️ **数字口径**：本 MD 只写公式、规律与概念；随演示变化的数字由派生视图 JS 实时算出，**不在这里固化**。个人实测数据留占位，学到时回填，不编造。

{body}

## 进度日志（学到时回填，勿提前编造）
```
第 {num} 周（日期 ____）｜阶段 {w['stage']}
· 本周跑通了什么：____________________
· 肉眼看到了什么：____________________
· 核心概念我能讲清吗：能 / 还有 ____ 处模糊
· bad case 回看的新理解：____________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
"""

def build_readme(w):
    num=w['num']
    days='\n'.join(f'| {d[0]} | {d[1]} | {d[2]} |' for d in w['days'])
    mods='\n'.join(w['mods_md'])
    res='\n'.join(f'| {r[0]} | {r[1]} |' for r in w['resources'])
    return f"""# 第 {num} 周 · {w['title']}（{w['stage']}）

> **阶段**：{w['stage']}　|　**参考投入**：10-15h　|　**前置**：{w['prereq']}
> **本周产出**：{w['milestone']}

---

## 本周定位
{w['position']}

> 🔗 **本周 bad case 回看锚点（1h）**：{w['badcase']}

## 本周目标
{w['goal']}

## 动手顺序表
{w['order_table']}

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
{days}

## 学什么 & 怎么学
{mods}

## 本周资源清单
| 用途 | 链接 |
|---|---|
{res}

## 验收清单（周末打勾）
{chr(10).join('- [ ] '+x for x in w['checklist'])}

## 常见坑 & 卡住怎么办
{chr(10).join('- '+x for x in w['pitfalls'])}

## 进度日志（本周日填）
```
第 {num} 周（日期 ____）｜阶段 {w['stage']}
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
"""

def build_exercise(w):
    return w['exercise']
