/* web/sources.js — 资料清单：列表/筛选/分页 + 上传登记 + 处理抽屉/删除。
   模型：一条资料包含一份解析产物、多个独立抽取结果与各自入库绑定。 */
var page=1, total=0, q='', kind='', fstate='', size=getListPer(), qTimer=null;
var projectId='';
var itemsCache=[];
var rows=document.getElementById('rows'),empty=document.getElementById('empty');
var pg=bindPager(document.getElementById('pager'),
  function(d){ page+=d; load(); },
  function(n){ size=n; page=1; load(); });

function srcUrl(row){ return '/srcfiles/'+row.id; }

function render(items){
  rows.innerHTML=items.map(function(r,i){
    var st=stateBadge(r.state);
    return '<tr data-id="'+r.id+'">'+
      '<td class="seq">'+((page-1)*size+i+1)+'</td>'+
      '<td class="mono">'+r.id+'</td>'+
      '<td><div class="namecell">'+thumbHtml(r.name,srcUrl(r))+
        '<a class="nm pipe-link" href="'+srcUrl(r)+'?download=1"'+
        ' title="下载原件">'+escHtml(r.name)+'</a></div></td>'+
      '<td>'+escHtml(r.project_name||'—')+'</td>'+
      '<td>'+(KIND_LABEL[r.kind]||escHtml(r.kind))+'</td>'+
      '<td class="num">'+fmtSize(r.size_bytes)+'</td>'+
      '<td>'+st+'</td>'+
      '<td class="num">'+fmtTime(r.created_at)+'</td>'+
      '<td class="col-act" style="white-space:nowrap">'+
        '<button type="button" class="btn mini" data-pipe="'+r.id+
        '" data-name="'+escHtml(r.name)+'" title="查看规则、抽取结果与入库目标">详情</button>'+
        '<button type="button" class="linkbtn danger" data-del="'+r.id+
        '" data-name="'+escHtml(r.name)+'">删除</button>'+
      '</td></tr>';
  }).join('');
  empty.hidden=items.length>0;
  pg.render({page:page,pages:Math.max(1,Math.ceil(total/size)),total:total,per:size});
}
function doSearch(){
  q=document.getElementById('q').value.trim();
  kind=document.getElementById('kind').value;
  fstate=document.getElementById('fstate').value;
  page=1; load();
}
document.getElementById('q').addEventListener('keydown',function(e){
  if(e.key==='Enter'){ e.preventDefault(); clearTimeout(qTimer); doSearch(); }
});
document.getElementById('q').addEventListener('input',function(){
  var v=this.value.trim(); clearTimeout(qTimer);
  qTimer=setTimeout(function(){ q=v; page=1; load(); },300);
});
document.getElementById('kind').onchange=function(){ kind=this.value; page=1; load(); };
document.getElementById('fstate').onchange=function(){ fstate=this.value; page=1; load(); };

function api(method,path,body){
  return fetch(path,{method:method,
    headers:{'Content-Type':'application/json'},
    body:body===undefined?undefined:JSON.stringify(body)})
    .then(function(r){return r.json().then(function(j){return {s:r.status,j:j};});});
}

