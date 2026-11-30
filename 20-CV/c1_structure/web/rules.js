/* web/rules.js — 抽取结果入库工作台与可复用目标表配置。 */
var dss=[],maps=[],bindings=[],ledger=[],cols=[];
var curDs=null,editDs=null,editLt=null,ltLocked=false,mapReadonly=false;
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
function showErr(msg){var b=document.getElementById('err');b.textContent=msg;b.hidden=false;}
function dsById(id){return dss.filter(function(d){return d.id===id;})[0]||null;}
function ltById(id){return maps.filter(function(t){return t.id===id;})[0]||null;}
function bindingOf(resultId){return bindings.filter(function(b){return b.extract_result_id===resultId;})[0]||null;}
function fieldMapOf(b){return b&&(b.field_map_json||b.field_map)||{};}
function businessKeysOf(b){return b&&(b.business_keys_json||b.business_keys)||[];}
function gateOf(r){return {records_n:r.records_n||0,pending:r.pending_n||0,edited:r.edited_n||0,confirmed:r.confirmed_n||0,rejected:r.rejected_n||0};}
function gatePassed(r){return r.records_n>0&&!r.rejected_n&&!(r.pending_n+r.edited_n);}
function resultUrl(r,page){return '/'+page+'?file='+encodeURIComponent(r.doc_id)+'&result='+encodeURIComponent(r.extract_result_id)+(page==='process'?'&node=load':'');}
function workStatus(r,b){
  if(b)return {label:{pending:'待确认',confirmed:'待执行',running:'入库中',ready:'已入库',failed:'入库失败'}[b.status]||b.status,cls:b.status};
  return gatePassed(r)?{label:'待配置入库',cls:'pending'}:{label:'待校验',cls:'review'};
}
function workActions(r,b){
  var rid=r.extract_result_id,status=b&&b.status,url=resultUrl(r,'process');
  if(status==='running'||status==='confirmed')
    return '<a class="btn mini" href="'+url+'">'+(status==='confirmed'?'执行入库':'查看进度')+'</a> <button type="button" class="linkbtn" data-receipt="'+rid+'">回执</button>';
  if(status==='ready')
    return '<a class="btn mini" href="'+url+'">查看结果</a> <button type="button" class="linkbtn" data-receipt="'+rid+'">回执</button>';
  if(status==='failed')
    return '<button type="button" class="btn mini" data-retry="'+rid+'">重新规划</button> <button type="button" class="linkbtn" data-receipt="'+rid+'">先看回执</button>';
  if(!gatePassed(r))
    return '<a class="btn mini" href="'+resultUrl(r,'preview')+'">去校验</a> <a class="linkbtn" href="'+resultUrl(r,'preview')+'">查看结果</a>';
  return '<button type="button" class="btn mini" data-configure="'+rid+'">'+(b?'继续配置':'配置入库')+'</button> <a class="linkbtn" href="'+resultUrl(r,'preview')+'">查看结果</a>';
}
function renderWork(){
  var rows=ledger.slice().sort(function(a,b){return b.extract_result_id-a.extract_result_id;});
  var info=pageSlice(rows,workPage,workSize);workPage=info.page;
  document.getElementById('worktable').hidden=!rows.length;
  document.getElementById('workempty').hidden=rows.length>0;
  document.getElementById('workrows').innerHTML=info.rows.map(function(r,i){
    var b=bindingOf(r.extract_result_id),st=workStatus(r,b),gate=gateOf(r);
    return '<tr><td class="seq">'+seqNo(info,i)+'</td>'+
      '<td class="left"><b>抽取结果 #'+r.extract_result_id+'</b><div class="cellsub">'+escHtml((r.rule&&r.rule.name)||'规则 #'+r.rule_id)+'</div></td>'+
      '<td class="left"><a class="linkbtn" href="/sources?focus='+encodeURIComponent(r.doc_id)+'">#'+r.doc_id+' · '+escHtml(r.name||'—')+'</a></td>'+
      '<td class="num">'+gate.records_n+'<div class="cellsub">'+(gate.rejected_n?'已拒 '+gate.rejected_n:'待审 '+(gate.pending_n+gate.edited_n))+'</div></td>'+
      '<td class="left">'+(b?escHtml(b.datasource_code)+'<div class="cellsub mono">'+escHtml(b.target_table)+'</div>':'<span class="muted">未配置</span>')+'</td>'+
      '<td>'+(b?escHtml(modeLabel(b.write_mode))+'<div class="cellsub mono">'+escHtml(businessKeysOf(b).join(', ')||'—')+'</div>':'—')+'</td>'+
      '<td><span class="wstatus '+st.cls+'">'+escHtml(st.label)+'</span></td>'+
      '<td style="white-space:nowrap">'+workActions(r,b)+'</td></tr>';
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
  var t=e.target,configure=t.closest?t.closest('[data-configure]'):null;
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
    return '<tr><td class="seq">'+seqNo(info,i)+'</td><td class="mono">'+m.id+'</td>'+
      '<td class="left"><a class="linkbtn" href="/dashboard?ds='+encodeURIComponent(m.datasource_id)+'&table='+encodeURIComponent(m.target_table)+'">'+escHtml(m.target_table)+'</a></td>'+
      '<td class="left mono">'+escHtml(m.code)+'</td>'+
      '<td class="num">'+(m.fields||[]).length+'</td><td class="num">'+bindings.filter(function(b){return b.table_code===m.code;}).length+'</td>'+
      '<td style="white-space:nowrap"><button type="button" class="linkbtn" data-editmap="'+m.id+'">查看</button>'+
      '<button type="button" class="linkbtn danger" data-delmap="'+m.id+'" data-name="'+escHtml(m.target_table)+'">删除</button></td></tr>';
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
function openMap(lt,readonly){
  editLt=lt||null;mapReadonly=!!readonly;ltLocked=!!(lt&&(lt.binding_refs||[]).length);var d=dsById(curDs);
  document.getElementById('mptitle').textContent=mapReadonly?'查看业务表':(lt?'编辑业务表':'登记业务表');
  document.getElementById('mpds').value=d?(d.name+' · '+d.code+' · '+d.host+':'+d.port+'/'+d.db_name):'';
  document.getElementById('mplock').hidden=!ltLocked&&!mapReadonly;document.getElementById('mpsave').hidden=mapReadonly;
  document.getElementById('mpsave').disabled=false;document.getElementById('mpmsg').textContent='';cols=[];document.getElementById('mpmeta').innerHTML='';document.getElementById('mpthint').textContent='';
  if(lt){document.getElementById('mptable').innerHTML='<option value="'+escHtml(lt.target_table)+'">'+escHtml(lt.target_table)+'</option>';document.getElementById('mptable').disabled=true;loadTableMeta(lt.target_table,renderTableMeta);}
  else{document.getElementById('mptable').innerHTML='<option value="">选择目标表</option>';loadTables();}
  dmap.hidden=false;
}
function renderTableMeta(){
  document.getElementById('mpmeta').innerHTML=cols.length?'<table class="list"><thead><tr><th>目标列</th><th>类型</th><th>主键</th><th>默认值</th></tr></thead><tbody>'+cols.map(function(c){return '<tr><td>'+escHtml(c.name)+'</td><td>'+escHtml(c.type||c.data_type||'')+'</td><td>'+(c.primary||c.is_primary?'是':'否')+'</td><td>'+escHtml(c.default==null?'—':c.default)+'</td></tr>';}).join('')+'</tbody></table>':'<div class="sthint">未读取到目标列。</div>';
}
function closeDmap(){dmap.hidden=true;}
document.getElementById('newmap').onclick=function(){if(curDs)openMap(null);};document.getElementById('mpclose').onclick=closeDmap;
dmap.addEventListener('click',function(e){if(e.target===dmap)closeDmap();});
document.getElementById('mptable').onchange=function(){if(document.getElementById('mptable').value){cols=[];document.getElementById('mpmeta').innerHTML='';loadTableMeta(document.getElementById('mptable').value,renderTableMeta);}};
document.getElementById('mpsave').onclick=function(){
  if(!document.getElementById('mptable').value){document.getElementById('mpmsg').textContent='请选择目标表';return;}if(!cols.length){document.getElementById('mpmsg').textContent='目标列尚未加载';return;}
  var fields=cols.map(function(c,i){return {field_name:c.name,data_type:c.type||c.data_type||'text',is_primary:!!(c.primary||c.is_primary),has_default:c.default!=null,sort_order:c.sort_order==null?i:c.sort_order};});
  (editLt?api('PATCH','/api/load/tables/'+editLt.id,{target_table:document.getElementById('mptable').value,fields:fields}):api('POST','/api/load/tables',{datasource_code:dsById(curDs).code,target_table:document.getElementById('mptable').value,fields:fields}))
    .then(function(){closeDmap();showOk('已保存业务表元数据；字段映射请在入库工作台中配置。');return loadAll(true);}).catch(function(e){document.getElementById('mpmsg').textContent=e.message;});
};
document.getElementById('maprows').addEventListener('click',function(e){
  var ed=e.target.closest?e.target.closest('[data-editmap]'):null;
  if(ed){var lt=ltById(Number(ed.getAttribute('data-editmap')));openMap(lt,true);return;}
  var del=e.target.closest?e.target.closest('[data-delmap]'):null;if(!del)return;
  if(!confirm('删除目标表配置「'+del.getAttribute('data-name')+'」？不会删除物理业务表；被绑定时后端会拒绝。'))return;
  api('DELETE','/api/load/tables/'+del.getAttribute('data-delmap')).then(function(){showOk('已删除目标表配置。');loadAll(true);}).catch(showErr);
});
document.addEventListener('keydown',function(e){if(e.key!=='Escape')return;if(!dds.hidden)closeDs();if(!dmap.hidden)closeDmap();});
loadAll(false);
