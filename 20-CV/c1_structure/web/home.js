/* web/home.js — 工作台首页：快速解析条 + 四张状态卡 + 待办列表。
   计数纯前端拼装
   （/api/sources/state ＋ /api/sources/ledger），无新端点、无状态落库。 */
var hpicked=[];
var hdrop=document.getElementById('hdrop'), hpick=document.getElementById('hpick');
var hlist=document.getElementById('hlist'), hgo=document.getElementById('hgo');
var hproject=document.getElementById('hproject');
var hmsg=document.getElementById('hmsg');
var items=[], led=[];
var pollT=null, loopT=null, lastFileId=null;
var todoPage=1, todoSize=getListPer();
var pgTodo=bindPager(document.getElementById('todopg'),
  function(d){ todoPage+=d; render(); },
  function(n){ todoSize=n; todoPage=1; render(); });

function say(t,cls){ hmsg.textContent=t; hmsg.className='qmsg'+(cls?' '+cls:''); }
function sayHtml(html,cls){ hmsg.innerHTML=html; hmsg.className='qmsg'+(cls?' '+cls:''); }

/* ---- 快速解析：选文件 → 就地提交（复用 /api/upload 通道） ---- */
var ALLOWED=['png','jpg','jpeg','bmp','webp','tif','tiff','pdf','csv','txt','md'];
hdrop.onclick=function(){ hpick.click(); };
hdrop.ondragover=function(e){e.preventDefault();hdrop.classList.add('on');};
hdrop.ondragleave=function(){hdrop.classList.remove('on');};
hdrop.ondrop=function(e){
  e.preventDefault();hdrop.classList.remove('on');addFiles(e.dataTransfer.files);
};
hpick.onchange=function(){ addFiles(hpick.files); hpick.value=''; };
function addFiles(fs){
  // 一条资料 = 一次运行（单文件）：一次只解析一个文件
  if(!fs||!fs.length) return;
  var f=fs[0];
  var multi=fs.length>1;
  var e=(f.name.split('.').pop()||'').toLowerCase();
  hpicked=[];
  if(ALLOWED.indexOf(e)<0){ say('不支持的格式：'+e+'，请选 pdf / 图片 / csv / txt / md','err'); renderPicked(); return; }
  if(f.size>20*1024*1024){ say('文件超过 20MB，已忽略','err'); renderPicked(); return; }
  hpicked.push(f);
  say((multi?'已选多个文件，本次只解析「'+f.name+'」；':'已选 ')+f.name+'，点击「开始解析」',multi?'warn':'');
  renderPicked();
}
function renderPicked(){
  hlist.hidden=hpicked.length===0;
  hlist.innerHTML=hpicked.map(function(f,i){
    return '<li><span title="'+escHtml(f.name)+'">'+escHtml(f.name)+'</span>'+
      '<span>'+ (f.size/1024).toFixed(0)+' KB</span>'+
      '<button type="button" class="fdel" data-i="'+i+'" title="移除">×</button></li>';
  }).join('');
  hgo.disabled=hpicked.length===0||!hproject.value;
}
hlist.addEventListener('click',function(e){
  var b=e.target.closest?e.target.closest('.fdel'):null;
  if(!b) return;
  hpicked.splice(Number(b.getAttribute('data-i')),1);
  renderPicked();
  if(!hpicked.length) say('未选择文件');
});