var projectChoices=[],projectQuery='',projectSorting=false,projectOrderBusy=false,editingProject=null;
function loadProjects(){
  return api('GET','/api/projects').then(function(o){
    projectChoices=Array.isArray(o.j.items)?o.j.items:[];
    if(projectId&&!projectChoices.some(function(p){return String(p.id)===String(projectId);}))projectId='';
    renderProjects();
    load();
  }).catch(function(){load();});
}
function renderProjects(){
  var query=projectQuery.toLowerCase();
  var visible=projectChoices.filter(function(p){return p.name.toLowerCase().indexOf(query)>=0;});
  document.getElementById('projectSortToggle').disabled=projectOrderBusy||!!query;
  document.getElementById('projectSortToggle').setAttribute('aria-pressed',projectSorting?'true':'false');
  document.getElementById('projectSortToggle').textContent=projectSorting?'退出排序':'排序';
  document.getElementById('projectSortBar').hidden=!projectSorting;
  document.getElementById('projectSortDone').disabled=projectOrderBusy;
  document.getElementById('projectSearch').value=projectQuery;
  document.getElementById('projectAllCount').textContent=projectChoices.reduce(function(n,p){return n+Number(p.doc_count||0);},0);
  document.getElementById('projectList').innerHTML=visible.map(function(p){
    var i=projectChoices.indexOf(p),selected=String(p.id)===String(projectId);
    var copy='<span class="project-glyph tone-'+(Number(p.id)%4)+'" aria-hidden="true">'+escHtml(String(p.name||'项').slice(0,1))+'</span>'+
      '<span class="project-copy"><span class="project-name">'+escHtml(p.name)+'</span><small>'+Number(p.doc_count||0)+' 份资料</small></span>';
    return '<div class="project-item'+(selected?' on':'')+'" data-project-id="'+p.id+'">'+
      '<button type="button" class="project-select" data-project-select="'+p.id+'" aria-pressed="'+(selected?'true':'false')+'">'+copy+'</button>'+
      (projectSorting?'<span class="project-order">'+
      '<button type="button" class="project-move" data-project-up="'+p.id+'"'+(i===0||projectOrderBusy?' disabled':'')+' aria-label="上移 '+escHtml(p.name)+'">↑</button>'+
      '<button type="button" class="project-move" data-project-down="'+p.id+'"'+(i===projectChoices.length-1||projectOrderBusy?' disabled':'')+' aria-label="下移 '+escHtml(p.name)+'">↓</button></span>':
      '<span class="project-manage"><button type="button" data-project-edit="'+p.id+'" aria-label="重命名 '+escHtml(p.name)+'" title="重命名">✎</button>'+
      '<button type="button" data-project-delete="'+p.id+'" aria-label="删除 '+escHtml(p.name)+'" title="删除项目"'+(p.is_default?' disabled':'')+'>×</button></span>')+'</div>';
  }).join('')||'<div class="side-empty">'+(projectQuery?'未找到匹配项目':'暂无项目')+'</div>';
  var current=projectChoices.filter(function(p){return String(p.id)===String(projectId);})[0];
  document.getElementById('projectTitle').textContent=current?current.name:'全部资料';
  document.getElementById('projectSummary').textContent=current?(current.doc_count+' 份资料'):(projectChoices.length+' 个项目');
  document.getElementById('upbtn').disabled=!projectId;
  document.getElementById('upbtn').title=current?('上传到「'+current.name+'」'):'请先在左侧选择项目';
  document.getElementById('projectAll').classList.toggle('on',!projectId);
  document.getElementById('projectAll').setAttribute('aria-pressed',!projectId?'true':'false');
}
function selectProject(id){
  projectId=id?String(id):'';
  if(projectId) localStorage.setItem('c1_project_id',projectId);
  else localStorage.removeItem('c1_project_id');
  page=1; renderProjects(); load();
}
document.getElementById('projectAll').onclick=function(){selectProject('');};
document.getElementById('projectSearch').oninput=function(){projectQuery=this.value.trim();projectSorting=false;renderProjects();};
document.getElementById('projectSortToggle').onclick=function(){if(projectOrderBusy||projectQuery)return;projectSorting=!projectSorting;renderProjects();};
document.getElementById('projectSortDone').onclick=function(){projectSorting=false;renderProjects();};
document.getElementById('projectList').addEventListener('click',function(e){
  var select=e.target.closest?e.target.closest('[data-project-select]'):null;
  if(select){
    var id=select.getAttribute('data-project-select');
    selectProject(String(id)===String(projectId)?'':id);
    return;
  }
  var edit=e.target.closest?e.target.closest('[data-project-edit]'):null;
  if(edit){
    editingProject=projectChoices.find(function(p){return p.id===Number(edit.getAttribute('data-project-edit'));});
    if(!editingProject) return;
    var form=document.getElementById('projectCreate');
    document.getElementById('projectFormLabel').textContent='项目名称';
    document.getElementById('projectFormSubmit').textContent='保存';
    document.getElementById('projectName').value=editingProject.name;
    form.hidden=false;document.getElementById('projectName').focus();return;
  }
  var remove=e.target.closest?e.target.closest('[data-project-delete]'):null;
  if(remove){
    var project=projectChoices.find(function(p){return p.id===Number(remove.getAttribute('data-project-delete'));});
    if(!project||project.is_default) return;
    if(!confirm('确认删除项目「'+project.name+'」？\n仅在没有资料和会话时可以删除。')) return;
    api('DELETE','/api/projects/'+project.id).then(function(o){
      if(!o.j.ok){alert('删除失败：'+(o.j.error||'请先清理项目下的资料和会话'));return;}
      if(String(projectId)===String(project.id)) selectProject('');
      else loadProjects();
    }).catch(function(){alert('删除失败：平台库不可用');});
    return;
  }
  var up=e.target.closest?e.target.closest('[data-project-up]'):null;
  var down=e.target.closest?e.target.closest('[data-project-down]'):null;
  if(!up&&!down||projectOrderBusy) return;
  var id=Number((up||down).getAttribute(up?'data-project-up':'data-project-down'));
  var index=projectChoices.findIndex(function(p){return p.id===id;});
  var target=index+(up?-1:1);
  if(index<0||target<0||target>=projectChoices.length) return;
  var next=projectChoices.slice(),row=next.splice(index,1)[0];next.splice(target,0,row);
  projectOrderBusy=true;renderProjects();
  api('PATCH','/api/projects/order',{project_ids:next.map(function(p){return p.id;})}).then(function(o){
    projectOrderBusy=false;
    if(!o.j.ok){renderProjects();alert(o.j.error||'排序保存失败');return;}
    projectChoices=next;renderProjects();
  }).catch(function(){projectOrderBusy=false;renderProjects();alert('排序保存失败：平台库不可用');});
});
function closeProjectCreate(){
  editingProject=null;
  document.getElementById('projectCreate').hidden=true;
  document.getElementById('projectCreateError').textContent='';
  document.getElementById('projectFormLabel').textContent='新项目名称';
  document.getElementById('projectFormSubmit').textContent='创建';
}
document.getElementById('projectAdd').onclick=function(){
  closeProjectCreate();
  document.getElementById('projectCreate').hidden=false;
  document.getElementById('projectName').value='';document.getElementById('projectName').focus();
};
document.getElementById('projectCreateCancel').onclick=closeProjectCreate;
document.getElementById('projectCreate').addEventListener('submit',function(e){
  e.preventDefault();
  var input=document.getElementById('projectName'),name=input.value.trim(),error=document.getElementById('projectCreateError');
  if(!name){error.textContent='请输入项目名称';return;}
  error.textContent='';
  var editingId=editingProject?editingProject.id:null;
  api(editingId?'PATCH':'POST',editingId?'/api/projects/'+editingId:'/api/projects',{name:name}).then(function(o){
    if(!o.j.ok){error.textContent=o.j.error||(editingId?'保存失败':'创建失败');return;}
    closeProjectCreate();
    return api('GET','/api/projects').then(function(r){
      projectChoices=r.j.items||[];
      if(editingId){if(String(projectId)===String(editingId)) renderProjects();else loadProjects();}
      else{projectId=String(o.j.id);projectQuery='';
        localStorage.setItem('c1_project_id',projectId);renderProjects();page=1;load();}
    });
  }).catch(function(){error.textContent='平台库不可用';});
});

