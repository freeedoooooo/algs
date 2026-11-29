(function(){
  'use strict';
  var file=null,uploads=[],currentIntent=null,currentPlan=null,fileId=null,phase='idle',timer=null;
  var planNode=null,progressNode=null,seenLogs=0,busy=false,expanded=false;
  var stageNodes={},stagePending={},tableOptions=null,results=[],resultNode=null;
  var selectedResultId=null,resultIntents={},descriptionIntent=null,resultRequest=0;
  var currentFileName='',completedStages={};
  var allowedFile=/\.(png|jpe?g|bmp|webp|tiff?|pdf|csv|txt|md)$/i,maxFileSize=20*1024*1024;
  var $=function(id){return document.getElementById(id);};
  var statusNames={ready:'等待确认',waiting_target:'等待选择目标表',target_missing:'目标表不存在',
    target_ambiguous:'目标表有歧义',mapping_incomplete:'请选择入库字段',no_records:'没有抽取记录',
    rule_empty:'规则生成失败',loaded:'入库完成',loading:'入库中',error:'处理失败'};

  function api(url,options){
    options=options||{};
    return fetch(url,options).then(function(r){
      return r.json().catch(function(){return {};}).then(function(j){
        if(!r.ok||j.ok===false) throw new Error(j.error||j.message||('HTTP '+r.status));
        return j;
      });
    });
  }
  function scrollBottom(){
    requestAnimationFrame(function(){var box=$('messages');box.scrollTop=box.scrollHeight;});
  }
  function addMessage(role,html,cls){
    $('welcome').hidden=true;
    var row=document.createElement('div');row.className='msg '+role;
    var avatar=document.createElement('div');avatar.className='avatar';avatar.textContent=role==='user'?'我':'AI';
    var body=document.createElement('div');body.className=cls||'bubble';body.innerHTML=html;
    row.appendChild(avatar);row.appendChild(body);$('messages').appendChild(row);scrollBottom();return body;
  }
  function stateBadge(text,color){
    $('chatState').textContent=text;$('chatState').className='badge '+(color||'blue');
    renderFlow();renderTaskContext();
  }
  function renderFlow(){
    var steps=['upload','parse','extract','mapping','load'],active=-1,error=false;
    var result=results.filter(function(r){return Number(r.id)===selectedResultId;})[0]||{};
    var binding=result.load_binding||{},loaded=binding.status==='ready'||binding.status==='loaded';
    if(fileId&&loaded)active=steps.length;
    else if(phase==='loading')active=4;
    else if(phase==='processing')active=completedStages.parse?2:1;
    else if(fileId)active=currentPlan&&currentPlan.status==='ready'?4:3;
    else if(uploads.length)active=0;
    error=$('chatState').classList.contains('red')&&active>=0;
    document.querySelectorAll('[data-flow]').forEach(function(node,index){
      var done=index<active,current=index===active;
      node.classList.toggle('done',done);node.classList.toggle('current',current);node.classList.toggle('error',current&&error);
      if(current)node.setAttribute('aria-current','step');else node.removeAttribute('aria-current');
      node.querySelector('span').textContent=done?'':String(index+1);
    });
  }
  function renderTaskContext(){
    var local=file&&!fileId,hasDoc=!!fileId;
    $('taskContext').hidden=!local&&!hasDoc;
    $('headTaskName').textContent=local?file.name:(hasDoc?(currentFileName||'资料 #'+fileId):'新建文档处理任务');
    var meta='上传文档，描述需要提取的信息与目标业务表';
    if(local)meta='已选择 '+uploads.length+' 份附件 · 填写处理要求后发送';
    else if(hasDoc){
      var result=results.filter(function(r){return Number(r.id)===selectedResultId;})[0]||{};
      if(phase==='processing')meta='资料 #'+fileId+' · 正在解析与抽取';
      else if(phase==='loading')meta='资料 #'+fileId+' · 结果 #'+selectedResultId+' 正在入库';
      else if(result.id)meta='资料 #'+fileId+' · 结果 #'+result.id+' · '+(result.load_binding?stateBadgeText(result.load_binding.status):extractStatusText(result.status));
      else meta='资料 #'+fileId+(results.length?' · '+results.length+' 个抽取结果，等待选择':' · 已读取');
    }
    $('headTaskMeta').textContent=meta;
    $('taskName').textContent=local?file.name:(currentFileName||'资料 #'+fileId);
    $('taskMeta').textContent=meta;
    $('taskLink').hidden=!hasDoc;
    if(hasDoc)$('taskLink').href='/process?file='+fileId;
  }
  function refreshRecentTasks(){
    api('/api/sources?size=5').then(function(data){
      var items=data.items||[],box=$('recentTasks');box.innerHTML='';
      if(!items.length){box.innerHTML='<div class="side-empty">暂无处理任务</div>';return;}
      items.forEach(function(item){
        var link=document.createElement('a');link.className='recent-item'+(Number(item.id)===Number(fileId)?' on':'');
        link.href='/chat?file='+item.id;
        var ext=(item.name||'DOC').split('.').pop().slice(0,3);
        var icon=document.createElement('span');icon.textContent=ext;
        var copy=document.createElement('span');copy.className='recent-copy';
        var name=document.createElement('b');name.textContent=item.name||('资料 #'+item.id);
        var status=document.createElement('small'),loaded=(item.load_bindings||[]).some(function(b){return b.status==='ready'||b.status==='loaded';});
        status.textContent=(loaded?'已入库':((item.extract_results||[]).length?'待处理':{ready:'已解析',processing:'处理中',failed:'处理失败',pending:'待处理'}[item.state]||'已上传'))+' · '+fmtTime(item.updated_at);
        copy.appendChild(name);copy.appendChild(status);link.appendChild(icon);link.appendChild(copy);box.appendChild(link);
      });
    }).catch(function(){ $('recentTasks').innerHTML='<div class="side-empty">最近任务暂不可用</div>'; });
  }
  function setFiles(list){
    uploads=Array.prototype.slice.call(list||[]);file=uploads[0]||null;$('fileChip').hidden=!file;
    if(file){$('fileName').textContent=file.name+(uploads.length>1?'（另 '+(uploads.length-1)+' 份参考）':'');$('fileSize').textContent=fmtSize(uploads.reduce(function(n,f){return n+f.size;},0));}
    else{$('fileInput').value='';}
    renderTaskContext();updateSend();
  }
  function chooseFiles(list){
    var files=Array.prototype.slice.call(list||[]);if(!files.length)return;
    if(files.length>10){addMessage('assistant','<div class="result-box err">最多上传 10 份附件，首份作为主文档。</div>');$('fileInput').value='';return;}
    for(var i=0;i<files.length;i++){
      var f=files[i];
      if(!allowedFile.test(f.name)){addMessage('assistant','<div class="result-box err">仅支持 PDF、图片、CSV 或文本文件。</div>');$('fileInput').value='';return;}
      if(!f.size||f.size>maxFileSize){addMessage('assistant','<div class="result-box err">附件不能为空，且每份大小不能超过 20MB。</div>');$('fileInput').value='';return;}
    }
    setFiles(files);
  }
  function updateSend(){
    $('send').disabled=busy||!uploads.length||!$('prompt').value.trim();
    $('send').textContent=phase==='loading'?'入库中…':(phase==='processing'?'处理中…':'发送');
  }
  function setComposerExpanded(value){
    expanded=!!value;var wrap=$('composerWrap'),button=$('expandComposer');
    wrap.classList.toggle('editor-expanded',expanded);
    button.setAttribute('aria-expanded',expanded?'true':'false');
    button.setAttribute('aria-label',expanded?'收起编辑输入框':'展开编辑输入框');
    button.title=expanded?'收起编辑':'展开编辑';
    button.querySelector('span').textContent=expanded?'收起编辑':'展开编辑';
    if(expanded)$('prompt').focus();
  }
  function setBusy(v){
    busy=v;$('pickFile').disabled=v;$('newChat').disabled=v;updateSend();
  }
  function addProgress(label){
    var body=addMessage('assistant','','bubble progress-card');
    body.innerHTML='<div class="progress-top"><span class="spinner"></span><b>'+escHtml(label)+'</b></div>'+
      '<div class="progress-track"><div class="progress-bar"></div></div><div class="progress-log"></div>';
    progressNode={body:body,bar:body.querySelector('.progress-bar'),log:body.querySelector('.progress-log')};
    seenLogs=0;return progressNode;
  }
  function showProgress(status){
    if(!progressNode)return;
    progressNode.bar.style.width=Math.max(0,Math.min(100,Number(status.progress)||0))+'%';
    var logs=status.logs||[],fresh=logs.slice(seenLogs);seenLogs=logs.length;
    fresh.forEach(function(row){
      var line=document.createElement('div');line.textContent=row.msg||'';progressNode.log.appendChild(line);
      if(row.event==='parse_complete')loadStageResult('parse');
      if(row.event==='extract_complete')loadStageResult('extract');
    });
    progressNode.log.scrollTop=progressNode.log.scrollHeight;scrollBottom();
  }
  function stopProgress(error){
    if(!progressNode)return;
    var spinner=progressNode.body.querySelector('.spinner');if(spinner)spinner.remove();
    if(error){progressNode.body.querySelector('b').textContent='处理未完成';}
    progressNode.bar.style.width='100%';
  }
  function renderStageResult(kind,data){
    if(!data||!['ready','empty'].includes(data.status))return;
    completedStages[kind]=true;renderFlow();
    if(stageNodes[kind])stageNodes[kind].remove();
    var body=addMessage('assistant','','stage-card');
    stageNodes[kind]=body;
    if(kind==='parse'){
      var report=data.report_available?' · <a href="/files/'+fileId+'/'+encodeURIComponent('解析报告.html')+'" target="_blank">打开解析报告 →</a>':'';
      body.innerHTML='<div class="stage-head"><span class="badge green">解析完成</span><b>'+escHtml(data.file_name||'附件')+'</b></div>'+
        '<div class="stage-stats"><span><b>'+escHtml(data.page_count||0)+'</b> 页</span><span><b>'+escHtml(data.text_fragments||0)+'</b> 个文本片段</span><span><b>'+escHtml(data.table_count||0)+'</b> 张表</span></div>'+
        '<p class="muted">文本块 '+escHtml(data.blocks||0)+' · 文本约 '+escHtml(data.text_chars||0)+' 字'+report+'</p>';
      return;
    }
    var summary=data.summary||data;
    var fields=summary.fields||[];
    var html='<div class="stage-head"><span class="badge green">多结果抽取完成</span><b>'+escHtml((data.extract_results||[]).length)+' 个独立结果</b></div>'+
      '<p class="muted">解析产物仅生成一次；每个结果拥有自己的记录、快照、审核状态、表映射与入库回执。请选择下方一个结果进行规划。</p>';
    if(fields.length&&summary.samples&&summary.samples.length){
      html+='<div class="field-chips">'+fields.map(function(name){return '<span>'+escHtml(name)+'</span>';}).join('')+'</div>';
    }
    body.innerHTML=html;
  }
  function resultList(detail){
    var f=detail.file||detail;
    return (f.results||f.extract_results||[]).map(function(r){return Object.assign({},r,{load_binding:r.load_binding||null});});
  }
  function resultName(r){return r.rule_name||('规则 #'+r.rule_id);}
  function renderResults(list){
    results=list;
    if(!resultNode||!resultNode.isConnected)resultNode=addMessage('assistant','','stage-card');
    if(!results.length){
      resultNode.innerHTML='<div class="stage-head"><span class="badge yellow">未生成抽取结果</span></div>'+
        '<p class="muted">可打开处理页，为文档选择规则并显式执行抽取。</p>'+
        '<p><a href="/process?file='+fileId+'" target="_blank">打开资料处理 →</a></p>';return;
    }
    resultNode.innerHTML='<div class="stage-head"><span class="badge green">抽取结果</span><b>选择一个结果继续</b></div>'+
      '<div class="result-overview"><b>'+results.length+'</b> 个独立结果 · 每个结果单独映射与入库</div>'+
      '<div class="rec-list">'+results.map(function(r){
        var b=r.load_binding,status=b?('入库：'+stateBadgeText(b.status)):('抽取：'+extractStatusText(r.status));
        return '<div class="rec-item"><div class="rec-info"><b>'+escHtml(resultName(r))+' · 结果 #'+escHtml(r.id)+'</b>'+
          '<span>'+escHtml(r.record_count||0)+' 条记录 · '+escHtml(status)+'</span></div>'+
          '<button type="button" class="btn ghost mini" data-result="'+escHtml(r.id)+'">规划此结果</button></div>';
      }).join('')+'</div>';
    resultNode.querySelectorAll('[data-result]').forEach(function(button){
      button.onclick=function(){selectResult(Number(button.getAttribute('data-result')));};
    });
    scrollBottom();
  }
  function extractStatusText(value){
    return {ready:'可入库',running:'抽取中',failed:'抽取失败',empty:'无记录'}[value]||value||'未知';
  }
  function stateBadgeText(value){
    return {pending:'待确认',confirmed:'已确认',running:'入库中',ready:'已入库',failed:'失败',loading:'入库中',loaded:'已入库'}[value]||value||'未知';
  }
  function showPlanStatus(plan){
    var result=results.filter(function(r){return Number(r.id)===selectedResultId;})[0]||{};
    var status=result.load_binding&&result.load_binding.status;
    if(status==='ready'||status==='loaded'){stateBadge('已入库','green');return;}
    if(status==='confirmed'||status==='running'||status==='loading'){stateBadge('入库中','cyan');return;}
    stateBadge(statusNames[plan.status]||plan.status,plan.status==='ready'?'green':'yellow');
  }
  function loadSourceResults(showCards){
    return api('/api/sources/'+fileId).then(function(detail){
      var f=detail.file||detail;currentFileName=f.name||currentFileName;
      renderResults(resultList(detail));renderTaskContext();
      if(showCards)renderStageResult('extract',{extract_results:results});
      return detail;
    });
  }
  function selectResult(id){
    if(phase!=='idle'||!results.some(function(r){return Number(r.id)===id}))return;
    var request=++resultRequest;
    selectedResultId=id;currentPlan=null;
    if(planNode)planNode.remove();planNode=null;
    currentIntent=resultIntents[id]||baseIntent();
    stateBadge('正在读取结果方案','blue');setBusy(true);
    api('/api/extract-results/'+id+'/load-plan',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({intent:currentIntent})}).then(function(plan){
      if(request!==resultRequest)return;
      currentPlan=plan;renderPlan(plan);showPlanStatus(plan);
    }).catch(function(err){
      if(request!==resultRequest)return;
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
      stateBadge('方案读取失败','red');
    }).then(function(){
      if(request===resultRequest){setBusy(false);scrollBottom();}
    });
  }
  function baseIntent(){return Object.assign({},descriptionIntent||{});}
  function loadStageResult(kind){
    if(stageNodes[kind])return Promise.resolve();
    if(kind==='extract'&&stagePending.parse)return stagePending.parse.then(function(){return loadStageResult('extract');});
    if(!fileId)return Promise.resolve();
    if(stagePending[kind])return stagePending[kind];
    if(kind==='extract')return loadSourceResults(true);
    stagePending[kind]=api('/api/sources/'+fileId+'/stage-results').then(function(result){
      renderStageResult(kind,result.parse||result);
    }).catch(function(err){
      addMessage('assistant','<div class="result-box err">'+escHtml((kind==='parse'?'解析':'抽取')+'结果读取失败：'+err.message)+'</div>');
    }).finally(function(){stagePending[kind]=null;});
    return stagePending[kind];
  }
  function poll(){
    clearTimeout(timer);
    api('/api/status').then(function(status){
      if(status.file_id!==fileId)return;
      showProgress(status);
      if(status.running){timer=setTimeout(poll,1200);return;}
      stopProgress(status.error);
      if(phase==='loading'){finishLoad(status);return;}
      if(phase==='processing'){finishPlan(status);return;}
    }).catch(function(err){
      if(phase==='idle')return;
      stopProgress(err.message);stateBadge('连接中断','red');phase='idle';setBusy(false);
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function finishPlan(status){
    phase='idle';
    return loadSourceResults(false).then(function(detail){
      var list=resultList(detail);
      loadStageResult('parse');
      if(status.error)addMessage('assistant','<div class="result-box err">'+escHtml(status.error)+'</div>');
      stateBadge(list.length?'抽取完成，请选择结果':'抽取完成，无结果',list.length?'green':'yellow');
      setBusy(false);scrollBottom();
    }).catch(function(err){
      stateBadge('结果读取失败','red');setBusy(false);
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function send(){
    if(busy||!uploads.length||!$('prompt').value.trim())return;
    var description=$('prompt').value.trim();
    if(expanded)setComposerExpanded(false);
    currentFileName=uploads[0].name;
    addMessage('user','<span class="file-ref">附件：'+escHtml(uploads.map(function(f){return f.name;}).join('、'))+'</span>'+escHtml(description));
    var pending=uploads.slice();setFiles(null);$('prompt').value='';updateSend();
    currentIntent={description:description};descriptionIntent=Object.assign({},currentIntent);currentPlan=null;fileId=null;planNode=null;
    stageNodes={};stagePending={};completedStages={};tableOptions=null;results=[];resultNode=null;
    selectedResultId=null;resultIntents={};
    setBusy(true);stateBadge('正在上传','blue');addProgress('正在提交附件与处理需求');
    Promise.all(pending.map(b64)).then(function(encoded){
      return api('/api/auto/process',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({files:encoded.map(function(data,i){return {name:pending[i].name,data:data};}),intent:currentIntent})});
    }).then(function(result){
      fileId=result.file_id;currentIntent.file_id=fileId;phase='processing';
      stateBadge('正在解析并生成多个抽取结果','blue');progressNode.body.querySelector('b').textContent='正在解析文档、生成规则并抽取多个独立结果';
      poll();
    }).catch(function(err){
      stopProgress(err.message);phase='idle';setBusy(false);stateBadge('提交失败','red');
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function replan(patch,button){
    if(!selectedResultId||phase!=='idle')return;
    var resultId=selectedResultId,request=++resultRequest;
    setBusy(true);if(button)button.disabled=true;
    var next=Object.assign({},currentIntent);
    Object.keys(patch).forEach(function(key){if(patch[key]===null)delete next[key];else next[key]=patch[key];});
    currentIntent=Object.assign({},next);
    delete currentIntent.confirmed;
    resultIntents[resultId]=currentIntent;
    api('/api/extract-results/'+resultId+'/load-plan',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({intent:currentIntent})}).then(function(plan){
      if(request!==resultRequest||selectedResultId!==resultId)return;
      currentPlan=plan;renderPlan(plan);showPlanStatus(plan);
      setBusy(false);
    }).catch(function(err){
      if(request!==resultRequest)return;
      setBusy(false);if(button)button.disabled=false;
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function addSelectOption(select,value,label){
    var option=document.createElement('option');option.value=String(value);option.textContent=label;select.appendChild(option);
  }
  function fillOtherTables(panel){
    var dsSelect=panel.querySelector('[data-other-datasource]'),tableSelect=panel.querySelector('[data-other-table]');
    var status=panel.querySelector('[data-other-status]'),button=panel.querySelector('[data-choose-other]');
    var previous=dsSelect.value;dsSelect.innerHTML='';tableSelect.innerHTML='';button.disabled=true;
    (tableOptions.datasources||[]).forEach(function(ds){addSelectOption(dsSelect,ds.code,ds.name+' · '+ds.code);});
    if(previous&&tableOptions.datasources.some(function(ds){return String(ds.code)===previous;}))dsSelect.value=previous;
    function fillTables(){
      tableSelect.innerHTML='';button.disabled=true;
      var items=(tableOptions.tables||[]).filter(function(item){return String(item.datasource_code)===dsSelect.value;});
      items.forEach(function(item){addSelectOption(tableSelect,item.table,item.table_code||item.table);});
      if(items.length){button.disabled=false;status.textContent='共 '+items.length+' 张业务表';}
      else{addSelectOption(tableSelect,'','该业务库没有可选业务表');status.textContent='该业务库没有可选业务表';}
    }
    dsSelect.onchange=fillTables;fillTables();
    if(tableOptions.warnings&&tableOptions.warnings.length)status.textContent+='；'+tableOptions.warnings.join('；');
  }
  function openOtherTables(panel,button){
    panel.hidden=false;button.hidden=true;
    if(tableOptions){fillOtherTables(panel);return;}
    api('/api/load/business-table-options').then(function(result){
      tableOptions=result;fillOtherTables(panel);
    }).catch(function(err){
      panel.querySelector('[data-other-status]').textContent='业务表读取失败：'+err.message;
    });
  }
  function renderPlan(plan){
    var old=planNode;planNode=addMessage('assistant','','plan-card');
    if(old)old.remove();
    var currentResult=results.filter(function(r){return Number(r.id)===selectedResultId;})[0]||{};
    var binding=currentResult.load_binding||{},bindingStatus=binding.status;
    var alreadyLoaded=bindingStatus==='ready'||bindingStatus==='loaded';
    var loadActive=bindingStatus==='confirmed'||bindingStatus==='running'||bindingStatus==='loading';
    var locked=alreadyLoaded||loadActive;
    var status=alreadyLoaded?'已入库':loadActive?'入库中':(statusNames[plan.status]||plan.status);
    var html='<div class="plan-head"><b>结果 #'+escHtml(selectedResultId)+' · 入库方案</b><span class="spacer"></span>'+
      '<span class="badge '+(plan.status==='ready'?'green':'yellow')+'">'+escHtml(status)+'</span></div><div class="plan-body">'+
      '<p>'+escHtml(plan.message||'')+'</p>';
    var target=plan.target||{},mapping=plan.mapping||{};
    if(target.table)html+='<dl class="kv-grid"><dt>目标表</dt><dd>'+escHtml(target.table)+
      ' <span class="muted">'+escHtml(target.table_code||target.datasource_code||('数据源 #'+target.datasource_id))+'</span></dd>'+
      '<dt>写入方式</dt><dd><select data-write-mode'+(locked?' disabled':'')+'>'+
      [{value:'insert',label:'仅新增'},{value:'upsert',label:'更新或新增'},{value:'update',label:'仅更新'}].map(function(mode){
        return '<option value="'+mode.value+'"'+(mode.value===(mapping.write_mode||'insert')?' selected':'')+'>'+mode.label+'</option>';
      }).join('')+'</select></dd></dl>';
    var fields=(mapping.fields||[]);
    if(fields.length){
      html+='<div class="plan-section"><h3>抽取字段（'+fields.length+'）</h3><div class="field-chips">'+
        fields.map(function(f){return '<span>'+escHtml(f.name)+'</span>';}).join('')+'</div></div>';
      html+='<div class="plan-section"><h3>数据预览</h3><div class="tblscroll"><table class="list"><thead><tr>'+
        fields.map(function(f){return '<th>'+escHtml(f.name)+'</th>';}).join('')+
        '</tr></thead><tbody><tr>'+fields.map(function(f){return '<td>'+escHtml((f.samples||[])[0]||'—')+'</td>';}).join('')+
        '</tr></tbody></table></div><p style="margin:7px 0 0">共 '+escHtml(mapping.record_count||'—')+
        ' 条记录 · <a href="/preview?file='+fileId+'&amp;result='+selectedResultId+'" target="_blank">打开完整预览与血缘 →</a></p></div>';
    }
    var recs=plan.recommendations||[];
    if(recs.length&&!locked){
      html+='<div class="plan-section"><h3>推荐目标表</h3><div class="rec-list">'+recs.map(function(r,i){
        return '<div class="rec-item"><div class="rec-info"><b>'+escHtml(r.table)+'</b><span>'+
          escHtml(r.table_code||r.datasource_code||('数据源 #'+r.datasource_id))+' · 匹配度 '+Math.round(Number(r.score||0)*100)+'%'+
          (r.comment?' · '+escHtml(r.comment):'')+'</span></div><button type="button" class="btn ghost mini" data-choose="'+i+'">选择此表</button></div>';
      }).join('')+'</div></div>';
    }
    if(!locked)html+='<div class="plan-section other-tables"><h3>其他目标表</h3>'+
      '<p>推荐列表没有需要的表？可从业务库已有表中选择；平台产品配置表不会列出。</p>'+
      '<button type="button" class="btn ghost mini" data-other-tables>选择其他现有表</button>'+
      '<div class="other-table-panel" data-other-panel hidden>'+
      '<label>业务库<select data-other-datasource></select></label>'+
      '<label>目标表<select data-other-table></select></label>'+
      '<div class="plan-actions"><button type="button" class="btn mini" data-choose-other disabled>使用此表重新规划</button>'+
      '<span class="muted" data-other-status>正在读取业务表…</span></div></div></div>';
    if(mapping.field_map){
      var fmap=mapping.field_map||{},conf=mapping.confidence||{},amb=mapping.ambiguous_fields||{};
      var names=Object.keys(fmap);(mapping.unmapped_fields||[]).forEach(function(n){if(names.indexOf(n)<0)names.push(n);});
      html+='<div class="plan-section"><h3>字段映射</h3>'+
        '<p class="muted">'+(locked?'该结果的入库配置已锁定，可查看回执与血缘。':'已预填高置信度建议；勾选需要入库的字段，至少选择一个。')+'</p>'+
        '<table class="mapping-table"><thead><tr><th>入库</th><th>中文字段</th><th>数据库列</th><th>置信度</th></tr></thead><tbody>'+
        names.map(function(name){
          var selected=!!fmap[name];
          return '<tr><td><input type="checkbox" data-load-field="'+escHtml(name)+'"'+(selected?' checked':'')+(locked?' disabled':'')+' aria-label="入库字段 '+escHtml(name)+'"></td>'+
            '<td>'+escHtml(name)+'</td><td><select data-field="'+escHtml(name)+'"'+(selected?'':' disabled')+(locked?' disabled':'')+'></select></td>'+
            '<td data-confidence="'+escHtml(name)+'" class="muted">'+(selected?escHtml(amb[name]?'建议候选，请确认':Math.round(Number(conf[name]||0)*100)+'%'):'')+'</td></tr>';
        }).join('')+'</tbody></table>';
      if(!locked)html+='<div class="plan-actions"><button type="button" class="btn ghost mini" data-save-map>保存并重新检查</button>'+
        '<span class="muted">仅所选字段会在确认后写入</span></div>';
      html+='</div>';
    }
    if(plan.warnings&&plan.warnings.length)html+='<div class="plan-section"><h3>提示</h3>'+
      plan.warnings.map(function(w){return '<p>· '+escHtml(w)+'</p>';}).join('')+'</div>';
    if(plan.status==='ready'&&!locked)html+='<div class="plan-actions"><button type="button" class="btn" data-confirm>确认并写入数据库</button>'+
      '<span class="muted">将向 '+escHtml(target.table)+' 执行 '+escHtml(mapping.write_mode||'insert')+'</span></div>';
    if(alreadyLoaded)html+='<div class="plan-actions"><button type="button" class="btn ghost mini" data-plan-receipts>查看回执与隔离记录</button>'+
      '<a href="/preview?file='+fileId+'&amp;result='+selectedResultId+'" target="_blank">查看记录与入库血缘 →</a></div>';
    html+='</div>';planNode.innerHTML=html;
    if(mapping.field_map){
      var fmap=mapping.field_map||{},amb=mapping.ambiguous_fields||{};
      var columns=mapping.available_columns||[];
      planNode.querySelectorAll('[data-field]').forEach(function(select){
        var name=select.getAttribute('data-field');
        var suggested=(amb[name]||[]).map(function(item){return item.target_column;});
        var ordered=suggested.slice();
        columns.forEach(function(column){
          if(ordered.indexOf(column.name)<0)ordered.push(column.name);
        });
        ordered.forEach(function(columnName){
          var column=columns.filter(function(item){return item.name===columnName;})[0]||{};
          addSelectOption(select,columnName,columnName+(column.comment?' · '+column.comment:''));
        });
        if(fmap[name])select.value=fmap[name];
        else{
          var preferred=ordered.filter(function(columnName){
            var column=columns.filter(function(item){return item.name===columnName;})[0];
            return column&&!column.primary&&column.default==null;
          });
          if(preferred.length)select.value=preferred[0];
          else if(ordered.length)select.value=ordered[0];
        }
      });
      planNode.querySelectorAll('[data-load-field]').forEach(function(checkbox){
        checkbox.onchange=function(){
          var name=checkbox.getAttribute('data-load-field');
          var select=planNode.querySelector('[data-field="'+CSS.escape(name)+'"]');
          var confidence=planNode.querySelector('[data-confidence="'+CSS.escape(name)+'"]');
          select.disabled=!checkbox.checked;
          if(!checkbox.checked){confidence.textContent='';return;}
          var suggestion=(amb[name]||[])[0];
          confidence.textContent=amb[name]?'建议候选，请确认':
            Math.round(Number((suggestion&&suggestion.confidence)||conf[name]||0)*100)+'%';
        };
      });
    }
    planNode.querySelectorAll('[data-choose]').forEach(function(btn){
      btn.onclick=function(){var r=recs[Number(btn.getAttribute('data-choose'))];
        replan({target_table:r.table,datasource_id:r.datasource_id,
          datasource_code:r.datasource_code,table_code:r.table_code,
          field_map:null,field_aliases:null},btn);};
    });
    var other=planNode.querySelector('[data-other-tables]'),otherPanel=planNode.querySelector('[data-other-panel]');
    if(other)other.onclick=function(){openOtherTables(otherPanel,other);};
    var chooseOther=planNode.querySelector('[data-choose-other]');
    if(chooseOther)chooseOther.onclick=function(){
      var ds=otherPanel.querySelector('[data-other-datasource]').value;
      var table=otherPanel.querySelector('[data-other-table]').value;
      if(!ds||!table)return;
      replan({target_table:table,datasource_id:null,datasource_code:ds,
        table_code:ds+'.'+table,field_map:null,field_aliases:null},chooseOther);
    };
    var writeMode=planNode.querySelector('[data-write-mode]');
    if(writeMode)writeMode.onchange=function(){
      var mapped=Object.keys(mapping.field_map||{}).map(function(name){return mapping.field_map[name];});
      var keys=(mapping.business_key||[]).filter(function(key){return mapped.indexOf(key)>=0;});
      replan({write_mode:writeMode.value,business_keys:writeMode.value==='insert'?[]:keys},writeMode);
    };
    var save=planNode.querySelector('[data-save-map]');
    if(save)save.onclick=function(){
      var patch={field_map:{}};
      planNode.querySelectorAll('[data-load-field]').forEach(function(checkbox){
        if(!checkbox.checked)return;
        var input=planNode.querySelector('[data-field="'+CSS.escape(checkbox.getAttribute('data-load-field'))+'"]');
        var value=input.value.trim();if(value)patch.field_map[checkbox.getAttribute('data-load-field')]=value;
      });replan(patch,save);
    };
    var confirm=planNode.querySelector('[data-confirm]');
    if(confirm)confirm.onclick=confirmLoad;
    var receipts=planNode.querySelector('[data-plan-receipts]');
    if(receipts)receipts.onclick=function(){openReceiptDrawer(fileId,selectedResultId);};
    scrollBottom();
  }
  function confirmLoad(){
    if(busy||!selectedResultId)return;
    var resultId=selectedResultId,button=planNode&&planNode.querySelector('[data-confirm]');
    var plan=currentPlan||{},target=plan.target||{};
    if(!window.confirm('仅将抽取结果 #'+resultId+' 写入 '+target.table+'（'+target.table_code+'）？\n此操作会修改业务数据库，其他结果不受影响。'))return;
    phase='loading';setBusy(true);if(button)button.disabled=true;addProgress('正在确认映射并写入所选结果');
    api('/api/extract-results/'+resultId+'/load-plan/apply',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({intent:Object.assign({},currentIntent,{confirmed:true})})}).then(function(){
      stateBadge('所选结果正在入库','cyan');poll();
    }).catch(function(err){
      stopProgress(err.message);phase='idle';setBusy(false);if(button)button.disabled=false;stateBadge('入库未启动','red');
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function finishLoad(status){
    phase='idle';setBusy(false);stateBadge(status.error?'入库失败':'结果入库完成',status.error?'red':'green');
    var resultId=selectedResultId;
    Promise.all([api('/api/extract-results/'+resultId),api('/api/extract-results/'+resultId+'/load-log')]).then(function(values){
      var result=values[0].result||values[0],logs=values[1];
      var receipts=logs.items||logs.receipts||logs.load_logs||(Array.isArray(logs)?logs:[]);
      var binding=values[0].load_binding||{},failed=(binding.status==='failed'||status.error);
      var html='<div class="result-box '+(failed?'err':'')+'"><b>抽取结果 #'+escHtml(resultId)+(failed?' 入库失败':' 入库完成')+'</b><br>'+
        '目标：'+escHtml(binding.target_table||'—')+'<br>回执：'+escHtml(receipts.length)+' 条<br>'+
        '<button type="button" class="btn ghost mini" data-result-receipts>查看回执与隔离记录</button> '+
        '<a href="/preview?file='+fileId+'&amp;result='+resultId+'" target="_blank">查看记录与入库血缘 →</a></div>';
      var body=addMessage('assistant',html);
      var receiptButton=body.querySelector('[data-result-receipts]');
      if(receiptButton)receiptButton.onclick=function(){openReceiptDrawer(fileId,resultId);};
      if(status.error)addMessage('assistant','<div class="result-box err">'+escHtml(status.error)+'</div>');
      refreshRecentTasks();
      return loadSourceResults(false);
    }).catch(function(err){addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');});
  }
  function openExistingSource(id){
    fileId=Number(id);descriptionIntent={file_id:fileId};currentIntent=baseIntent();
    phase='processing';setBusy(true);stateBadge('正在读取已有资料','blue');
    addMessage('user','继续处理资料 #'+fileId);
    api('/api/sources/'+fileId+'/stage-results').then(function(result){
      currentFileName=(result.parse&&result.parse.file_name)||currentFileName;
      renderStageResult('parse',result.parse||result);
      return loadSourceResults(true);
    }).then(function(){
      phase='idle';setBusy(false);stateBadge('已读取资料，请选择结果','green');refreshRecentTasks();scrollBottom();
    }).catch(function(err){
      phase='idle';setBusy(false);stateBadge('资料读取失败','red');
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function newChat(){
    if(busy)return;
    if(expanded)setComposerExpanded(false);
    clearTimeout(timer);fileId=null;currentFileName='';currentIntent=null;descriptionIntent=null;currentPlan=null;phase='idle';planNode=null;progressNode=null;
    stageNodes={};stagePending={};completedStages={};tableOptions=null;results=[];resultNode=null;selectedResultId=null;resultIntents={};setFiles(null);
    $('prompt').value='';$('messages').querySelectorAll('.msg').forEach(function(n){n.remove();});
    $('welcome').hidden=false;stateBadge('准备就绪','blue');refreshRecentTasks();updateSend();
    if(new URLSearchParams(location.search).has('file'))history.replaceState(null,'',location.pathname);
  }
  $('pickFile').onclick=function(){$('fileInput').click();};
  $('welcomeUpload').onclick=function(){if(!busy){$('fileInput').click();$('prompt').focus();}};
  $('fileInput').onchange=function(){chooseFiles(this.files);};
  $('removeFile').onclick=function(){setFiles(null);};
  $('expandComposer').onclick=function(){setComposerExpanded(!expanded);};
  document.addEventListener('keydown',function(e){
    if(e.key==='Escape'&&expanded){e.preventDefault();setComposerExpanded(false);$('expandComposer').focus();}
  });
  $('send').onclick=send;
  $('newChat').onclick=newChat;
  $('prompt').oninput=updateSend;
  $('prompt').onkeydown=function(e){if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();send();}};
  document.querySelectorAll('[data-example]').forEach(function(btn){
    btn.onclick=function(){if(busy)return;$('prompt').value=btn.getAttribute('data-example');updateSend();$('prompt').focus();};
  });
  ['dragenter','dragover'].forEach(function(ev){$('dropZone').addEventListener(ev,function(e){e.preventDefault();if(!busy)$('dropZone').classList.add('on');});});
  ['dragleave','drop'].forEach(function(ev){$('dropZone').addEventListener(ev,function(e){e.preventDefault();$('dropZone').classList.remove('on');});});
  $('dropZone').addEventListener('drop',function(e){var files=e.dataTransfer.files;if(files.length&&!busy)chooseFiles(files);});
  var initialSource=new URLSearchParams(location.search).get('file');
  if(initialSource)openExistingSource(initialSource);
  else stateBadge('准备就绪','blue');
  refreshRecentTasks();updateSend();
})();
