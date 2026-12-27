"""生成 weekly/week-05/code-walkthrough.html（与 week-04 同款代码审阅页）。

内嵌源码直接读取两个 .py 文件做语法高亮，保证与磁盘逐行一致；
改动 week-05 脚本后重跑本脚本即可同步源码（批注行号需相应核对）。
"""
import html
import io
import keyword
import os
import tokenize
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # <项目根>/weekly
W5 = os.path.join(ROOT, 'week-05')
OUT = os.path.join(W5, 'code-walkthrough.html')


def highlight(src):
    lines = src.splitlines()
    by_line = defaultdict(list)
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
                        tokenize.DEDENT, tokenize.ENDMARKER):
            continue
        if tok.type == tokenize.COMMENT:
            cls = 'cm'
        elif tok.type == tokenize.STRING:
            cls = 'st'
        elif tok.type == tokenize.NUMBER:
            cls = 'nu'
        elif tok.type == tokenize.NAME and tok.string in keyword.kwlist:
            cls = 'kw'
        else:
            cls = None
        srow, scol = tok.start
        erow, ecol = tok.end
        if srow == erow:
            by_line[srow].append((scol, ecol, tok.string, cls))
        else:
            offset = scol
            for k, seg in enumerate(tok.string.split('\n')):
                r = srow + k
                c0 = offset if k == 0 else 0
                c1 = c0 + len(seg)
                by_line[r].append((c0, c1, seg, cls))
                offset = 0
    out = []
    for ln, text in enumerate(lines, 1):
        segs = sorted(by_line[ln], key=lambda t: t[0])
        body, pos = '', 0
        for c0, c1, seg, cls in segs:
            if c0 < pos:
                continue
            body += html.escape(text[pos:c0])
            piece = html.escape(seg)
            body += '<span class="%s">%s</span>' % (cls, piece) if cls else piece
            pos = c1
        body += html.escape(text[pos:])
        assert body.replace('<span class="kw">', '').replace('<span class="st">', '') \
            .replace('<span class="cm">', '').replace('<span class="nu">', '') \
            .replace('</span>', '') == html.escape(text), 'highlight mismatch at line %d' % ln
        out.append('<div class="cl" data-ln="%d"><span class="ln">%d</span><span class="ct">%s</span></div>'
                   % (ln, ln, body))
    return '\n'.join(out)


def code_lines(path, pane_id):
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    return highlight(src)


