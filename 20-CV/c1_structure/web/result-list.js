(function(){
  'use strict';
  var kind=document.body.getAttribute('data-result-kind');
  if(!kind)return;
  var page=1,size=getListPer(),items=[],request=0;
  var pg=bindPager(document.getElementById('resultPager'),function(d){page+=d;render();},function(n){size=n;page=1;render();});
  function statusOf(r){
    if(kind==='extract')return {label:{running:'抽取中',ready:'已抽取',failed:'抽取失败'}[r.status]||r.status||'—',cls:r.status||''};
    if(r.status==='failed')return {label:'抽取失败',cls:'failed'};
    if(!r.records_n)return {label:'暂无记录',cls:''};
    if(r.rejected_n)return {label:'有拒绝记录',cls:'failed'};
    if(r.pending_n+r.edited_n)return {label:'待校验',cls:'pending'};
    return {label:'已通过',cls:'ready'};
  }
  function drawerButton(label,url,title,width,cls){
    return '<button type="button" class="'+(cls||'linkbtn')+'" data-result-drawer="'+escHtml(url)+
      '" data-result-title="'+escHtml(title||label)+'" data-result-width="'+width+'">'+escHtml(label)+'</button>';
  }
  function actions(r){
    var base='/preview?file='+r.doc_id+'&result='+r.extract_result_id+'&embed=drawer';
    if(kind==='extract'){
      if(r.status==='running')return '<span class="cell-meta">抽取处理中，请稍后刷新</span>';
      if(r.file_state==='loaded')
        return '<div class="ledger-actions">'+drawerButton('查看数据',base,'数据预览','xl','btn mini')+'</div>';
      return '<div class="ledger-actions">'+drawerButton('配置 / 重新抽取','/process?file='+r.doc_id+'&node=extract&result='+r.extract_result_id+'&embed=drawer','配置 / 重新抽取','lg','btn mini')+drawerButton(r.status==='failed'?'查看错误':'查看数据',base,'数据预览','xl','btn ghost mini')+'</div>';
    }
    if(r.status==='failed')return '<div class="ledger-actions">'+drawerButton('查看错误',base,'数据预览','xl','btn ghost mini')+'</div>';
    if(r.status==='running')return '<span class="cell-meta">抽取处理中，请稍后刷新</span>';
    return '<div class="ledger-actions">'+drawerButton(statusOf(r).cls==='ready'?'查看校验':'继续校验',base+'&view=review','数据校验','xl','btn mini')+drawerButton('查看数据',base,'数据预览','xl','btn ghost mini')+'</div>';
  }
  function render(){
    var rows=items.slice().sort(function(a,b){return b.extract_result_id-a.extract_result_id;});
    var info=pageSlice(rows,page,size);page=info.page;
    document.getElementById('resultTable').hidden=!rows.length;
    document.getElementById('resultEmpty').hidden=!!rows.length;
    document.getElementById('resultRows').innerHTML=info.rows.map(function(r,i){
      var st=statusOf(r),counts=r.pending_n+r.edited_n;
      var result='<td><b>抽取结果 #'+r.extract_result_id+'</b>'+
        '<span class="cell-meta"> · '+escHtml(r.created_at||'—')+'</span></td>';
      var source='<td class="left"><a class="linkbtn" href="/sources?focus='+encodeURIComponent(r.doc_id)+'">#'+r.doc_id+' · '+escHtml(r.name||'—')+'</a></td>';
      var rule='<td class="left"><a class="linkbtn" href="/extract?rule='+encodeURIComponent(r.rule_id)+'">'+escHtml((r.rule&&r.rule.name)||('抽取规则 #'+r.rule_id))+'</a></td>';
      var lead=source+rule+result;
      return '<tr><td class="seq">'+seqNo(info,i)+'</td>'+lead+
        '<td class="num">'+r.records_n+'<span class="cell-meta">'+(r.records_n?(' · 已确认 '+r.confirmed_n+(counts?' · 待审 '+counts:'')+(r.rejected_n?' · 拒绝 '+r.rejected_n:'')):'')+'</span></td>'+
        '<td><span class="wstatus '+st.cls+'">'+escHtml(st.label)+'</span></td>'+
        '<td>'+actions(r)+'</td></tr>';
    }).join('');pg.render(info);
  }
  function load(){
    var current=++request;
    document.getElementById('resultEmpty').hidden=false;
    document.getElementById('resultEmpty').innerHTML='<b>加载中…</b>';
    fetch('/api/sources/ledger').then(function(r){return r.json();}).then(function(j){
      if(current!==request)return;
      if(j.ok===false)throw new Error(j.error||j.message||'读取失败');
      items=j.items||[];page=1;
      document.getElementById('resultEmpty').innerHTML='<b>暂无结果</b>';
      render();
    }).catch(function(e){
      if(current!==request)return;
      document.getElementById('resultTable').hidden=true;document.getElementById('resultEmpty').hidden=false;
      document.getElementById('resultEmpty').innerHTML='<b>读取失败</b>'+escHtml(e.message||'平台库不可用');
    });
  }
  document.getElementById('resultRows').addEventListener('click',function(e){
    var b=e.target.closest?e.target.closest('[data-result-drawer]'):null;
    if(!b)return;
    openFrameDrawer(b.getAttribute('data-result-title'),b.getAttribute('data-result-drawer'),{width:b.getAttribute('data-result-width')||'lg'});
  });
  document.getElementById('resultRefresh').onclick=load;
  load();
})();
