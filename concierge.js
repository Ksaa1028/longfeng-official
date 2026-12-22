(() => {
  const links = {
    集团简介:'about.html', 品牌目录:'brands.html', 地图导航:'https://ditu.amap.com/place/B01D60N6U0',
    其其利亚:'qiqiliya.html', 乐园电话:'tel:04708550888',
    实时资讯:'news.html', 影像展厅:'media.html', 招商合作:'leasing.html',
    招商手册:'assets/leasing-guide.pdf', 联系我们:'contact.html', 品牌许愿:'wish.html'
  };
  const shortcuts = {
    营业时间:['几点开门和关门？','商场营业时间为 09:00–21:00。门店和影院请以各自公告为准。','联系我们'],
    停车与导航:['怎么去商场，能停车吗？','导航搜索「龙凤新天地购物广场」。约有 550 个户外车位，空位及收费以现场为准。','地图导航'],
    便民服务:['服务台有哪些便民服务？','1F 服务台提供失物招领、寻人寻童广播、叫车协助和开票指引，也有共享雨伞和儿童防走失手环。咨询电话 0470-8315555。'],
    招商合作:['如何联系招商团队？','可在线查看招商手册，或拨打招商热线 15714707658。','招商合作']
  };
  const box = document.createElement('div');
  box.id = 'lf-help';
  box.innerHTML = `
    <button class="lf-open" aria-controls="lf-panel" aria-expanded="false" aria-label="咨询其其利亚"><span>问问我</span></button>
    <section id="lf-panel" role="dialog" aria-label="其其利亚 AI 客服" hidden>
      <div class="lf-cover"><strong>其其利亚</strong><small>龙凤新天地 · AI 客服</small><button aria-label="关闭客服">×</button></div>
      <div class="lf-log" role="log" aria-label="对话"></div>
      <div class="lf-quick"></div>
      <form><input required maxlength="500" autocomplete="off" aria-label="咨询内容" placeholder="想问点什么？"><button>发送</button></form>
      <small>回答由 AI 生成，仅供参考。请勿输入个人隐私信息。</small>
    </section>`;
  document.body.append(box);
  const panel = box.querySelector('section'), open = box.querySelector('.lf-open');
  const log = box.querySelector('.lf-log'), form = box.querySelector('form'), input = form.querySelector('input');
  let session = '', expires = 0, active;
  let lastQuick = '';
  const submit = form.querySelector('button');
  // Also clear the document when it enters the browser's back/forward cache.
  window.addEventListener('pagehide', () => {
    active?.abort();
    active = null;
    session = '';
    expires = 0;
    lastQuick = '';
    log.replaceChildren(greeting);
    input.value = '';
    submit.disabled = false;
    panel.hidden = true;
    open.hidden = false;
    open.setAttribute('aria-expanded', 'false');
  });
  function fitWindow() {
    const view = window.visualViewport;
    if (!view || panel.hidden) return;
    panel.style.setProperty('--lf-height', view.height + 'px');
    panel.style.setProperty('--lf-offset', Math.max(0, window.innerHeight - view.height - view.offsetTop) + 'px');
    panel.classList.toggle('lf-compact', view.height < 490);
    log.scrollTop = log.scrollHeight;
  }
  window.visualViewport?.addEventListener('resize', fitWindow);
  window.visualViewport?.addEventListener('scroll', fitWindow);
  function toggle(show) {
    panel.hidden = !show;
    open.hidden = show;
    open.setAttribute('aria-expanded', String(show));
    fitWindow();
    const target = matchMedia('(pointer: coarse)').matches ? box.querySelector('.lf-cover button') : input;
    (show ? target : open).focus({preventScroll:true});
  }
  open.onclick = () => toggle(true);
  box.querySelector('.lf-cover button').onclick = () => toggle(false);
  box.addEventListener('keydown', e => { if (e.key === 'Escape') toggle(false); });
  function bubble(text, actions = [], mine = false) {
    const item = document.createElement('div');
    item.className = mine ? 'lf-mine' : 'lf-answer';
    item.textContent = text;
    appendLinks(item, actions);
    log.append(item);
    log.scrollTop = log.scrollHeight;
    return item;
  }
  function appendLinks(item, actions) {
    for (const name of actions) {
      if (!Object.hasOwn(links, name)) continue;
      const a = document.createElement('a');
      a.href = links[name];
      a.textContent = name;
      item.append(a);
    }
  }
  const greeting = bubble('你好呀，我是其其利亚！想逛哪家店、在哪儿停车，或是带孩子来玩，都可以问我。');
  for (const [label, shortcut] of Object.entries(shortcuts)) {
    const button = document.createElement('button');
    button.textContent = label;
    button.onclick = () => {
      lastQuick = shortcut[0];
      bubble(lastQuick, [], true);
      bubble(shortcut[1], shortcut.slice(2));
    };
    box.querySelector('.lf-quick').append(button);
  }
  async function send(message) {
    if (!message || submit.disabled) return;
    const controller = new AbortController();
    active = controller;
    if (Date.now() >= expires) session = '';
    const timeout = setTimeout(() => controller.abort(), 60000);
    submit.disabled = true;
    input.value = '';
    const topic = lastQuick;
    lastQuick = '';
    bubble(message, [], true);
    let complete = false;
    const pending = bubble('正在思考…');
    try {
      const response = await fetch('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({message: topic && message.length + topic.length < 480 ? '上一条快捷问题：' + topic + '\n追问：' + message : message, session}), signal:controller.signal});
      if (!response.ok) {
        if (response.status === 429) return bubble('咨询有些频繁，请稍后再试。');
        throw Error();
      }
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = '', answer = '';
      while (true) {
        const {value, done} = await reader.read();
        if (active !== controller) return;
        if (done) throw Error('Incomplete stream');
        buffer += value;
        const lines = buffer.split('\n');
        buffer = lines.pop();
        for (const line of lines) {
          const data = JSON.parse(line);
          if (data.error) throw Error('Interrupted');
          if (data.delta) {
            answer = (answer + data.delta).replace(/【(?:服务台|招商热线)】/g, '');
            pending.textContent = answer.replaceAll('**', '').replace(/【[^】]*$/, '');
            log.scrollTop = log.scrollHeight;
          }
          if (data.session && answer.trim()) {
            session = data.session;
            expires = Date.now() + 3600000;
            const actions = new Set();
            const text = answer.replace(/【([^【】]+)】/g, (tag, name) => {
              if (!Object.hasOwn(links, name)) return tag;
              actions.add(name);
              return '';
            });
            pending.textContent = text.replaceAll('**', '').trim();
            appendLinks(pending, [...actions].slice(0, 4));
            log.scrollTop = log.scrollHeight;
            complete = true;
            return;
          }
        }
      }
    } catch {
      if (active !== controller) return;
      bubble('智能客服暂时无法连接，请稍后再试，或致电 0470-8315555。', ['品牌目录','招商合作']);
    } finally {
      clearTimeout(timeout);
      if (!complete) pending.remove();
      if (active === controller) {
        active = null;
        submit.disabled = false;
      }
    }
  }
  form.onsubmit = e => { e.preventDefault(); send(input.value.trim()); };
})();
