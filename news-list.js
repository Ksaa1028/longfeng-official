(() => {
  // Same list for the homepage, news page and offline snapshot.
  // Add approved items here in display order: { title, href, category, type, date, summary }.
  const entries = [{title:'落地呼伦贝尔怎么玩？海拉尔冬日一日游攻略，吃喝玩乐购一站解锁',href:'news-ice-snow.html',category:'旅行攻略',type:'guide',cover:'assets/ice-snow-news-cover.webp',summary:'一张票根，解锁双份快乐'}];
  const host = document.querySelector('[data-news-list]');
  if (!host) return;
  const getLink = (href) => {
    if (typeof href !== 'string') return null;
    if (/^[\w-]+\.html(?:#[\w-]+)?$/i.test(href)) return href;
    try {
      const url = new URL(href);
      return url.protocol === 'https:' && !url.username && !url.password ? url.href : null;
    } catch { return null; }
  };
  const list = document.createElement('ul');
  list.className = 'news-links';
  for (const item of entries) {
    const href = getLink(item.href);
    if (!href || typeof item.title !== 'string' || !item.title.trim()) continue;
    const li = document.createElement('li');
    li.dataset.newsType = item.type || '';
    const card = document.createElement('a');
    card.className = 'panel news-link';
    card.href = href;
    let copy = card;
    if (item.cover && host.closest('.news-index')) {
      card.classList.add('with-cover');
      const img = document.createElement('img');
      img.className = 'news-preview-image';
      img.src = item.cover;
      img.width = 1671;
      img.height = 941;
      img.alt = '';
      copy = document.createElement('div');
      copy.className = 'news-card-copy';
      card.append(img, copy);
    }
    if (item.category || item.date) {
      const meta = document.createElement('span');
      meta.className = 'news-meta';
      meta.textContent = [item.category, item.date].filter(Boolean).join(' · ');
      copy.append(meta);
    }
    const title = document.createElement('strong');
    title.textContent = item.title;
    copy.append(title);
    if (item.summary) {
      const summary = document.createElement('span');
      summary.className = 'news-summary';
      summary.textContent = item.summary;
      copy.append(summary);
    }
    li.append(card);
    list.append(li);
  }
  if (list.childElementCount) host.replaceChildren(list);
  const filters = document.querySelector('[data-news-filters]');
  const empty = document.querySelector('[data-news-empty]');
  if (!filters || !empty) return;
  filters.hidden = false;
  const buttons = [...filters.querySelectorAll('[data-news-filter]')];
  for (const button of buttons) button.addEventListener('click', () => {
    const selected = button.dataset.newsFilter;
    for (const other of buttons) other.setAttribute('aria-pressed', String(button === other));
    let visible = 0;
    for (const item of list.children) {
      item.hidden = selected !== 'all' && selected !== item.dataset.newsType;
      if (!item.hidden) visible++;
    }
    host.hidden = !visible;
    empty.hidden = !!visible;
  });
})();
