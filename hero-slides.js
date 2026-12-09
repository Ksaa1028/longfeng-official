(() => {
  const at=id=>document.getElementById(id);
  const fallbacks=[
    {src:'assets/ice-snow-news-cover.png',title:'冰雪嘉年华',link:'news-ice-snow.html',alt:'龙凤新天地购物广场邀您共赏冰雪嘉年华'},
    {src:'assets/exterior-night.webp',title:'外立面夜景效果图',alt:'有蓝金灯光的商业建筑外立面夜景效果图'},
    {src:'assets/qiqi-winter-play.webp',title:'其其利亚冬日插画 · 占位图',alt:'其其利亚在雪地里和雪人玩耍'}
  ];
  const endpoint='/api/hero-slides';
  const api=async(url=endpoint,options)=>{
    const r=await fetch(url,{cache:'no-store',...options});
    let data;
    try{data=await r.json();}catch{throw new Error('暂时无法连接在线素材服务。');}
    if(!r.ok)throw new Error(data.error||'请求未完成，请重试。');
    return data;
  };
  const hrefFor=s=>{
    if(!s)return '';
    if(/^\/?(?:index|news|news-ice-snow)\.html(?:#[\w-]+)?$/i.test(s))return s.replace(/^\//,'');
    try{const u=new URL(s);return u.protocol==='https:'&&!u.username&&!u.password&&!u.port?u.href:'';}catch{return '';}
  };
  const photo=at('cover-slide-image');
  if(photo){
    const link=at('cover-slide-link'), caption=at('cover-slide-caption'), controls=at('cover-slides-controls');
    const dots=at('cover-slide-dots'), pause=at('cover-slide-pause');
    const cover=photo.closest('.cover-light');
    const motion=window.matchMedia('(prefers-reduced-motion: reduce)');
    let slides=fallbacks, index=0, timer, stopped=motion.matches, hovering=false;
    let buttons=[];
    function render(next,announce=false){
      index=(next+slides.length)%slides.length;
      const item=slides[index], original=fallbacks[index];
      const url=item.src;
      photo.dataset.target=url;
      const apply=(entry,src)=>{
        photo.closest('.night-picture').classList.toggle('show-full-poster',src==='assets/ice-snow-news-cover.png');
        photo.src=src;
        photo.alt=entry.alt||entry.title;
        caption.setAttribute('aria-live',announce?'polite':'off');
        caption.textContent=entry.title;
        const destination=hrefFor(entry.link);
        if(destination){
          link.href=destination;
          link.setAttribute('aria-label','打开 '+entry.title);
          link.classList.add('has-link');
        }else{
          link.removeAttribute('href');
          link.removeAttribute('aria-label');
          link.classList.remove('has-link');
        }
      };
      if(photo.getAttribute('src')===url){apply(item,url);}
      else{
        link.removeAttribute('href');
        link.removeAttribute('aria-label');
        link.classList.remove('has-link');
        const probe=new Image();
        probe.onload=()=>{if(photo.dataset.target===url)apply(item,url);};
        probe.onerror=()=>{if(photo.dataset.target===url)apply(original,original.src);};
        probe.src=url;
      }
      buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)));
    }
    function schedule(){
      clearInterval(timer);
      pause.textContent=stopped?'播放':'暂停';
      pause.setAttribute('aria-label',stopped?'播放轮播':'暂停轮播');
      if(!stopped&&!hovering&&!document.hidden)timer=setInterval(()=>render(index+1),6500);
    }
    function go(i){render(i,true);schedule();}
    buttons=fallbacks.map((_,i)=>{
      const b=document.createElement('button');b.type='button';b.setAttribute('aria-label','显示第 '+(i+1)+' 张');
      b.onclick=()=>go(i);return b;
    });
    dots.replaceChildren(...buttons);
    at('cover-slide-prev').onclick=()=>go(index-1);
    at('cover-slide-next').onclick=()=>go(index+1);
    pause.onclick=()=>{stopped=!stopped;schedule();};
    cover.addEventListener('mouseenter',()=>{hovering=true;schedule();});
    cover.addEventListener('mouseleave',()=>{hovering=false;schedule();});
    cover.addEventListener('focusin',e=>{if(e.target!==pause){stopped=true;schedule();}});
    controls.addEventListener('keydown',e=>{
      if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();go(index+(e.key==='ArrowLeft'?-1:1));}
    });
    document.addEventListener('visibilitychange',schedule);
    let xStart;
    photo.addEventListener('touchstart',e=>{xStart=e.touches[0]?.clientX;},{passive:true});
    photo.addEventListener('touchend',e=>{
      const dx=e.changedTouches[0]?.clientX-xStart;
      if(Math.abs(dx)>44){if(e.cancelable)e.preventDefault();go(index+(dx<0?1:-1));stopped=true;schedule();}
    },{passive:false});
    controls.hidden=false;
    render(0);schedule();
    if(location.protocol!=='file:')api().then(m=>{
      slides=fallbacks.map((base,i)=>{
        const s=m.slides?.[i];
        return s?.href==='/content/hero-slide-'+(i+1)
          ?{src:s.href+'?v='+encodeURIComponent(s.updatedAt||''),title:s.title||'首页轮播图',link:s.link}
          :base;
      });
      render(index);
    }).catch(()=>{});
  }
  const forms=[...document.querySelectorAll('form[data-hero-slot]')];
  if(!forms.length)return;
  async function refresh(){
    const m=await api();
    forms.forEach((f,i)=>{
      const row=m.slides?.[i];
      at('hero-shown-'+(i+1)).textContent=row
        ?'已上传：'+row.name+(row.link?'（已设置链接）':'')
        :'当前使用示意图';
      if(row&&!f.elements.title.value)f.elements.title.value=row.title||'';
      if(row&&!f.elements.link.value)f.elements.link.value=row.link||'';
    });
  }
  refresh().catch(err=>forms.forEach(f=>{at('hero-shown-'+f.dataset.heroSlot).textContent=err.message;}));
  forms.forEach(f=>f.addEventListener('submit',async e=>{
    e.preventDefault();
    const out=f.querySelector('[role=status]'),button=f.querySelector('button'),file=f.elements.image.files[0];
    const link=f.elements.link.value.trim();
    if(!file||!file.size||file.size>(12<<20)){out.textContent='请选择不超过 12 MB 的图片。';return;}
    if(link&&!hrefFor(link)){out.textContent='请粘贴 HTTPS 文章链接，或填写站内资讯链接（如 news.html）。';return;}
    const type=file.type||({jpg:'image/jpeg',jpeg:'image/jpeg',png:'image/png',webp:'image/webp'}[file.name.split('.').at(-1).toLowerCase()]);
    if(!['image/jpeg','image/png','image/webp'].includes(type)){out.textContent='请选择 JPG、PNG 或 WebP。';return;}
    button.disabled=true;out.textContent='正在上传，请不要关闭页面…';
    try{
      await api(endpoint+'/'+f.dataset.heroSlot,{method:'PUT',headers:{
        'Content-Type':type,'X-Filename':encodeURIComponent(file.name),
        'X-Hero-Title':encodeURIComponent(f.elements.title.value.trim()),'X-Hero-Link':encodeURIComponent(link)
      },body:file});
      f.reset();
      out.textContent='已保存。刷新首页即可查看。';
      try{await refresh();}catch{}
    }catch(err){out.textContent=err.message==='Failed to fetch'?'网络中断，请先刷新核对是否保存成功。':err.message;}
    finally{button.disabled=false;}
  }));
})();