hproject.onchange=function(){
  localStorage.setItem('c1_project_id',hproject.value);
  renderPicked();
  say(hproject.value?'已选择项目':'请先选择项目',hproject.value?'':'err');
};
hgo.onclick=function(){
  if(!hproject.value){say('请先选择项目','err');return;}
  hgo.disabled=true; say('正在读取文件…','run');
  Promise.all(hpicked.map(function(f){
    return b64(f).then(function(d){ return {name:f.name,data:d}; });
  })).then(function(files){
    return fetch('/api/upload',{method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({files:files,project_id:Number(hproject.value)})
    }).then(function(r){return r.json();});
  }).then(function(j){
    if(!j.ok) throw new Error(j.error||'提交失败');
    sayHtml('已提交，正在解析…　<a class="linkbtn" href="/parse">查看进度</a>','run');
    pollStatus();
  }).catch(function(e){
    say('提交失败：'+e.message,'err'); hgo.disabled=hpicked.length===0;
  });
};
function pollStatus(){
  fetch('/api/status').then(function(r){return r.json();}).then(function(s){
    if(s.running){ pollT=setTimeout(pollStatus,800); return; }
    clearTimeout(pollT); pollT=null;
    if(s.error){
      sayHtml('解析失败，未生成暂存：'+escHtml(s.error)+
        '　<a class="linkbtn" href="/sources?focus='+encodeURIComponent(s.file_id||lastFileId||'')+'">查看详情</a>','err'); refresh(); return; }
    if(s.ready&&s.file_id){
      lastFileId=s.file_id;
      sayHtml('解析完成，资料 #'+s.file_id+
        '　<a class="linkbtn" href="/sources?focus='+encodeURIComponent(s.file_id)+'">查看资料</a>','ok');
      hpicked=[]; renderPicked(); refresh();
    }
  }).catch(function(){ pollT=setTimeout(pollStatus,1500); });
}

/* ---- 状态卡数字口径 ---- */
function nums(){
  var busy=items.filter(function(t){
    return t.state==='parsing'||t.state==='pending';
  });
  var toExtract=items.filter(function(t){return t.state==='to_extract';});
  var reviewFiles=0, reviewTasks=0, loadTasks=[];
  led.forEach(function(t){
    if(t.file_state==='to_load'){ loadTasks.push(t); return; }
    if(t.file_state==='to_review'&&t.pending_n+t.edited_n>0){
      reviewFiles++; reviewTasks++;
    }
  });
  var failed=items.filter(function(t){return t.state==='failed';});
  return {busy:busy, toExtract:toExtract, reviewFiles:reviewFiles,
    reviewTasks:reviewTasks, loadTasks:loadTasks, failed:failed};
}
function setCard(id,n,zero){
  var num=(typeof n==='number'&&isFinite(n))?n:0;
  document.getElementById('n'+id).textContent=num;
  document.getElementById('card'+id).classList.toggle('zero',!!zero);
}
function renderCards(){
  var v=nums();
  setCard(1, v.busy.length, !v.busy.length);
  setCard(2, v.toExtract.length, !v.toExtract.length);
  setCard(3, v.reviewTasks, !v.reviewFiles);
  setCard(4, v.loadTasks.length, !v.loadTasks.length);
  /* H1：只有 1 个待入库 → 点卡直达该结果的入库节点 */
  var l4=document.getElementById('l4');
  if(v.loadTasks.length===1){
    var task=v.loadTasks[0];
    l4.textContent='立即入库 #'+task.doc_id+' →';
    l4.href='/process?file='+task.doc_id+'&node=load'+(task.extract_result_id?'&result='+task.extract_result_id:'')+'&embed=drawer';
    l4.onclick=function(e){e.preventDefault();openFrameDrawer('入库 · '+task.name,l4.href,{width:'xl'});};
  }else{ l4.textContent='前往入库 →'; l4.href='/rules?tab=results'; l4.onclick=null; }
  return v;
}

