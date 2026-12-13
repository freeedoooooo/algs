# -*- coding: utf-8 -*-
"""把 viz_data.json 内联进自包含 index.html（五个可视化视角）。"""
import os, json
here = os.path.dirname(__file__)
data = json.load(open(os.path.join(here, 'viz_data.json'), encoding='utf-8'))
DATA = json.dumps(data, ensure_ascii=False, separators=(',', ':'))

HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>MNIST 训练过程 · 五个可视化视角</title>
<style>
:root{--bg:#f7f8fa;--card:#fff;--ink:#1f2430;--ink2:#5b6474;--line:#e3e7ee;--accent:#2563eb;--ok:#0f9d58;--err:#d93025;--code:#f2f4f8;--shadow:0 1px 3px rgba(16,24,40,.06),0 6px 20px rgba(16,24,40,.04)}
@media(prefers-color-scheme:dark){:root{--bg:#0f1218;--card:#181d26;--ink:#e6eaf2;--ink2:#9aa6b8;--line:#2b3340;--accent:#6ea8fe;--ok:#5bd6a0;--err:#ff8a80;--code:#111620;--shadow:0 1px 2px rgba(0,0,0,.4)}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.7 -apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif}
.wrap{max-width:1000px;margin:0 auto;padding:0 20px 80px}
header{padding:40px 0 22px;border-bottom:1px solid var(--line);margin-bottom:24px}
.kicker{color:var(--accent);font-weight:600;font-size:13px}h1{font-size:28px;margin:8px 0 6px}.sub{color:var(--ink2);font-size:15px}
.badge{display:inline-block;font-size:12px;padding:3px 10px;border-radius:16px;background:var(--ok);color:#fff;margin-top:10px}
h2{font-size:20px;margin:36px 0 4px;scroll-margin-top:12px}h2 .n{color:var(--accent);margin-right:8px}
.lead{color:var(--ink2);margin:4px 0 14px;font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:14px 0;box-shadow:var(--shadow)}
.cap{color:var(--ink2);font-size:13px;margin:6px 0}
.row{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start}
.btn{font:inherit;font-size:13px;padding:6px 13px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:8px;cursor:pointer}
.btn:hover{border-color:var(--accent);color:var(--accent)}.btn.on{background:var(--accent);color:#fff;border-color:var(--accent)}
input[type=range]{accent-color:var(--accent);width:220px}
.pix{image-rendering:pixelated}
.note{border-left:3px solid var(--accent);background:var(--code);border-radius:0 8px 8px 0;padding:9px 14px;font-size:13px;margin-top:10px}
.back{display:inline-block;margin-top:36px;color:var(--accent);text-decoration:none;font-size:14px}
</style>
</head>
<body>
<div class="wrap">
<header>
<div class="kicker">CV 学习笔记 · 派生可视化（数据来自真实训练）</div>
<h1>MNIST 训练过程 · 五个可视化视角</h1>
<div class="sub">用本地 MNIST 真实训练一个 softmax 回归（784→10），把学到的权重、曲线、混淆矩阵画出来。五个视角各回答一个问题。</div>
<div class="badge" id="badge"></div>
</header>

<h2><span class="n">①</span>输入样本：数据长什么样</h2>
<p class="lead">每张 28×28 手写图展平成 784 维，像素灰度就是输入 X。先看懂模型吃什么。</p>
<div class="card"><div class="row" id="samples"></div><div class="note">从左到右依次是数字 0~9，每类一张（测试集里模型预测正确的样本）。注意手写体千差万别——模型要从这些各不相同的写法里抓住每类的共同特征。</div></div>

<h2><span class="n">②</span>权重模板：模型学到了什么（最本质）</h2>
<p class="lead">W 的第 j 列有 784 个数，reshape 成 28×28 就是一张图——它代表"模型心中数字 j 的样子"。分类时，新图跟哪个模板最像就判成哪类。拖动下面的滑块看模板怎么学出来。</p>
<div class="card">
  <div class="row" style="align-items:center;margin-bottom:10px"><span>轮次 <b id="epLabel">0</b></span><input type="range" id="epSlider" min="0" max="0" step="1"></div>
  <div class="row" id="templates"></div>
  <div class="note"><b>模板怎么来的</b>：W 是 784×10，每一列 784 个数对应一个像素对该类的权重；把这列按原图位置 reshape 成 28×28、拉伸到灰度，就是一张模板。所以"类7模板"= 模型心中"7 长什么样"——亮处是判成 7 的笔画位置。开局 W 随机（噪声），训练把同类图的共同笔画累加进去、差异抵消，字形就显出来。<b>Δ</b>=相对轮0平均每像素改了多少级灰度。分类 = 新图跟哪张模板最像就判成哪类。</div>
</div>

<h2><span class="n">③</span>单图概率演化：一张图经历了什么</h2>
<p class="lead">盯住一张真实测试图，看它 10 类概率随训练轮次怎么变。这里特意挑了一张"模型一开始就认错、后来认对"的图，好让你看到学习过程。</p>
<div class="card">
<div class="row"><canvas id="pickCanvas" width="112" height="112" class="pix" style="image-rendering:pixelated;border:1px solid var(--line)"></canvas>
<div style="flex:1;min-width:260px"><div class="cap">真实类别 <b id="pickLabel"></b> · 点"播放"看概率随轮次变化</div>
<div class="row" style="margin:6px 0"><button class="btn" id="playProb">播放 ▶</button><span>轮次 <b id="probEp">0</b></span></div>
<div id="probBars"></div></div></div>
<div class="note"><b>先认清数据集</b>：MNIST 官方共 70,000 张（训练 60,000 + 测试 10,000）。本实验为了演示快，<b>只从 6 万训练图里抽了 6000 张</b>来训练，测试仍用完整 1 万张。<b>一轮</b>=把训练用的这 6000 张过一遍（每批 128，共 <b>47 个 batch、权重更新 47 次</b>），不是只看这一张；若用完整 6 万张，一轮就是 469 次更新。<b>轮数可自定</b>（本实验 8 轮），太多会过拟合。轮0 时 W 随机、这张图正确类只有 0.109，欠得越多 |dZ|=|p−1| 越大、推力越猛；连推 47 次后轮1 到 0.982，之后推力自动变小、收敛到 0.99。</div>
</div>

<h2><span class="n">④</span>loss / 准确率：整体学得怎么样</h2>
<p class="lead">loss 下降、准确率上升；train 与 test 两条线越接近越健康，明显张开（train 升、test 降）才是过拟合。</p>
<div class="card"><div id="curves"></div></div>

<h2><span class="n">⑤</span>混淆矩阵：在哪些类上犯错</h2>
<p class="lead">横轴=预测、纵轴=真实，格子颜色越亮=数量越多。绿色对角线=分对；红色非对角=分错，亮点就是易混的数字对。</p>
<div class="card"><div class="row"><div id="cm"></div><div id="cmInfo" style="font-size:13px;color:var(--ink2);max-width:280px">点任意格子看详情。</div></div></div>

<a class="back" href="../index.html">← 返回学习笔记首页</a>
</div>
<script>
var D=__DATA__;
function cv(n){var s=document.createElement('span');s.style.display='none';s.style.color='var('+n+')';document.body.appendChild(s);var c=getComputedStyle(s).color;s.remove();return c}
function gray(v){return 'rgb('+v+','+v+','+v+')'}
function drawPix(canvas,pix,n){
  var ctx=canvas.getContext('2d'),cell=canvas.width/n;
  for(var i=0;i<n*n;i++){ctx.fillStyle=gray(Math.round(pix[i]*255));ctx.fillRect((i%n)*cell,Math.floor(i/n)*cell,cell,cell)}
}
// ① 样本
(function(){
  var h='';D.samples.forEach(function(s){
    h+='<div style="text-align:center"><canvas class="pix" width="84" height="84" data-pix="'+s.label+'"></canvas><div class="cap">真实 '+s.label+'</div></div>';
  });
  document.getElementById('samples').innerHTML=h;
  Array.prototype.forEach.call(document.querySelectorAll('[data-pix]'),function(c){
    var s=D.samples[+c.getAttribute('data-pix')];drawPix(c,s.pix,28);
  });
  document.getElementById('badge').textContent='本地真实训练：从 60000 训练图抽 '+D.meta.n_train+' 张 · '+D.meta.epochs+' 轮 · 完整 10000 张测试准确率 '+(D.meta.test_acc*100).toFixed(1)+'%';
})();
// ② 权重模板：固定统一色标（跨轮可比）+ 显示相对轮0的变化量
(function(){
  var eps=D.template_epochs,sl=document.getElementById('epSlider');sl.max=eps.length-1;sl.value=eps.length-1;
  function show(k){
    var ep=eps[k];document.getElementById('epLabel').textContent='第 '+ep+' 轮';
    var arr=D.templates[String(ep)],base=D.templates[String(eps[0])],h='';
    for(var c=0;c<10;c++){
      var diff=0;for(var i=0;i<784;i++)diff+=Math.abs(arr[c][i]-base[c][i]);diff=Math.round(diff/784);
      h+='<div style="text-align:center"><canvas class="pix" width="84" height="84" data-t="'+c+'"></canvas><div class="cap">数字 '+c+(k>0?' <span style="color:var(--accent)">Δ'+diff+'</span>':'')+'</div></div>';
    }
    document.getElementById('templates').innerHTML=h;
    Array.prototype.forEach.call(document.querySelectorAll('[data-t]'),function(cv2){
      var cls=+cv2.getAttribute('data-t'),ctx=cv2.getContext('2d'),cell=84/28,pix=arr[cls].slice();
      // 每张模板独立按 2%~98% 分位拉伸到 0~255，字形对比度拉满（全局色标会让字糊成一片灰）
      var sort=pix.slice().sort(function(a,b){return a-b});
      var lo=sort[Math.floor(784*0.02)],hi=sort[Math.floor(784*0.98)];
      for(var i=0;i<784;i++){
        var g=Math.max(0,Math.min(255,Math.round((pix[i]-lo)/(hi-lo+1e-9)*255)));
        ctx.fillStyle=gray(g);ctx.fillRect((i%28)*cell,Math.floor(i/28)*cell,cell,cell);
      }
    });
  }
  sl.oninput=function(){show(+this.value)};show(eps.length-1);
})();
// ③ 单图概率：正确类概率大数字 + 10类柱状 + 折线轨迹
(function(){
  drawPix(document.getElementById('pickCanvas'),D.pick_pix,28);
  document.getElementById('pickLabel').textContent=D.pick_label;
  var timer=null,k=0,n=D.prob_track.length;
  function show(k){
    document.getElementById('probEp').textContent=k;
    var p=D.prob_track[k],pc=p[D.pick_label];
    var h='<div style="font-size:13px;margin:6px 0">正确类 <b>'+D.pick_label+'</b> 概率 = <b style="color:var(--ok);font-size:18px">'+pc.toFixed(3)+'</b>　模型押注=<b>'+argmax(p)+'</b>'+(argmax(p)===D.pick_label?' ✓':' ✗')+'</div>';
    for(var j=0;j<10;j++){
      var w=Math.round(p[j]*100*3.2);
      h+='<div style="display:flex;align-items:center;gap:6px;margin:2px 0;font-size:12px"><span style="width:14px">'+j+'</span>'+
         '<div style="height:12px;width:'+w+'px;background:'+(j===D.pick_label?'var(--ok)':'var(--accent)')+';border-radius:3px"></div>'+
         '<span>'+p[j].toFixed(3)+'</span></div>';
    }
    // 概率折线轨迹
    h+='<div style="font-size:12px;color:var(--ink2);margin-top:10px">正确类概率轨迹（0→末轮，0~1）：</div>';
    h+='<svg viewBox="0 0 300 90" width="100%" style="margin-top:2px">';
    h+='<text x="26" y="14" text-anchor="end" font-size="10" fill="var(--ink2)">1.0</text>';
    h+='<line x1="30" y1="10" x2="296" y2="10" stroke="var(--line)" stroke-dasharray="3 3"/>';
    h+='<text x="26" y="52" text-anchor="end" font-size="10" fill="var(--ink2)">0.5</text>';
    h+='<line x1="30" y1="48" x2="296" y2="48" stroke="var(--line)" stroke-dasharray="3 3"/>';
    h+='<text x="26" y="86" text-anchor="end" font-size="10" fill="var(--ink2)">0</text>';
    var path=D.prob_track.map(function(pp,i){var x=30+i*(266/(n-1)),y=84-pp[D.pick_label]*74;return (i?'L':'M')+x.toFixed(1)+','+y.toFixed(1)}).join(' ');
    h+='<path d="'+path+'" fill="none" stroke="var(--ok)" stroke-width="2"/>';
    var cx=30+k*(266/(n-1)),cy=84-pc*74;
    h+='<circle cx="'+cx.toFixed(1)+'" cy="'+cy.toFixed(1)+'" r="4" fill="var(--ok)"/></svg>';
    document.getElementById('probBars').innerHTML=h;
  }
  function argmax(p){var m=0;for(var j=1;j<10;j++)if(p[j]>p[m])m=j;return m}
  show(0);
  document.getElementById('playProb').onclick=function(){
    if(timer){clearInterval(timer);timer=null;this.textContent='播放 ▶';return}
    var b=this;b.textContent='暂停';timer=setInterval(function(){k++;if(k>=n){k=0;clearInterval(timer);timer=null;b.textContent='播放 ▶'}show(k)},900);
  };
})();
// ④ 曲线：上下独立子图，刻度与单位分列，图内无覆盖文字
(function(){
  var H=D.hist,W=900,L=72,R=24,T1=16,T2=116,H1=80,H2=80;
  function x(i){return L+i*(W-L-R)/(H.length-1)}
  function path(key,fn){return H.map(function(d,i){return (i?'L':'M')+x(i).toFixed(1)+','+fn(d[key]).toFixed(1)}).join(' ')}
  var maxL=H[0].loss,last=H[H.length-1],gap=(last.train-last.test)*100;
  function yLoss(v){return T1+(1-v/maxL)*H1}
  function yAcc(v){return T2+(1-v)*H2}
  var s='<svg viewBox="0 0 '+W+' 216" width="100%" role="img">';
  // 上：loss 子图。刻度数字右对齐于 x=L-8；单位标签"loss"置于最左、垂直居中
  s+='<text x="'+(L-8)+'" y="'+(T1+6)+'" text-anchor="end" font-size="11" fill="var(--ink2)">'+maxL.toFixed(1)+'</text>';
  s+='<text x="'+(L-8)+'" y="'+(T1+H1+4)+'" text-anchor="end" font-size="11" fill="var(--ink2)">0</text>';
  s+='<text x="6" y="'+(T1+H1/2)+'" font-size="11" fill="var(--err)">loss</text>';
  s+='<line x1="'+L+'" y1="'+(T1+H1)+'" x2="'+(W-R)+'" y2="'+(T1+H1)+'" stroke="var(--line)"/>';
  s+='<path d="'+path('loss',yLoss)+'" fill="none" stroke="var(--err)" stroke-width="2"/>';
  // 下：accuracy 子图。刻度 1.0/0.5/0
  s+='<text x="'+(L-8)+'" y="'+(T2+6)+'" text-anchor="end" font-size="11" fill="var(--ink2)">1.0</text>';
  s+='<text x="'+(L-8)+'" y="'+(T2+H2/2+4)+'" text-anchor="end" font-size="11" fill="var(--ink2)">0.5</text>';
  s+='<text x="'+(L-8)+'" y="'+(T2+H2+4)+'" text-anchor="end" font-size="11" fill="var(--ink2)">0</text>';
  s+='<text x="6" y="'+(T2+H2/2)+'" font-size="11" fill="var(--ink2)">准确率</text>';
  s+='<line x1="'+L+'" y1="'+(T2+H2)+'" x2="'+(W-R)+'" y2="'+(T2+H2)+'" stroke="var(--line)"/>';
  s+='<path d="'+path('train',yAcc)+'" fill="none" stroke="var(--accent)" stroke-width="2"/>';
  s+='<path d="'+path('test',yAcc)+'" fill="none" stroke="var(--ok)" stroke-width="2" stroke-dasharray="5 3"/>';
  s+='<text x="'+(W-R)+'" y="212" text-anchor="end" font-size="12" fill="var(--ink2)">轮次 0→'+(H.length-1)+'</text>';
  s+='</svg>';
  s+='<div class="cap">上图 loss：'+H[0].loss.toFixed(2)+'→'+last.loss.toFixed(2)+'（越低越好）。下图准确率：<span style="color:var(--accent)">蓝实=train</span>，<span style="color:var(--ok)">绿虚=test</span>；末轮 '+(last.train*100).toFixed(1)+'% vs '+(last.test*100).toFixed(1)+'%，差 <b>'+gap.toFixed(1)+' 个百分点</b>。</div>';
  s+='<div class="note">两线几乎重合（差 '+gap.toFixed(1)+'pt）= <b>健康</b>。过拟合是 train 升、test 降、两线张开；线性模型容量小，本就不易过拟合。</div>';
  document.getElementById('curves').innerHTML=s;
})();
// ⑤ 混淆矩阵：上方"预测→"、左侧"真实↓"独立排版，格子区干净
(function(){
  var cm=D.confusion,max=0,rowsum=[];
  cm.forEach(function(r,i){var sm=0;r.forEach(function(v){if(v>max)max=v;sm+=v});rowsum.push(sm)});
  var cell=34;
  var h='<div style="font-size:12px;color:var(--ink2);margin-bottom:4px;text-align:center;padding-left:30px">模型预测的数字 →</div>';
  h+='<div style="display:flex;align-items:center">';
  h+='<div style="writing-mode:vertical-rl;text-orientation:upright;font-size:12px;color:var(--ink2);padding:0 8px;letter-spacing:2px;white-space:nowrap">真实数字↓</div>';
  h+='<div style="display:grid;grid-template-columns:repeat(10,'+cell+'px);gap:2px">';
  for(var j=0;j<10;j++)h+='<div style="text-align:center;color:var(--ink2);font-size:11px;height:16px">'+j+'</div>';
  cm.forEach(function(r,i){
    h+='<div style="display:contents">';
    r.forEach(function(v,j){
      var a=v/max,bg=(i===j?'rgba(15,157,88,':'rgba(217,48,37,')+(0.12+a*0.8)+')';
      h+='<div data-r="'+i+'" data-c="'+j+'" style="position:relative;width:'+cell+'px;height:'+cell+'px;display:flex;align-items:center;justify-content:center;background:'+bg+';border-radius:4px;cursor:pointer;font-size:12px">'+v+'</div>';
    });
    h+='</div>';
  });
  h+='</div></div>';
  h+='<div style="font-size:12px;color:var(--ink2);margin-top:6px;padding-left:30px"><span style="display:inline-block;width:12px;height:12px;background:rgba(15,157,88,.7);border-radius:2px;vertical-align:middle"></span> 绿=分对（对角线）　<span style="display:inline-block;width:12px;height:12px;background:rgba(217,48,37,.7);border-radius:2px;vertical-align:middle"></span> 红=分错（非对角）</div>';
  // 最易混对
  var pairs=[];for(var i=0;i<10;i++)for(var j=0;j<10;j++)if(i!==j&&cm[i][j]>0)pairs.push({i:i,j:j,v:cm[i][j]});
  pairs.sort(function(a,b){return b.v-a.v});
  h+='<div style="font-size:12px;color:var(--ink2);margin-top:8px;padding-left:30px"><b>最易混淆三对</b>（真实→预测）：'+pairs.slice(0,3).map(function(p){return p.i+'→'+p.j+'（'+p.v+'张）'}).join('　')+'</div>';
  document.getElementById('cm').innerHTML=h;
  function info(r,c){
    var v=cm[r][c],pct=(v/rowsum[r]*100).toFixed(1);
    if(r===c)return '真实 <b>'+r+'</b> → 预测 <b>'+c+'</b>：<b>'+v+'</b> 张（该类 '+pct+'%）——<span style="color:var(--ok)">分对了</span>。对角线越亮，这个类学得越好。';
    return '真实 <b>'+r+'</b> → 被误判成 <b>'+c+'</b>：<b>'+v+'</b> 张（该类 '+pct+'%）——<span style="color:var(--err)">分错了</span>。这两个数字长得像，模型把它们搞混了。';
  }
  document.getElementById('cmInfo').innerHTML='<b>怎么读</b>：找真实数字那一行，看颜色落在哪一列。落在<b>绿色对角线</b>=分对，落在<b>红色格</b>=分错。点任意格子看具体数字。';
  Array.prototype.forEach.call(document.querySelectorAll('#cm [data-r]'),function(el){
    el.onclick=function(){document.getElementById('cmInfo').innerHTML=info(+this.getAttribute('data-r'),+this.getAttribute('data-c'))};
  });
})();
</script>
</body>
</html>
'''
open(os.path.join(here, 'index.html'), 'w', encoding='utf-8').write(HTML.replace('__DATA__', DATA))
print('index.html bytes', os.path.getsize(os.path.join(here, 'index.html')))