rows.addEventListener('click',function(e){
  var pipe=e.target.closest?e.target.closest('[data-pipe]'):null;
  if(pipe){openPipe(Number(pipe.getAttribute('data-pipe')),pipe.getAttribute('data-name'));return;}
  var b=e.target.closest?e.target.closest('[data-del]'):null;
  if(b){
    var id=b.getAttribute('data-del'),name=b.getAttribute('data-name');
    if(!confirm('确认删除「'+name+'」的登记记录及其原件文件？\n已生成的产物不受影响。')) return;
    api('DELETE','/api/sources/'+id).then(function(o){
      if(o.s===409){ alert('不能删除：'+(o.j.error||'正在处理或已入库')); return; }
      if(!o.j.ok){ alert('删除失败：'+(o.j.error||o.s)); return; }
      load();
    }).catch(function(){ alert('删除失败：平台库不可用'); });
    return;
  }
});
function load(){
  var u='/api/sources?page='+page+'&size='+size+'&q='+encodeURIComponent(q)+
    '&kind='+encodeURIComponent(kind)+'&state='+encodeURIComponent(fstate)+
    (projectId?'&project_id='+encodeURIComponent(projectId):'');
  fetch(u).then(function(r){
    if(r.status===503){ document.getElementById('degraded').hidden=false;
      total=0; itemsCache=[]; render([]); return null; }
    document.getElementById('degraded').hidden=true; return r.json();
  }).then(function(j){
    if(!j) return;
    total=j.total||0; itemsCache=j.items||[]; render(itemsCache);
  }).catch(function(){ document.getElementById('degraded').hidden=false; render([]); });
};

