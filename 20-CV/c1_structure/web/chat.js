(function(){
  'use strict';
  var file=null,uploads=[],currentIntent=null,currentPlan=null,fileId=null,phase='idle',timer=null;
  var planNode=null,progressNode=null,seenLogs=0,busy=false,expanded=false;
  var stageNodes={},stagePending={},tableOptions=null,results=[],resultNode=null;
  var selectedResultId=null,resultIntents={},descriptionIntent=null,resultRequest=0;
  var currentFileName='',completedStages={},drawerReturnFocus=null,pendingAction=null;
  var historyItems=[],historyLimit=10,historyQuery='',historyRequest=0;
  var projectChoices=[],currentProjectId='',collapsedProjects={},threadId=null,currentThreadTitle='';
  var threadDocuments=[],docStates={},renameTarget=null,sidebarCollapsed=false,docRequest=0;
  var sidebarWidth=264,pollRequest=0;
  var allowedFile=/\.(png|jpe?g|bmp|webp|tiff?|pdf|csv|txt|md)$/i,maxFileSize=20*1024*1024;
  var $=function(id){return document.getElementById(id);};
  var statusNames={ready:'等待确认',waiting_target:'等待选择目标表',target_missing:'目标表不存在',
    target_ambiguous:'目标表有歧义',mapping_incomplete:'请选择入库字段',no_records:'没有抽取记录',
    rule_empty:'规则生成失败',loaded:'入库完成',loading:'入库中',error:'处理失败'};

  function requestId(){
    if(window.crypto&&window.crypto.randomUUID)return window.crypto.randomUUID().replace(/-/g,'').slice(0,24);
    return Date.now().toString(36)+Math.random().toString(36).slice(2,10);
  }
  function requestError(message,id){
    var err=new Error(message+(id?'（请求编号：'+id+'）':''));
    err.requestId=id||'';return err;
  }
  function api(url,options){
    options=Object.assign({},options||{});
    var id=requestId();options.headers=Object.assign({},options.headers||{}, {'X-Request-ID':id});
    var longCall=/^\/api\/chat\/(message|interpret|execute)$/.test(url);
    var launchCall=/^\/api\/(auto\/process|upload)$/.test(url);
    var wait=options.timeout===undefined?(longCall?150000:launchCall?0:30000):Number(options.timeout);
    var controller=new AbortController(),timeout=null;
    if(wait>0){timeout=setTimeout(function(){controller.abort();},wait);if(timeout.unref)timeout.unref();}
    options.signal=controller.signal;delete options.timeout;
    return fetch(url,options).then(function(r){
      var responseId=r.headers.get('x-request-id')||id;
      return r.json().catch(function(){return {};}).then(function(j){
        if(!r.ok||j.ok===false)throw requestError(j.error||j.message||('HTTP '+r.status),responseId);
        return j;
      });
    }).catch(function(err){
      if(controller.signal.aborted)throw requestError('请求等待超时，请检查网络后重试',id);
      if(err.requestId)throw err;
      throw requestError(err.message||'网络请求失败',id);
    }).finally(function(){if(timeout)clearTimeout(timeout);});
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
  function plainText(html){
    return String(html||'').replace(/<br\s*\/?\s*>/gi,'\n').replace(/<[^>]*>/g,'').trim();
  }
  function saveThreadContext(){
    if(!threadId)return;
    api('/api/chat/threads/'+threadId,{method:'PATCH',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({file_id:fileId,selected_result_id:selectedResultId})}).catch(function(){});
  }
  function persistMessage(role,text,kind,payload,docId){
    if(!threadId)return;
    // 存历史失败只影响刷新恢复，不能中断当前消息的渲染与后续流程。
    try{
      api('/api/chat/threads/'+threadId+'/messages',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({role:role,content_text:plainText(text),kind:kind||'text',payload:payload||null,
          doc_id:docId===undefined?fileId:docId})}).catch(function(){});
    }catch(err){}
  }
  function addMessage(role,html,cls,record,docId,payload){
    $('welcome').hidden=true;
    var owner=docId===undefined?fileId:docId;
    var row=document.createElement('div');row.className='msg '+role;
    var avatar=document.createElement(role==='assistant'?'img':'div');avatar.className='avatar';
    if(role==='assistant'){avatar.src='/static/assets/xiaowen-avatar-corporate-classic-v9.png';avatar.alt='小文';}
    else avatar.textContent='我';
    var body=document.createElement('div');body.className=cls||'bubble';
    if(owner&&threadDocuments.length>1){
      var doc=threadDocuments.filter(function(item){return Number(item.doc_id)===Number(owner);})[0];
      var tag=document.createElement('span');tag.className='message-doc';tag.textContent=doc?doc.file_name:'资料 #'+owner;body.appendChild(tag);
    }
    body.insertAdjacentHTML('beforeend',html);
    row.appendChild(avatar);row.appendChild(body);$('messages').appendChild(row);scrollBottom();
    if(record!==false){
      var storeText=body.textContent||body.innerText||plainText(html);
      // 抽屉按钮文字不进正文，刷新后由 payload 重建，避免重复显示。
      if(payload&&payload.drawer_url&&body.querySelectorAll){
        var clone=body.cloneNode(true);
        clone.querySelectorAll('[data-chat-drawer]').forEach(function(node){node.remove();});
        storeText=clone.textContent||clone.innerText||storeText;
      }
      persistMessage(role,storeText,'text',payload||null,owner);
    }
    return body;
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
  function closeDocMenu(restoreFocus){
    var menu=$('docSwitcherMenu'),trigger=$('docSwitcher');
    if(menu.hidden)return;
    menu.hidden=true;trigger.setAttribute('aria-expanded','false');
    if(restoreFocus)trigger.focus();
  }
  function openUploadPicker(){
    closeDocMenu(false);$('fileInput').click();$('prompt').focus();
  }
  function renderDocMenu(){
    var menu=$('docSwitcherMenu');menu.innerHTML='';
    function action(key,label,help,icon,handler){
      var button=document.createElement('button');button.type='button';button.className='doc-switch-action';
      button.setAttribute('role','menuitem');button.setAttribute('data-doc-action',key);
      button.innerHTML='<span class="doc-switch-action-icon">'+icon+'</span>'+
        '<span class="doc-switch-action-copy"><b>'+escHtml(label)+'</b><small>'+escHtml(help)+'</small></span>';
      button.onclick=function(){closeDocMenu(false);handler();};menu.appendChild(button);
    }
    action('upload','上传文件','从电脑选择文档或图片',
      '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 13V3m-3 3 3-3 3 3M4 12v4h12v-4"/></svg>',openUploadPicker);
    action('existing','选择已有资料','从当前项目中添加',
      '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 5h5l2 2h7v9H3Z"/></svg>',openDocPicker);
    if(threadDocuments.length>1){
      var divider=document.createElement('div');divider.className='doc-switch-divider';menu.appendChild(divider);
      var heading=document.createElement('div');heading.className='doc-switch-heading';heading.textContent='切换当前资料';menu.appendChild(heading);
      threadDocuments.forEach(function(doc){
        var active=!file&&Number(doc.doc_id)===Number(fileId);
        var button=document.createElement('button');button.type='button';button.className='doc-switch-item';
        button.setAttribute('role','menuitemradio');button.setAttribute('aria-checked',active?'true':'false');
        var check=document.createElement('span');check.className='doc-switch-check';check.textContent=active?'✓':'';
        var name=document.createElement('span');name.textContent=doc.file_name;
        var id=document.createElement('small');id.textContent='资料 #'+doc.doc_id;
        button.appendChild(check);button.appendChild(name);button.appendChild(id);
        button.onclick=function(){closeDocMenu(false);if(file)setFiles(null);switchDocument(doc.doc_id);$('docSwitcher').focus();};
        menu.appendChild(button);
      });
    }
  }
  function openDocMenu(){
    if(busy||!currentProjectId)return;
    var menu=$('docSwitcherMenu'),trigger=$('docSwitcher');
    if(!menu.hidden){closeDocMenu(true);return;}
    renderDocMenu();menu.hidden=false;trigger.setAttribute('aria-expanded','true');
    var first=menu.querySelector('[aria-checked=true]')||menu.querySelector('button');
    if(first)first.focus();
  }
  function renderTaskContext(){
    var local=!!file,hasDoc=!!fileId&&!local,textThread=!!threadId&&!hasDoc&&!local;
    var empty=!local&&!hasDoc&&!textThread;
    $('taskContext').hidden=!currentProjectId;
    $('taskContext').classList.toggle('is-empty',empty);
    $('taskContext').classList.toggle('has-file',local);
    $('taskContextCopy').hidden=empty;$('taskDocIcon').hidden=empty;
    $('idpFlow').hidden=!local&&!hasDoc;
    $('headTaskName').textContent=local?file.name:(hasDoc?(currentFileName||'资料 #'+fileId):(textThread?'需求交流':'新对话'));
    var meta=textThread?'文字交流 · 可随时添加文档继续处理':'先交流需求，或添加文档开始处理';
    if(local)meta='文档已就绪 · 填写处理要求后发送';
    else if(textThread)meta='文字交流 · 可随时添加文档继续处理';
    else if(hasDoc){
      var result=results.filter(function(r){return Number(r.id)===selectedResultId;})[0]||{};
      if(phase==='processing')meta='资料 #'+fileId+' · 正在解析与抽取';
      else if(phase==='loading')meta='资料 #'+fileId+' · 结果 #'+selectedResultId+' 正在入库';
      else if(result.id)meta='资料 #'+fileId+' · 结果 #'+result.id+' · '+(result.load_binding?stateBadgeText(result.load_binding.status):extractStatusText(result.status));
      else meta='资料 #'+fileId+(results.length?' · '+results.length+' 个抽取结果，等待选择':' · 已读取');
    }
    $('headTaskMeta').textContent=meta;
    $('taskName').textContent=local?file.name:(textThread?(currentThreadTitle||'需求交流'):(currentFileName||'资料 #'+fileId));
    $('taskMeta').textContent=meta;
    $('taskLink').hidden=!hasDoc;
    $('newChatProject').hidden=!!threadId;
    $('chatProject').disabled=busy||!!threadId;
    $('commandSuggestions').hidden=!hasDoc||phase!=='idle';
    $('removeFile').hidden=!local;
    $('docSwitchControl').hidden=!currentProjectId;
    $('docSwitcherLabel').textContent=local?'更换资料':(hasDoc?'添加 / 切换资料':'添加资料');
    $('docSwitcher').disabled=busy;
    if($('docSwitchControl').hidden)closeDocMenu(false);else renderDocMenu();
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
      return String(item.name||item.title||'').toLowerCase().indexOf(historyQuery)>=0||
        String(item.id).indexOf(historyQuery)>=0||
        (item.documents||[]).some(function(doc){return String(doc.doc_id).indexOf(historyQuery)>=0||
          String(doc.file_name||'').toLowerCase().indexOf(historyQuery)>=0;});
    });
  }
  function renderRecentTasks(){
    var items=filteredHistory(),box=$('recentTasks'),more=$('showMoreHistory');box.innerHTML='';
    more.hidden=items.length<=historyLimit;more.disabled=busy;
    more.textContent='显示更多'+(items.length>historyLimit?'（还有 '+(items.length-historyLimit)+' 条）':'');
    if(!items.length){box.innerHTML='<div class="side-empty">'+(historyQuery?'未找到匹配的会话':'暂无会话历史')+'</div>';return;}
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
      var chevron=document.createElement('span');chevron.className='history-chevron'+(open?' open':'');
      chevron.innerHTML='<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4"/></svg>';
      var name=document.createElement('span');name.className='history-group-name';name.textContent=data.name;
      var count=document.createElement('small');count.textContent=data.items.length+' 个会话';
      title.appendChild(chevron);title.appendChild(name);title.appendChild(count);
      title.onclick=function(){
        collapsedProjects[key]=open;localStorage.setItem('c1_collapsed_projects',JSON.stringify(collapsedProjects));
        renderRecentTasks();
      };
      var heading=document.createElement('div');heading.className='history-group-heading';
      heading.appendChild(title);
      var project=projectChoices.filter(function(p){return String(p.id)===key;})[0];
      if(project){
        var actions=document.createElement('span');actions.className='project-actions';
        var edit=document.createElement('button');edit.type='button';edit.className='iconbtn';edit.title='重命名项目';edit.setAttribute('aria-label','重命名 '+project.name);edit.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="m4 16-1 5 5-1L19 9l-4-4Z"/></svg>';
        edit.disabled=busy;edit.onclick=function(){openRename('project',project);};
        var del=document.createElement('button');del.type='button';del.className='iconbtn danger';del.title='删除项目';del.setAttribute('aria-label','删除 '+project.name);del.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 7h16M9 7V4h6v3M7 7l1 13h8l1-13"/></svg>';
        del.disabled=busy||project.is_default;del.setAttribute('data-default',project.is_default?'true':'false');del.onclick=function(){deleteProject(project);};
        actions.appendChild(edit);actions.appendChild(del);heading.appendChild(actions);
      }
      group.appendChild(heading);
      var content=document.createElement('div');content.className='history-group-items';content.id=groupId;content.hidden=!open;
      data.items.slice(0,remaining).forEach(function(item){
        remaining--;
        var button=document.createElement('button'),active=Number(item.id)===Number(threadId);
        button.type='button';button.className='recent-item'+(active?' on':'');button.disabled=busy;
        button.title=(item.title||('会话 #'+item.id))+' · 会话 #'+item.id+
          ((item.documents||[]).length?( ' · '+(item.documents||[]).map(function(doc){return doc.file_name+' #'+doc.doc_id;}).join('、')):'');
        if(active)button.setAttribute('aria-current','true');
        button.onclick=function(){if(!busy)openThread(item.id);};
        var icon=document.createElement('span');icon.textContent='聊';
        var copy=document.createElement('span');copy.className='recent-copy';
        var name=document.createElement('b');name.textContent=item.title||('会话 #'+item.id);
        var meta=document.createElement('small');
        var detail=document.createElement('span');detail.className='history-time';
        var docLabel=(item.documents||[]).length>1?(item.document_count+' 份资料'):
          ((item.documents||[])[0]?('资料 #'+item.documents[0].doc_id):'未关联资料');
        detail.textContent='会话 #'+item.id+' · '+docLabel+' · '+fmtTime(item.updated_at);
        meta.appendChild(detail);copy.appendChild(name);copy.appendChild(meta);
        button.appendChild(icon);button.appendChild(copy);
        var row=document.createElement('div');row.className='recent-row';row.appendChild(button);
        var manage=document.createElement('span');manage.className='recent-manage';
        var edit=document.createElement('button');edit.type='button';edit.className='iconbtn';edit.title='重命名会话';edit.setAttribute('aria-label','重命名 '+item.title);edit.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="m4 16-1 5 5-1L19 9l-4-4Z"/></svg>';
        edit.disabled=busy;edit.onclick=function(){openRename('thread',item);};
        var del=document.createElement('button');del.type='button';del.className='iconbtn danger';del.title='删除会话';del.setAttribute('aria-label','删除会话 '+item.title);del.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 7h16M9 7V4h6v3M7 7l1 13h8l1-13"/></svg>';
        del.disabled=busy;del.onclick=function(){deleteThread(item);};
        manage.appendChild(edit);manage.appendChild(del);row.appendChild(manage);content.appendChild(row);
      });
      group.appendChild(content);box.appendChild(group);
    });
  }
  function defaultProjectId(){
    var project=projectChoices.filter(function(p){return p.is_default;})[0]||projectChoices[0];
    return project?String(project.id):'';
  }
  function fetchThreadHistory(){
    var items=[],offset=0;
    function nextPage(){
      return api('/api/chat/threads?limit=200&offset='+offset).then(function(result){
        var batch=result.items||[];items=items.concat(batch);offset+=batch.length;
        return batch.length===200?nextPage():items;
      });
    }
    return nextPage();
  }
  function refreshRecentTasks(){
    var request=++historyRequest;
    return Promise.all([api('/api/projects'),fetchThreadHistory()]).then(function(values){
      if(request!==historyRequest)return;
      var data=values[0],threads=values[1];
      projectChoices=data.items||[];
      var select=$('chatProject');
      select.innerHTML='<option value="">请选择项目</option>';
      projectChoices.forEach(function(project){addSelectOption(select,project.id,project.name);});
      var valid=projectChoices.filter(function(p){return String(p.id)===String(currentProjectId);})[0];
      currentProjectId=String(valid?valid.id:defaultProjectId());
      select.value=currentProjectId;
      select.disabled=busy||!!threadId;
      try{collapsedProjects=JSON.parse(localStorage.getItem('c1_collapsed_projects')||'{}')||{};}catch(_err){collapsedProjects={};}
      historyItems=threads;renderRecentTasks();updateSend();
    }).catch(function(){
      if(request!==historyRequest)return;
      $('recentTasks').innerHTML='<div class="side-empty">会话历史暂不可用</div>';
      $('showMoreHistory').hidden=true;updateSend();
    });
  }
  function setFiles(list){
    uploads=Array.prototype.slice.call(list||[]).slice(0,1);file=uploads[0]||null;
    if(!file)$('fileInput').value='';
    renderTaskContext();updateSend();
  }
  function chooseFiles(list){
    var files=Array.prototype.slice.call(list||[]);if(!files.length)return;
    if(files.length>1){addMessage('assistant','<div class="result-box err">每次只能上传 1 份文档。</div>');$('fileInput').value='';return;}
    for(var i=0;i<files.length;i++){
      var f=files[i];
      if(!allowedFile.test(f.name)){addMessage('assistant','<div class="result-box err">仅支持 PDF、图片、CSV 或文本文件。</div>');$('fileInput').value='';return;}
      if(!f.size||f.size>maxFileSize){addMessage('assistant','<div class="result-box err">文档不能为空，且大小不能超过 20MB。</div>');$('fileInput').value='';return;}
    }
    setFiles(files);
  }
  function updateSend(){
    $('send').disabled=busy||!currentProjectId||!$('prompt').value.trim();
    $('send').textContent=phase==='loading'?'入库中…':(phase==='processing'?'处理中…':'发送');
  }
  function setComposerExpanded(value){
    expanded=!!value;var wrap=$('composerWrap'),button=$('expandComposer');
    wrap.classList.toggle('editor-expanded',expanded);
    button.setAttribute('aria-expanded',expanded?'true':'false');
    button.setAttribute('aria-label',expanded?'收起编辑输入框':'展开编辑输入框');
    button.title=expanded?'收起编辑':'展开编辑';
    button.innerHTML=expanded?
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m8 8 8 8M16 8l-8 8"/></svg>':
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 4h6v6M20 4l-7 7"/><path d="M10 20H4v-6M4 20l7-7"/></svg>';
    if(expanded)$('prompt').focus();
  }
  function setBusy(v){
    busy=v;$('removeFile').disabled=v;$('welcomeUpload').disabled=v;
    $('newChat').disabled=v;$('expandComposer').disabled=v;updateSend();
    $('chatProjectAdd').disabled=v;$('chatProject').disabled=v||!!threadId;
    $('historySearch').disabled=v;$('showMoreHistory').disabled=v;
    document.querySelectorAll('.recent-item').forEach(function(button){button.disabled=v;});
    document.querySelectorAll('.recent-manage button,.project-actions button').forEach(function(button){button.disabled=v||button.getAttribute('data-default')==='true';});
    $('docSwitcher').disabled=v;
    if(v)closeDocMenu(false);
    document.querySelectorAll('[data-command],[data-example]').forEach(function(button){button.disabled=v;});
  }
  function sendText(){
    var message=$('prompt').value.trim();if(!message||busy)return;
    if(!currentProjectId){addMessage('assistant','<div class="result-box err">请先选择或新建项目。</div>');return;}
    if(expanded)setComposerExpanded(false);
    $('prompt').value='';addMessage('user',escHtml(message),null,false);
    var node=addMessage('assistant','正在思考…','bubble stream-reply streaming',false);
    var id=requestId(),responseId=id,text='',finished=false;
    var controller=new AbortController(),timeout=setTimeout(function(){controller.abort();},180000);
    if(timeout.unref)timeout.unref();
    setBusy(true);stateBadge('正在思考','blue');
    function render(){node.textContent=text||'正在思考…';scrollBottom();}
    function consume(block){
      var event='message',data=[];
      block.split('\n').forEach(function(line){
        if(line.indexOf('event:')===0)event=line.slice(6).trim();
        else if(line.indexOf('data:')===0)data.push(line.slice(5).trim());
      });
      if(!data.length)return;
      var payload=JSON.parse(data.join('\n'));
      if(event==='meta'){
        responseId=payload.request_id||responseId;
        if(!threadId&&payload.thread){threadId=Number(payload.thread.id);currentThreadTitle=message.slice(0,40);history.replaceState(null,'','/chat?thread='+threadId);renderTaskContext();}
      }else if(event==='delta'){
        text+=payload.text||'';render();
      }else if(event==='done'){
        finished=true;text=payload.reply||text;node.classList.remove('streaming');render();
      }else if(event==='error'){
        throw requestError(payload.error||'回复生成失败',payload.request_id||responseId);
      }
    }
    fetch('/api/chat/message/stream',{method:'POST',headers:{'Content-Type':'application/json','X-Request-ID':id},
      body:JSON.stringify({thread_id:threadId,project_id:Number(currentProjectId),message:message}),signal:controller.signal}).then(function(response){
      responseId=response.headers.get('x-request-id')||id;
      if(!response.ok)return response.json().catch(function(){return {};}).then(function(body){throw requestError(body.error||body.message||('HTTP '+response.status),responseId);});
      if(!response.body)throw requestError('当前浏览器不支持流式回复，请升级浏览器',responseId);
      var reader=response.body.getReader(),decoder=new TextDecoder('utf-8'),pending='';
      function pump(){
        return reader.read().then(function(result){
          if(result.done){
            pending+=decoder.decode();if(pending.trim())consume(pending);
            if(!finished)throw requestError('回复连接提前关闭',responseId);
            return;
          }
          pending+=decoder.decode(result.value,{stream:true});
          var parts=pending.split('\n\n');pending=parts.pop();
          parts.forEach(consume);return pump();
        });
      }
      return pump();
    }).then(function(){
      setBusy(false);stateBadge('等待你的下一步','green');refreshRecentTasks();
    }).catch(function(err){
      node.classList.remove('streaming');
      var detail=controller.signal.aborted?requestError('回复等待超时，请根据请求编号查看日志',responseId):err;
      if(!detail.requestId)detail=requestError(detail.message||'网络请求失败',responseId);
      node.textContent=(text?text+'\n\n':'')+detail.message;scrollBottom();
      setBusy(false);stateBadge('消息发送失败','red');
    }).finally(function(){clearTimeout(timeout);});
  }
  var BRIEF_STAGE={
    parse_start:'正在解析文档', parse_reused:'正在解析文档', reparse_start:'正在解析文档',
    parse_complete:'解析完成',
    rule_generate_start:'正在生成抽取方案', rule_generate_complete:'正在生成抽取方案',
    rule_reused:'正在生成抽取方案', rule_saved:'正在生成抽取方案', rule_skipped:'正在生成抽取方案',
    extract_start:'正在抽取数据', extract_complete:'抽取完成', rule_extract_complete:'抽取完成',
    load_start:'正在写入业务数据', load_complete:'入库完成',
    task_complete:'处理完成', done:'处理完成',
    task_failed:'处理未完成', auto_failed:'处理未完成', load_failed:'处理未完成'
  };
  function addProgress(label){
    var body=addMessage('assistant','','bubble progress-card',false);
    body.innerHTML='<div class="progress-top"><span class="spinner"></span><b>'+escHtml(label)+'</b></div>'+
      '<div class="progress-track"><div class="progress-bar"></div></div><div class="progress-log"></div>';
    progressNode={body:body,bar:body.querySelector('.progress-bar'),log:body.querySelector('.progress-log'),seenText:{}};
    seenLogs=0;return progressNode;
  }
  function showProgress(status){
    if(!progressNode)return;
    progressNode.bar.style.width=Math.max(0,Math.min(100,Number(status.progress)||0))+'%';
    var logs=status.logs||[],fresh=logs.slice(seenLogs);seenLogs=logs.length;
    fresh.forEach(function(row){
      var text=BRIEF_STAGE[row.event];
      if(text&&!progressNode.seenText[text]){
        progressNode.seenText[text]=true;
        var line=document.createElement('div');line.textContent=text;progressNode.log.appendChild(line);
      }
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
    if(stageNodes[kind])removeMessageCard(stageNodes[kind]);
    var body=addMessage('assistant','','stage-card',false);
    stageNodes[kind]=body;
    if(kind==='parse'){
      var report=data.report_available?' · '+drawerButton('打开解析报告','/files/'+fileId+'/'+encodeURIComponent('解析报告.html'),'解析报告'):'';
      body.innerHTML='<div class="stage-head"><span class="badge green">解析完成</span><b>'+escHtml(data.file_name||'文档')+'</b></div>'+
        '<div class="stage-stats"><span><b>'+escHtml(data.page_count||0)+'</b> 页</span><span><b>'+escHtml(data.text_fragments||0)+'</b> 个文本片段</span><span><b>'+escHtml(data.table_count||0)+'</b> 张表</span></div>'+
        '<p class="muted">文本块 '+escHtml(data.blocks||0)+' · 文本约 '+escHtml(data.text_chars||0)+' 字'+report+'</p>';
      return;
    }
    var summary=data.summary||data;
    var fields=summary.fields||[];
    var html='<div class="stage-head"><span class="badge green">多结果抽取完成</span><b>'+escHtml((data.extract_results||[]).length)+' 个独立结果</b></div>'+
      '<p class="muted">每个结果可独立查看与入库，请选择下方一个结果继续。</p>';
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
    if(!resultNode||!resultNode.isConnected)resultNode=addMessage('assistant','','stage-card',false);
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
    var sourceFile=fileId,request=resultRequest;
    return api('/api/sources/'+sourceFile).then(function(detail){
      if(sourceFile!==fileId||request!==resultRequest)return detail;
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
    if(planNode)removeMessageCard(planNode);planNode=null;
    currentIntent=resultIntents[id]||baseIntent();
    stateBadge('正在读取结果方案','blue');setBusy(true);
    api('/api/extract-results/'+id+'/load-plan',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({intent:currentIntent})}).then(function(plan){
      if(request!==resultRequest)return;
      currentPlan=plan;syncIntentFromPlan(plan);renderPlan(plan);showPlanStatus(plan);saveThreadContext();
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
    var sourceFile=fileId,request=docRequest;
    stagePending[kind]=api('/api/sources/'+sourceFile+'/stage-results').then(function(result){
      if(sourceFile===fileId&&request===docRequest)renderStageResult(kind,result.parse||result);
    }).catch(function(err){
      addMessage('assistant','<div class="result-box err">'+escHtml((kind==='parse'?'解析':'抽取')+'结果读取失败：'+err.message)+'</div>');
    }).finally(function(){stagePending[kind]=null;});
    return stagePending[kind];
  }
  function poll(){
    clearTimeout(timer);
    var request=++pollRequest,expectedFile=fileId,expectedPhase=phase,misses=0;
    function check(){
      if(request!==pollRequest||phase!==expectedPhase||fileId!==expectedFile)return;
      api('/api/status').then(function(status){
        if(request!==pollRequest||phase!==expectedPhase||fileId!==expectedFile)return;
        if(status.file_id!==expectedFile){
          if(++misses<3){timer=setTimeout(check,1200);return;}
          stopProgress('任务状态已被其他操作占用');phase='idle';setBusy(false);
          stateBadge('任务状态已变更','red');
          addMessage('assistant','<div class="result-box err">当前任务状态不可用，请打开资料处理页确认执行结果后重试。</div>');
          return;
        }
        misses=0;showProgress(status);
        if(status.running){timer=setTimeout(check,1200);return;}
        stopProgress(status.error);
        if(phase==='loading'){finishLoad(status);return;}
        if(phase==='processing'){finishPlan(status);return;}
      }).catch(function(err){
        if(request!==pollRequest||phase!==expectedPhase||phase==='idle')return;
        stopProgress(err.message);stateBadge('连接中断','red');phase='idle';setBusy(false);
        addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
      });
    }
    check();
  }
  function finishPlan(status){
    phase='idle';
    return loadSourceResults(false).then(function(detail){
      var list=resultList(detail);
      loadStageResult('parse');
      if(status.error)addMessage('assistant','<div class="result-box err">'+escHtml(status.error)+'</div>');
      // 抽取成功且存在结果：自动打开本次最新结果的预览；失败时只保留错误提示，不自动预览。
      var latest=null;
      if(!status.error){
        var summaries=status.extract_results||[];
        var candidate=summaries.length?summaries[summaries.length-1].extract_result_id:null;
        if(candidate==null&&list.length)candidate=list[list.length-1].id;
        if(candidate!=null){
          candidate=Number(candidate);
          if(list.some(function(r){return Number(r.id)===candidate;}))latest=candidate;
        }
      }
      refreshRecentTasks();
      if(latest!=null){
        var previewUrl='/preview?file='+fileId+'&result='+latest+'&embed=drawer';
        var previewTitle='抽取结果 #'+latest+' · 数据预览';
        var reopenLabel='打开结果 #'+latest;
        addMessage('assistant','已自动打开结果 #'+escHtml(latest)+' 的预览，可直接查看样本数据。　'+
          drawerButton(reopenLabel,previewUrl,previewTitle),null,undefined,undefined,
          {drawer_url:previewUrl,drawer_title:previewTitle,drawer_label:reopenLabel});
        selectResult(latest);
        openChatDrawer(previewUrl,previewTitle);
      }else{
        // 后台任务失败/空结果时 error 可能为空（如 rule_empty），必须显式回执，
        // 否则对话里只剩“正在生成方案并抽取”，用户以为一直卡在处理中。
        var terminalStages=['rule_empty','clarification'];
        if(terminalStages.indexOf(status.stage)>=0){
          var reason=(status.steps||[]).slice(-1)[0]||'本次处理没有产出结果';
          addMessage('assistant','<div class="result-box err">'+escHtml(reason)+'</div>');
        }
        stateBadge(list.length?'抽取完成，请选择结果':'抽取完成，无结果',list.length?'green':'yellow');
        setBusy(false);scrollBottom();
      }
    }).catch(function(err){
      stateBadge('结果读取失败','red');setBusy(false);
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function renderCommandConfirmation(response){
    var info=response.confirmation||{};
    var card=addMessage('assistant','','plan-card command-card',false);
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
      body:JSON.stringify({thread_id:threadId,file_id:Number(fileId),selected_result_id:selectedResultId,action:action,confirmed:confirmed===true})}).then(function(response){
      if(response.requires_confirmation){setBusy(false);stateBadge('等待确认','yellow');renderCommandConfirmation(response);return;}
      pendingAction=null;
      if(response.action.action==='select_result'){
        setBusy(false);selectResult(response.result_id);addMessage('assistant',escHtml(response.message||'已切换结果。'),null,false);return;
      }
      if(response.background){
        var labels={load:'正在入库',reparse:'正在重新解析',extract_natural:'正在生成方案并抽取'};
        var briefLabel=labels[response.action.action]||'正在处理';
        phase=response.action.action==='load'?'loading':'processing';
        addProgress(briefLabel);stateBadge(briefLabel,'cyan');poll();return;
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
        var drawerPayload=null;
        if(response.action.action==='open_preview'&&response.result_id){
          var previewUrl='/preview?file='+fileId+'&result='+response.result_id+'&embed=drawer';
          var previewTitle='完整数据预览';
          openChatDrawer(previewUrl,previewTitle);
          drawerPayload={drawer_url:previewUrl,drawer_title:previewTitle,
                         drawer_label:'打开完整数据预览'};
        }
        var text=response.message||'操作已完成。';
        if(response.action.action==='preview'){
          var d=response.data||{};text+=' 预计新增 '+Number(d.insert||0)+' 条、更新 '+Number(d.update||0)+
            ' 条、跳过 '+Number(d.skip||0)+' 条、隔离 '+Number(d.quarantine||0)+' 条。';
        }
        var html='<div class="result-box">'+escHtml(text)+
          (drawerPayload?'　'+drawerButton(drawerPayload.drawer_label,
            drawerPayload.drawer_url,drawerPayload.drawer_title):'')+'</div>';
        addMessage('assistant',html,null,drawerPayload?undefined:false,undefined,drawerPayload);
        setBusy(false);stateBadge('操作完成','green');refreshRecentTasks();scrollBottom();
      });
    }).catch(function(err){
      pendingAction=null;setBusy(false);stateBadge('操作未执行','red');
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function sendCommand(){
    var message=$('prompt').value.trim();if(!message||!fileId||busy)return;
    if(pendingAction&&/^(确认|确定|可以|执行)$/.test(message)){var action=pendingAction;addMessage('user',escHtml(message),null,false);$('prompt').value='';executeCommandAction(action,true);return;}
    if(pendingAction&&/^(取消|算了|不执行)$/.test(message)){
      addMessage('user',escHtml(message));
      pendingAction=null;$('prompt').value='';updateSend();stateBadge('已取消','green');
      document.querySelectorAll('.command-card').forEach(function(card){card.remove();});
      addMessage('assistant','已取消，没有执行任何操作。');return;
    }
    if(pendingAction){
      pendingAction=null;
      document.querySelectorAll('.command-card').forEach(function(card){card.remove();});
    }
    addMessage('user',escHtml(message),null,false);$('prompt').value='';updateSend();setBusy(true);stateBadge('正在理解操作','blue');
    api('/api/chat/interpret',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({thread_id:threadId,file_id:Number(fileId),selected_result_id:selectedResultId,message:message})}).then(function(response){
      var action=response.action||{};
      if(action.action==='clarify'){setBusy(false);stateBadge('等待补充信息','yellow');addMessage('assistant',escHtml(action.message||'请补充操作信息。'),null,false);return;}
      setBusy(false);return executeCommandAction(action,false);
    }).catch(function(err){
      setBusy(false);stateBadge('理解失败','red');addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function send(){
    if(busy||!$('prompt').value.trim())return;
    if(!uploads.length){if(fileId)sendCommand();else sendText();return;}
    if(!currentProjectId){addMessage('assistant','<div class="result-box err">请先选择或新建项目。</div>');return;}
    var projectId=currentProjectId;
    var description=$('prompt').value.trim();
    if(expanded)setComposerExpanded(false);
    currentFileName=uploads[0].name;
    var pending=uploads.slice();
    setFiles(null);$('prompt').value='';updateSend();
    clearDocTaskState();currentIntent={description:description};descriptionIntent=Object.assign({},currentIntent);fileId=null;
    setBusy(true);stateBadge('正在创建会话','blue');
    var created=threadId?Promise.resolve(null):api('/api/chat/threads',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({project_id:Number(projectId),title:description.slice(0,80)||currentFileName})});
    created.then(function(thread){
      if(thread){threadId=thread.id;history.replaceState(null,'','/chat?thread='+threadId);refreshRecentTasks();}
      addMessage('user','<span class="file-ref">文档：'+escHtml(pending[0].name)+'</span>'+escHtml(description),null,false,null);
      addProgress('正在提交文档与处理需求');
      return Promise.all(pending.map(b64));
    }).then(function(encoded){
      return api('/api/auto/process',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({thread_id:threadId,files:encoded.map(function(data,i){return {name:pending[i].name,data:data};}),project_id:Number(projectId),intent:currentIntent})});
    }).then(function(result){
      fileId=result.file_id;currentIntent.file_id=fileId;phase='processing';
      threadDocuments.forEach(function(doc){doc.is_active=Number(doc.doc_id)===Number(fileId);});
      if(!threadDocuments.some(function(doc){return Number(doc.doc_id)===Number(fileId);})){
        threadDocuments.push({doc_id:fileId,file_name:currentFileName,selected_result_id:null,result_count:0,is_active:true});
      }
      renderTaskContext();
      stateBadge('正在解析并生成多个抽取结果','blue');progressNode.body.querySelector('b').textContent='正在解析文档、生成规则并抽取多个独立结果';
      poll();
    }).catch(function(err){
      stopProgress(err.message);phase='idle';setBusy(false);stateBadge('提交结果待确认','yellow');
      addMessage('assistant','<div class="result-box err">处理请求未收到成功回执，后台可能仍在运行。请先刷新资料列表确认，不要立即重复提交。<br>'+escHtml(err.message)+'</div>');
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
      currentPlan=plan;syncIntentFromPlan(plan);renderPlan(plan);showPlanStatus(plan);saveThreadContext();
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
    var old=planNode;planNode=addMessage('assistant','','plan-card',false);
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
      ' <span class="muted">'+escHtml(target.table_code||target.datasource_code||'')+'</span></dd>'+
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
          escHtml(r.table_code||r.datasource_code||'')+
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
      var fmap=mapping.field_map||{},amb=mapping.ambiguous_fields||{};
      var names=Object.keys(fmap);(mapping.unmapped_fields||[]).forEach(function(n){if(names.indexOf(n)<0)names.push(n);});
      html+='<div class="plan-section"><h3>字段映射</h3>'+
        '<p class="muted">'+(locked?'该结果的入库配置已锁定，可查看回执与血缘。':'已预填字段匹配建议；勾选需要入库的字段，至少选择一个。')+'</p>'+
        '<table class="mapping-table"><thead><tr><th>入库</th><th>中文字段</th><th>数据库列</th><th>匹配建议</th></tr></thead><tbody>'+
        names.map(function(name){
          var selected=!!fmap[name];
          return '<tr><td><input type="checkbox" data-load-field="'+escHtml(name)+'"'+(selected?' checked':'')+(locked?' disabled':'')+' aria-label="入库字段 '+escHtml(name)+'"></td>'+
            '<td>'+escHtml(name)+'</td><td><select data-field="'+escHtml(name)+'"'+(selected?'':' disabled')+(locked?' disabled':'')+'></select></td>'+
            '<td data-confidence="'+escHtml(name)+'" class="muted">'+(selected?(amb[name]?'建议核对':'已匹配'):'')+'</td></tr>';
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
          confidence.textContent=amb[name]?'建议核对':'已匹配';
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
  function rememberDocState(){
    if(!fileId)return;
    docStates[fileId]={selectedResultId:selectedResultId,currentIntent:currentIntent,
      descriptionIntent:descriptionIntent,currentPlan:currentPlan,resultIntents:resultIntents,
      completedStages:completedStages};
  }
  function removeMessageCard(node){
    if(!node)return;var row=node;
    while(row&&!String(row.className||'').split(/\s+/).includes('msg'))row=row.parentNode;
    (row||node).remove();
  }
  function clearDocTaskState(){
    resultRequest++;removeMessageCard(planNode);planNode=null;progressNode=null;pendingAction=null;
    Object.keys(stageNodes).forEach(function(kind){removeMessageCard(stageNodes[kind]);});
    removeMessageCard(resultNode);resultNode=null;
    currentIntent=null;descriptionIntent=null;currentPlan=null;selectedResultId=null;
    results=[];resultIntents={};completedStages={};stageNodes={};stagePending={};resultNode=null;tableOptions=null;
  }
  function loadDocument(id,keepBusy,restoring){
    var request=++docRequest,doc=threadDocuments.filter(function(item){return Number(item.doc_id)===Number(id);})[0]||{};
    var cached=docStates[id]||{};clearDocTaskState();fileId=Number(id);currentFileName=doc.file_name||('资料 #'+id);
    phase='idle';if(!keepBusy)setBusy(true);stateBadge('正在读取资料上下文','blue');renderTaskContext();
    var saveContext=restoring?Promise.resolve():api('/api/chat/threads/'+threadId,{method:'PATCH',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({file_id:Number(id)})}).then(function(response){
      if(request!==docRequest)return;
      threadDocuments=response.thread.documents||threadDocuments;renderTaskContext();
    }).catch(function(){});
    return Promise.all([saveContext,loadSourceResults(false)]).then(function(){
      if(request!==docRequest)return;
      var resultId=cached.selectedResultId||doc.selected_result_id;
      if(resultId&&results.some(function(r){return Number(r.id)===Number(resultId);})){
        selectedResultId=Number(resultId);currentIntent=cached.currentIntent||{file_id:fileId};descriptionIntent=cached.descriptionIntent||currentIntent;
        renderTaskContext();
      }
    }).then(function(){
      if(request!==docRequest)return;phase='idle';if(!keepBusy)setBusy(false);stateBadge('资料上下文已切换','green');scrollBottom();
    }).catch(function(err){
      if(request!==docRequest)return;phase='idle';if(!keepBusy)setBusy(false);stateBadge('资料读取失败','red');
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>',null,false,fileId);
    });
  }
  function switchDocument(id){
    if(busy||!threadId||Number(id)===Number(fileId))return;
    rememberDocState();loadDocument(id,false);
  }
  function openDocPicker(){
    if(busy||!currentProjectId)return;
    $('docPickerList').innerHTML='<div class="side-empty">正在读取项目资料…</div>';$('docPicker').hidden=false;
    api('/api/sources?size=200&project_id='+Number(currentProjectId)).then(function(result){
      var linked=threadDocuments.map(function(doc){return Number(doc.doc_id);}),items=(result.items||[]).filter(function(doc){return linked.indexOf(Number(doc.id))<0;});
      var box=$('docPickerList');box.innerHTML='';
      if(!items.length){box.innerHTML='<div class="side-empty">当前项目的资料都已加入此会话。</div>';return;}
      items.forEach(function(doc){
        var button=document.createElement('button');button.type='button';button.className='doc-pick-item';
        var name=document.createElement('span');name.textContent=doc.name;var id=document.createElement('small');id.textContent='资料 #'+doc.id;
        button.appendChild(name);button.appendChild(id);button.onclick=function(){attachExistingDocument(doc);};box.appendChild(button);
      });
    }).catch(function(err){$('docPickerList').innerHTML='<div class="side-empty">读取失败：'+escHtml(err.message)+'</div>';});
  }
  function attachExistingDocument(doc){
    if(busy)return;
    var draft=$('prompt').value;
    if(!threadId){
      $('docPicker').hidden=true;if(file)setFiles(null);openExistingSource(doc.id,draft);
      updateSend();return;
    }
    if(file)setFiles(null);
    setBusy(true);$('docPicker').hidden=true;stateBadge('正在加入资料','blue');
    api('/api/chat/threads/'+threadId+'/documents',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({file_id:Number(doc.id)})}).then(function(response){
      threadDocuments=response.thread.documents||[];setBusy(false);return loadDocument(doc.id,false);
    }).catch(function(err){setBusy(false);stateBadge('选择资料失败','red');addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>',null,false);});
  }
  function resetTaskState(){
    docRequest++;pollRequest++;clearTimeout(timer);timer=null;resultRequest++;
    fileId=null;threadId=null;threadDocuments=[];docStates={};currentFileName='';currentThreadTitle='';currentIntent=null;descriptionIntent=null;currentPlan=null;phase='idle';planNode=null;progressNode=null;pendingAction=null;
    stageNodes={};stagePending={};completedStages={};tableOptions=null;results=[];resultNode=null;selectedResultId=null;resultIntents={};
    setFiles(null);$('prompt').value='';$('messages').querySelectorAll('.msg').forEach(function(n){n.remove();});
    $('welcome').hidden=false;renderRecentTasks();
    if(!$('chatLinkDrawer').hidden)closeChatDrawer();
    if(typeof closeReceiptDrawer==='function')closeReceiptDrawer();
  }
  function openExistingSource(id,draft){
    if(busy)return;
    if(!currentProjectId){alert('请先选择所属项目');return;}
    resetTaskState();
    if(draft!==undefined){$('prompt').value=draft;updateSend();}
    setBusy(true);stateBadge('正在创建会话','blue');
    api('/api/chat/threads',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({project_id:Number(currentProjectId),title:'资料 #'+id,file_id:Number(id)})}).then(function(thread){
      return openThread(thread.id,true,draft,true);
    }).catch(function(err){
      setBusy(false);stateBadge('会话创建失败','red');addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function openThread(id,skipBusy,draft,isNew){
    if(busy&&!skipBusy)return;
    resetTaskState();threadId=Number(id);
    if(draft!==undefined){$('prompt').value=draft;updateSend();}
    phase='processing';setBusy(true);stateBadge('正在恢复会话','blue');
    history.replaceState(null,'','/chat?thread='+threadId);
    api('/api/chat/threads/'+threadId).then(function(thread){
      currentProjectId=String(thread.project_id);$('chatProject').value=currentProjectId;
      threadDocuments=thread.documents||[];currentFileName=thread.file_name||currentFileName;
      currentThreadTitle=thread.title||currentThreadTitle;
      renderTaskContext();
      localStorage.setItem('c1_project_id',currentProjectId);
      thread.messages.forEach(function(message){
        var text=escHtml(message.content_text||'');
        var payload=message.payload||{};
        var reopen=payload.drawer_url?
          '　'+drawerButton(payload.drawer_label||'重新打开',
            payload.drawer_url,payload.drawer_title||'详情'):'';
        var body=addMessage(message.role,message.kind==='confirmation'?
          '<div class="result-box">'+text+'<br><span class="muted">历史确认提示；请重新发送指令并进行确认。</span></div>':
          text+reopen,null,false,message.doc_id);
        if(message.kind==='confirmation')body.classList.add('command-card');
      });
      var activeDoc=(thread.documents||[]).filter(function(doc){return doc.is_active;})[0]||
        (thread.documents||[]).filter(function(doc){return Number(doc.doc_id)===Number(thread.doc_id);})[0];
      if(activeDoc)return loadDocument(activeDoc.doc_id,true,!!thread.doc_id&&Number(activeDoc.doc_id)===Number(thread.doc_id)).then(function(){if(isNew)return loadStageResult('parse');});
      if((thread.documents||[]).length)return loadDocument(thread.documents[0].doc_id,true,false).then(function(){if(isNew)return loadStageResult('parse');});
    }).then(function(){
      phase='idle';setBusy(false);stateBadge('会话已恢复','green');renderRecentTasks();scrollBottom();
    }).catch(function(err){
      phase='idle';setBusy(false);stateBadge('会话读取失败','red');renderRecentTasks();
      addMessage('assistant','<div class="result-box err">'+escHtml(err.message)+'</div>');
    });
  }
  function newChat(){
    if(busy)return;
    currentProjectId=defaultProjectId();
    if(!currentProjectId){alert('请先新建项目');$('chatProjectAdd').focus();return;}
    localStorage.setItem('c1_project_id',currentProjectId);
    if(expanded)setComposerExpanded(false);
    resetTaskState();$('chatProject').value=currentProjectId;
    stateBadge('准备就绪','blue');refreshRecentTasks();updateSend();
    if(new URLSearchParams(location.search).has('file')||new URLSearchParams(location.search).has('thread'))history.replaceState(null,'',location.pathname);
  }
  function openRename(kind,item){
    if(busy)return;renameTarget={kind:kind,item:item};
    $('renameTitle').textContent=kind==='project'?'重命名项目':'重命名会话';
    $('renameInput').value=item.name||item.title||'';$('renameError').textContent='';$('renameDialog').hidden=false;
    $('renameInput').focus();$('renameInput').select();
  }
  function closeRename(){$('renameDialog').hidden=true;renameTarget=null;}
  $('renameCancel').onclick=closeRename;
  $('renameDialog').addEventListener('click',function(e){if(e.target===this)closeRename();});
  $('renameForm').addEventListener('submit',function(e){
    e.preventDefault();if(!renameTarget||busy)return;
    var target=renameTarget,name=$('renameInput').value.trim();if(!name){$('renameError').textContent='名称不能为空';return;}
    var project=target.kind==='project',url=project?'/api/projects/'+target.item.id:'/api/chat/threads/'+target.item.id;
    $('renameError').textContent='';$('renameForm').querySelector('[type=submit]').disabled=true;
    api(url,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(project?{name:name}:{title:name})}).then(function(result){
      if(project){if(String(currentProjectId)===String(target.item.id)){currentProjectId=String(target.item.id);localStorage.setItem('c1_project_id',currentProjectId);}}
      else if(Number(threadId)===Number(target.item.id))currentThreadTitle=name;
      closeRename();refreshRecentTasks();renderTaskContext();
    }).catch(function(err){$('renameError').textContent=err.message||'保存失败';}).finally(function(){$('renameForm').querySelector('[type=submit]').disabled=false;});
  });
  function deleteThread(item){
    if(busy)return;
    if(!confirm('删除会话「'+(item.title||'会话 #'+item.id)+'」及其聊天记录？\n资料、抽取结果和入库回执不会删除。'))return;
    api('/api/chat/threads/'+item.id,{method:'DELETE'}).then(function(){
      if(Number(threadId)===Number(item.id))newChat();else refreshRecentTasks();
    }).catch(function(err){alert(err.message||'删除会话失败');});
  }
  function deleteProject(project){
    if(busy||project.is_default)return;
    if(!confirm('删除空项目「'+project.name+'」？\n仍有资料或会话的项目不能删除。'))return;
    api('/api/projects/'+project.id,{method:'DELETE'}).then(function(){
      if(String(currentProjectId)===String(project.id)){currentProjectId='';localStorage.removeItem('c1_project_id');}
      refreshRecentTasks();
    }).catch(function(err){alert(err.message||'删除项目失败');});
  }
  function setSidebarWidth(width){
    sidebarWidth=Math.max(220,Math.min(380,Number(width)||264));
    var layout=$('chatLayout');
    if(sidebarCollapsed)layout.style.removeProperty('--chat-side-width');
    else layout.style.setProperty('--chat-side-width',sidebarWidth+'px');
    $('sideResize').setAttribute('aria-valuenow',String(sidebarWidth));localStorage.setItem('c1_chat_side_width',String(sidebarWidth));
  }
  function renderSidebar(){
    var layout=$('chatLayout');
    layout.classList.toggle('side-collapsed',sidebarCollapsed);
    setSidebarWidth(sidebarWidth);
    $('sidebarCollapse').title='收起会话栏';
    $('sidebarExpand').title='展开会话栏';
    $('sidebarCollapse').setAttribute('aria-label','收起会话栏');
    $('sidebarExpand').setAttribute('aria-label','展开会话栏');
    localStorage.setItem('c1_chat_side_collapsed',sidebarCollapsed?'true':'false');
  }
  function collapseDesktopSidebar(){
    sidebarCollapsed=true;renderSidebar();$('sidebarExpand').focus();
  }
  function expandDesktopSidebar(focusSearch){
    sidebarCollapsed=false;renderSidebar();
    (focusSearch?$('historySearch'):$('sidebarCollapse')).focus();
  }
  $('sidebarCollapse').onclick=collapseDesktopSidebar;
  $('sidebarExpand').onclick=function(){expandDesktopSidebar(false);};
  $('railNewChat').onclick=newChat;
  $('railHistory').onclick=function(){expandDesktopSidebar(true);};
  $('sideResize').addEventListener('pointerdown',function(e){
    if(sidebarCollapsed)return;
    e.preventDefault();var startX=e.clientX,layout=$('chatLayout'),handle=$('sideResize');
    var start=sidebarWidth;
    layout.classList.add('side-resizing');
    function move(ev){setSidebarWidth(start+ev.clientX-startX);}
    function up(){
      document.removeEventListener('pointermove',move);
      document.removeEventListener('pointerup',up);
      document.removeEventListener('pointercancel',up);
      layout.classList.remove('side-resizing');
    }
    document.addEventListener('pointermove',move);
    document.addEventListener('pointerup',up);
    document.addEventListener('pointercancel',up);
  });
  $('sideResize').addEventListener('dblclick',function(e){
    e.preventDefault();setSidebarWidth(264);
  });
  $('sideResize').addEventListener('keydown',function(e){
    if(sidebarCollapsed)return;
    var current=sidebarWidth;
    if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
      e.preventDefault();setSidebarWidth(current+(e.key==='ArrowRight'?12:-12));
    }else if(e.key==='Home'||e.key==='End'){
      e.preventDefault();setSidebarWidth(e.key==='Home'?220:380);
    }
  });
  window.addEventListener('resize',renderSidebar);
  $('docSwitcher').onclick=openDocMenu;
  $('docSwitcherMenu').addEventListener('keydown',function(e){
    var buttons=Array.from($('docSwitcherMenu').querySelectorAll('button'));
    var index=buttons.indexOf(document.activeElement);
    if(e.key==='Escape'){
      e.preventDefault();e.stopPropagation();closeDocMenu(true);return;
    }
    var next=null;
    if(e.key==='ArrowDown')next=(index+1)%buttons.length;
    else if(e.key==='ArrowUp')next=(index-1+buttons.length)%buttons.length;
    else if(e.key==='Home')next=0;
    else if(e.key==='End')next=buttons.length-1;
    else if(e.key==='Tab')closeDocMenu(false);
    if(next!==null){e.preventDefault();buttons[next].focus();}
  });
  $('docPickerClose').onclick=function(){$('docPicker').hidden=true;};
  $('welcomeUpload').onclick=openUploadPicker;
  $('fileInput').onchange=function(){chooseFiles(this.files);this.value='';};
  $('removeFile').onclick=function(){setFiles(null);};
  $('expandComposer').onclick=function(){setComposerExpanded(!expanded);};
  document.addEventListener('keydown',function(e){
    if(e.key==='Escape'&&!$('renameDialog').hidden){e.preventDefault();closeRename();return;}
    if(e.key==='Escape'&&!$('docPicker').hidden){e.preventDefault();$('docPicker').hidden=true;return;}
    if(e.key==='Escape'&&!$('chatLinkDrawer').hidden){e.preventDefault();closeChatDrawer();return;}
    if(e.key==='Escape'&&expanded){e.preventDefault();setComposerExpanded(false);$('expandComposer').focus();}
  });
  document.addEventListener('click',function(e){
    if(!e.target.closest||!e.target.closest('.doc-switch-control'))closeDocMenu(false);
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
  $('chatProject').onchange=function(){if(!busy&&!threadId){currentProjectId=this.value;localStorage.setItem('c1_project_id',currentProjectId);updateSend();renderTaskContext();}};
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
  var params=new URLSearchParams(location.search),initialThread=params.get('thread'),initialSource=params.get('file');
  sidebarCollapsed=localStorage.getItem('c1_chat_side_collapsed')==='true';
  sidebarWidth=Number(localStorage.getItem('c1_chat_side_width'))||264;renderSidebar();
  refreshRecentTasks().then(function(){
    if(initialThread)openThread(Number(initialThread));
    else if(initialSource)openExistingSource(initialSource);
    else stateBadge('准备就绪','blue');
  });
  updateSend();
})();