/* ---- 待办列表：需要你动手的，新在前，共用分页组件 ---- */
function todoRow(seq,fileId,name,what,act,href,warn){
  return '<tr><td class="seq">'+seq+'</td>'+
    '<td class="mono">#'+fileId+'</td>'+
    '<td class="left"><span class="desc" title="'+escHtml(name)+'">'+escHtml(name||'—')+'</span></td>'+
    '<td class="left'+(warn?' warn':'')+'">'+escHtml(what)+'</td>'+
    '<td><div class="ledger-actions">'+act+'</div></td></tr>';
}
document.getElementById('todorows').addEventListener('click',function(e){
  var link=e.target.closest?e.target.closest('.ledger-actions a'):null;
  if(!link)return;
  var href=link.getAttribute('href')||'';
  if(href.indexOf('/preview?')!==0&&href.indexOf('/process?')!==0)return;
  e.preventDefault();
  openFrameDrawer(link.textContent.trim()+' · '+link.closest('tr').querySelector('.desc').textContent,href,{width:'xl'});
});
function renderTodo(v){
  var rows=[];
  v.toExtract.forEach(function(t){
    rows.push({id:t.id,name:t.name,what:'② 解析完成，待抽取',
      act:'<a class="linkbtn" href="/process?file='+t.id+'&node=extract">执行抽取</a>',
      t:t.created_at});
  });
  led.forEach(function(t){
    if(t.file_state!=='to_review') return;
    var pend=t.pending_n+t.edited_n;
    if(pend>0) rows.push({id:t.doc_id,name:t.name,
      what:'③ 尚有 '+pend+' 条记录待校验',
      act:'<a class="linkbtn" href="/preview?file='+t.doc_id+'&result='+t.extract_result_id+'&view=review">前往校验</a>',
      t:t.created_at});
  });
  v.loadTasks.forEach(function(t){
    rows.push({id:t.doc_id,name:t.name,what:'④ 校验完成，待入库',
      act:'<a class="linkbtn" href="/process?file='+t.doc_id+'&node=load'+(t.extract_result_id?'&result='+t.extract_result_id:'')+'">前往入库</a>',
      t:t.created_at});
  });
  v.busy.forEach(function(t){
    var pending=(t.state==='pending');
    rows.push({id:t.id,name:t.name,what:(pending?'① 待解析':'① 解析中…'),
      act:pending
        ? '<a class="linkbtn" href="/parse?from_source='+t.id+'">前往解析</a>'
        : '<a class="linkbtn" href="/parse">查看进度</a>',
      t:t.created_at});
  });
  v.failed.forEach(function(t){
    rows.push({id:t.id,name:t.name,what:'① 解析失败',
      act:'<a class="linkbtn" href="/sources?focus='+t.id+'">查看详情</a>',t:t.created_at});
  });
  rows.sort(function(a,b){ return (a.t<b.t?1:(a.t>b.t?-1:0)); });
  var info=pageSlice(rows,todoPage,todoSize); todoPage=info.page;
  var tb=document.getElementById('todorows'), table=document.getElementById('todotable');
  var empty=document.getElementById('todoempty');
  empty.hidden=rows.length>0; table.hidden=rows.length===0;
  tb.innerHTML=info.rows.map(function(r,i){
    return todoRow(seqNo(info,i),r.id,r.name,r.what,r.act);
  }).join('');
  pgTodo.render(info);
}
/* ---- 拉数 + 轮询（仅页面可见时，5s） ---- */
function render(){
  var v=renderCards();
  renderTodo(v);
}
function loadProjects(){
  return fetch('/api/projects').then(function(r){return r.json();}).then(function(j){
    var projects=j.items||[],saved=localStorage.getItem('c1_project_id');
    var selected=projects.some(function(p){return String(p.id)===saved;})?saved:
      (projects[0]?String(projects[0].id):'');
    hproject.disabled=!projects.length;
    hproject.innerHTML=projects.map(function(p){
      return '<option value="'+escHtml(p.id)+'">'+escHtml(p.name)+'</option>';
    }).join('')||'<option value="">暂无项目，请先在资料页创建</option>';
    hproject.value=selected;
    if(selected)localStorage.setItem('c1_project_id',selected);else localStorage.removeItem('c1_project_id');
    renderPicked();
    if(!projects.length)say('请先在资料页创建项目','err');
  }).catch(function(){
    hproject.disabled=true;hproject.innerHTML='<option value="">项目加载失败</option>';
    renderPicked();say('项目加载失败，请刷新重试','err');
  });
}
function refresh(){
  Promise.all([
    fetch('/api/sources/state').then(function(r){return r.json();}),
    fetch('/api/sources/ledger').then(function(r){return r.json();})
  ]).then(function(res){
    items=res[0].items||[]; led=res[1].items||[];
    render();
  }).catch(function(e){
    items=[]; led=[];
    render();
    say('平台库不可用：'+e.message,'err');
  });
}

loadProjects();
refresh();
document.addEventListener('visibilitychange',function(){
  if(document.hidden){ clearTimeout(pollT); pollT=null; return; }
  loop();
});
function loop(){
  clearInterval(loopT);
  loopT=setInterval(function(){
    if(!document.hidden&&!hpicked.length) refresh();
  },5000);
}
loop();
