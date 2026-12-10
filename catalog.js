(() => {
  const isDir=!!document.querySelector('.catalog-directory');
  const sections=[...document.querySelectorAll(isDir?'.directory-section':'.category-section')];
  if(!sections.length)return;
  const picker=document.getElementById('directory-picker');
  const navigation=[...document.querySelectorAll(isDir?'.catalog-sidebar a':'.category-jump a')];
  if(picker){
    picker.closest('.catalog-mobile-picker').hidden=false;
    picker.closest('.directory-layout').classList.add('has-picker');
    picker.addEventListener('change',()=>{ location.hash=picker.value; });
  }
  // Keep bookmarked directory links useful where a category moved.
  const moved={'#c03-s02':'#c03-s01','#c07-s03':'#c01-s18','#c07-s04':'#c09-s05','#c08-s02':'#c01-s18','#c08-s03':'#c09-s06','#c08-s04':'#c08-s01','#c09-s02':'#c09-s08'};
  function update(initial){
    let active=sections.find(s=>'#'+s.id===location.hash);
    if(!active){
      active=isDir&&sections.find(s=>'#'+s.id===moved[location.hash])||sections[0];
      history.replaceState(null,'','#'+active.id);
    }
    for(const section of sections)section.hidden=section!==active;
    for(const a of navigation){
      if(a.hash==='#'+active.id){
        a.setAttribute('aria-current','location');
        if(isDir)a.closest('details').open=true;
      }else a.removeAttribute('aria-current');
    }
    if(isDir){
      if(initial)for(const group of document.querySelectorAll('.catalog-sidebar details'))group.open=group.dataset.category===active.id.slice(0,3);
      if(picker)picker.value=active.id;
    }
  }
  update(true);
  window.addEventListener('hashchange',()=>update(false));
})();
