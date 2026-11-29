(function(){
  'use strict';
  var file=null,uploads=[],currentIntent=null,currentPlan=null,fileId=null,phase='idle',timer=null;
  var planNode=null,progressNode=null,seenLogs=0,busy=false,expanded=false;
  var stageNodes={},stagePending={},tableOptions=null,results=[],resultNode=null;
  var selectedResultId=null,resultIntents={},descriptionIntent=null,resultRequest=0;
  var currentFileName='',completedStages={},drawerReturnFocus=null,pendingAction=null;
  var historyItems=[],historyLimit=10,historyQuery='',historyRequest=0;
  var projectChoices=[],currentProjectId='',collapsedProjects={};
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
  function drawerButton(label,url,title){
    return '<button type="button" class="linkbtn" data-chat-drawer="'+escHtml(url)+
      '" data-chat-drawer-title="'+escHtml(title||label)+'">'+escHtml(label)+'</button>';
  }
  function openChatDrawer(url,title){
    if(!url||url.charAt(0)!=='/'||url.charAt(1)==='/')return;
    var drawer=$('chatLinkDrawer');
    drawerReturnFocus=document.activeElement;
    $('chatLinkTitle').textContent=title||'详情';
    $('chatLinkOpen').href=url;$('chatLinkOpen').hidden=false;
    $('chatLinkLoading').hidden=false;
    $('chatLinkFrame').src=url;
    animDrawerOpen(drawer);$('chatLinkClose').focus();
  }
  function closeChatDrawer(){
    var drawer=$('chatLinkDrawer');
    if(drawer.hidden)return;
    animDrawerClose(drawer);
    setTimeout(function(){if(drawerReturnFocus&&drawerReturnFocus.isConnected)drawerReturnFocus.focus();},260);
  }
  function scrollBottom(){
    requestAnimationFrame(function(){var box=$('messages');box.scrollTop=box.scrollHeight;});
  }
  function addMessage(role,html,cls){
    $('welcome').hidden=true;
    var row=document.createElement('div');row.className='msg '+role;
    var avatar=document.createElement(role==='assistant'?'img':'div');avatar.className='avatar';
    if(role==='assistant'){avatar.src='/static/assets/xiaowen-avatar.png';avatar.alt='小文';}
    else avatar.textContent='我';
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
    $('commandSuggestions').hidden=!hasDoc||phase!=='idle';
    if(hasDoc)$('taskLink').onclick=function(){openChatDrawer('/process?file='+fileId+'&embed=drawer','资料处理');};
  }
  function historyState(item){
    var loaded=(item.load_bindings||[]).some(function(b){return b.status==='ready'||b.status==='loaded';});
    var extracts=item.extract_results||[];
    if(loaded||item.state==='loaded')return {label:'已入库',color:'green'};
    if(item.state==='failed'||extracts.some(function(r){return r.status==='failed';}))return {label:'处理失败',color:'red'};
    if(item.state==='loading'||extracts.some(function(r){return r.status==='running';}))return {label:'处理中',color:'blue'};
    var states={pending:['待处理','gray'],parsing:['解析中','blue'],processing:['处理中','blue'],
      ready:['已解析','green'],to_extract:['待抽取','orange'],to_review:['待校验','purple'],
      to_load:['待入库','yellow'],edited:['已修改','yellow'],confirmed:['已确认','green'],rejected:['已拒绝','red']};
    if(states[item.state])return {label:states[item.state][0],color:states[item.state][1]};
    if(extracts.length)return {label:'待规划',color:'yellow'};
    return {label:'已上传',color:'gray'};
  }
  function filteredHistory(){
    if(!historyQuery)return historyItems;
    return historyItems.filter(function(item){
      return String(item.name||'').toLowerCase().indexOf(historyQuery)>=0||String(item.id).indexOf(historyQuery)>=0;
    });
  }
  function renderRecentTasks(){
    var items=filteredHistory(),box=$('recentTasks'),more=$('showMoreHistory');box.innerHTML='';
    more.hidden=items.length<=historyLimit;more.disabled=busy;
    more.textContent='显示更多'+(items.length>historyLimit?'（还有 '+(items.length-historyLimit)+' 条）':'');
    if(!items.length){box.innerHTML='<div class="side-empty">'+(historyQuery?'未找到匹配的资料':'暂无会话历史')+'</div>';return;}
    var groups={},order=projectChoices.map(function(p){return String(p.id);});
    projectChoices.forEach(function(p){groups[String(p.id)]={name:p.name,items:[]};});
    items.forEach(function(item){
      var key=String(item.project_id||'unknown');
      if(!groups[key]){groups[key]={name:item.project_name||'未分类项目',items:[]};order.push(key);}
      groups[key].items.push(item);
    });
    var remaining=historyLimit;
    order.forEach(function(key){
      var data=groups[key];if(!data)return;
      if(remaining<=0&&data.items.length)return;
      var group=document.createElement('section');group.className='history-group';
      var groupId='history-group-'+key,open=historyQuery||!collapsedProjects[key];
      var title=document.createElement('button');title.type='button';title.className='history-group-title';
      title.setAttribute('aria-expanded',open?'true':'false');title.setAttribute('aria-controls',groupId);
      var chevron=document.createElement('span');chevron.className='history-chevron';chevron.textContent=open?'⌄':'›';
      var name=document.createElement('span');name.className='history-group-name';name.textContent=data.name;
      var count=document.createElement('small');count.textContent=data.items.length+' 份资料';
      title.appendChild(chevron);title.appendChild(name);title.appendChild(count);
      title.onclick=function(){
        collapsedProjects[key]=open;localStorage.setItem('c1_collapsed_projects',JSON.stringify(collapsedProjects));
        renderRecentTasks();
      };
      group.appendChild(title);
      var content=document.createElement('div');content.className='history-group-items';content.id=groupId;content.hidden=!open;
      data.items.slice(0,remaining).forEach(function(item){
        remaining--;
        var button=document.createElement('button'),active=Number(item.id)===Number(fileId),state=historyState(item);
        button.type='button';button.className='recent-item'+(active?' on':'');button.disabled=busy;
        button.title=(item.name||('资料 #'+item.id))+' · 资料 #'+item.id+' · '+state.label;
        if(active)button.setAttribute('aria-current','true');
        button.onclick=function(){if(!busy)openExistingSource(item.id);};
        var ext=(item.name||'DOC').split('.').pop().slice(0,3);
        var icon=document.createElement('span');icon.textContent=ext;
        var copy=document.createElement('span');copy.className='recent-copy';
        var name=document.createElement('b');name.textContent='资料 #'+item.id+' · '+(item.name||'未命名资料');
        var meta=document.createElement('small');
        var badge=document.createElement('span');badge.className='badge '+state.color+' history-state';badge.textContent=state.label;
        var detail=document.createElement('span');detail.className='history-time';
        var resultCount=(item.extract_results||[]).length;
        detail.textContent=(resultCount?resultCount+' 个结果':'暂无结果')+' · '+fmtTime(item.updated_at);
        meta.appendChild(badge);meta.appendChild(detail);copy.appendChild(name);copy.appendChild(meta);
        button.appendChild(icon);button.appendChild(copy);content.appendChild(button);
      });
      group.appendChild(content);box.appendChild(group);
    });
  }
  function refreshRecentTasks(){
    var request=++historyRequest;
    api('/api/projects').then(function(data){
      if(request!==historyRequest)return;
      projectChoices=data.items||[];
      var saved=localStorage.getItem('c1_project_id');
      var valid=projectChoices.filter(function(p){return String(p.id)===saved;})[0];
      currentProjectId=String(valid?valid.id:(projectChoices[0]||{}).id||'');
      try{collapsedProjects=JSON.parse(localStorage.getItem('c1_collapsed_projects')||'{}')||{};}catch(_err){collapsedProjects={};}
      return Promise.all(projectChoices.map(function(project){
        return api('/api/sources?size=200&project_id='+encodeURIComponent(project.id)).then(function(result){
          return (result.items||[]).map(function(item){return Object.assign({},item,{project_id:project.id,project_name:project.name});});
        });
      })).then(function(groups){
        if(request!==historyRequest)return;
        historyItems=groups.flat();renderRecentTasks();
      });
    }).catch(function(){
      if(request!==historyRequest)return;
      $('recentTasks').innerHTML='<div class="side-empty">会话历史暂不可用</div>';
      $('showMoreHistory').hidden=true;
    });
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
    $('send').disabled=busy||(!uploads.length&&!fileId)||!$('prompt').value.trim();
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
    $('chatProjectAdd').disabled=v;
    $('historySearch').disabled=v;$('showMoreHistory').disabled=v;
    document.querySelectorAll('.recent-item').forEach(function(button){button.disabled=v;});
    document.querySelectorAll('[data-command]').forEach(function(button){button.disabled=v;});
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
      var report=data.report_available?' · '+drawerButton('打开解析报告','/files/'+fileId+'/'+encodeURIComponent('解析报告.html'),'解析报告'):'';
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
        '<p>'+drawerButton('打开资料处理','/process?file='+fileId+'&embed=drawer','资料处理')+'</p>';return;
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
      currentPlan=plan;syncIntentFromPlan(plan);renderPlan(plan);showPlanStatus(plan);
    }).catch(function(err){
      if(request!==resultRequest)return;
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
      stateBadge('方案读取失败','red');
    }).then(function(){
      if(request===resultRequest){setBusy(false);scrollBottom();}
    });
  }
  function baseIntent(){return Object.assign({},descriptionIntent||{});}
  function syncIntentFromPlan(plan){
    if(!currentIntent)currentIntent=baseIntent();
    var target=plan.target||{},mapping=plan.mapping||{};
    ['datasource_id','datasource_code','table_code'].forEach(function(key){if(target[key]!=null)currentIntent[key]=target[key];});
    if(target.table)currentIntent.target_table=target.table;
    if(mapping.field_map)currentIntent.field_map=mapping.field_map;
    if(mapping.write_mode)currentIntent.write_mode=mapping.write_mode;
    if(mapping.business_key)currentIntent.business_keys=mapping.business_key;
  }
  function loadStageResult(kind,force){
    if(stageNodes[kind]&&!force)return Promise.resolve();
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
      refreshRecentTasks();setBusy(false);scrollBottom();
    }).catch(function(err){
      stateBadge('结果读取失败','red');setBusy(false);
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function renderCommandConfirmation(response){
    var info=response.confirmation||{};
    var card=addMessage('assistant','','plan-card command-card');
    card.innerHTML='<div class="plan-head"><b>'+escHtml(info.title||'请确认操作')+'</b></div><div class="plan-body">'+
      '<p>'+escHtml(info.summary||'')+'</p><div class="plan-actions">'+
      '<button type="button" class="btn" data-command-confirm>确认执行</button>'+
      '<button type="button" class="btn ghost mini" data-command-cancel>取消</button>'+
      '<span class="muted">只有确认后才会执行</span></div></div>';
    card.querySelector('[data-command-confirm]').onclick=function(){executeCommandAction(pendingAction,true);};
    card.querySelector('[data-command-cancel]').onclick=function(){
      pendingAction=null;card.remove();addMessage('assistant','已取消，没有执行任何操作。');
      setBusy(false);stateBadge('已取消','green');updateSend();
    };
  }
  function executeCommandAction(action,confirmed){
    if(!action||busy)return;
    if(!confirmed&&['reparse','reextract','load'].indexOf(action.action)>=0)pendingAction=action;
    else pendingAction=null;
    setBusy(true);stateBadge('正在理解操作','blue');
    api('/api/chat/execute',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({file_id:Number(fileId),selected_result_id:selectedResultId,action:action,confirmed:confirmed===true})}).then(function(response){
      if(response.requires_confirmation){setBusy(false);stateBadge('等待确认','yellow');renderCommandConfirmation(response);return;}
      pendingAction=null;
      if(response.action.action==='select_result'){
        setBusy(false);selectResult(response.result_id);addMessage('assistant',escHtml(response.message||'已切换结果。'));return;
      }
      if(response.background){
        phase=response.action.action==='load'?'loading':'processing';
        addProgress(response.message);stateBadge(response.action.action==='load'?'正在入库':'正在重新解析','cyan');poll();return;
      }
      var refresh=response.refresh||{};
      var waits=[];
      if(refresh.source)waits.push(loadSourceResults(false));
      if(refresh.parse)waits.push(loadStageResult('parse',true));
      return Promise.all(waits).then(function(){
        if(response.plan){currentPlan=response.plan;syncIntentFromPlan(response.plan);renderPlan(response.plan);showPlanStatus(response.plan);}
        else if(refresh.plan&&response.result_id)return selectResult(response.result_id);
      }).then(function(){
        if(response.action.action==='show_receipts')openReceiptDrawer(fileId,response.result_id||selectedResultId);
        if(response.action.action==='open_preview'&&response.result_id){
          openChatDrawer('/preview?file='+fileId+'&result='+response.result_id+'&embed=drawer','完整数据预览');
        }
        var text=response.message||'操作已完成。';
        if(response.action.action==='preview'){
          var d=response.data||{};text+=' 预计新增 '+Number(d.insert||0)+' 条、更新 '+Number(d.update||0)+
            ' 条、跳过 '+Number(d.skip||0)+' 条、隔离 '+Number(d.quarantine||0)+' 条。';
        }
        addMessage('assistant','<div class="result-box">'+escHtml(text)+'</div>');
        setBusy(false);stateBadge('操作完成','green');refreshRecentTasks();scrollBottom();
      });
    }).catch(function(err){
      pendingAction=null;setBusy(false);stateBadge('操作未执行','red');
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function sendCommand(){
    var message=$('prompt').value.trim();if(!message||!fileId||busy)return;
    if(pendingAction&&/^(确认|确定|可以|执行)$/.test(message)){var action=pendingAction;$('prompt').value='';executeCommandAction(action,true);return;}
    if(pendingAction&&/^(取消|算了|不执行)$/.test(message)){
      pendingAction=null;$('prompt').value='';updateSend();stateBadge('已取消','green');
      document.querySelectorAll('.command-card').forEach(function(card){card.remove();});
      addMessage('assistant','已取消，没有执行任何操作。');return;
    }
    if(pendingAction){
      pendingAction=null;
      document.querySelectorAll('.command-card').forEach(function(card){card.remove();});
    }
    addMessage('user',escHtml(message));$('prompt').value='';updateSend();setBusy(true);stateBadge('正在理解操作','blue');
    api('/api/chat/interpret',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({file_id:Number(fileId),selected_result_id:selectedResultId,message:message})}).then(function(response){
      var action=response.action||{};
      if(action.action==='clarify'){setBusy(false);stateBadge('等待补充信息','yellow');addMessage('assistant',escHtml(action.message||'请补充操作信息。'));return;}
      setBusy(false);return executeCommandAction(action,false);
    }).catch(function(err){
      setBusy(false);stateBadge('理解失败','red');addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function send(){
    if(busy||!$('prompt').value.trim())return;
    if(!uploads.length){sendCommand();return;}
    if(!currentProjectId){addMessage('assistant','<div class="result-box err">请先选择或新建项目。</div>');return;}
    var projectId=currentProjectId;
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
        body:JSON.stringify({files:encoded.map(function(data,i){return {name:pending[i].name,data:data};}),project_id:Number(projectId),intent:currentIntent})});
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
      currentPlan=plan;syncIntentFromPlan(plan);renderPlan(plan);showPlanStatus(plan);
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
      var sampleRows=fields.reduce(function(max,f){return Math.max(max,(f.samples||[]).length);},0);
      var previewRows=Math.min(5,sampleRows),rows='';
      for(var rowIndex=0;rowIndex<previewRows;rowIndex++){
        rows+='<tr>'+fields.map(function(f){
          var value=(f.samples||[])[rowIndex];
          return '<td>'+escHtml(value==null?'—':value)+'</td>';
        }).join('')+'</tr>';
      }
      html+='<div class="plan-section"><h3>数据预览（前 '+previewRows+' 条）</h3><div class="tblscroll"><table class="list"><thead><tr>'+
        fields.map(function(f){return '<th>'+escHtml(f.name)+'</th>';}).join('')+
        '</tr></thead><tbody>'+rows+'</tbody></table></div><p style="margin:7px 0 0">共 '+escHtml(mapping.record_count==null?'—':mapping.record_count)+
        ' 条记录 · '+drawerButton('打开完整预览与血缘','/preview?file='+fileId+'&result='+selectedResultId+'&embed=drawer','完整预览与血缘')+'</p></div>';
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
      drawerButton('查看记录与入库血缘','/preview?file='+fileId+'&result='+selectedResultId+'&embed=drawer','记录与入库血缘')+'</div>';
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
        drawerButton('查看记录与入库血缘','/preview?file='+fileId+'&result='+resultId+'&embed=drawer','记录与入库血缘')+'</div>';
      var body=addMessage('assistant',html);
      var receiptButton=body.querySelector('[data-result-receipts]');
      if(receiptButton)receiptButton.onclick=function(){openReceiptDrawer(fileId,resultId);};
      if(status.error)addMessage('assistant','<div class="result-box err">'+escHtml(status.error)+'</div>');
      refreshRecentTasks();
      return loadSourceResults(false);
    }).catch(function(err){addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');});
  }
  function resetTaskState(){
    clearTimeout(timer);timer=null;resultRequest++;
    fileId=null;currentFileName='';currentIntent=null;descriptionIntent=null;currentPlan=null;phase='idle';planNode=null;progressNode=null;pendingAction=null;
    stageNodes={};stagePending={};completedStages={};tableOptions=null;results=[];resultNode=null;selectedResultId=null;resultIntents={};
    setFiles(null);$('prompt').value='';$('messages').querySelectorAll('.msg').forEach(function(n){n.remove();});
    $('welcome').hidden=false;renderRecentTasks();
    if(!$('chatLinkDrawer').hidden)closeChatDrawer();
    if(typeof closeReceiptDrawer==='function')closeReceiptDrawer();
  }
  function openExistingSource(id){
    if(busy)return;
    resetTaskState();
    fileId=Number(id);descriptionIntent={file_id:fileId};currentIntent=baseIntent();renderRecentTasks();
    phase='processing';setBusy(true);stateBadge('正在读取已有资料','blue');
    history.replaceState(null,'','/chat?file='+fileId);
    api('/api/sources/'+fileId+'/stage-results').then(function(result){
      currentFileName=(result.parse&&result.parse.file_name)||currentFileName;
      renderStageResult('parse',result.parse||result);
      return loadSourceResults(true);
    }).then(function(){
      phase='idle';setBusy(false);stateBadge('已读取资料，请选择结果','green');refreshRecentTasks();scrollBottom();
    }).catch(function(err){
      phase='idle';setBusy(false);stateBadge('资料读取失败','red');refreshRecentTasks();
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function newChat(){
    if(busy)return;
    if(expanded)setComposerExpanded(false);
    resetTaskState();stateBadge('准备就绪','blue');refreshRecentTasks();updateSend();
    if(new URLSearchParams(location.search).has('file'))history.replaceState(null,'',location.pathname);
  }
  $('pickFile').onclick=function(){$('fileInput').click();};
  $('welcomeUpload').onclick=function(){if(!busy){$('fileInput').click();$('prompt').focus();}};
  $('fileInput').onchange=function(){chooseFiles(this.files);};
  $('removeFile').onclick=function(){setFiles(null);};
  $('expandComposer').onclick=function(){setComposerExpanded(!expanded);};
  document.addEventListener('keydown',function(e){
    if(e.key==='Escape'&&!$('chatLinkDrawer').hidden){e.preventDefault();closeChatDrawer();return;}
    if(e.key==='Escape'&&expanded){e.preventDefault();setComposerExpanded(false);$('expandComposer').focus();}
  });
  document.addEventListener('click',function(e){
    var trigger=e.target.closest?e.target.closest('[data-chat-drawer]'):null;
    if(!trigger)return;
    e.preventDefault();openChatDrawer(trigger.getAttribute('data-chat-drawer'),trigger.getAttribute('data-chat-drawer-title'));
  });
  $('chatLinkClose').onclick=closeChatDrawer;
  $('chatLinkFrame').addEventListener('load',function(){$('chatLinkLoading').hidden=true;});
  $('send').onclick=send;
  $('newChat').onclick=newChat;
  $('chatProjectAdd').onclick=function(){
    var name=(prompt('新项目名称')||'').trim();if(!name)return;
    api('/api/projects',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:name})}).then(function(result){
      localStorage.setItem('c1_project_id',String(result.id));refreshRecentTasks();
    }).catch(function(err){alert(err.message||'创建项目失败');});
  };
  $('historySearch').oninput=function(){historyQuery=this.value.trim().toLowerCase();historyLimit=10;renderRecentTasks();};
  $('showMoreHistory').onclick=function(){if(!busy){historyLimit+=10;renderRecentTasks();}};
  $('prompt').oninput=updateSend;
  $('prompt').onkeydown=function(e){if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();send();}};
  document.querySelectorAll('[data-example]').forEach(function(btn){
    btn.onclick=function(){if(busy)return;$('prompt').value=btn.getAttribute('data-example');updateSend();$('prompt').focus();};
  });
  document.querySelectorAll('[data-command]').forEach(function(btn){
    btn.onclick=function(){if(busy||!fileId)return;$('prompt').value=btn.getAttribute('data-command');updateSend();sendCommand();};
  });
  ['dragenter','dragover'].forEach(function(ev){$('dropZone').addEventListener(ev,function(e){e.preventDefault();if(!busy)$('dropZone').classList.add('on');});});
  ['dragleave','drop'].forEach(function(ev){$('dropZone').addEventListener(ev,function(e){e.preventDefault();$('dropZone').classList.remove('on');});});
  $('dropZone').addEventListener('drop',function(e){var files=e.dataTransfer.files;if(files.length&&!busy)chooseFiles(files);});
  var initialSource=new URLSearchParams(location.search).get('file');
  if(initialSource)openExistingSource(initialSource);
  else stateBadge('准备就绪','blue');
  refreshRecentTasks();updateSend();
})();
