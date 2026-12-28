'use strict';
(() => {
  const id = key => document.getElementById(key);
  const all = css => Array.from(document.querySelectorAll(css));
  const options = {wish:'wish',join:'registration'};
  const submitted = new Set();
  const deepLink = () => ({'#join':'join','#wish':'wish'})[location.hash];
  let targeted=deepLink(), state={}, current=null, busy=false, pending=false;
  const root=document.documentElement, deck=id('participate'), view=window.visualViewport;
  const receiptName = key => 'lf-journey:2027:'+key;
  for(const key of Object.keys(options)){
    try { if(sessionStorage.getItem(receiptName(key))==='received')submitted.add(key); } catch{}
  }
  function resizeBar(){
    root.style.setProperty('--dock-size',(id('dock').offsetHeight+1)+'px');
    const keyboard=!!current&&view&&view.scale<=1.02;
    const lift=keyboard?Math.max(0,innerHeight-view.height-view.offsetTop):0;
    deck.style.setProperty('--view-height',(keyboard?view.height:innerHeight)+'px');
    deck.style.setProperty('--lift',lift+'px');
  }
  if('ResizeObserver' in window)new ResizeObserver(resizeBar).observe(id('dock'));
  window.addEventListener('resize',resizeBar);
  if(view)for(const name of ['resize','scroll'])view.addEventListener(name,resizeBar);
  const available=key=>state[options[key]]===true;
  const inputFor=key=>document.querySelector('[data-to='+key+']');
  function activate(key){
    if(busy)return;
    const previous=current;
    current=key;
    for (const k of Object.keys(options)){
      id('panel-'+k).hidden=k!==key;
      inputFor(k).setAttribute('aria-expanded',String(k===key));
      id(k+'-head').setAttribute('aria-pressed',String(k===key));
    }
    const open=!!key;
    root.classList.toggle('sheet-open',open);
    id('sheet').hidden=id('scrim').hidden=!open;
    for (const el of [id('reading'),id('dock')]){
      el.toggleAttribute('inert',open);
      if(open)el.setAttribute('aria-hidden','true');else el.removeAttribute('aria-hidden');
    }
    deck.setAttribute('role',open?'dialog':'region');
    deck.setAttribute('aria-label',open?(key==='wish'?'写心愿':'报名同行'):'参与灵魂之旅');
    if(open){
      deck.setAttribute('aria-modal','true');
      const panel=id('panel-'+key);
      panel.querySelector('.sheet-scroll').scrollTop=0;
      (submitted.has(key)?panel.querySelector('.success'):panel).focus({preventScroll:true});
    }else{
      deck.removeAttribute('aria-modal');
      if(previous)inputFor(previous).focus({preventScroll:true});
    }
    resizeBar();
  }
  function select(key){
    if(busy||key===current||(key&&!available(key)&&!submitted.has(key)))return;
    if(deepLink()&&['http:','https:'].includes(location.protocol)){
      try{ history.replaceState(history.state,'',location.pathname+location.search+(key?'#'+key:'')); }catch{}
    }
    activate(key);
  }
  id('close').onclick=id('scrim').onclick=()=>select(null);
  all('.finish').forEach(b=>b.onclick=()=>select(null));
  all('.choice').forEach(b=>b.onclick=()=>select(b.dataset.to));
  all('.switch').forEach(b=>b.onclick=()=>select(b.dataset.switch));
  all('.next').forEach(b=>b.onclick=()=>select(b.dataset.other));
  id('reveal').onclick=()=>{
    const p=id('terms');
    p.hidden=!p.hidden;
    id('reveal').setAttribute('aria-expanded',String(!p.hidden));
    if(!p.hidden)p.scrollIntoView({block:'nearest'});
  };
  document.addEventListener('keydown',e=>{
    if(!current)return;
    if(e.key==='Escape'){e.preventDefault();select(null);return;}
    if(e.key!=='Tab')return;
    const controls=all('#sheet button,#sheet input,#sheet textarea,#sheet summary').filter(el=>!el.disabled&&el.getClientRects().length);
    const first=controls[0], last=controls[controls.length-1];
    if(!first)return;
    if(e.shiftKey&&(document.activeElement===first||!controls.includes(document.activeElement))){
      e.preventDefault();last.focus();
    }else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}
  });
  function refresh(){
    const early=state.stage==='early', ended=state.stage==='ended', guide=state.stage==='guide';
    const hasStatus=!!state.stage;
    id('close').disabled=busy;
    id('choices').classList.toggle('wish-only',guide);
    id('choices').hidden=!hasStatus||early||(ended&&!submitted.size);
    const upcoming=Date.now()<Date.parse('2027-01-31T00:00:00+08:00');
    id('notice').textContent=({
      early:'1月1日起可写心愿或报名同行。',open:'',
      guide:'登山报名已截止。仍可写心愿，晚间篝火无需报名。',
      ended:upcoming?'心愿征集与登山报名已结束。1月30日晚，欢迎到龙凤新天地参加篝火晚会，无需报名。':'本次活动已结束，感谢您的参与。'
    })[state.stage]||'';
    for(const key of Object.keys(options)){
      const panel=id('panel-'+key),sent=submitted.has(key),on=available(key),button=inputFor(key);
      button.disabled=busy||(!on&&!sent);
      button.hidden=!on&&!sent;
      button.toggleAttribute('data-sent',sent);
      id(key+'-head').disabled=busy||(!on&&!sent);
      id(key+'-head').hidden=hasStatus&&!on&&!sent&&current!==key;
      id(key+'-note').textContent=key==='wish'?(sent?'心愿已收到':'匿名填写，无需到场'):(sent?'已提交，请留意短信':'非会员也可报名');
      panel.querySelector('form').hidden=sent;
      panel.querySelector('.success').hidden=!sent;
      const next=panel.querySelector('.next');
      next.hidden=!available(next.dataset.other)||submitted.has(next.dataset.other);
      const submit=panel.querySelector('.primary');
      submit.disabled=busy||sent||(hasStatus&&!on);
      submit.textContent=busy&&key===current?'正在提交…':!hasStatus?'重新连接':!on?'已截止':key==='wish'?'送出心愿':'提交报名';
      if(hasStatus&&!on&&!sent&&current===key)panel.querySelector('.error').textContent=key==='wish'?'心愿征集已结束。':'登山报名已截止，晚间篝火无需报名。';
    }
    if(targeted&&hasStatus){
      const next=targeted;
      targeted=null;
      if(available(next)||submitted.has(next))activate(next);
    }
    resizeBar();
  }
  async function request(path,data){
    const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort(),15000);
    try{
      const r=await fetch('/api/journey-2027/'+path,{method:data?'POST':'GET',cache:'no-store',credentials:'omit',
        headers:data?{'Content-Type':'application/json','X-Journey':'2027'}:{},
        body:data?JSON.stringify(data):undefined,signal:ctl.signal});
      if(r.status===429)throw Error('提交次数较多，请稍后重试。');
      const j=await r.json().catch(()=>null);
      if(!r.ok||!j)throw Error((j&&j.error)||'暂时无法连接，请在本页重试。');
      return j;
    }catch(e){
      throw Error(e instanceof TypeError||e.name==='AbortError'?'连接中断，请在本页重试。':e.message);
    }finally{clearTimeout(timer);}
  }
  async function loadStatus(){
    if(pending||busy)return;
    pending=true;
    try{
      const response=await request('status');
      if(!['early','open','guide','ended'].includes(response.stage) ||
         typeof response.wish!=='boolean'||typeof response.registration!=='boolean')throw Error();
      state=response;
      id('problem').hidden=true;
    }catch{
      state={};
      id('problem').hidden=false;
    }finally{pending=false;refresh();}
  }

  id('retry').onclick=loadStatus;
  window.addEventListener('hashchange',()=>{
    if(busy)return;
    targeted=deepLink();
    if(targeted)refresh();else activate(null);
  });
  id('words').oninput=e=>id('counter').value=e.target.value.length+' / 100';
  const normalPhone=input=>input.trim().replace(/[\s-]/g,'').replace(/^\+86/,'');
  function flag(input,err){
    input.setAttribute('aria-invalid',String(!!err));
    id(input.id+'-error').textContent=err;
  }
  function validate(form){
    const check=form.id==='wishes'?[[id('words'),!id('words').value.trim()?'请先写下您的心愿。':'']]:[
      [id('name'),!id('name').value.trim()?'请填写本人姓名。':''],
      [id('phone'),!/^1[3-9][0-9]{9}$/.test(normalPhone(id('phone').value))?'请填写正确的11位手机号。':''],
      [id('consent'),!id('consent').checked?'请阅读并同意活动报名及个人信息使用说明。':'']
    ];
    check.forEach(([field,error])=>flag(field,error));
    const bad=check.find(pair=>pair[1]);
    if(!bad)return true;
    bad[0].focus({preventScroll:true});
    bad[0].scrollIntoView({block:'center'});
    return false;
  }
  for(const form of all('form')){
    let key;
    const page=form.closest('.panel').dataset.kind;
    const err=form.querySelector('.error');
    form.oninput=e=>{
      if(busy)return;
      key=null;err.textContent='';
      if(e.target.id&&id(e.target.id+'-error'))flag(e.target,'');
    };
    form.onsubmit=async e=>{
      e.preventDefault();
      if(busy||submitted.has(page))return;
      if(!state.stage){await loadStatus();return;}
      if(!available(page)||!validate(form))return;
      const data=Object.fromEntries(new FormData(form));
      if(page==='join'){
        data.consent=form.elements.consent.checked;
        data.name=data.name.trim();
        data.phone=normalPhone(data.phone);
      }else data.wish=data.wish.trim();
      key=key||Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
      busy=true;err.textContent='';
      const controls=Array.from(form.elements);
      controls.forEach(c=>c.disabled=true);
      refresh();
      try{
        const res=await request(form.id,{...data,key});
        if(res.received!==true)throw Error('暂未确认收到，请在本页重试。');
        submitted.add(page);
        try{sessionStorage.setItem(receiptName(page),'received');}catch{}
        form.reset();key=null;
        if(page==='wish')id('counter').value='0 / 100';
      }catch(e){err.textContent=e.message;}
      finally{busy=false;controls.forEach(c=>c.disabled=false);refresh();}
      if(submitted.has(page))activate(page);
      loadStatus();
    };
  }
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)loadStatus();});
  window.addEventListener('pageshow',e=>{if(e.persisted)loadStatus();});
  setInterval(()=>{if(!document.hidden)loadStatus();},60000);
  resizeBar();loadStatus();
})();
