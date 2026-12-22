(() => {
  const menu = document.querySelector('.menu');
  const nav = document.getElementById('navigation');
  function toggle(next) {
    nav.classList.toggle('is-open', next);
    menu.setAttribute('aria-expanded', String(next));
    menu.textContent=next?'关闭':'菜单';
  }
  menu?.addEventListener('click',()=>toggle(menu.getAttribute('aria-expanded')!=='true'));
  nav?.querySelectorAll('a').forEach(a=>a.addEventListener('click',()=>toggle(false)));
  document.addEventListener('keydown', e=>{
    if(e.key==='Escape'&&menu?.getAttribute('aria-expanded')==='true'){toggle(false);menu.focus();}
  });
  const top=document.querySelector('.scroll-top');
  if(top){
    const sync=()=>{top.hidden=window.scrollY<730};
    addEventListener('scroll',sync,{passive:true});sync();
    top.addEventListener('click',()=>{window.scrollTo(0,0);document.querySelector('.brand')?.focus({preventScroll:true})});
  }
})();
document.head.append(Object.assign(document.createElement('script'), {src:'concierge.js'}));