/* 上传 = 只登记不解析（不去重，每次新行）；单文件 */
document.getElementById('upbtn').onclick=function(){ document.getElementById('picker').click(); };
document.getElementById('picker').onchange=async function(){
  // 先做数组快照再清空 input：this.files 是 FileList 引用，直接 value='' 会把它清空
  var fs=Array.prototype.slice.call(this.files||[]); this.value='';
  if(!fs.length) return;
  if(!projectId){alert('请先在左侧选择项目');return;}
  var msg=document.getElementById('upmsg');
  msg.hidden=false; msg.textContent='正在登记…';
  var added=0,fail=[];
  for(var i=0;i<fs.length;i++){
    var f=fs[i];
    if(f.size>20*1024*1024){ fail.push(f.name+'（超过 20MB）'); continue; }
    try{
      var res=await fetch('/api/sources',{method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({name:f.name,data:await b64(f),project_id:Number(projectId)})});
      var j=await res.json();
      if(j.ok) added++;
      else fail.push(f.name+'（'+(j.error||res.status)+'）');
    }catch(e){ fail.push(f.name+'（网络错误）'); }
  }
  var parts=[];
  if(added) parts.push('已登记 '+added+' 个');
  if(fail.length) parts.push('失败：'+fail.join('、'));
  msg.innerHTML=(fail.length?'<span class="err">':'<span class="ok">')+
    escHtml(parts.join(' · '))+'</span>';
  page=1; loadProjects();
};

