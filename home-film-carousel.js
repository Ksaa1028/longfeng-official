(() => {
  const carousel = document.getElementById('home-film-carousel');
  if (!carousel) return;

  const viewport = carousel.querySelector('.home-film-viewport');
  const slides = [...carousel.querySelectorAll('.home-film-slide')];
  const videos = slides.map(slide => slide.querySelector('video'));
  const choices = [...carousel.querySelectorAll('[data-film-index]')];
  const previous = carousel.querySelector('[data-film-prev]');
  const next = carousel.querySelector('[data-film-next]');
  let active = 0;
  let scrollFrame = 0;

  function select(index, scroll = false) {
    const selected = Math.max(0, Math.min(index, slides.length - 1));
    videos.forEach((video, videoIndex) => {
      if (videoIndex !== selected) video.pause();
    });
    active = selected;
    choices.forEach((button, buttonIndex) => {
      button.setAttribute('aria-pressed', String(buttonIndex === active));
    });
    previous.disabled = active === 0;
    next.disabled = active === slides.length - 1;
    if (scroll) viewport.scrollTo({ left: active * viewport.clientWidth, behavior: 'auto' });
  }

  choices.forEach(button => {
    button.addEventListener('click', () => select(Number(button.dataset.filmIndex), true));
  });
  previous.addEventListener('click', () => select(active - 1, true));
  next.addEventListener('click', () => select(active + 1, true));
  viewport.addEventListener('scroll', () => {
    cancelAnimationFrame(scrollFrame);
    scrollFrame = requestAnimationFrame(() => {
      select(Math.round(viewport.scrollLeft / Math.max(1, viewport.clientWidth)));
    });
  }, { passive: true });
  viewport.addEventListener('keydown', event => {
    if (event.target !== viewport) return;
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    select(active + (event.key === 'ArrowRight' ? 1 : -1), true);
  });
  videos.forEach((video, index) => {
    video.addEventListener('play', () => select(index, true));
  });
  window.addEventListener('resize', () => select(active, true));
  select(0);
})();
