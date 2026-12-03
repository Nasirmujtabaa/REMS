/* EstateFlow - shared front-end behaviour (favourites, confirm dialogs, suggestions, gallery) */
(function () {
  'use strict';
  const body = document.body;
  const isAuth = body.dataset.auth === '1';
  const loginUrl = body.dataset.loginUrl || '/accounts/login/';
  const csrf = () => (document.querySelector('meta[name="csrf-token"]') || {}).content || '';

  // Navbar shadow on scroll
  const nav = document.querySelector('.ef-navbar');
  const onScroll = () => nav && nav.classList.toggle('scrolled', window.scrollY > 8);
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  // Favourites (AJAX; backed by /properties/<id>/favorite/)
  document.addEventListener('click', async function (e) {
    const btn = e.target.closest('[data-fav-toggle]');
    if (!btn) return;
    e.preventDefault();
    if (!isAuth) { window.location.href = loginUrl + '?next=' + encodeURIComponent(window.location.pathname); return; }
    btn.disabled = true;
    try {
      const res = await fetch(btn.dataset.url, { method: 'POST', headers: { 'X-CSRFToken': csrf(), 'X-Requested-With': 'fetch' }, credentials: 'same-origin' });
      if (res.status === 401) { window.location.href = loginUrl; return; }
      if (!res.ok) throw new Error('failed');
      const data = await res.json();
      btn.classList.toggle('active', data.favorited);
      const icon = btn.querySelector('i');
      if (icon) { icon.classList.toggle('bi-heart-fill', data.favorited); icon.classList.toggle('bi-heart', !data.favorited); }
      btn.setAttribute('aria-pressed', data.favorited ? 'true' : 'false');
      if (btn.dataset.removeCard && !data.favorited) {
        const card = btn.closest('[data-card-wrap]') || btn.closest('[data-card]'); if (card) card.remove();
      }
    } catch (err) {
      alert('Sorry, we could not update your favourites. Please try again.');
    } finally { btn.disabled = false; }
  });

  // Confirmation dialog for destructive actions: <form data-confirm="Are you sure?">
  const modalEl = document.getElementById('confirmModal');
  if (modalEl && window.bootstrap) {
    const modal = new bootstrap.Modal(modalEl);
    let pendingForm = null;
    document.addEventListener('submit', function (e) {
      const form = e.target;
      if (form.dataset && form.dataset.confirm && !form.dataset.confirmed) {
        e.preventDefault();
        pendingForm = form;
        modalEl.querySelector('[data-confirm-text]').textContent = form.dataset.confirm;
        modal.show();
      }
    });
    modalEl.querySelector('[data-confirm-yes]').addEventListener('click', function () {
      if (pendingForm) { pendingForm.dataset.confirmed = '1'; modal.hide(); pendingForm.submit(); }
    });
  }

  // Search suggestions: <input data-suggest="/properties/suggest/">
  document.querySelectorAll('input[data-suggest]').forEach(function (input) {
    const box = document.createElement('div');
    box.className = 'suggest-box d-none';
    input.parentElement.style.position = 'relative';
    input.parentElement.appendChild(box);
    let timer;
    input.addEventListener('input', function () {
      clearTimeout(timer);
      const q = input.value.trim();
      if (q.length < 2) { box.classList.add('d-none'); return; }
      timer = setTimeout(async function () {
        try {
          const res = await fetch(input.dataset.suggest + '?q=' + encodeURIComponent(q));
          const data = await res.json();
          box.innerHTML = '';
          data.results.forEach(function (text) {
            const b = document.createElement('button');
            b.type = 'button'; b.textContent = text;
            b.addEventListener('click', function () { input.value = text; box.classList.add('d-none'); });
            box.appendChild(b);
          });
          box.classList.toggle('d-none', data.results.length === 0);
        } catch (err) { box.classList.add('d-none'); }
      }, 220);
    });
    document.addEventListener('click', function (e) { if (!box.contains(e.target) && e.target !== input) box.classList.add('d-none'); });
  });

  // Property gallery thumbnails
  const main = document.getElementById('galleryMain');
  document.querySelectorAll('.gallery-thumbs img').forEach(function (thumb) {
    thumb.addEventListener('click', function () {
      if (main) main.src = thumb.dataset.full || thumb.src;
      document.querySelectorAll('.gallery-thumbs img').forEach(function (t) { t.classList.remove('active'); });
      thumb.classList.add('active');
    });
  });

  // Auto-dismiss flash messages
  setTimeout(function () {
    document.querySelectorAll('.alert-dismissible[data-autohide]').forEach(function (a) {
      if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(a).close();
    });
  }, 6000);

  // Broken images never break the layout
  document.addEventListener('error', function (e) {
    const img = e.target;
    if (img.tagName === 'IMG' && img.dataset.fallback && !img.dataset.failed) {
      img.dataset.failed = '1';
      img.src = img.dataset.fallback;
    }
  }, true);
})();