TEMPLATE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>代码审阅模式 · 逐行读懂 week-05 · CV 学习笔记</title>
<style>
:root{--bg:#f7f8fa;--card:#fff;--ink:#1f2430;--ink2:#5b6474;--line:#e3e7ee;--accent:#2563eb;--accent-bg:#eaf1ff;--ok:#0f9d58;--ok-bg:#e6f6ed;--code:#f6f8fa;--border:#dde2ea;--mono:'SFMono-Regular',Consolas,Menlo,monospace;
--kw:#0000ff;--st:#a31515;--cm:#008000;--nu:#098658;--fn:#795e26;
--c1:#3b82f6;--c2:#8b5cf6;--c3:#16a34a;--c4:#f59e0b;--c5:#ef4444;--c6:#64748b;--muted:#eef1f6;--muted-foreground:#6b7280;}
@media(prefers-color-scheme:dark){:root{--bg:#0f1218;--card:#181d26;--ink:#e6eaf2;--ink2:#9aa6b8;--line:#2b3340;--accent:#6ea8fe;--accent-bg:#1b2b45;--ok:#5bd6a0;--ok-bg:#14362a;--code:#111620;--border:#2b3340;
--kw:#c586c0;--st:#ce9178;--cm:#6a9955;--nu:#b5cea8;--fn:#dcdcaa;
--c1:#6ea8fe;--c2:#a78bfa;--c3:#5bd6a0;--c4:#fbbf24;--c5:#ff8a80;--c6:#94a3b8;--muted:#202634;--muted-foreground:#9aa6b8}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 -apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif}
.wrap{max-width:1500px;margin:0 auto;padding:0 24px 60px}
header{padding:26px 0 16px;border-bottom:1px solid var(--line);margin-bottom:16px}
.kicker{color:var(--accent);font-weight:600;font-size:12px;letter-spacing:.04em}
h1{font-size:23px;margin:6px 0 4px}
.sub{color:var(--ink2);font-size:13px}
.chips{margin-top:10px;display:flex;flex-wrap:wrap;gap:7px}
.chip{font-size:11px;padding:3px 10px;border-radius:20px;background:var(--code);border:1px solid var(--line);color:var(--ink2)}
.chip.ok{background:var(--ok-bg);color:var(--ok);border-color:transparent}
.note{border-left:3px solid var(--accent);background:var(--accent-bg);border-radius:0 8px 8px 0;padding:8px 13px;margin:10px 0;font-size:12.5px}
.filerow{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 4px}
.fbtn{font:inherit;font-size:12.5px;padding:7px 14px;border:1px solid var(--line);background:var(--card);color:var(--ink2);border-radius:8px;cursor:pointer}
.fbtn:hover{border-color:var(--accent)}
.fbtn.active{background:var(--accent);color:var(--card);border-color:var(--accent);font-weight:500}
.tabs{display:flex;gap:7px;flex-wrap:wrap;margin:14px 0}
.tab{font-size:13px;padding:7px 15px;border:1px solid var(--line);background:var(--card);color:var(--ink2);border-radius:8px;cursor:pointer}
.tab:hover{border-color:var(--accent)}
.tab.active{background:var(--accent);color:var(--card);border-color:var(--accent);font-weight:500}
.review{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:44px;align-items:start;position:relative}
.connsvg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:5;overflow:visible}
.codepane{border:0.5px solid var(--border);border-radius:12px;overflow:hidden;background:var(--card);position:sticky;top:12px}
.codepane.off,.annopane.off{display:none}
.codehead{background:var(--muted);padding:7px 13px;font-size:12px;color:var(--ink2);font-family:var(--mono);display:flex;justify-content:space-between;align-items:center}
.codebody{font-family:var(--mono);font-size:11.5px;line-height:1.85;padding:6px 0;max-height:74vh;overflow:auto}
.cl{display:flex;padding:0 12px 0 0;white-space:pre;border-left:2px solid transparent;position:relative}
.cl.cur{background:var(--accent-bg);border-left-color:var(--accent)}
.cl.mark .ln{color:var(--accent);font-weight:600}
.cl.hasann{cursor:pointer}
.cl.hasann:hover{background:var(--muted)}
.cl.hasann .ln{position:relative;color:var(--accent)}
.cl.hasann .ln:before{content:'';position:absolute;left:-9px;top:50%;transform:translateY(-50%);width:5px;height:5px;border-radius:50%;background:var(--accent)}
.cl.cur.hasann .ln:before{width:7px;height:7px;left:-10px}
.ln{display:inline-block;width:38px;text-align:right;color:var(--muted-foreground);margin-right:14px;user-select:none;flex:none}
.ct{color:var(--ink)}
.kw{color:var(--kw)}.st{color:var(--st)}.cm{color:var(--cm)}.nu{color:var(--nu)}
.annopane{min-width:0;position:relative}
.annobar{display:flex;gap:8px;align-items:center;margin-bottom:10px;flex-wrap:wrap}
.annobar button{font:inherit;font-size:12px;padding:6px 12px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:7px;cursor:pointer}
.annobar button:hover{border-color:var(--accent)}
.annobar .pos{font-size:12px;color:var(--ink2)}
.bubble{position:relative;border:0.5px solid var(--accent);border-radius:12px;background:var(--card);padding:14px 16px}
.btag{font-size:12px;color:var(--accent);font-weight:500;margin-bottom:6px}
.bloc{font-family:var(--mono);font-size:11.5px;color:var(--muted-foreground);margin-bottom:6px}
.bdesc{font-size:13px;line-height:1.8;margin-bottom:10px;color:var(--ink)}
.teach{margin:10px 0 12px;padding:12px 14px;border:1px solid var(--accent);border-radius:10px;background:var(--accent-bg);font:13px/1.85 -apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif}
.teach .tq{font-weight:600;color:var(--accent);margin-bottom:6px}
.teach p{margin:6px 0}
.bdetail{background:var(--muted);border-radius:8px;padding:9px 11px;font-size:12px;line-height:1.85;min-height:52px;margin-top:8px}
.mgrid{display:grid;gap:3px;margin:8px 0}
.cell{width:36px;height:36px;border-radius:6px;display:flex;align-items:center;justify-content:center;font-family:var(--mono);font-size:11px;border:0.5px solid var(--border);color:var(--ink)}
.cell.click{cursor:pointer}.cell.click:hover{outline:2px solid var(--accent);outline-offset:1px}
.cell.zero{opacity:.55}
.mlabel{font-size:11px;color:var(--muted-foreground);font-family:var(--mono);margin-bottom:4px}
.stage{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-start}
.arrow{font-size:15px;color:var(--ink2);padding-top:30px}
.arrowbig{font-size:18px;color:var(--ink2)}
.back{display:inline-block;margin-top:26px;color:var(--accent);text-decoration:none;font-size:13px}
.vbox{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:var(--card);margin-bottom:8px}
.vrow{display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:12px;color:var(--ink2);margin-bottom:9px}
.vrow select{font:inherit;font-size:12px;padding:4px 6px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.vrow input[type=range]{accent-color:var(--accent);width:140px}
.vline{font-size:12.5px;line-height:1.9;margin:5px 0}
.vbars{margin-top:6px}
.vbar{display:flex;align-items:center;gap:8px;font-size:11px;margin:3px 0;font-family:var(--mono)}
.vbl{width:22px;color:var(--ink2)}
.vbtrack{flex:1;height:9px;background:var(--muted);border-radius:5px;overflow:hidden}
.vbfill{height:100%;border-radius:5px}
.vbn{width:58px;text-align:right;color:var(--ink2)}
.tbl{width:100%;border-collapse:collapse;font-size:12px;line-height:1.65;margin:8px 0;table-layout:auto}
.tbl th,.tbl td{border:0.5px solid var(--line);padding:6px 9px;text-align:left;vertical-align:top}
.tbl th{color:var(--ink2);font-weight:500;background:var(--muted);white-space:nowrap}
.tbl tr.clk{cursor:pointer}.tbl tr.clk:hover{background:var(--muted)}
.fcard{border:0.5px solid var(--border);border-radius:8px;padding:7px 10px;background:var(--muted);font-size:12px;min-width:116px;cursor:pointer}
.fcard:hover{border-color:var(--accent)}
.fcard b{display:block;font-family:var(--mono);color:var(--ink)}
.fcard span{color:var(--ink2);font-size:11px}
.tcard{border:0.5px solid var(--border);border-radius:8px;padding:8px 10px;background:var(--muted);font-size:12px;cursor:pointer;min-width:130px}
.tcard:hover{border-color:var(--accent)}
.tcard b{display:block;color:var(--accent);margin-bottom:3px}
@media(max-width:960px){.review{grid-template-columns:1fr}.codepane{position:static}}
</style>
</head>
<body>
<div class="wrap">
<header>
  <div class="kicker">代码审阅模式 · 左侧完整源码 / 右侧批注可视化</div>
  <h1>逐行读懂 week-05 PyTorch 入门</h1>
  <div class="sub">左侧是补全后的完整代码（Python 语法高亮），当前讲解行被框选并自动滚动定位；右侧是 Word 审阅式批注，含「为什么」教学区与可点方块图。切换批注，左侧高亮跟着走；点代码行可直达对应批注。</div>
  <div class="chips">
    <span class="chip ok">真相源 week-05/notes.md</span>
    <span class="chip">对应 b_ex_pytorch_fundamentals.py + d_ex_train_loop.py</span>
    <span class="chip">方块数值由同款公式现算</span>
    <span class="chip">自包含离线可开</span>
  </div>
</header>

<div class="note"><b>怎么用</b>　先选文件 → 再选分组 → 右侧显示该组批注、左侧自动滚到对应代码行并框选。点「为什么」看因果，点方块格子展开计算来源。演示维度缩小为 2 样本 / 3→4→3，计算规则与真实代码一致；曲线为趋势示意，不预填实测数字。</div>

<div class="filerow" id="filerow">
  <button class="fbtn active" data-f="b">b_ex_pytorch_fundamentals.py · 张量 / autograd / nn.Module</button>
  <button class="fbtn" data-f="d">d_ex_train_loop.py · DataLoader / 训练循环</button>
</div>

<div class="tabs" id="tabs"></div>

<div class="review">
  <svg class="connsvg" id="connsvg" xmlns="http://www.w3.org/2000/svg"></svg>
  <div class="codepane" id="pane-b">
    <div class="codehead"><span>b_ex_pytorch_fundamentals.py</span><span id="curline-b">行 —</span></div>
    <div class="codebody" id="codebody-b">{{CODE_B}}</div>
  </div>
  <div class="codepane off" id="pane-d">
    <div class="codehead"><span>d_ex_train_loop.py</span><span id="curline-d">行 —</span></div>
    <div class="codebody" id="codebody-d">{{CODE_D}}</div>
  </div>
  <div class="annopane">
    <div id="annowrap">
      <div class="annobar">
        <button id="prev">← 上一条</button>
        <button id="next">下一条 →</button>
        <span class="pos" id="pos"></span>
      </div>
      <div class="bubble" id="bubble"></div>
    </div>
  </div>
</div>

<a class="back" href="../../index.html">← 返回笔记总入口</a>
</div>

<script>
const C={c1:'var(--c1)',c2:'var(--c2)',c3:'var(--c3)',c4:'var(--c4)',c5:'var(--c5)',c6:'var(--c6)'};
const VEC={a:[0.80,-0.40,1.20,0.50],w:[-0.30,1.10,0.60,-0.90],b:0.20};
const LOGITS=[[1.20,-0.40,0.30],[0.10,0.80,-0.50]],YLAB=[0,2];
const LIN={x:[0.50,-0.20,0.80],
  W:[[0.40,-0.30,0.50,0.10],[0.20,0.60,-0.40,0.30],[-0.10,0.20,0.70,-0.50]],
  b:[0.10,0.00,-0.10,0.20]};
const W4={X:[[1,0,1],[0,1,1]],W1:[[1.46,0.356,0.079,-1.522],[-0.226,-0.29,-0.068,-0.512],[-0.036,-0.39,-1.073,0.722]],
  b1:[0,0,0,0],W2:[[1.225,-0.02,-0.7],[0.756,0.408,-0.28],[-0.108,0.51,0.868],[0.4,-0.72,0.28]],b2:[0,0,0]};
function s2(x){return (+x).toFixed(2);}
function p2(x){var t=s2(x);return x<0?'('+t+')':t;}
function a2(arr){return arr.map(s2).join(', ');}
function T(M){return M[0].map(function(_,j){return M.map(function(r){return r[j];});});}
function mat(vals,color,label){let h='<div class="mgrid" style="grid-template-columns:repeat('+vals[0].length+',36px)">';
 for(let i=0;i<vals.length;i++)for(let j=0;j<vals[0].length;j++){const v=vals[i][j];const txt=Math.abs(v)<1e-9?'0':s2(v);h+='<div class="cell click'+(Math.abs(v)<1e-9?' zero':'')+'" data-i="'+i+'" data-j="'+j+'" data-block="'+(label||'')+'" style="background:'+color+'">'+txt+'</div>';}
 return h+'</div>';}
function blk(label,vals,color){return '<div><div class="mlabel">'+label+' ('+vals.length+','+vals[0].length+')</div>'+mat(vals,color,label)+'</div>';}
function bind(detailId,fn){document.querySelectorAll('#bubble .cell').forEach(function(c){c.onclick=function(){var i=+c.dataset.i,j=+c.dataset.j,b=c.dataset.block;document.getElementById(detailId).innerHTML=fn(i,j,b);};});}
const AR='<div class="arrow">→</div>',AT='<div class="arrow">@</div>',PL='<div class="arrow">+</div>';
function calcDot(A,B,i,j,out){var t=[];for(var q=0;q<B.length;q++)t.push(s2(A[i][q])+'×'+p2(B[q][j]));return '　计算：'+t.join(' + ')+' ≈ '+s2(out[i][j]);}
function softmax(row){var mx=Math.max.apply(null,row),e=row.map(function(v){return Math.exp(v-mx);}),s=e.reduce(function(a,b){return a+b;},0);return e.map(function(v){return v/s;});}
function logSoftmax(row){var mx=Math.max.apply(null,row),e=row.map(function(v){return Math.exp(v-mx);}),l=Math.log(e.reduce(function(a,b){return a+b;},0));return row.map(function(v){return v-mx-l;});}
function linOut(){return [0,1,2,3].map(function(j){var s=LIN.b[j];for(var k=0;k<3;k++)s+=LIN.x[k]*LIN.W[k][j];return s;});}
function w4Z1(){return W4.X.map(function(r){return W4.W1[0].map(function(_,j){var s=W4.b1[j];for(var k=0;k<3;k++)s+=r[k]*W4.W1[k][j];return s;});});}
function w4A1(){return w4Z1().map(function(r){return r.map(function(v){return Math.max(0,v);});});}
function w4Z2(){return w4A1().map(function(r){return W4.W2[0].map(function(_,j){var s=W4.b2[j];for(var k=0;k<4;k++)s+=r[k]*W4.W2[k][j];return s;});});}
function smExplain(row,label){var p=softmax(row),mx=Math.max.apply(null,row),e=row.map(function(v){return Math.exp(v-mx);}),s=e.reduce(function(a,b){return a+b;},0);
 return '<b>'+label+' = ['+a2(row)+']</b><br>① 减最大 '+s2(mx)+' → ['+a2(row.map(function(v){return v-mx;}))+']。<br>② 逐格 exp() → ['+a2(e)+']，和为 '+s2(s)+'。<br>③ 除以行和 → ['+a2(p)+']（和为 1）。';}
let agX=3.00, zgMode='on', lrVal=0.10, evalMode='eval', gradMode='off', batchEp=1;

const ANN=[
 {f:'b',g:'ag',line:28,tag:'批注 · requires_grad 是「记账本」',loc:'第 28-30 行',
  desc:'x 设了 requires_grad=True；执行 y = x**2 时，PyTorch 顺手记下「平方」这一步该怎么求导。',
  teach:'<div class="tq">为什么加一个 requires_grad=True，就能自动求导？</div>'
   +'<p>week-04 你手写 <b>forward</b> 时，得自己保存 Z1、A1、Z2、A2，再手写 7 行 backward 沿原路算梯度。</p>'
   +'<p>PyTorch 做的是同一件事，只是自动记账：凡是碰到 requires_grad=True 的张量，运算都会记进 <b>计算图</b>（谁由谁算出、当地导数是什么）。</p>'
   +'<p>调用 <b>backward()</b> 时，框架从 y 沿图反向，逐站套链式法则，把结果写进叶子张量的 <b>.grad</b>。所以 x.grad 就是 week-04 手算出来的那个 dy/dx。</p>'
   +'<p>普通张量不进图，省掉不必要的开销；只有需要更新的参数与参与求导的输入才开记账本。</p>',
  draw:function(){return '<div class="vbox"><div class="vrow"><span>x =</span><input id="agx" type="range" min="-3" max="5" step="0.5" value="3"><span id="agxv"></span></div><div id="agout"></div></div>';},
  setup:function(){
    var bd=document.getElementById('bd');if(bd)bd.textContent='拖动滑块改变 x，观察 x² 与导数 2x 同步变化；梯度始终是 2x。';
    var upd=function(){
      var el=document.getElementById('agx');if(!el)return;agX=+el.value;
      document.getElementById('agxv').innerHTML='<b>'+s2(agX)+'</b>';
      document.getElementById('agout').innerHTML='<div class="stage">'+blk('x',[[agX]],C.c1)+AR+blk('y = x²',[[agX*agX]],C.c4)+'</div>'
        +'<div class="vline" style="margin-top:6px">反向求导：dy/dx = 2x = 2 × '+p2(agX)+' = <b>'+s2(2*agX)+'</b>，写入 x.grad。</div>'
        +blk('x.grad',[[2*agX]],C.c5);
      bind('bd',ANN[0].click);
    };
    var el=document.getElementById('agx');if(el)el.oninput=upd;upd();
  },
  click:function(){return '当前 x = '+s2(agX)+'，y = x² = '+s2(agX*agX)+'。<br>反向求导：dy/dx = 2x = '+s2(2*agX)+'。';}},
 {f:'b',g:'ag',line:32,tag:'批注 · 标量 backward() 与 .grad',loc:'第 31-34 行',
  desc:'y 是标量（单个数字），所以 backward() 不用传权重；结果累加进 x.grad。',
  teach:'<div class="tq">为什么 loss 必须是标量？为什么梯度写在 .grad 里？</div>'
   +'<p>对一个 4 维向量直接调用 backward()，PyTorch 需要知道这 4 个数各自的目标权重是多少（数学上要求雅可比矩阵）。</p>'
   +'<p>训练里我们只有一个标量 loss，所以直接写 <b>loss.backward()</b> 即可。</p>'
   +'<p><b>.grad 是累加写入，不是覆盖</b>：本次 backward 算出的梯度会加到原来的 .grad 上。</p>'
   +'<p>这个设计服务于梯度累积，也正是 d 文件里每批必须先写 <b>optimizer.zero_grad()</b> 的原因。</p>',
  draw:function(){return '<div class="vbox"><table class="tbl"><tr><th>情形</th><th>调用</th><th>得到的梯度</th></tr>'
   +'<tr class="clk" data-k="scalar"><td>标量 y = x²</td><td>y.backward()</td><td>x.grad = 2x</td></tr>'
   +'<tr class="clk" data-k="vector"><td>向量 z（4 个数）</td><td>z.backward(weights)</td><td>需给 4 个权重</td></tr></table></div>'
   +'<div class="stage">'+blk('x',[[agX]],C.c1)+AR+blk('x.grad',[[2*agX]],C.c5)+'</div>';},
  setup:function(){var bd=document.getElementById('bd');if(bd)bd.textContent='点击表格行，查看两种调用的区别；注意 .grad 默认累加。';
    document.querySelectorAll('#bubble tr[data-k]').forEach(function(r){r.onclick=function(){
      document.getElementById('bd').innerHTML=r.dataset.k==='scalar'?
        '标量 backward()：无需传权重，沿图反向一次，梯度写进 x.grad（当前为 '+s2(2*agX)+'）。':
        '向量 backward()：要传同形权重向量，否则报错 <code>grad can be implicitly created only for scalar outputs</code>。<br>训练中 loss 已平均成标量，所以总能直接调用。';};});},
  click:function(){return '当前 x = '+s2(agX)+'，x.grad = '+s2(2*agX)+'。<br>若再次调用 backward()，x.grad 会变成 '+s2(4*agX)+'（累加，不覆盖）。';}},
 {f:'b',g:'ag',line:45,tag:'批注 · 向量版 z = (w * a).sum() + b',loc:'第 43-50 行',
  desc:'先 .sum() 压成标量才能 backward；逐元素相乘求和使 dz/dw = a、dz/da = w、dz/db = 1。',
  teach:'<div class="tq">为什么必须 .sum()？为什么 dz/dw 恰好等于 a？</div>'
   +'<p>w * a 是 4 个数，没有 .sum() 就没有唯一的标量目标，<b>backward() 会拒绝执行</b>。</p>'
   +'<p>.sum() 把 4 项合成一个 z，梯度才有定义。</p>'
   +'<p>z = Σ wᵢaᵢ + b。求 ∂z/∂wᵢ 时，另外 3 项与 wᵢ 无关、导数为 0，只剩同位的 aᵢ。</p>'
   +'<p>同理 ∂z/∂aᵢ = wᵢ；b 对 z 是加 1 倍，所以 ∂z/∂b = 1。</p>'
   +'<p>对照 week-04 的 <b>dW = A.T @ dZ</b>：那里也是「上游激活 × 本层敏感度，再按样本相加」。一维逐元素版本就是这里的 aᵢ × 1，同一个模式。</p>',
  draw:function(){var wa=VEC.w.map(function(v,i){return v*VEC.a[i];});
   return '<div class="stage">'+blk('w',[VEC.w],C.c1)+blk('a',[VEC.a],C.c3)+AR+blk('w * a',[wa],C.c4)+'</div>'
    +'<div class="vline">z = ('+a2(wa)+') 之和 + '+s2(VEC.b)+' = <b>'+s2(wa.reduce(function(x,y){return x+y;},0)+VEC.b)+'</b>（标量）。</div>'
    +'<div class="stage">'+blk('dz/dw (=a)',[VEC.a],C.c5)+blk('dz/da (=w)',[VEC.w],C.c5)+blk('dz/db',[[1]],C.c5)+'</div>';},
  click:function(i,j,b){if(b.indexOf('dz/dw')===0)return '<b>∂z/∂w['+j+'] = a['+j+'] = '+s2(VEC.a[j])+'</b><br>同位的 a 就是这一格的导数。';
   if(b.indexOf('dz/da')===0)return '<b>∂z/∂a['+j+'] = w['+j+'] = '+s2(VEC.w[j])+'</b><br>同位的 w 就是这一格的导数。';
   if(b.indexOf('dz/db')===0)return '<b>∂z/∂b = 1</b><br>z 里 b 出现一次，且系数为 1。';
   if(b.indexOf('w * a')===0)return 'w['+j+'] × a['+j+'] = '+p2(VEC.w[j])+' × '+p2(VEC.a[j])+' ≈ '+s2(VEC.w[j]*VEC.a[j])+'。';
   return b+'['+j+'] = '+s2(b.indexOf('w')===0?VEC.w[j]:VEC.a[j])+'；参与第 '+j+' 项 w['+j+'] × a['+j+']。';}},
 {f:'b',g:'mod',line:62,tag:'批注 · nn.Module 与 Sequential',loc:'第 55-67 行',
  desc:'继承 nn.Module 自动管理参数；Sequential 把四层按顺序串成 self.net(x)。',
  teach:'<div class="tq">为什么一定要继承 nn.Module？Sequential 替我做了什么？</div>'
   +'<p>把层作为属性挂在 nn.Module 上，框架会自动登记所有参数：<b>parameters()</b> 交给优化器、<b>to(device)</b> 一键搬设备。</p>'
   +'<p><b>train()/eval()</b> 切换行为，<b>state_dict()</b> 负责保存与加载（week-06 会用）。</p>'
   +'<p>不继承就得自己维护 W 和 b 的列表。</p>'
   +'<p><b>Sequential</b> 相当于把 week-04 手写的 forward 四步按序排好：<code>Flatten → Linear(784,128) → ReLU → Linear(128,10)</code>。</p>'
   +'<p>调用 <code>model(x)</code> 时触发 <code>forward</code>，依次执行这四层。</p>'
   +'<p>输入形状按 PyTorch 的 <code>NCHW</code> 约定，即 <code>(B, C, H, W)</code>：其中 <code>C=1</code> 是灰度图的单通道（RGB 为 3）。1D / 2D / 3D 数据分别扩展为 3 / 4 / 5 维，详见 notes.md「图像思维」。</p>',
  draw:function(){return '<div class="vbox"><div class="vline">点每层卡片，看形状变化与 week-04 对应代码：</div><div class="stage" style="margin-top:8px">'
   +'<div class="fcard" data-k="0"><b>输入</b><span>(B,1,28,28)</span></div><div class="arrow">→</div>'
   +'<div class="fcard" data-k="1"><b>Flatten</b><span>(B,784)</span></div><div class="arrow">→</div>'
   +'<div class="fcard" data-k="2"><b>Linear+ReLU</b><span>(B,128)</span></div><div class="arrow">→</div>'
   +'<div class="fcard" data-k="3"><b>Linear</b><span>(B,10) logits</span></div></div></div>';},
  setup:function(){var notes=['输入：PyTorch 图像按 NCHW = (B, C, H, W) 组织；灰度图 C = 1，一个 batch 是 (B,1,28,28)，别用表格思维。',
   'nn.Flatten()：把 (B,1,28,28) 拉成 (B,784)，对应 week-04 里的 X.reshape(-1,784)。',
   'nn.Linear(784,128) + nn.ReLU()：对应 week-04 的 Z1 = X @ W1 + b1、A1 = relu(Z1)。',
   'nn.Linear(128,10)：对应 week-04 的 Z2 = A1 @ W2 + b2，输出未归一分数 logits (B,10)。'];
   var bd=document.getElementById('bd');if(bd)bd.textContent='点任意一层卡片，查看对应的 week-04 代码。';
   document.querySelectorAll('#bubble .fcard').forEach(function(el){el.onclick=function(){document.getElementById('bd').innerHTML=notes[+el.dataset.k];};});},
  click:function(){return 'Sequential 按定义顺序前向；week-04 的 forward 四步被压进 self.net(x) 一行。';}},
 {f:'b',g:'mod',line:64,tag:'批注 · nn.Linear = x @ W.T + b',loc:'第 62-67 行',
  desc:'权重 W 存成 (out,in)，前向做 x @ W.T + b；默认 kaiming_uniform_ 与 week-04 的 He 初始化同思路。',
  teach:'<div class="tq">为什么 PyTorch 的权重形状是 (out,in)，还要转置？</div>'
   +'<p>week-04 里 W1 存成 <b>(784,128)</b>，直接算 <code>X @ W1</code>。</p>'
   +'<p>PyTorch 的 nn.Linear 把权重存成 <b>(out_features, in_features)</b>，也就是 <b>(128,784)</b>，前向时转置成 <code>x @ W.T</code>。两者只是存放约定不同，参数个数完全相同。</p>'
   +'<p>写法上不必纠结转置：只需记住 <code>nn.Linear(in, out)</code> 把每个 in 维映射到 out 维。</p>'
   +'<p>初始化默认 <b>kaiming_uniform_</b>（He 家族），与 week-04 手写的 <code>sqrt(2/fan_in)</code> 目的一致：配 ReLU 让信号不消失、不爆炸。</p>',
  draw:function(){var y=linOut();return '<div class="stage">'+blk('x (1,3)',[LIN.x],C.c3)+AT+blk('W.T (3,4)',T(LIN.W),C.c1)+PL+blk('b (1,4)',[LIN.b],C.c4)+AR+blk('y (1,4)',[y],C.c2)+'</div>';},
  click:function(i,j,b){var y=linOut();if(b.indexOf('y')===0){var t=[];for(var k=0;k<3;k++)t.push(s2(LIN.x[k])+' × '+p2(LIN.W[k][j]));
    return '<b>y[0,'+j+'] ≈ '+s2(y[j])+'</b><br>计算：'+t.join(' + ')+' + b('+s2(LIN.b[j])+') ≈ '+s2(y[j])+'。';}
   if(b.indexOf('W.T')===0)return '<b>W.T[0,'+j+'] = '+s2(LIN.W[j][0])+'</b><br>即 W['+j+',0]，连接输入 0 到输出 '+j+'。';
   return b+'['+j+'] = '+s2(b.indexOf('x')===0?LIN.x[j]:LIN.b[j])+'（演示值；真实网络由 kaiming_uniform_ 初始化）。';}},
 {f:'b',g:'mod',line:72,tag:'批注 · 返回 logits，不套 softmax',loc:'第 69-72 行',
  desc:'forward 输出 (B,10) 未归一分数 logits；softmax 交给 CrossEntropyLoss 内部完成。',
  teach:'<div class="tq">为什么这里不直接输出概率？</div>'
   +'<p><b>nn.CrossEntropyLoss</b> 内部把 log_softmax 与负对数似然合在一起，直接吃 logits 数值更稳定（先减最大值再取 log，避免 exp 溢出）。</p>'
   +'<p>如果你自己先 softmax 再送进去，等于做了两次 softmax，loss 偏大、梯度也不对。</p>'
   +'<p>预测时也不需要 softmax：<code>logits.argmax(1)</code> 与 <code>softmax(logits).argmax(1)</code> 完全相同，因为 softmax 单调。</p>',
  draw:function(){return '<div class="vbox"><div class="vrow"><span>同一行 logits 的两种视角：</span><button id="lgmode" style="font:inherit;font-size:12px;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);cursor:pointer">切到 softmax 概率</button></div><div id="lgout"></div></div>';},
  setup:function(){var showProb=false;
    var upd=function(){var rows=showProb?LOGITS.map(softmax):LOGITS;
      document.getElementById('lgout').innerHTML='<div class="stage">'+blk(showProb?'softmax 概率':'logits',rows,C.c3)+'</div>'
        +'<div class="vline">'+(showProb?'每行和为 1，argmax 不变。':'数值可正可负、不要求和为 1，直接送 CrossEntropyLoss。')+'</div>';
      bind('bd',ANN[5].click);};
    var btn=document.getElementById('lgmode');if(btn)btn.onclick=function(){showProb=!showProb;btn.textContent=showProb?'切回 logits':'切到 softmax 概率';upd();};
    var bd=document.getElementById('bd');if(bd)bd.textContent='点按钮切换视角；点格子看 softmax 三步计算。';upd();},
  click:function(i,j,b){if(b.indexOf('logits')===0)return '<b>logits['+i+','+j+'] = '+s2(LOGITS[i][j])+'</b><br>第 '+i+' 个样本判为第 '+j+' 类的未归一分数。';
   return smExplain(LOGITS[i],'第 '+i+' 行 logits');}},
 {f:'b',g:'cmp',line:87,tag:'批注 · 参数量 101770 与 week-04 对齐',loc:'第 83-88 行',
  desc:'sum(p.numel() for p in model.parameters()) 逐层计数，与 week-04 numpy 版逐项相等。',
  teach:'<div class="tq">为什么框架版与手写版参数量一模一样？</div>'
   +'<p>网络结构没有变：784 → 128(ReLU) → 10。</p>'
   +'<p>PyTorch 的每一层参数，只是 week-04 中 W1/b1/W2/b2 换个存放方式：<code>fc1.weight (128,784)</code> 对应 W1.T，<code>fc1.bias (128,)</code> 对应 b1，依此类推。</p>'
   +'<p><code>numel()</code> 返回一个张量的元素个数；把 <code>parameters()</code> 全加起来就是总参数量。这个数在 week-06 保存模型、对比容量时还会用到。</p>',
  draw:function(){return '<table class="tbl"><tr><th>层</th><th>参数形状</th><th>个数</th><th>week-04 对应</th></tr>'
   +'<tr class="clk" data-k="0"><td>Flatten</td><td>无参数</td><td>0</td><td>X.reshape(-1,784)</td></tr>'
   +'<tr class="clk" data-k="1"><td>fc1.weight / bias</td><td>(128,784) / (128,)</td><td>100352 + 128 = 100480</td><td>W1 / b1</td></tr>'
   +'<tr class="clk" data-k="2"><td>fc2.weight / bias</td><td>(10,128) / (10,)</td><td>1280 + 10 = 1290</td><td>W2 / b2</td></tr>'
   +'<tr class="clk" data-k="3"><td><b>合计</b></td><td>—</td><td><b>101770</b></td><td>完全一致</td></tr></table>';},
  setup:function(){var notes=['Flatten 只改视图与形状，不含可学习参数。',
   'fc1：784 × 128 个连接权重 + 128 个隐藏元偏置；权重存成 (128,784)，转置后参与前向。',
   'fc2：128 × 10 个连接权重 + 10 个类别偏置。',
   '100480 + 1290 = 101770；数量一致说明「框架只是把 week-04 手写的四块参数自动化管理了」。'];
   var bd=document.getElementById('bd');if(bd)bd.textContent='点任意一行，展开该项参数来源。';
   document.querySelectorAll('#bubble tr[data-k]').forEach(function(r){r.onclick=function(){document.getElementById('bd').innerHTML=notes[+r.dataset.k];};});},
  click:function(){return '总参数量 101770 = 784 × 128 + 128 + 128 × 10 + 10，与 week-04 手写版逐项相等。';}},

 {f:'d',g:'dl',line:26,tag:'批注 · 预处理 = PaddleOCR 那座桥',loc:'第 24-27 行',
  desc:'load_fashion_mnist(flatten=True) 把 0–255 像素 ÷255 归一到 0–1，并展平成 (N,784)。',
  teach:'<div class="tq">为什么像素要 ÷255？这和 P0 的 bad case 回看有什么关系？</div>'
   +'<p>原始像素是 0–255 的整数，直接送进网络会让前向数值和梯度都偏大、训练不易收敛；<b>÷255</b> 把它们压到 0–1，是最基本的归一化。</p>'
   +'<p>回想 P0 跑 PaddleOCR：图片进模型前同样要 resize、归一化、转张量。</p>'
   +'<p>本周你自己写的这套预处理，正是「别人训好的模型」与「自己训模型」之间最重要的那座桥。</p>'
   +'<p>若 bad case 来自尺寸异常、未归一化或通道顺序错（BGR / RGB），根因往往在预处理，而非模型。</p>'
   +'<p><b>flatten=True</b> 把 (N,28,28) 拉成 (N,784) 喂全连接层；记住 P0 护栏第 2 条：PyTorch 图像按 NCHW = (B, C, H, W) 组织，别用表格思维。</p>',
  draw:function(){var px=[[0,128,255],[64,192,32],[255,16,240]],norm=px.map(function(r){return r.map(function(v){return v/255;});});
   return '<div class="stage">'+blk('原始像素 0–255',px,C.c4)+'<div class="arrow">÷255</div>'+blk('归一化 0–1',norm,C.c3)+'</div>'
    +'<div class="vline">形状：(60000,28,28) → flatten → (60000,784)。<br>标签 y_train 形状 (60000,)，整数 0–9。</div>';},
  click:function(i,j,b){var v=[[0,128,255],[64,192,32],[255,16,240]][i][j];
   return b+'['+i+','+j+']：原始像素 '+v+' → ÷255 = '+s2(v/255)+'（float32）。';}},
 {f:'d',g:'dl',line:53,tag:'批注 · TensorDataset + DataLoader',loc:'第 50-54 行',
  desc:'Dataset 按第 0 维绑定 (x,y)；DataLoader 自动打乱、切片、拼 batch。',
  teach:'<div class="tq">为什么不用手写切片？shuffle 做了什么？标签为什么是整数？</div>'
   +'<p><b>TensorDataset</b> 把 X 和 y 按样本序号一一绑定，取第 i 项就拿到 (xᵢ, yᵢ)。</p>'
   +'<p><b>DataLoader</b> 把 week-04 手写的 <code>permutation</code> + <code>range(0,N,batch_size)</code> 打包了：每轮打乱顺序、按 128 切片、拼成 (B,784) 和 (B,) 的张量。</p>'
   +'<p>打乱是为了避免「同一批总是同类样本」导致更新方向偏。</p>'
   +'<p><b>y 必须是 int64 类别号</b>（0–9），<code>CrossEntropyLoss</code> 按这个下标取正确类；传 one-hot 会报 shape 错。</p>'
   +'<p>顶部 <code>N_TRAIN_USE</code> 可先设 5000 快速跑通，再改回 60000 跑全量。</p>',
  draw:function(){return '<div class="vbox"><div class="vrow"><span>epoch</span><button id="bep" style="font:inherit;font-size:12px;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);cursor:pointer">切到 epoch 2</button><span>8 个样本，batch_size=3</span></div><div id="batchout"></div></div>';},
  setup:function(){var bd=document.getElementById('bd');if(bd)bd.textContent='切换 epoch，看 shuffle 如何改变 batch 组成；点样本格看 (x, y) 对齐。';
    var upd=function(){var order=batchEp===1?[2,7,0,5,1,4,6,3]:[5,0,3,6,2,7,4,1],groups=[order.slice(0,3),order.slice(3,6),order.slice(6,8)];
      var h='<div class="stage">';
      groups.forEach(function(g,gi){h+='<div class="vbox" style="margin:0"><div class="mlabel">batch '+gi+'（'+g.length+' 样本）</div><div class="stage">';
        g.forEach(function(idx){h+='<div class="cell click" data-i="'+gi+'" data-j="'+idx+'" data-block="batch" style="background:'+C.c1+'">#'+idx+'</div>';});
        h+='</div></div>'+(gi<2?'<div class="arrow">→</div>':'');});
      h+='</div><div class="vline">每个 batch 产出一对：xb (B,784) 与 yb (B,)，标签为整数。</div>';
      document.getElementById('batchout').innerHTML=h;bind('bd',ANN[8].click);};
    var btn=document.getElementById('bep');if(btn)btn.onclick=function(){batchEp=batchEp===1?2:1;btn.textContent=batchEp===1?'切到 epoch 2':'切到 epoch 1';upd();};upd();},
  click:function(i,j,b){return '样本 #'+j+' 在第 '+(i+1)+' 个 batch：x 是 784 维向量，y 是整数类别标签（0–9）。<br>两张量按同一下标对齐。';}},

 {f:'d',g:'loop',line:61,tag:'批注 · 训练循环五步总览',loc:'第 57-79 行',
  desc:'每批五步：送设备 → 前向 → loss → zero_grad / backward / step → 累计。',
  teach:'<div class="tq">这五步各替代 week-04 的哪几行？</div>'
   +'<p>① <b>送设备</b>：本周 CPU，<code>to(device)</code> 只是占位，第 6 周换 cuda 时不用改循环体。</p>'
   +'<p>② <b>前向</b>：<code>model(xb)</code> = week-04 的 <code>forward(Xb)</code>；③ <b>算 loss</b> = week-04 的 <code>cross_entropy(A2_full, Y_oh)</code>。</p>'
   +'<p>④ <b>zero_grad → backward → step</b> = week-04 手写的 7 行反向 + <code>W -= lr*dW</code>；⑤ <b>累计</b> = week-04 的 loss / acc 记录。</p>'
   +'<p>整个循环比手写短得多，但每一步都有明确对应。</p>',
  draw:function(){var cards=[['① 送设备','xb.to(device)','week-04 无（全在 CPU）'],['② 前向','logits = model(xb)','forward(Xb)'],['③ 算 loss','loss_fn(logits,yb)','cross_entropy(A2,Y_oh)'],['④ 反向更新','zero_grad/backward/step','backward 七行 + W-=lr*dW'],['⑤ 累计','loss.item()*bs','losses.append / acc']];
   return '<div class="stage">'+cards.map(function(c,i){return '<div class="fcard" data-k="'+i+'"><b>'+c[0]+'</b><span style="font-family:var(--mono)">'+c[1]+'</span></div>';}).join('')+'</div>';},
  setup:function(){var pairs=[['① 送设备：把数据和模型放到同一设备（本周都是 cpu）。','week-04 没有设备概念，所有 numpy 数组都在内存。'],
   ['② 前向：model(xb) 自动调用 MLP.forward，产出 (B,10) logits。','week-04：Z1, A1, Z2, A2 = forward(Xb)，要把中间量留给反向。'],
   ['③ 算 loss：CrossEntropyLoss(logits, 整数标签) 内部含 softmax。','week-04：先 softmax 得 A2，再 one_hot 掩码取 −log 平均。'],
   ['④ 反向更新：autograd 算梯度写进 .grad，optimizer 按 .grad 更新。','week-04：手写 dZ2…db1 共 7 行，再手动 W -= lr*dW。'],
   ['⑤ 累计：按样本数加权记 loss 与正确数，轮末评估。','week-04：losses.append(loss); accs.append(acc)。']];
   var bd=document.getElementById('bd');if(bd)bd.textContent='点任意步骤卡片，看 PyTorch 与 week-04 的对应。';
   document.querySelectorAll('#bubble .fcard').forEach(function(el){el.onclick=function(){var p=pairs[+el.dataset.k];document.getElementById('bd').innerHTML='<b>PyTorch：</b>'+p[0]+'<br><b>week-04：</b>'+p[1];};});},
  click:function(){return '五步循环 = week-04 的「打乱 → 分 batch → forward → backward → 更新 → 评估」自动化版。';}},
 {f:'d',g:'loop',line:64,tag:'批注 · 前向 model(xb) = week-04 forward',loc:'第 62-64 行',
  desc:'Flatten → fc1 → ReLU → fc2 出 (B,10) logits；中间量由计算图自动保存。',
  teach:'<div class="tq">为什么这里不用自己保存 Z1、A1？</div>'
   +'<p>week-04 的 <code>forward</code> 返回 4 个中间量，是因为手写 backward 要用到它们。</p>'
   +'<p>PyTorch 在 <code>model(xb)</code> 执行每一步运算时，就把「Z1 由 X @ W1 + b1 得到、A1 由 relu(Z1) 得到」这类信息挂在计算图上。</p>'
   +'<p>等 <code>loss.backward()</code> 沿图回走时，框架自己取用所需中间量，所以前向只需返回最后的 logits。</p>',
  draw:function(){return '<div class="stage">'+blk('X',W4.X,C.c3)+AT+blk('W1',W4.W1,C.c1)+AR+blk('Z1',w4Z1(),C.c2)+AR+blk('A1',w4A1(),C.c1)+AR+blk('Z2',w4Z2(),C.c4)+'</div>'
    +'<div class="vline">演示用 week-04 同款 2 样本 / 3 → 4 → 3 数据，规则与真实 784 → 128 → 10 一致。</div>';},
  click:function(i,j,b){var msg='';
   if(b.indexOf('Z1')===0){var t=[];for(var k=0;k<3;k++)t.push(s2(W4.X[i][k])+' × '+p2(W4.W1[k][j]));msg='计算：'+t.join(' + ')+' + b('+s2(W4.b1[j])+') ≈ '+s2(w4Z1()[i][j]);}
   else if(b.indexOf('A1')===0)msg='max(0, '+s2(w4Z1()[i][j])+') = '+s2(w4A1()[i][j]);
   else if(b.indexOf('Z2')===0){var u=[];for(var k=0;k<4;k++)u.push(s2(w4A1()[i][k])+' × '+p2(W4.W2[k][j]));msg='计算：'+u.join(' + ')+' + b('+s2(W4.b2[j])+') ≈ '+s2(w4Z2()[i][j]);}
   else if(b.indexOf('W1')===0)msg='连接输入 '+i+' 到隐藏元 '+j+' 的权重。';
   else msg='样本 '+i+' 的第 '+j+' 个输入像素。';
   if(msg && !/[。；]$/.test(msg))msg+='。';
   return '<b>'+b+'['+i+','+j+'] = '+(msg.indexOf('计算：')===0?'':msg)+'</b>'
    +(msg.indexOf('计算：')===0?'<br>'+msg:'')+'<br>数值与 week-04 代码理解页一致；PyTorch 自动保存这些中间量。';}},
 {f:'d',g:'loop',line:67,tag:'批注 · CrossEntropyLoss 内部做了什么',loc:'第 65-67 行',
  desc:'内部 = log_softmax + 按整数标签取 −log + 对 batch 平均；直接吃 logits 与整数标签。',
  teach:'<div class="tq">为什么不要自己套 softmax，也不要传 one-hot？</div>'
   +'<p>week-04 你手写了 <code>loss = −Σ(Y_oh × log(A2+1e-12))/N</code>。</p>'
   +'<p>PyTorch 的 <b>CrossEntropyLoss</b> 把前三步合成一步：先对 logits 做 <code>log_softmax</code>（减最大值防溢出、再取 log），再按<b>整数标签</b>挑出正确类的那一格取负，最后对 batch 平均。</p>'
   +'<p>所以：传 logits + 整数标签就够；自己先 softmax 会算两次 softmax，传 one-hot 会因为维度不匹配直接报错。</p>',
  draw:function(){var ls=LOGITS.map(logSoftmax),per=LOGITS.map(function(r,i){return -ls[i][YLAB[i]];});
   return '<div class="stage">'+blk('logits',LOGITS,C.c4)+'<div class="arrow">log_softmax</div>'+blk('log_probs',ls,C.c1)+'</div>'
    +'<div class="vline">标签 Y = ['+YLAB.join(', ')+'] → 取对应格取负：'+a2(per)+'。<br>平均 loss = <b>'+s2(per.reduce(function(a,b){return a+b;},0)/per.length)+'</b>。</div>';},
  click:function(i,j,b){var ls=LOGITS.map(logSoftmax),p=softmax(LOGITS[i]);
   if(b.indexOf('logits')===0)return '<b>logits['+i+','+j+'] = '+s2(LOGITS[i][j])+'</b><br>样本 '+i+' 的第 '+j+' 类分数；正确类是 '+YLAB[i]+'（概率 '+s2(p[YLAB[i]])+'）。';
   return '<b>log_probs['+i+','+j+'] = '+s2(ls[i][j])+'</b><br>= log('+s2(p[j])+')；样本 '+i+' 的正确类取 −log 得 '+s2(-ls[i][YLAB[i]])+'。';}},
 {f:'d',g:'loop',line:70,tag:'批注 · optimizer.zero_grad()（本周最高频 bug）',loc:'第 68-70 行',
  desc:'PyTorch 梯度默认累加，每批反向前必须清零，否则更新混进上一批的梯度。',
  teach:'<div class="tq">为什么每批都要清零？week-04 为什么不用？</div>'
   +'<p>PyTorch 的 <code>.grad</code> 默认<b>累加不覆盖</b>（为梯度累积、多卡等场景设计）。</p>'
   +'<p>调用 <code>loss.backward()</code> 是把新梯度<b>加到</b>现有 .grad 上；如果忘了 <code>zero_grad()</code>，第 2 批 <code>step()</code> 用的其实是 g1 + g2，更新方向就歪了。</p>'
   +'<p>week-04 的 dW1、dW2 是每次 backward 新算的局部变量，天然不会累加，所以没有这一步。</p>',
  draw:function(){return '<div class="vbox"><div class="vrow"><button id="zgbtn" style="font:inherit;font-size:12px;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);cursor:pointer">切到「不清零」看后果</button><span>w = 1.00，g1 = 0.30，g2 = -0.10，lr = 0.50</span></div><div id="zgout"></div></div>';},
  setup:function(){var bd=document.getElementById('bd');if(bd)bd.textContent='切换两种模式：观察 step() 实际用哪个梯度，以及 w 更新到多少。';
    var upd=function(){var g=zgMode==='on'?-0.10:0.20,w=1.00-0.50*g;
      document.getElementById('zgout').innerHTML='<div class="vline">batch1 后 grad = 0.30 → '+(zgMode==='on'?'<b>zero_grad()</b> 清零 → 0.00':'<b>未清零</b> → 仍是 0.30')+'。<br>'
       +'batch2 后 grad = <b>'+s2(g)+'</b> → step 更新 w = 1.00 − 0.50 × '+p2(g)+' = <b>'+s2(w)+'</b>。</div>'
       +'<div class="stage" style="margin-top:6px">'+blk('step 用的梯度',[[g]],zgMode==='on'?C.c3:C.c5)+blk('更新后 w',[[w]],C.c2)+'</div>';};
    var btn=document.getElementById('zgbtn');if(btn)btn.onclick=function(){zgMode=zgMode==='on'?'off':'on';btn.textContent=zgMode==='on'?'切到「不清零」看后果':'切回「清零」正常版';upd();};upd();},
  click:function(){return '清零后 step 用 g2 = -0.10；不清零则用 g1 + g2 = 0.20，权重被上一批梯度带偏。';}},
 {f:'d',g:'loop',line:71,tag:'批注 · loss.backward() = week-04 手写七行',loc:'第 71 行',
  desc:'autograd 沿计算图自动算完所有参数的梯度，写进各参数的 .grad。',
  teach:'<div class="tq">这一行具体替我做了 week-04 的哪几行？</div>'
   +'<p>它一口气替代了 week-04 <code>backward()</code> 里的 <b>7 行</b>：dZ2、dW2、db2、dA1、dZ1、dW1、db1。</p>'
   +'<p>框架从标量 loss 出发，沿计算图逐站套链式法则，把梯度写进 <code>fc1.weight.grad</code>、<code>fc1.bias.grad</code>、<code>fc2.weight.grad</code>、<code>fc2.bias.grad</code>。</p>'
   +'<p>正因为 week-04 亲手推过这 7 行，你现在才能说清 <code>.grad</code> 里装的是什么，而不是把 backward 当成黑盒。</p>',
  draw:function(){var rows=[['dZ2 = (A2−Y)/N','自动（不存为参数 .grad）','(B,10)'],['dW2 = A1.T @ dZ2','fc2.weight.grad','(10,128)'],['db2 = dZ2.sum(0)','fc2.bias.grad','(10,)'],['dA1 = dZ2 @ W2.T','自动（中间梯度）','(B,128)'],['dZ1 = dA1*(Z1>0)','自动（ReLU 闸门）','(B,128)'],['dW1 = X.T @ dZ1','fc1.weight.grad','(128,784)'],['db1 = dZ1.sum(0)','fc1.bias.grad','(128,)']];
   return '<table class="tbl"><tr><th>week-04 手写</th><th>PyTorch 自动落到</th><th>形状</th></tr>'
    +rows.map(function(r,i){return '<tr class="clk" data-k="'+i+'"><td>'+r[0]+'</td><td>'+r[1]+'</td><td>'+r[2]+'</td></tr>';}).join('')+'</table>';},
  setup:function(){var notes=['softmax 与交叉熵约分后的输出层敏感度，作为整条反向链的起点。',
   '权重被所有样本共用：上游激活 A1 转置乘 dZ2，按样本累加。',
   '偏置被所有样本共用：沿样本维求和；因 dZ2 已除 N，不再重复平均。',
   '责任沿 W2 原路回传给隐藏元，少了它第一层收不到梯度。',
   'ReLU 局部导数：Z1 ≤ 0 的神经元当时没参与前向，梯度归零。',
   '与第一层同构，只是上游值换成原始输入 X。',
   '第一层偏置梯度，同样沿样本维求和。'];
   var bd=document.getElementById('bd');if(bd)bd.textContent='点任意一行，看该梯度的因果来源（详见 week-04 代码批注页）。';
   document.querySelectorAll('#bubble tr[data-k]').forEach(function(r){r.onclick=function(){document.getElementById('bd').innerHTML=notes[+r.dataset.k];};});},
  click:function(){return '七行手写梯度 → 一行 loss.backward()；详细因果推导见 week-04/code-walkthrough.html。';}},
 {f:'d',g:'loop',line:72,tag:'批注 · optimizer.step() = W -= lr*dW',loc:'第 72 行',
  desc:'优化器持有 model.parameters() 的引用，按 .grad 原地更新所有参数。',
  teach:'<div class="tq">优化器怎么知道改哪些参数？减号从哪来？</div>'
   +'<p>构造 <code>torch.optim.SGD(model.parameters(), lr=0.1)</code> 时，优化器拿到了所有参数的引用。</p>'
   +'<p><code>step()</code> 读每项的 <code>.grad</code>，原地执行 <code>p -= lr * p.grad</code>。因此不需要 <code>global</code>，也不需要手动写回 W1 / W2。</p>'
   +'<p>梯度指向 <b>loss 增大</b> 的方向，所以要<b>减去</b>它；<code>lr</code> 决定每步走多远。对应 week-04 的 <code>W1 -= lr*dW1</code> 等四行。</p>',
  draw:function(){return '<div class="vbox"><div class="vrow"><span>lr =</span><input id="lrr" type="range" min="0" max="1" step="0.05" value="0.10"><span id="lrv"></span></div><div id="lrout"></div></div>';},
  setup:function(){var bd=document.getElementById('bd');if(bd)bd.textContent='拖动 lr，看同一权重格 w_old = 1.20、grad = 0.40 时更新到多少。';
    var upd=function(){var el=document.getElementById('lrr');if(!el)return;lrVal=+el.value;
      document.getElementById('lrv').innerHTML='<b>'+s2(lrVal)+'</b>';
      document.getElementById('lrout').innerHTML='<div class="vline">w_new = w_old − lr × grad = '+s2(1.20)+' − '+s2(lrVal)+' × '+s2(0.40)+' = <b>'+s2(1.20-lrVal*0.40)+'</b>。</div>'
       +'<div class="stage" style="margin-top:6px">'+blk('w_old',[[1.20]],C.c1)+blk('grad',[[0.40]],C.c5)+AR+blk('w_new',[[1.20-lrVal*0.40]],C.c2)+'</div>';
      bind('bd',ANN[14].click);};
    var el=document.getElementById('lrr');if(el)el.oninput=upd;upd();},
  click:function(){return '当前 lr = '+s2(lrVal)+'：w_new = 1.20 − '+s2(lrVal)+' × 0.40 = '+s2(1.20-lrVal*0.40)+'。<br>减号来自「沿负梯度方向下降」。';}},
 {f:'d',g:'loop',line:76,tag:'批注 · .item() 与按样本数加权',loc:'第 73-79 行',
  desc:'loss.item() 取出 Python 数断开计算图；乘 bs 累加再除总样本数，避免末批权重偏高。',
  teach:'<div class="tq">为什么 loss 要 .item()，还要乘 batch 大小？</div>'
   +'<p><code>loss</code> 是带着计算图的 0 维张量，<code>.item()</code> 把它取成普通 Python 浮点数、断开图引用，累计时才不会一直挂着整批中间量。</p>'
   +'<p>60000 张按 128 切分，最后一批只有 96 张。如果用 <code>sum(loss)/len(loader)</code>，96 张的末批和 128 张的整批权重相同，平均会偏高。</p>'
   +'<p><b>乘 bs 累加再除以总样本数 n</b>，才是真正的样本平均。</p>',
  draw:function(){var bs=[128,128,96],ls=[0.72,0.55,0.60];var num=bs.reduce(function(a,b,i){return a+b*ls[i];},0),den=bs.reduce(function(a,b){return a+b;},0);
   return '<table class="tbl"><tr><th>batch</th><th>样本数 bs</th><th>批平均 loss</th><th>贡献 loss × bs</th></tr>'
    +bs.map(function(b,i){return '<tr class="clk" data-k="'+i+'"><td>'+(i+1)+'</td><td>'+b+'</td><td>'+s2(ls[i])+'</td><td>'+s2(b*ls[i])+'</td></tr>';}).join('')+'</table>'
    +'<div class="vline">按样本加权 = '+s2(num)+' / '+den+' = <b>'+s2(num/den)+'</b>。<br>若按 batch 平均 = '+s2((ls[0]+ls[1]+ls[2])/3)+'（末批被高估）。</div>';},
  setup:function(){var bd=document.getElementById('bd');if(bd)bd.textContent='点行看单批贡献；数值仅为口径演示，非实测。';
    document.querySelectorAll('#bubble tr[data-k]').forEach(function(r){r.onclick=function(){var i=+r.dataset.k;document.getElementById('bd').innerHTML='batch '+(i+1)+'：'+s2([0.72,0.55,0.60][i])+' × '+[128,128,96][i]+' 张 = '+s2([0.72,0.55,0.60][i]*[128,128,96][i])+'；末批只有 96 张。';};});},
  click:function(){return '按样本数加权，让 96 张的末批不会被当作 128 张；.item() 断开计算图。';}},

 {f:'d',g:'eval',line:82,tag:'批注 · @torch.no_grad() 与 model.eval()',loc:'第 82-90 行',
  desc:'eval() 切 dropout / BN 行为，no_grad() 关计算图；评估时两者都用。',
  teach:'<div class="tq">两个开关各管什么，为什么缺一不可？</div>'
   +'<p><b>model.eval()</b> 管的是层的行为：dropout 不再随机置零，BatchNorm 改用训练期累计的均值与方差（week-06 会加这些层）。</p>'
   +'<p><b>torch.no_grad()</b> 管的是计算图：评估不需要反向，关掉后不记录中间量，省内存和时间。</p>'
   +'<p>week-04 的纯 numpy 网络没有 dropout / BN，也没计算图，所以 <code>forward(X)</code> 就能评估；换成 PyTorch 后这两件事要分别关。</p>',
  draw:function(){return '<div class="vbox"><div class="vrow"><button id="evbtn" style="font:inherit;font-size:12px;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);cursor:pointer">切到 train + 有梯度</button><span>点按钮看当前组合的影响</span></div><div id="evout"></div></div>';},
  setup:function(){var bd=document.getElementById('bd');if(bd)bd.textContent='两个开关正交：一个管层行为，一个管计算图。';
    var upd=function(){var e=evalMode==='eval',g=gradMode==='off';
      document.getElementById('evout').innerHTML='<div class="vline">模式：<b>'+evalMode+'</b> + <b>'+(g?'no_grad':'grad')+'</b><br>'
       +'dropout / BN：'+(e?'评估行为（随机置零关闭，用累计统计量）':'训练行为（随机置零，用当前 batch 统计量）')+'<br>'
       +'计算图：'+(g?'不记录，省内存与计算（推荐评估）':'记录中间量，为 backward 做准备')+'</div>';};
    var btn=document.getElementById('evbtn');if(btn)btn.onclick=function(){evalMode=evalMode==='eval'?'train':'eval';gradMode=gradMode==='off'?'on':'off';btn.textContent=evalMode==='eval'?'切到 train + 有梯度':'切回 eval + no_grad';upd();};upd();},
  click:function(){return 'model.eval() 管层行为；torch.no_grad() 管计算图；两者互不替代。';}},
 {f:'d',g:'eval',line:113,tag:'批注 · 主循环与曲线输出',loc:'第 103-120 行',
  desc:'先小数据跑通再上全量；每轮记录 train_loss 与 test_acc，画到 output/week5_curve.png。',
  teach:'<div class="tq">本周的验收标准是什么？</div>'
   +'<p>把 <code>N_TRAIN_USE</code> 先设 5000，几分钟内确认 <b>loss 下降、acc 上升</b>，再改回 60000 跑全量。</p>'
   +'<p>每轮末在测试集上评估，结果写进 <code>output/week5_curve.png</code>（与 week-04 的 <code>output/mlp_curve.png</code> 同位置）。</p>'
   +'<p>本周<b>不强求 &gt;90%</b>（那是 week-06 加正则 / GPU / 保存后的里程碑）。真正的验收核心是能对着上面的组件对照表讲清：每一行 PyTorch 对应 week-04 手写的哪一步。</p>',
  draw:function(){return '<div class="vbox"><div class="vline">趋势示意（<b>非实测数据</b>，真实数值请自行运行脚本）：</div>'
   +'<svg viewBox="0 0 440 130" width="100%" style="margin-top:6px"><line x1="30" y1="12" x2="30" y2="110" stroke="var(--line)" stroke-width="1"/><line x1="30" y1="110" x2="420" y2="110" stroke="var(--line)" stroke-width="1"/>'
   +'<polyline points="38,26 114,50 190,65 266,76 342,84 412,90" fill="none" stroke="var(--c5)" stroke-width="2"/>'
   +'<polyline points="38,105 114,88 190,70 266,56 342,44 412,34" fill="none" stroke="var(--c1)" stroke-width="2"/>'
   +'<text x="40" y="22" font-size="11" fill="var(--c5)">train_loss ↓</text><text x="40" y="124" font-size="11" fill="var(--c1)">test_acc ↑</text>'
   +'<text x="355" y="124" font-size="11" fill="var(--muted-foreground)">epoch</text></svg></div>';},
  setup:function(){var bd=document.getElementById('bd');if(bd)bd.textContent='曲线仅示意方向，不预填实测准确率；跑完后回填 notes.md 进度日志。';},
  click:function(){return '先设 N_TRAIN_USE = 5000 跑通，再改回 60000 跑全量。<br>验收核心是讲清组件对照，而非冲刺 90%。';}},
];
const GROUPS=[['b','ag','autograd 自动求导'],['b','mod','nn.Module 搭 MLP'],['b','cmp','参数量对照'],
              ['d','dl','DataLoader 与形状'],['d','loop','训练循环五步'],['d','eval','评估与曲线']];
let curFile='b',group='ag',cur=0;
function inGroups(){return GROUPS.filter(function(g){return g[0]===curFile;});}
function inAnn(){return ANN.map(function(a,i){return a.f===curFile?i:-1;}).filter(function(i){return i>=0;});}
function inGroup(){return inAnn().filter(function(i){return ANN[i].g===group;});}
function curCodeBody(){return document.getElementById('codebody-'+curFile);}

function markAnnotated(){
  var seen={};
  ANN.forEach(function(a,idx){
    var nums=a.loc.match(/\d+/g)||[];nums.push(String(a.line));
    nums.forEach(function(n){var row=document.querySelector('#codebody-'+a.f+' .cl[data-ln="'+n+'"]');if(!row)return;
      if(!seen[a.f])seen[a.f]={};
      if(!seen[a.f][n])seen[a.f][n]=[];
      seen[a.f][n].push(idx);
      row.classList.add('hasann');row.title='批注：'+a.tag;});
  });
  Object.keys(seen).forEach(function(f){Object.keys(seen[f]).forEach(function(n){
    var row=document.querySelector('#codebody-'+f+' .cl[data-ln="'+n+'"]');
    row.onclick=function(){
      var exact=seen[f][n].filter(function(k){return ANN[k].line===+n;});
      var idx=exact.length?exact[0]:seen[f][n][0];
      curFile=f;group=ANN[idx].g;cur=idx;switchFileUI();render();};});});
}
function drawConn(){
  var svg=document.getElementById('connsvg'),rv=document.querySelector('.review'),row=document.querySelector('#pane-'+curFile+' .cl.cur'),bubble=document.getElementById('bubble'),box=document.getElementById('codebody-'+curFile);
  if(!svg||!rv||!row||!bubble||!box)return;
  var rr=rv.getBoundingClientRect(),rb=row.getBoundingClientRect(),bb=bubble.getBoundingClientRect(),bx=box.getBoundingClientRect();
  var xBub=bb.left-rr.left,xCode=bx.right-rr.left+18,yBub=bb.top+bb.height/2-rr.top;
  var rawY=rb.top+rb.height/2-rr.top,cTop=bx.top-rr.top+14,cBot=bx.bottom-rr.top-14;
  var yCode=Math.max(cTop,Math.min(cBot,rawY)),clamped=(rawY!==yCode),col='var(--accent)';
  var tipX=xCode,baseX=xCode+8,span=xBub-baseX;
  var d='M '+xBub+' '+yBub+' C '+(xBub-span*0.5)+' '+yBub+', '+(baseX+span*0.5)+' '+yCode+', '+baseX+' '+yCode;
  var arrow;
  if(clamped){var dir=rawY<cTop?-1:1,ay=yCode+dir*6;
    arrow='<polygon points="'+(tipX-4)+','+ay+' '+(tipX+3)+','+(ay-dir*4)+' '+(tipX+3)+','+(ay+dir*4)+'" fill="'+col+'" opacity=".85"/>';}
  else{arrow='<polygon points="'+tipX+','+yCode+' '+baseX+','+(yCode-4.5)+' '+baseX+','+(yCode+4.5)+'" fill="'+col+'" opacity=".9"/>';}
  svg.innerHTML='<path d="'+d+'" fill="none" stroke="'+col+'" stroke-width="1.5" opacity=".55" stroke-linecap="round"/>'+arrow+'<circle cx="'+xBub+'" cy="'+yBub+'" r="2.5" fill="'+col+'" opacity=".9"/>';
}
function switchFileUI(){
  document.querySelectorAll('#filerow .fbtn').forEach(function(b){b.classList.toggle('active',b.dataset.f===curFile);});
  ['b','d'].forEach(function(f){document.getElementById('pane-'+f).classList.toggle('off',f!==curFile);});
  var gs=inGroups();
  document.getElementById('tabs').innerHTML=gs.map(function(g){return '<div class="tab'+(g[1]===group?' active':'')+'" data-g="'+g[1]+'">'+g[2]+'</div>';}).join('');
  document.querySelectorAll('#tabs .tab').forEach(function(t){t.onclick=function(){
    group=t.dataset.g;document.querySelectorAll('#tabs .tab').forEach(function(x){x.classList.remove('active');});t.classList.add('active');
    cur=ANN.findIndex(function(a){return a.f===curFile&&a.g===group;});render();};});
}
function render(){
  document.querySelectorAll('.cl').forEach(function(r){r.classList.remove('cur','mark');});
  const a=ANN[cur];
  const row=document.querySelector('#codebody-'+a.f+' .cl[data-ln="'+a.line+'"]');
  if(row){row.classList.add('cur');var ls=a.loc.match(/(\d+)/g);if(ls)ls.forEach(function(n){var r=document.querySelector('#codebody-'+a.f+' .cl[data-ln="'+n+'"]');if(r)r.classList.add('mark');});
    var box=document.getElementById('codebody-'+a.f);
    box.scrollTop=Math.max(0,row.offsetTop-box.offsetHeight/3);}
  document.getElementById('curline-b').textContent=a.f==='b'?a.loc:'—';
  document.getElementById('curline-d').textContent=a.f==='d'?a.loc:'—';
  const g=inGroup(),idx=g.indexOf(cur);
  document.getElementById('pos').textContent='本组第 '+(idx+1)+' / '+g.length+' 条 · 本文件 '+inAnn().length+' 条';
  document.getElementById('bubble').innerHTML='<div class="btag">'+a.tag+'</div><div class="bloc">'+a.loc+'</div><div class="bdesc">'+a.desc+'</div>'+(a.teach?'<div class="teach">'+a.teach+'</div>':'')+a.draw()+'<div class="bdetail" id="bd">点方块格子看计算来源</div>';
  bind('bd',a.click);
  if(a.setup)a.setup();
  drawConn();
}
document.querySelectorAll('#filerow .fbtn').forEach(function(b){b.onclick=function(){
  curFile=b.dataset.f;group=inGroups()[0][1];cur=ANN.findIndex(function(a){return a.f===curFile&&a.g===group;});
  switchFileUI();render();};});
document.getElementById('prev').onclick=function(){var g=inGroup(),i=g.indexOf(cur);cur=g[(i-1+g.length)%g.length];render();};
document.getElementById('next').onclick=function(){var g=inGroup(),i=g.indexOf(cur);cur=g[(i+1)%g.length];render();};
markAnnotated();
switchFileUI();
render();
var _pc=false;
function onScroll2(){if(_pc)return;_pc=true;requestAnimationFrame(function(){_pc=false;drawConn();});}
['codebody-b','codebody-d'].forEach(function(id){var b=document.getElementById(id);if(b)b.addEventListener('scroll',onScroll2,{passive:true});});
window.addEventListener('resize',onScroll2);
</script>
</body>
</html>
'''


def main():
    cb = code_lines(os.path.join(W5, 'b_ex_pytorch_fundamentals.py'), 'b')
    cd = code_lines(os.path.join(W5, 'd_ex_train_loop.py'), 'd')
    out = TEMPLATE.replace('{{CODE_B}}', cb).replace('{{CODE_D}}', cd)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(out)
    print('written:', OUT, 'bytes:', len(out.encode('utf-8')),
          'lines_b:', cb.count('\n') + 1, 'lines_d:', cd.count('\n') + 1)


if __name__ == '__main__':
    main()
