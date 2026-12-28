'use strict';
const id=k=>document.getElementById(k),all=s=>document.querySelectorAll(s);
const panel=id('panel'),login=id('login'),message=id('message'),body=document.querySelector('tbody');
let tab='registrations',page=1,range={},sequence=0,expires,role;
function lock(){
  sequence++;role=null;clearTimeout(expires);expires=null;
  panel.hidden=true;id('session').hidden=true;login.hidden=false;login.reset();
  body.replaceChildren();
  for(const k of ['wishes','total','unique','extra','members','asof','page'])id(k).textContent='';
  tab='registrations';page=1;range={};id('filter').reset();
}
async function request(url,params){
  const options={headers:{'X-Journey':'2027'},cache:'no-store',credentials:'same-origin'};
  if(params){options.method='POST';options.body=JSON.stringify(params);options.headers['Content-Type']='application/json';}
  const r=await fetch('/api/journey-2027/'+url,options);
  if(!r.ok){
    if(r.status===401){lock();if(url!=='login')return null;}
    const d=await r.json().catch(()=>null);
    throw Error(d?.error||'访问失败，请检查网络或稍后重试。');
  }
  return url.startsWith('export/')?r.blob():r.json();
}
function row(node,arr,type){
  const tr=document.createElement('tr');
  arr.forEach((v,i)=>{const c=document.createElement(type);c.textContent=v;
    if(i===5&&v>1)c.className='flag';tr.append(c);});
  node.append(tr);
}
async function load(){
  const seq=++sequence;
  message.textContent=''; panel.hidden=true;
  try{
    const data=await request('summary?'+new URLSearchParams({...range,tab,page}));
    if(!data||seq!==sequence)return;
    role=data.role;
    document.body.classList.toggle('it',role==='it');
    document.querySelector('#panel h1').textContent=role==='it'?'IT 会员核验':'心愿与报名';
    id('identity').textContent=role==='it'?'IT 核验':'活动运营';
    const c=data.counts;
    for(const k of ['wishes','total','unique','extra'])id(k).textContent=c[k]??'';
    id('members').textContent=Object.entries(c.members).map(([k,v])=>k+' '+v).join('　/　');
    id('asof').textContent='截至 '+data.stamp+'　·　北京时间';
    const wish=tab==='wishes',n=wish?c.wishes:c.total,head=document.querySelector('thead');
    head.replaceChildren();body.replaceChildren();
    if(role==='ops'){
      row(head,wish?['心愿编号','提交时间','心愿内容']:['报名编号','提交时间','姓名','手机号','自报会员','同号笔数'],'th');
      data.rows.forEach(r=>row(body,wish?[r.id,r.created,r.wish]:[r.id,r.created,r.name,r.phone,r.member,r.n],'td'));
      all('[data-tab]').forEach(b=>b.setAttribute('aria-pressed',String(tab===b.dataset.tab)));
      id('page').textContent=n?'共 '+n+' 条　'+page+' / '+Math.ceil(n/20):'暂无记录';
      id('prev').disabled=page<=1;id('next').disabled=page*20>=n;
    }
    login.hidden=true;panel.hidden=false;id('session').hidden=false;
    if(!expires)expires=setTimeout(()=>{lock();message.textContent='请重新登录。';},1800000);
  }catch(e){lock();message.textContent=e.message;}
}
login.onsubmit=async e=>{
  e.preventDefault();message.textContent='';
  try{await request('login',{password:id('key').value});login.reset();expires=null;await load();}
  catch(e){message.textContent=e.message;}
};
id('logout').onclick=async()=>{
  lock();
  try{await request('logout',{});message.textContent='已退出。';}
  catch{message.textContent='退出请求未确认，请关闭浏览器并清除本站 Cookie。';}
};
id('filter').onsubmit=e=>{
  e.preventDefault();
  if(id('start').value&&id('end').value&&id('start').value>id('end').value){
    message.textContent='开始日期应早于或等于结束日期。';return;
  }
  range={start:id('start').value,end:id('end').value};page=1;load();
};
id('reset').onclick=()=>{id('filter').reset();range={};page=1;load();};
id('prev').onclick=()=>{page--;load();};id('next').onclick=()=>{page++;load();};
all('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;page=1;load();});
all('[data-export]').forEach(b=>b.onclick=async()=>{
  if((range.start||'')!==id('start').value||(range.end||'')!==id('end').value){
    message.textContent='日期已改动，请先点击查询。';return;
  }
  const kind=b.dataset.export;
  const label={it:'IT会员核验表',registrations:'报名明细',wishes:'匿名心愿'}[kind];
  b.disabled=true;message.textContent='';
  try{
    const blob=await request('export/'+kind+'?'+new URLSearchParams(range));
    if(!blob||!role)return;
    if(!blob.type.includes('spreadsheetml'))throw Error('文件获取失败。');
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);
    a.download='灵魂之旅_'+label+'_'+(range.start||'开始')+'_'+(range.end||'至今')+'.xlsx';
    document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  }catch(e){message.textContent=e.message;}
  finally{b.disabled=false;}
});
window.addEventListener('pagehide',lock);
window.addEventListener('pageshow',e=>{if(e.persisted)load();});
load();
