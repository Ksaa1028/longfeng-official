(() => {
  const formMessages = {
    leasing: '提交未成功，请拨打招商热线 15714707658。',
    wish: '提交未成功，请稍后再试。'
  };

  async function sendJson(url, value) {
    const response = await fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Accept': 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(value)
    });
    if (!response.ok) {
      const error = new Error('提交失败');
      error.status = response.status;
      throw error;
    }
    return response.json().catch(() => ({}));
  }

  function bindForm(selector, endpoint, kind, successText, onSuccess) {
    const form = document.querySelector(selector);
    if (!form) return;
    const button = form.querySelector('button[type="submit"]');
    const status = form.querySelector('[role="status"]');
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (!form.reportValidity() || button.disabled) return;
      const values = Object.fromEntries(new FormData(form).entries());
      button.disabled = true;
      status.textContent = '正在提交…';
      try {
        await sendJson(endpoint, values);
        form.reset();
        status.textContent = successText;
        onSuccess?.();
      } catch (error) {
        status.textContent = error.status === 429
          ? '提交较频繁，请稍后再试。'
          : formMessages[kind];
      } finally {
        button.disabled = false;
      }
    });
  }

  async function enableAvailableForms() {
    try {
      const response = await fetch('/api/feedback-status', {
        cache: 'no-store',
        credentials: 'same-origin',
        headers: { 'Accept': 'application/json' }
      });
      if (!response.ok) return;
      const availability = await response.json();
      const leasingButton = document.querySelector('.leasing-message-form button[type="submit"]');
      const wishButton = document.querySelector('.home-wish-form button[type="submit"]');
      if (availability.leasing === true && leasingButton) {
        leasingButton.disabled = false;
        document.querySelector('.leasing-form-status').textContent = '填写后可直接提交给招商团队。';
      }
      if (availability.wishes === true && wishButton) {
        wishButton.disabled = false;
        document.querySelector('.wish-status').textContent = '提交后经过审核，心愿会在这里展示。';
      }
    } catch {
      // Keep forms closed until a receiving service is connected.
    }
  }

  const wishList = document.querySelector('.wish-list');
  const wishListStatus = document.querySelector('.wish-list-status');
  const categories = {
    fashion: '服饰与零售', food: '餐饮与饮品', family: '亲子与娱乐',
    service: '生活服务', other: '其他'
  };

  function renderWish(wish) {
    const item = document.createElement('li');
    item.className = 'wish-card';

    const category = document.createElement('span');
    category.className = 'wish-card-category';
    category.textContent = categories[wish.category] || '品牌心愿';
    item.append(category);

    const heading = document.createElement('h3');
    heading.textContent = wish.brand;
    item.append(heading);

    if (wish.reason) {
      const reason = document.createElement('p');
      reason.textContent = wish.reason;
      item.append(reason);
    }

    const likeButton = document.createElement('button');
    likeButton.type = 'button';
    likeButton.className = 'wish-like';
    const likes = Math.max(0, Number(wish.likes) || 0);
    likeButton.textContent = `${wish.liked ? '已支持' : '♡ 支持'} ${likes}`;
    likeButton.setAttribute('aria-label', `支持 ${wish.brand}，当前 ${likes} 人支持`);
    likeButton.disabled = Boolean(wish.liked);
    likeButton.addEventListener('click', async () => {
      likeButton.disabled = true;
      likeButton.setAttribute('aria-busy', 'true');
      try {
        const result = await sendJson(`/api/brand-wishes/${encodeURIComponent(String(wish.id))}/like`, {});
        const updatedLikes = Number.isFinite(Number(result.likes)) ? Number(result.likes) : likes + 1;
        likeButton.textContent = `已支持 ${updatedLikes}`;
        likeButton.setAttribute('aria-label', `已支持 ${wish.brand}，当前 ${updatedLikes} 人支持`);
        wishListStatus.textContent = '感谢支持这条品牌心愿。';
      } catch (error) {
        if (error.status === 409) {
          likeButton.textContent = `已支持 ${likes}`;
          wishListStatus.textContent = '您已经支持过这条心愿。';
        } else {
          likeButton.disabled = false;
          wishListStatus.textContent = '点赞未成功，请稍后再试。';
        }
      } finally {
        likeButton.removeAttribute('aria-busy');
      }
    });
    item.append(likeButton);
    return item;
  }

  let loading = false;
  async function loadWishes() {
    if (!wishList || loading || document.hidden) return;
    loading = true;
    try {
      const response = await fetch('/api/brand-wishes?limit=6', {
        cache: 'no-store',
        signal: AbortSignal.timeout(12000),
        credentials: 'same-origin',
        headers: { 'Accept': 'application/json' }
      });
      if (!response.ok) throw new Error('读取失败');
      const result = await response.json();
      if (!Array.isArray(result.wishes)) throw new Error('数据格式不正确');
      const approved = result.wishes.filter(wish =>
        wish && wish.status === 'approved' && wish.id != null && typeof wish.brand === 'string'
      ).slice(0, 6);
      wishList.replaceChildren(...approved.map(renderWish));
      wishListStatus.textContent = approved.length ? '' : '暂无公开心愿，欢迎写下你的期待。';
    } catch {
      wishList.replaceChildren();
      wishListStatus.textContent = '暂时无法读取心愿，请稍后再试。';
    } finally {
      loading = false;
    }
  }

  bindForm('.leasing-message-form', '/api/leasing-inquiries', 'leasing',
    '招商留言已提交，我们会根据您留下的联系方式沟通。');
  bindForm('.home-wish-form', '/api/brand-wishes', 'wish',
    '心愿已提交，审核通过后将在这里展示。', loadWishes);
  if (wishList) {
    loadWishes();
    setInterval(loadWishes, 30000);
    document.addEventListener('visibilitychange', loadWishes);
  } else {
    enableAvailableForms();
  }
})();
