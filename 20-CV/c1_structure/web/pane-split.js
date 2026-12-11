(function(){
  'use strict';
  function bindPaneSplit(root,handle,storageKey){
    if(!root||!handle)return null;
    var ratio=50,dragging=false;
    try{var saved=Number(localStorage.getItem(storageKey));if(saved>=25&&saved<=75)ratio=saved;}catch(e){}
    function apply(value){
      ratio=Math.max(25,Math.min(75,value));
      root.style.setProperty('--split-left',ratio+'%');
      handle.setAttribute('aria-valuenow',String(Math.round(ratio)));
      try{localStorage.setItem(storageKey,String(Math.round(ratio)));}catch(e){}
    }
    function layout(){
      var stacked=root.clientWidth<780;
      var panels=root.children.length>=3?[root.children[0],root.children[2]]:[];
      var single=panels.length<2||panels.some(function(panel){return !panel||panel.hidden;});
      root.classList.toggle('split-stacked',stacked);
      root.classList.toggle('split-single',single);
      handle.hidden=stacked||single;
    }
    apply(ratio);layout();
    if(window.ResizeObserver)new ResizeObserver(layout).observe(root);
    else window.addEventListener('resize',layout);
    if(window.MutationObserver)new MutationObserver(layout).observe(root,{
      attributes:true,attributeFilter:['hidden']});
    handle.addEventListener('pointerdown',function(e){
      if(handle.hidden||e.button!==0)return;
      e.preventDefault();dragging=true;root.classList.add('split-resizing');
      var width=root.clientWidth;
      function move(ev){apply((ev.clientX-root.getBoundingClientRect().left)/width*100);}
      function up(){
        dragging=false;root.classList.remove('split-resizing');
        document.removeEventListener('pointermove',move);
        document.removeEventListener('pointerup',up);
        document.removeEventListener('pointercancel',up);
      }
      document.addEventListener('pointermove',move);
      document.addEventListener('pointerup',up);
      document.addEventListener('pointercancel',up);
    });
    handle.addEventListener('dblclick',function(e){e.preventDefault();apply(50);});
    handle.addEventListener('keydown',function(e){
      if(handle.hidden)return;
      var step=e.shiftKey?10:2,next=null;
      if(e.key==='ArrowLeft')next=ratio-step;
      else if(e.key==='ArrowRight')next=ratio+step;
      else if(e.key==='Home')next=25;
      else if(e.key==='End')next=75;
      if(next!==null){e.preventDefault();apply(next);}
    });
    return {reset:function(){apply(50);},layout:layout,isDragging:function(){return dragging;}};
  }
  window.bindPaneSplit=bindPaneSplit;
})();