/* ---- 资料详情：规则 → 抽取结果 → 入库目标 ---- */
var pipeData=null,pipeRequest=0;
function resultFields(r){
  var snap=r.rule_snapshot_json||{};
  var schema=snap.output_schema_json||snap.output_schema||snap;
  return ((schema&&schema.fields)||[]).map(function(f){
    return typeof f==='string'?f:(f.name||f.label||f.key||'');
  }).filter(Boolean);
}
function countTag(label,value,tone){
  return '<span class="chain-count'+(tone?' '+tone:'')+'">'+label+' <b>'+escHtml(value||0)+'</b></span>';
}
function chainActions(url,title,width,label,ghost){
  return '<button type="button" class="btn mini'+(ghost?' ghost':'')+'" data-drawer-url="'+escHtml(url)+
    '" data-drawer-title="'+escHtml(title)+'" data-drawer-width="'+width+'">'+escHtml(label)+'</button>';
}
function renderChain(r,p){
  var id=r.extract_result_id||r.id,fields=resultFields(r),load=r.load_binding,counts=r.review_counts||{};
  var rule='<div class="chain-step chain-rule"><div class="chain-kicker">抽取规则</div>'+
    '<div class="chain-title">'+escHtml(r.rule_name||'规则 #'+r.rule_id)+'</div>'+
    '<div class="chain-meta">规则 #'+escHtml(r.rule_id)+'</div>'+
    '<div class="chain-field-label">输出字段 · '+fields.length+'</div>'+
    '<div class="chain-fields">'+(fields.length?fields.map(function(f){return '<span>'+escHtml(f)+'</span>';}).join(''):
      '<span class="chain-muted">未定义输出字段</span>')+'</div>'+
    '<div class="chain-actions">'+chainActions('/process?file='+p.file_id+'&node=extract&result='+id+'&embed=drawer','配置 / 重新抽取','lg','配置规则',true)+'</div></div>';
  var result='<div class="chain-step chain-result"><div class="chain-kicker">抽取结果</div>'+
    '<div class="chain-title">结果 #'+escHtml(id)+'</div>'+
    '<div class="chain-meta">状态 '+escHtml(r.status||'—')+'</div>'+
    '<div class="chain-record-count"><b>'+escHtml(r.record_count||0)+'</b><span>条记录</span></div>'+
    '<div class="chain-counts">'+countTag('已确认',counts.confirmed,'ok')+countTag('已修改',counts.edited,'warn')+
      countTag('已拒绝',counts.rejected,'bad')+countTag('待确认',counts.pending,'')+'</div>'+
    (r.error?'<div class="chain-error">'+escHtml(r.error)+'</div>':'')+
    '<div class="chain-actions">'+chainActions('/preview?file='+p.file_id+'&result='+id+'&embed=drawer','数据预览 · '+r.rule_name,'xl','查看数据')+
      chainActions('/preview?file='+p.file_id+'&result='+id+'&view=review&embed=drawer','数据校验 · '+r.rule_name,'xl','开始校验',true)+'</div></div>';
  var target;
  if(!load){
    target='<div class="chain-step chain-target is-empty"><div class="chain-kicker">入库目标</div>'+
      '<div class="chain-title chain-muted">尚未配置</div><div class="chain-meta">该结果还没有绑定业务表</div>'+
      '<div class="chain-actions">'+chainActions('/process?file='+p.file_id+'&node=load&result='+id+'&embed=drawer','配置入库 · '+r.rule_name,'lg','配置入库')+'</div></div>';
  }else{
    var map=load.field_map_json||load.field_map||{},pairs=Object.keys(map).slice(0,4);
    target='<div class="chain-step chain-target"><div class="chain-kicker">入库目标</div>'+
      '<div class="chain-title mono">'+escHtml(load.target_table||'—')+'</div>'+
      '<div class="chain-meta">'+escHtml(load.datasource_name||load.datasource_code||'—')+' · '+escHtml(load.status||'—')+'</div>'+
      '<div class="chain-map-label">字段映射 · '+Object.keys(map).length+'</div>'+
      '<div class="chain-map">'+(pairs.length?pairs.map(function(f){return '<div><span>'+escHtml(f)+'</span><i>→</i><b>'+escHtml(map[f])+'</b></div>';}).join(''):
        '<span class="chain-muted">未配置字段映射</span>')+'</div>'+
      '<div class="chain-actions">'+chainActions('/process?file='+p.file_id+'&node=load&result='+id+'&embed=drawer','入库配置 · '+r.rule_name,'lg','入库配置',true)+
      chainActions('/dashboard?ds='+encodeURIComponent(load.datasource_id||'')+'&table='+encodeURIComponent(load.target_table||'')+'&file='+p.file_id+'&result='+id+'&embed=drawer','数据看板 · '+load.target_table,'xl','数据看板')+'</div></div>';
  }
  return '<article class="chain-card">'+rule+'<div class="chain-arrow" aria-hidden="true">→</div>'+result+
    '<div class="chain-arrow" aria-hidden="true">→</div>'+target+'</article>';
}
function renderPipe(){
  var p=pipeData||{},list=p.results||[];
  var records=list.reduce(function(n,r){return n+Number(r.record_count||0);},0);
  var bound=list.filter(function(r){return r.load_binding;}).length;
  var confirmed=list.reduce(function(n,r){return n+Number((r.review_counts||{}).confirmed||0);},0);
  var busy=String(p.state||'')==='parsing';
  document.getElementById('pipeBody').innerHTML='<div class="pipe-overview">'+
    '<div class="pipe-doc-icon" aria-hidden="true">DOC</div><div class="pipe-doc-copy"><div class="pipe-doc-name">'+escHtml(p.name||'资料')+'</div>'+
    '<div class="pipe-doc-meta">资料 #'+escHtml(p.file_id)+' · '+stateBadge(p.state)+' · 上传后所有处理记录集中展示</div></div>'+
    '<div class="pipe-metrics"><div><b>'+list.length+'</b><span>抽取规则</span></div><div><b>'+records+'</b><span>抽取记录</span></div>'+
    '<div><b>'+confirmed+'</b><span>已确认</span></div><div><b>'+bound+'</b><span>已绑定表</span></div></div>'+
    '<div class="pipe-overview-actions">'+chainActions('/process?file='+p.file_id+'&node=parse&embed=drawer','解析详情','lg','解析详情',true)+
    '<button type="button" class="btn mini" id="actParse"'+(busy?' disabled':'')+'>'+(busy?'解析中…':'重新解析')+'</button></div></div>'+
    '<div class="pipe-section-head"><div><b>规则到入库链路</b><span>按规则分别展示抽取结果和最终落表，点击操作可在右侧抽屉继续处理。</span></div></div>'+
    (list.length?'<div class="chain-list">'+list.map(function(r){return renderChain(r,p);}).join('')+'</div>':
      '<div class="pipe-empty"><b>还没有抽取结果</b><span>先完成解析，再在抽取页选择规则；结果会在这里形成完整链路。</span>'+
      chainActions('/process?file='+p.file_id+'&node=extract&embed=drawer','前往抽取','lg','前往抽取')+'</div>');
  bindPipeActions(p);
}
function bindPipeActions(p){
  var body=document.getElementById('pipeBody');
  body.onclick=function(e){
    var b=e.target.closest?e.target.closest('[data-drawer-url]'):null;
    if(b){
      var url=b.getAttribute('data-drawer-url');
      closePipe();
      setTimeout(function(){openFrameDrawer(b.getAttribute('data-drawer-title'),url,{width:b.getAttribute('data-drawer-width')||'lg'});},30);
      return;
    }
    if(e.target.closest&&e.target.closest('#actParse'))runParse(p);
  };
}
function runParse(p){
  var test=String(p.state||'')==='loaded';
  if(!confirm(test?'确认重新执行解析？仅生成 test/ 下的新产物；业务数据和已有结果全部保留。':'确认执行解析？将清空该资料已有抽取结果、暂存和回执。'))return;
  var b=document.getElementById('actParse');if(b)b.disabled=true;
  api('POST','/api/sources/'+p.file_id+'/reparse',test?{test_mode:true}:{}).then(function(o){
    if(!(o.s===200&&o.j.ok)){alert('操作失败：'+((o.j&&o.j.error)||o.s));return;}
    load();openPipe(p.file_id,p.name||('资料 '+p.file_id));
  }).catch(function(){alert('操作失败：平台库不可用');if(b)b.disabled=false;});
}
function openPipe(fileId,name){
  var d=document.getElementById('pipe'),request=++pipeRequest;
  document.getElementById('pipeTitle').textContent='资料详情 · '+name;
  document.getElementById('pipeBody').innerHTML='<div class="empty">加载中…</div>';
  if(typeof animDrawerOpen==='function')animDrawerOpen(d);else d.hidden=false;
  fetch('/api/sources/'+fileId+'/pipeline').then(function(r){
    return r.json().then(function(j){return {ok:r.ok,j:j};});
  }).then(function(o){
    if(request!==pipeRequest)return;
    if(!o.ok||!o.j.ok){document.getElementById('pipeBody').innerHTML='<div class="empty">读取失败：'+escHtml((o.j&&o.j.error)||'平台库不可用')+'</div>';return;}
    pipeData=o.j.pipeline||{};pipeData.name=name;renderPipe();
  }).catch(function(){
    if(request===pipeRequest)document.getElementById('pipeBody').innerHTML='<div class="empty">读取失败：平台库不可用</div>';
  });
}
function closePipe(){
  var d=document.getElementById('pipe');
  if(typeof animDrawerClose==='function')animDrawerClose(d);else d.hidden=true;
}
document.getElementById('pipeClose').onclick=closePipe;
document.getElementById('pipe').addEventListener('click',function(e){if(e.target===this)closePipe();});
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!document.getElementById('pipe').hidden)closePipe();});

/* 深链 ?state= 过滤（工作台卡片跳转） */
var qs=new URLSearchParams(location.search);
if(qs.get('state')){ fstate=qs.get('state'); var sel=document.getElementById('fstate'); if(sel) sel.value=fstate; }

bindLightbox();
loadProjects();
