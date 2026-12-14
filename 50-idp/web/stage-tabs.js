(function(){
  'use strict';
  var root=document.querySelector('[data-stage-tabs]');
  if(!root)return;
  var buttons=Array.prototype.slice.call(root.querySelectorAll('[data-stage-tab]'));
  var panels=Array.prototype.slice.call(document.querySelectorAll('[data-stage-panel]'));
  function select(name,updateUrl){
    var active=buttons.filter(function(b){return b.getAttribute('data-stage-tab')===name;})[0]||buttons[0];
    if(!active)return;
    var value=active.getAttribute('data-stage-tab');
    buttons.forEach(function(b){
      var on=b===active;b.classList.toggle('on',on);b.setAttribute('aria-selected',on?'true':'false');b.tabIndex=on?0:-1;
    });
    panels.forEach(function(p){p.hidden=p.getAttribute('data-stage-panel')!==value;});
    if(updateUrl&&window.history&&history.replaceState){
      var url=new URL(location.href);url.searchParams.set('tab',value);
      history.replaceState(null,'',url.pathname+url.search);
    }
    document.dispatchEvent(new CustomEvent('stage-tab-change',{detail:{tab:value}}));
  }
  root.addEventListener('click',function(e){
    var b=e.target.closest?e.target.closest('[data-stage-tab]'):null;
    if(b)select(b.getAttribute('data-stage-tab'),true);
  });
  root.addEventListener('keydown',function(e){
    var index=buttons.indexOf(document.activeElement);
    if(index<0)return;
    var next=null;
    if(e.key==='ArrowRight')next=(index+1)%buttons.length;
    else if(e.key==='ArrowLeft')next=(index-1+buttons.length)%buttons.length;
    else if(e.key==='Home')next=0;
    else if(e.key==='End')next=buttons.length-1;
    if(next===null)return;
    e.preventDefault();buttons[next].focus();select(buttons[next].getAttribute('data-stage-tab'),true);
  });
  window.addEventListener('popstate',function(){select(new URL(location.href).searchParams.get('tab'),false);});
  select(new URL(location.href).searchParams.get('tab'),false);
})();
