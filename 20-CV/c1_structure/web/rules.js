/* web/rules.js — 抽取结果入库工作台与可复用目标表配置。 */
var dss=[],maps=[],bindings=[],ledger=[],cols=[];
var curDs=null,editDs=null,ltLocked=false,mapReadonly=false;
var mapPage=1,mapSize=getListPer(),workPage=1,workSize=getListPer();
var loadRequest=0;
var pgMap=bindPager(document.getElementById('mappager'),function(d){mapPage+=d;renderMaps();},function(n){mapSize=n;mapPage=1;renderMaps();});
var pgWork=bindPager(document.getElementById('workpager'),function(d){workPage+=d;renderWork();},function(n){workSize=n;workPage=1;renderWork();});
var dds=document.getElementById('dds'),dmap=document.getElementById('dmap');
function api(method,url,body){
  var opt={method:method,headers:{}};
  if(body!==undefined){opt.headers['Content-Type']='application/json';opt.body=JSON.stringify(body);}
  return fetch(url,opt).then(function(r){return r.json().catch(function(){return {};}).then(function(j){
    if(!r.ok||j.ok===false)throw new Error(j.error||j.message||('HTTP '+r.status));return j;
  });});
}
function showOk(msg){var b=document.getElementById('ok');b.textContent=msg;b.hidden=false;document.getElementById('err').hidden=true;}
function showErr(msg){var b=document.getElementById('err');b.textContent=msg;b.hidden=false;document.getElementById('ok').hidden=true;}
function dsById(id){return dss.filter(function(d){return d.id===id;})[0]||null;}
function ltById(id){return maps.filter(function(t){return t.id===id;})[0]||null;}
function bindingOf(resultId){return bindings.filter(function(b){return b.extract_result_id===resultId;})[0]||null;}
function fieldMapOf(b){return b&&(b.field_map_json||b.field_map)||{};}
function businessKeysOf(b){return b&&(b.business_keys_json||b.business_keys)||[];}
function gateOf(r){return {records_n:r.records_n||0,pending:r.pending_n||0,edited:r.edited_n||0,confirmed:r.confirmed_n||0,rejected:r.rejected_n||0};}
function gatePassed(r){return r.records_n>0&&!r.rejected_n&&!(r.pending_n+r.edited_n);}
function resultUrl(r,page){return '/'+page+'?file='+encodeURIComponent(r.doc_id)+'&result='+encodeURIComponent(r.extract_result_id)+(page==='process'?'&node=load':'')+'&embed=drawer';}
function workStatus(r,b){
  if(b)return {label:{pending:'待确认',confirmed:'待执行',running:'入库中',ready:'已入库',failed:'入库失败'}[b.status]||b.status,cls:b.status};
  return gatePassed(r)?{label:'待配置入库',cls:'pending'}:{label:'待校验',cls:'review'};
}
function workButton(label,title,attrs,primary){
  return '<button type="button" class="btn mini'+(primary?'':' ghost')+'" title="'+escHtml(title)+'" '+attrs+'>'+label+'</button>';
}
function workLink(label,title,url,primary){
  return '<a class="btn mini'+(primary?'':' ghost')+'" title="'+escHtml(title)+'" data-drawer-title="'+escHtml(title)+'" href="'+url+'">'+label+'</a>';
}
function workActions(r,b){
  var rid=r.extract_result_id,status=b&&b.status,url=resultUrl(r,'process');
  if(status==='running'||status==='confirmed')
    return workLink(status==='confirmed'?'执行':'进度','执行入库 · 结果 #'+rid,url,true)+workButton('回执','入库回执与隔离记录','data-receipt="'+rid+'"');
  if(status==='ready')
    return workLink('查看','查看抽取数据 · 结果 #'+rid,resultUrl(r,'preview'),true)+workButton('回执','入库回执与隔离记录','data-receipt="'+rid+'"');
  if(status==='failed')
    return workButton('重试','重新规划入库 · 结果 #'+rid,'data-retry="'+rid+'"',true)+workButton('回执','入库回执与隔离记录','data-receipt="'+rid+'"');
  if(!gatePassed(r))
    return workLink('查看','查看抽取数据 · 结果 #'+rid,resultUrl(r,'preview'),true)+workLink('校验','校验抽取数据 · 结果 #'+rid,resultUrl(r,'preview')+'&view=review',true);
  return workLink('查看','查看抽取数据 · 结果 #'+rid,resultUrl(r,'preview'),true)+workButton(b?'继续':'配置',(b?'继续配置入库':'配置入库')+' · 结果 #'+rid,'data-configure="'+rid+'"',true);
}
function renderWork(){
  var rows=ledger.slice().sort(function(a,b){return b.extract_result_id-a.extract_result_id;});
  var info=pageSlice(rows,workPage,workSize);workPage=info.page;
  document.getElementById('worktable').hidden=!rows.length;
  document.getElementById('workempty').hidden=rows.length>0;
  document.getElementById('workcount').textContent='共 '+rows.length+' 条';
  document.getElementById('workrows').innerHTML=info.rows.map(function(r,i){
    var b=bindingOf(r.extract_result_id),st=workStatus(r,b),gate=gateOf(r);
    var ruleName=(r.rule&&r.rule.name)||('抽取规则 #'+r.rule_id);
    var ruleTitle='抽取规则 #'+r.rule_id+' · '+ruleName;
    var target=b?(b.table_code||b.target_table):'未配置';
    var gateTitle=gate.rejected_n?'已拒绝 '+gate.rejected_n+' 条':'待确认 '+(gate.pending+gate.edited)+' 条';
    return '<tr><td class="seq">'+seqNo(info,i)+'</td>'+
      '<td class="left work-doc" title="#'+r.doc_id+' · '+escHtml(r.name||'—')+'"><a class="linkbtn" href="/sources?focus='+encodeURIComponent(r.doc_id)+'">#'+r.doc_id+' · '+escHtml(r.name||'—')+'</a></td>'+
      '<td class="left work-rule" title="'+escHtml(ruleTitle)+'"><a class="linkbtn" href="/extract?rule='+encodeURIComponent(r.rule_id)+'">'+escHtml(ruleTitle)+'</a></td>'+
      '<td class="mono">'+r.extract_result_id+'</td>'+
      '<td class="num" title="'+gateTitle+'">'+gate.records_n+(gate.rejected_n?'<span class="cell-meta"> / 拒 '+gate.rejected_n+'</span>':(gate.pending+gate.edited?'<span class="cell-meta"> · 待 '+(gate.pending+gate.edited)+'</span>':''))+'</td>'+
      '<td class="left work-target" title="'+escHtml(b?(b.datasource_code+' · '+b.target_table):'尚未配置目标表')+'">'+escHtml(target)+'</td>'+
      '<td title="'+escHtml(b?('业务键：'+businessKeysOf(b).join('、')):'尚未配置写入方式')+'">'+(b?escHtml(modeLabel(b.write_mode)):'—')+'</td>'+
      '<td><span class="wstatus '+st.cls+'">'+escHtml(st.label)+'</span></td>'+
      '<td class="col-act"><div class="ledger-actions">'+workActions(r,b)+'</div></td></tr>';
  }).join('');pgWork.render(info);
}
function openWorkWizard(r,b){
  if(b&&b.status==='failed'&&!confirm('修改失败绑定会清空该绑定在平台侧的旧回执和隔离记录；已经写入业务数据库的数据不会回滚。继续重新规划吗？'))return;
  try{
    openLoadWizard({fileId:r.doc_id,extractResultId:r.extract_result_id,result:{load_binding:b},gate:gateOf(r),
      onDone:function(){loadAll(true);}});
  }catch(e){showErr(e.message);}
}
document.getElementById('workrows').addEventListener('click',function(e){
  var t=e.target,link=t.closest?t.closest('.ledger-actions a'):null;
  if(link){
    var href=link.getAttribute('href')||'';
    if(href.indexOf('/preview?')===0||href.indexOf('/process?')===0){
      e.preventDefault();openFrameDrawer(link.getAttribute('data-drawer-title')||link.textContent.trim(),href,{width:'xl'});return;
    }
  }
  var configure=t.closest?t.closest('[data-configure]'):null;
  var retry=t.closest?t.closest('[data-retry]'):null;
  var receipt=t.closest?t.closest('[data-receipt]'):null;
  var target=configure||retry||receipt;if(!target)return;
  var id=Number(target.getAttribute(configure?'data-configure':retry?'data-retry':'data-receipt'));
  var r=ledger.filter(function(x){return x.extract_result_id===id;})[0];if(!r)return;
  if(receipt)openReceiptDrawer(r.doc_id,id);else openWorkWizard(r,bindingOf(id));
});
function renderDs(){
  document.getElementById('dslist').innerHTML=dss.map(function(d,i){
    return '<div class="dsitem'+(d.id===curDs?' active':'')+'" data-ds="'+d.id+'">'+
      '<div class="dsmain"><b>'+(i+1)+'. '+escHtml(d.name)+'</b><span class="badge">'+d.table_count+' 业务表</span></div>'+
      '<div class="dsmeta mono">'+escHtml('ID '+d.id+' · '+d.code+' · '+d.host+':'+d.port+'/'+d.db_name)+'</div>'+
      '<div class="dsops"><button type="button" class="linkbtn" data-test="'+d.id+'">测试</button>'+
      '<button type="button" class="linkbtn" data-editds="'+d.id+'">编辑</button>'+
      '<button type="button" class="linkbtn danger" data-delds="'+d.id+'" data-name="'+escHtml(d.name)+'">删除</button></div></div>';
  }).join('');document.getElementById('dsempty').hidden=dss.length>0;
}
function renderMaps(){
  var d=dsById(curDs);document.getElementById('newmap').disabled=!d;
  var list=d?maps.filter(function(m){return m.datasource_code===d.code;}):[],info=pageSlice(list,mapPage,mapSize);mapPage=info.page;
  document.getElementById('mapnone').hidden=!!d;document.getElementById('maptable').hidden=!d||!list.length;
  document.getElementById('mapempty').hidden=!d||list.length>0;
  document.getElementById('maprows').innerHTML=info.rows.map(function(m,i){
    var dashboard='/dashboard?ds='+encodeURIComponent(m.datasource_id)+'&table='+encodeURIComponent(m.target_table)+'&lt='+encodeURIComponent(m.code)+'&embed=drawer';
    return '<tr><td class="seq">'+seqNo(info,i)+'</td><td class="mono">'+m.id+'</td>'+
      '<td class="left"><button type="button" class="linkbtn" data-dashboard="'+escHtml(dashboard)+'" data-dashboard-title="'+escHtml(m.target_table)+'">'+escHtml(m.target_table)+'</button></td>'+
      '<td class="left mono">'+escHtml(m.code)+'</td>'+
      '<td class="num">'+(m.fields||[]).length+'</td><td class="num">'+bindings.filter(function(b){return b.table_code===m.code;}).length+'</td>'+
      '<td class="col-act"><div class="ledger-actions"><button type="button" class="btn mini" data-viewmap="'+m.id+'">查看</button>'+
      '<button type="button" class="linkbtn danger" data-delmap="'+m.id+'" data-name="'+escHtml(m.target_table)+'">删除</button></div></td></tr>';
  }).join('');pgMap.render(info);
}
function loadAll(keepSel){
  var request=++loadRequest;
  return Promise.all([
    api('GET','/api/load/datasources'),api('GET','/api/load/tables'),
    api('GET','/api/load/bindings'),api('GET','/api/sources/ledger')]).then(function(res){
      if(request!==loadRequest)return;
      dss=res[0].items||[];maps=res[1].items||[];bindings=res[2].items||[];ledger=res[3].items||[];
      if(!keepSel||!dsById(curDs))curDs=dss.length?dss[0].id:null;
      renderDs();renderMaps();renderWork();document.getElementById('err').hidden=true;
    }).catch(function(e){
      if(request!==loadRequest)return;
      dss=[];maps=[];bindings=[];ledger=[];curDs=null;renderDs();renderMaps();renderWork();showErr('平台库未连接：入库工作台暂不可用（'+e.message+'）');
    });
}
document.getElementById('dslist').addEventListener('click',function(e){
  var t=e.target,test=t.closest?t.closest('[data-test]'):null;
  if(test){var tid=test.getAttribute('data-test');test.disabled=true;api('POST','/api/load/datasources/'+tid+'/test').then(function(j){showOk('连接成功：'+j.detail);}).catch(function(err){showErr('连接失败：'+err.message);}).then(function(){test.disabled=false;});return;}
  var ed=t.closest?t.closest('[data-editds]'):null;if(ed){openDs(dsById(Number(ed.getAttribute('data-editds'))));return;}
  var del=t.closest?t.closest('[data-delds]'):null;
  if(del){var did=del.getAttribute('data-delds'),name=del.getAttribute('data-name');if(!confirm('删除业务库「'+name+'」？已被目标表引用时后端会拒绝。'))return;api('DELETE','/api/load/datasources/'+did).then(function(){showOk('已删除业务库。');loadAll(true);}).catch(function(err){showErr(err.message);});return;}
  var item=t.closest?t.closest('[data-ds]'):null;if(item){curDs=Number(item.getAttribute('data-ds'));mapPage=1;renderDs();renderMaps();}
});
var DS_FIELDS=['dsname','dscode','dshost','dsport','dsuser','dspass','dsdb'];
function openDs(d){
  editDs=d||null;document.getElementById('dstitle').textContent=d?'编辑业务库':'新建业务库';
  document.getElementById('dsname').value=d?d.name:'';document.getElementById('dscode').value=d?d.code:'';
  document.getElementById('dshost').value=d?d.host:'';
  document.getElementById('dsport').value=d?d.port:'3306';document.getElementById('dsuser').value=d?d.user:'';
  document.getElementById('dspass').value=d?d.password:'';document.getElementById('dsdb').value=d?d.db_name:'';
  var locked=!!(d&&d.table_count>0);['dscode','dshost','dsport','dsdb'].forEach(function(id){document.getElementById(id).disabled=locked;});
  document.getElementById('dslock').hidden=!locked;document.getElementById('dsmsg').textContent='';dds.hidden=false;
}
function closeDs(){dds.hidden=true;}
document.getElementById('newds').onclick=function(){openDs(null);};document.getElementById('dsclose').onclick=closeDs;
dds.addEventListener('click',function(e){if(e.target===dds)closeDs();});
document.getElementById('dssave').onclick=function(){
  document.getElementById('dsmsg').textContent='';var v={};DS_FIELDS.forEach(function(id){v[id]=document.getElementById(id).value.trim();});
  if(!v.dsname){document.getElementById('dsmsg').textContent='名称不能为空';return;}if(!editDs&&(!v.dshost||!v.dsdb)){document.getElementById('dsmsg').textContent='主机与库名不能为空';return;}
  var body={name:v.dsname,user:v.dsuser,password:v.dspass};if(!editDs||!editDs.table_count){body.host=v.dshost;body.port=v.dsport;body.db_name=v.dsdb;if(v.dscode)body.code=v.dscode;}
  (editDs?api('PATCH','/api/load/datasources/'+editDs.id,body):api('POST','/api/load/datasources',body)).then(function(){closeDs();showOk('已保存业务库。');return loadAll(true);}).catch(function(e){document.getElementById('dsmsg').textContent=e.message;});
};
function loadTables(){
  document.getElementById('mptable').disabled=true;document.getElementById('mptable').innerHTML='<option value="">加载中…</option>';document.getElementById('mpthint').textContent='';
  api('GET','/api/load/datasources/'+curDs+'/tables').then(function(j){var ts=j.items||[];document.getElementById('mptable').innerHTML='<option value="">选择目标表</option>'+ts.map(function(t){return '<option value="'+escHtml(t)+'">'+escHtml(t)+'</option>';}).join('');document.getElementById('mptable').disabled=ltLocked||mapReadonly;document.getElementById('mpthint').textContent='共 '+ts.length+' 张已有物理表；仅读取表结构。';}).catch(function(e){document.getElementById('mptable').innerHTML='<option value="">加载失败</option>';document.getElementById('mpthint').textContent=e.message;});
}
function loadTableMeta(table,after){
  api('GET','/api/load/datasources/'+curDs+'/columns?table='+encodeURIComponent(table)).then(function(j){cols=j.items||[];if(after)after();}).catch(function(e){document.getElementById('mpthint').textContent='目标列加载失败：'+e.message;});
}
function openMap(lt){
  mapReadonly=!!lt;ltLocked=false;var d=dsById(curDs);
  document.getElementById('mptitle').textContent=lt?'查看业务表':'登记业务表';
  document.getElementById('mpds').value=d?(d.name+' · '+d.code+' · '+d.host+':'+d.port+'/'+d.db_name):'';
  document.getElementById('mplock').hidden=!lt;cols=[];
  document.getElementById('mpmeta').innerHTML='';document.getElementById('mpthint').textContent='';
  var foot=document.getElementById('mpfoot');foot.hidden=!!lt;foot.innerHTML='';
  if(lt){
    document.getElementById('mptable').innerHTML='<option value="'+escHtml(lt.target_table)+'">'+escHtml(lt.target_table)+'</option>';
    document.getElementById('mptable').disabled=true;loadTableMeta(lt.target_table,renderTableMeta);
  }else{
    document.getElementById('mptable').innerHTML='<option value="">选择目标表</option>';loadTables();
    foot.innerHTML='<span class="msg" id="mpmsg"></span><span class="spacer"></span><button type="button" class="btn" id="mpsave">保存业务表</button>';
    document.getElementById('mpsave').onclick=saveMap;
  }
  dmap.hidden=false;
}
function renderTableMeta(){
  document.getElementById('mpmeta').innerHTML=cols.length?'<table class="list"><thead><tr><th>目标列</th><th>类型</th><th>主键</th><th>默认值</th></tr></thead><tbody>'+cols.map(function(c){return '<tr><td>'+escHtml(c.name)+'</td><td>'+escHtml(c.type||c.data_type||'')+'</td><td>'+(c.primary||c.is_primary?'是':'否')+'</td><td>'+escHtml(c.default==null?'—':c.default)+'</td></tr>';}).join('')+'</tbody></table>':'<div class="sthint">未读取到目标列。</div>';
}
function closeDmap(){dmap.hidden=true;}
document.getElementById('newmap').onclick=function(){if(curDs)openMap(null);};document.getElementById('mpclose').onclick=closeDmap;
dmap.addEventListener('click',function(e){if(e.target===dmap)closeDmap();});
document.getElementById('mptable').onchange=function(){if(document.getElementById('mptable').value){cols=[];document.getElementById('mpmeta').innerHTML='';loadTableMeta(document.getElementById('mptable').value,renderTableMeta);}};
function saveMap(){
  var table=document.getElementById('mptable').value,msg=document.getElementById('mpmsg');
  if(!table){msg.textContent='请选择目标表';return;}if(!cols.length){msg.textContent='目标列尚未加载';return;}
  msg.textContent='';
  var fields=cols.map(function(c,i){return {field_name:c.name,data_type:c.type||c.data_type||'text',is_primary:!!(c.primary||c.is_primary),has_default:c.default!=null,sort_order:c.sort_order==null?i:c.sort_order};});
  var btn=document.getElementById('mpsave');btn.disabled=true;
  api('POST','/api/load/tables',{datasource_code:dsById(curDs).code,target_table:table,fields:fields})
    .then(function(){closeDmap();showOk('已保存业务表元数据；字段映射请在入库结果中配置。');return loadAll(true);})
    .catch(function(e){msg.textContent=e.message;btn.disabled=false;});
}
document.getElementById('maprows').addEventListener('click',function(e){
  var dashboard=e.target.closest?e.target.closest('[data-dashboard]'):null;
  if(dashboard){openFrameDrawer('数据看板 · '+dashboard.getAttribute('data-dashboard-title'),dashboard.getAttribute('data-dashboard'),{width:'xl'});return;}
  var view=e.target.closest?e.target.closest('[data-viewmap]'):null;
  if(view){openMap(ltById(Number(view.getAttribute('data-viewmap'))));return;}
  var del=e.target.closest?e.target.closest('[data-delmap]'):null;if(!del)return;
  if(!confirm('删除目标表配置「'+del.getAttribute('data-name')+'」？不会删除物理业务表；被绑定时后端会拒绝。'))return;
  api('DELETE','/api/load/tables/'+del.getAttribute('data-delmap')).then(function(){showOk('已删除目标表配置。');loadAll(true);}).catch(showErr);
});
document.addEventListener('keydown',function(e){if(e.key!=='Escape')return;if(!dds.hidden)closeDs();if(!dmap.hidden)closeDmap();});
document.getElementById('workrefresh').onclick=function(){loadAll(true);};
loadAll(false);
