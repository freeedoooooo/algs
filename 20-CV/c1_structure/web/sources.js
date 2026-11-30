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
      '<td class="col-act"><div class="ledger-actions">'+
        '<button type="button" class="btn mini" data-pipe="'+r.id+
        '" data-name="'+escHtml(r.name)+'" title="查看抽取规则、结果与入库目标">查看</button>'+
        '<button type="button" class="btn ghost mini" data-process="'+r.id+
        '" data-name="'+escHtml(r.name)+'">处理</button>'+
        '<button type="button" class="linkbtn danger" data-del="'+r.id+
        '" data-name="'+escHtml(r.name)+'"'+
        (['parsing','loading','loaded'].indexOf(r.state)>=0?' disabled title="处理中或已入库的资料不可删除"':'')+'>删除</button>'+
      '</div></td></tr>';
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
  var process=e.target.closest?e.target.closest('[data-process]'):null;
  if(process){openProcess(Number(process.getAttribute('data-process')),process.getAttribute('data-name'));return;}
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

/* ---- 资料查看：解析参数 + 每规则的配置、结果与入库映射 ---- */
var pipeData=null,pipeRequest=0,pipeFileId=null,pipeName='';
function resultFields(r){
  var snap=r.rule_snapshot_json||{};
  var schema=snap.output_schema_json||snap.output_schema||snap;
  return ((schema&&schema.fields)||[]).map(function(f){
    return typeof f==='string'?f:(f.name||f.label||f.key||'');
  }).filter(Boolean);
}
function pipeAction(url,title,width,label,ghost){
  return '<button type="button" class="btn mini'+(ghost?' ghost':'')+'" data-drawer-url="'+escHtml(url)+
    '" data-drawer-title="'+escHtml(title)+'" data-drawer-width="'+width+'">'+escHtml(label)+'</button>';
}
function pipeCount(label,value,tone){
  return '<span class="pipe-count'+(tone?' '+tone:'')+'">'+label+' <b>'+escHtml(value||0)+'</b></span>';
}
function pipeValue(p,params){
  var v=params&&Object.prototype.hasOwnProperty.call(params,p.key)?params[p.key]:(p.value!==undefined?p.value:p.default);
  if(p.key==='page'&&(v===undefined||v===null||v===''||String(v).toLowerCase()==='all'))return '全部页';
  if(v===undefined||v===null||v==='') return '—';
  if(typeof v==='boolean') return v?'是':'否';
  if(Array.isArray(v)) return v.join('、')||'—';
  if(typeof v==='object') return JSON.stringify(v);
  var opts=p.options||p.choices||[];
  var match=opts.filter(function(o){return String(typeof o==='object'?o.value:o)===String(v);})[0];
  return match&&typeof match==='object'?(match.label||match.value):String(v);
}
function pipeStages(state){
  var rank={pending:0,parsing:1,to_extract:2,to_review:3,to_load:4,loading:5,loaded:6}[state];
  return [['parse','解析',1],['extract','抽取',2],['review','校验',3],['load','入库',4]].map(function(n){
    var cls=rank==null?'':(state==='failed'?'fail':((state==='pending'||state==='parsing')&&n[0]==='parse'?'doing':(rank>n[2]?'done':(rank===n[2]?'doing':''))));
    return '<div class="pipe-stage '+cls+'"><span class="pipe-stage-dot"></span><b>'+n[1]+'</b></div>';
  }).join('');
}
function renderParse(p){
  var params=p.parse_params||{},schema=p.parse_schema||[],id=p.file_id||pipeFileId;
  var fields=schema.filter(function(s){return !s.hidden;}).map(function(s){
    var value=pipeValue(s,params);
    return '<div class="pipe-param"><dt>'+escHtml(s.label||s.key)+'</dt><dd title="'+escHtml(value)+'">'+escHtml(value)+'</dd></div>';
  }).join('')||'<div class="pipe-muted">暂无解析参数</div>';
  var artifacts=p.parse_artifacts||[];
  var links=artifacts.map(function(name){
    return '<a class="btn mini ghost" target="_blank" rel="noopener" href="/files/'+id+'/'+
      String(name).split('/').map(encodeURIComponent).join('/')+'">'+escHtml(name.replace(/\.html$/,'').replace(/\.json$/,''))+'</a>';
  }).join(' ');
  return '<section class="pipe-card pipe-parse"><div class="pipe-card-head"><div><span class="pipe-kicker">01 · 解析</span>'+
    '<h3>解析参数与产物</h3></div><div class="pipe-actions">'+links+
    pipeAction('/process?file='+id+'&node=parse&embed=drawer','解析详情','lg','配置 / 重新解析',true)+'</div></div>'+
    '<dl class="pipe-params">'+fields+'</dl></section>';
}
function renderChain(r,p){
  var id=r.extract_result_id||r.id,fileId=p.file_id||pipeFileId,fields=resultFields(r);
  var load=r.load_binding,counts=r.review_counts||{},map=load&&(load.field_map_json||load.field_map||{});
  var pairs=load?Object.keys(map).map(function(k){
    return '<div class="pipe-map-row"><span title="'+escHtml(k)+'">'+escHtml(k)+'</span><i>→</i><b title="'+escHtml(map[k])+'">'+escHtml(map[k])+'</b></div>';
  }).join(''):'';
  var ruleSpec=r.rule_snapshot_json&&(r.rule_snapshot_json.extraction_spec_json||r.rule_snapshot_json.extraction_spec);
  var actions='';
  if(p.state!=='loaded'&&r.status!=='running')
    actions+=pipeAction('/process?file='+fileId+'&node=extract&result='+id+'&embed=drawer','配置 / 重新抽取','lg','配置规则',true);
  actions+=pipeAction('/preview?file='+fileId+'&result='+id+'&embed=drawer',r.status==='failed'?'抽取错误 · '+r.rule_name:'数据预览 · '+r.rule_name,'xl',r.status==='failed'?'查看错误':'查看数据');
  if(r.status==='ready'&&p.state!=='loaded')
    actions+=pipeAction('/preview?file='+fileId+'&result='+id+'&view=review&embed=drawer','数据校验 · '+r.rule_name,'xl','开始校验',true);
  var loadActions=r.status==='ready'?pipeAction('/process?file='+fileId+'&node=load&result='+id+'&embed=drawer','入库配置 · '+r.rule_name,'lg',load?'入库配置':'配置入库',true):'';
  return '<article class="pipe-card pipe-result-card"><div class="pipe-card-head"><div><span class="pipe-kicker">抽取结果 #'+escHtml(id)+'</span>'+
    '<h3>'+escHtml(r.rule_name||'规则 #'+r.rule_id)+'</h3></div><div class="pipe-actions">'+actions+
    '</div></div><div class="pipe-result-grid">'+
    '<section class="pipe-detail"><h4>抽取规则</h4><div class="pipe-kv"><span>规则 ID</span><b>'+escHtml(r.rule_id)+'</b></div>'+
      '<div class="pipe-kv"><span>输出字段</span><b>'+fields.length+'</b></div>'+
      '<div class="pipe-tags">'+(fields.length?fields.map(function(f){return '<span title="'+escHtml(f)+'">'+escHtml(f)+'</span>';}).join(''):'<span class="pipe-muted">未定义输出字段</span>')+'</div>'+
      (ruleSpec?'<details class="pipe-spec"><summary>查看规则定义</summary><pre>'+escHtml(JSON.stringify(ruleSpec,null,2))+'</pre></details>':'')+
    '</section>'+
    '<section class="pipe-detail"><h4>抽取与校验结果</h4><div class="pipe-result-number"><b>'+escHtml(r.record_count||0)+'</b><span>条记录</span>'+
      '<span class="badge '+(r.status==='failed'?'red':'blue')+'">'+escHtml(r.status==='failed'?'抽取失败':(r.status==='running'?'抽取中':'已抽取'))+'</span></div>'+
      '<div class="pipe-counts">'+pipeCount('已确认',counts.confirmed,'ok')+pipeCount('已修改',counts.edited,'warn')+
      pipeCount('已拒绝',counts.rejected,'bad')+pipeCount('待确认',counts.pending,'')+'</div>'+
      (r.error?'<div class="pipe-error">'+escHtml(r.error)+'</div>':'')+
    '</section>'+
    '<section class="pipe-detail"><h4>入库目标</h4>'+(load?
      '<div class="pipe-kv"><span>业务库</span><b title="'+escHtml(load.datasource_name||load.datasource_code||'—')+'">'+escHtml(load.datasource_name||load.datasource_code||'—')+'</b></div>'+
      '<div class="pipe-kv"><span>目标表</span><b class="mono" title="'+escHtml(load.target_table||'—')+'">'+escHtml(load.table_code||load.target_table||'—')+'</b></div>'+
      '<div class="pipe-kv"><span>写入方式</span><b>'+escHtml(modeLabel(load.write_mode))+'</b></div>'+
      '<div class="pipe-kv"><span>绑定状态</span><b>'+escHtml(load.status||'—')+'</b></div>'+
      '<div class="pipe-map-label">字段映射 · '+Object.keys(map).length+'</div><div class="pipe-map">'+(pairs||'<span class="pipe-muted">未配置字段映射</span>')+'</div>'+
      '<div class="pipe-actions">'+loadActions+
      pipeAction('/dashboard?ds='+encodeURIComponent(load.datasource_id||'')+'&table='+encodeURIComponent(load.target_table||'')+(load.table_code?'&lt='+encodeURIComponent(load.table_code):'')+'&file='+fileId+'&result='+id+'&embed=drawer','数据看板 · '+load.target_table,'xl','数据看板')+'</div>':
      '<div class="pipe-target-empty">'+(r.status==='ready'?'尚未绑定业务表':(r.status==='running'?'抽取完成后可配置入库':'请先成功抽取'))+'</div><div class="pipe-actions">'+loadActions+'</div>')+
    '</section></div></article>';
}
function renderPipe(){
  var p=pipeData||{},list=p.results||[];
  var records=list.reduce(function(n,r){return n+Number(r.record_count||0);},0);
  var bound=list.filter(function(r){return r.load_binding;}).length;
  var confirmed=list.reduce(function(n,r){return n+Number((r.review_counts||{}).confirmed||0);},0);
  document.getElementById('pipeBody').innerHTML='<div class="pipe-overview"><div class="pipe-doc-icon" aria-hidden="true">DOC</div>'+
    '<div class="pipe-doc-copy"><div class="pipe-doc-name">'+escHtml(p.name||'资料')+'</div><div class="pipe-doc-meta">资料 #'+escHtml(p.file_id)+' · '+stateBadge(p.state)+'</div></div>'+
    '<div class="pipe-metrics"><div><b>'+list.length+'</b><span>抽取规则</span></div><div><b>'+records+'</b><span>抽取记录</span></div>'+
    '<div><b>'+confirmed+'</b><span>已确认</span></div><div><b>'+bound+'</b><span>已绑定表</span></div></div></div>'+
    '<div class="pipe-flow">'+pipeStages(p.state)+'</div>'+renderParse(p)+
    '<div class="pipe-section-head"><b>规则与结果</b><span>每条规则独立展示参数、校验进度与落表映射。</span></div>'+
    (list.length?'<div class="pipe-results">'+list.map(function(r){return renderChain(r,p);}).join('')+'</div>':
      '<div class="pipe-empty"><b>还没有抽取结果</b><span>完成解析后选择抽取规则。</span>'+
      pipeAction('/process?file='+p.file_id+'&node=extract&embed=drawer','前往抽取','lg','前往抽取')+'</div>');
  bindPipeActions();
}
function bindPipeActions(){
  var body=document.getElementById('pipeBody');
  body.onclick=function(e){
    var b=e.target.closest?e.target.closest('[data-drawer-url]'):null;
    if(b){
      var url=b.getAttribute('data-drawer-url');
      closePipe();
      setTimeout(function(){openFrameDrawer(b.getAttribute('data-drawer-title'),url,{width:b.getAttribute('data-drawer-width')||'lg'});},270);
    }
  };
}
function openProcess(fileId,name){
  openFrameDrawer('处理 · '+name,'/process?file='+fileId+'&embed=drawer',{width:'xl'});
}
function openPipe(fileId,name){
  var d=document.getElementById('pipe'),request=++pipeRequest;
  pipeFileId=fileId;pipeName=name;
  document.getElementById('pipeTitle').textContent='查看 · '+name;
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
  pipeRequest++;
  var d=document.getElementById('pipe');
  if(typeof animDrawerClose==='function')animDrawerClose(d);else d.hidden=true;
}
document.getElementById('pipeClose').onclick=closePipe;
document.getElementById('pipeProcess').onclick=function(){
  var id=pipeFileId,name=pipeName;
  closePipe();
  setTimeout(function(){if(id)openProcess(id,name);},270);
};
document.getElementById('pipe').addEventListener('click',function(e){if(e.target===this)closePipe();});
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!document.getElementById('pipe').hidden)closePipe();});

/* 深链：工作台按状态过滤；结果台账定位资料并直接打开查看抽屉 */
var qs=new URLSearchParams(location.search);
if(qs.get('state')){ fstate=qs.get('state'); var sel=document.getElementById('fstate'); if(sel) sel.value=fstate; }
var focusId=qs.get('focus');
if(focusId){
  fetch('/api/sources/'+encodeURIComponent(focusId)).then(function(r){
    if(!r.ok)throw new Error('资料不存在');return r.json();
  }).then(function(j){
    if(j.ok&&j.file)openPipe(j.file.id,j.file.name);
  }).catch(function(e){
    document.getElementById('pipeTitle').textContent='查看资料';
    document.getElementById('pipeBody').innerHTML='<div class="empty">'+escHtml(e.message)+'</div>';
    var d=document.getElementById('pipe');if(typeof animDrawerOpen==='function')animDrawerOpen(d);else d.hidden=false;
  });
}

bindLightbox();
loadProjects();
