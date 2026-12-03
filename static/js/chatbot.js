/* EstateFlow AI Assistant widget. Talks ONLY to our Django backend (/chatbot/message/); the Groq key stays on the server. */
(function () {
  'use strict';
  const root = document.getElementById('chatWidget');
  if (!root) return;
  const fab = document.getElementById('chatFab');
  const panel = document.getElementById('chatPanel');
  const bodyEl = document.getElementById('chatBody');
  const form = document.getElementById('chatForm');
  const input = document.getElementById('chatInput');
  const sendBtn = document.getElementById('chatSend');
  const chips = document.getElementById('chatChips');
  const csrf = () => (document.querySelector('meta[name="csrf-token"]') || {}).content || '';
  let loaded = false, busy = false;

  function scroll() { bodyEl.scrollTop = bodyEl.scrollHeight; }
  function addMsg(text, cls) {
    const d = document.createElement('div');
    d.className = 'msg ' + cls;
    d.textContent = text;           // textContent: AI output is never injected as HTML
    bodyEl.appendChild(d); scroll(); return d;
  }
  function addProps(list) {
    if (!list || !list.length) return;
    const wrap = document.createElement('div'); wrap.className = 'chat-props';
    list.forEach(function (p) {
      const a = document.createElement('a'); a.className = 'chat-prop'; a.href = p.url;
      const img = document.createElement('img'); img.src = p.image; img.alt = '';
      img.dataset.fallback = root.dataset.placeholder; img.loading = 'lazy';
      const box = document.createElement('div');
      const t = document.createElement('strong'); t.textContent = p.title;
      const l = document.createElement('span'); l.textContent = p.location + ', ' + p.city;
      const pr = document.createElement('span'); pr.className = 'price';
      pr.textContent = p.price + ' · ' + (p.bedrooms ? p.bedrooms + ' BHK · ' : '') + p.area;
      box.append(t, l, pr); a.append(img, box); wrap.appendChild(a);
    });
    bodyEl.appendChild(wrap); scroll();
  }
  function typing() {
    const d = document.createElement('div'); d.className = 'msg bot typing';
    d.innerHTML = '<span></span><span></span><span></span>'; bodyEl.appendChild(d); scroll(); return d;
  }

  async function loadHistory() {
    addMsg("Hi! I'm the EstateFlow AI Assistant. I can find properties by budget and city, and explain buying, renting and visit booking. How can I help?", 'bot');
    try {
      const res = await fetch(root.dataset.historyUrl, { credentials: 'same-origin' });
      if (!res.ok) return;
      const data = await res.json();
      data.messages.forEach(function (m) { addMsg(m.content, m.role === 'user' ? 'user' : 'bot'); });
    } catch (e) { /* history is optional */ }
  }

  async function send(text) {
    if (busy || !text.trim()) return;
    busy = true; sendBtn.disabled = true;
    addMsg(text, 'user'); input.value = ''; if (chips) chips.style.display = 'none';
    const t = typing();
    try {
      const res = await fetch(root.dataset.messageUrl, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
        body: JSON.stringify({ message: text })
      });
      let data = {};
      try { data = await res.json(); } catch (e) { /* non-JSON error */ }
      t.remove();
      if (!res.ok) { addMsg(data.error || 'Something went wrong. Please try again in a moment.', 'error'); }
      else { addMsg(data.reply, 'bot'); addProps(data.properties); }
    } catch (e) {
      t.remove(); addMsg('Network problem - please check your connection and try again.', 'error');
    } finally { busy = false; sendBtn.disabled = false; input.focus(); }
  }

  const nudge = document.getElementById('chatNudge');
  function hideNudge(remember) {
    if (!nudge) return;
    nudge.classList.remove('show');
    if (remember) { try { sessionStorage.setItem('efNudgeSeen', '1'); } catch (e) { /* storage may be blocked */ } }
  }
  try {
    if (nudge && !sessionStorage.getItem('efNudgeSeen')) {
      setTimeout(function () { if (!panel.classList.contains('open')) nudge.classList.add('show'); }, 2500);
      setTimeout(function () { hideNudge(true); }, 16000);
    }
  } catch (e) { /* ignore */ }
  if (nudge) nudge.querySelector('button').addEventListener('click', function () { hideNudge(true); });

  fab.addEventListener('click', function () {
    const open = panel.classList.toggle('open');
    hideNudge(true);
    fab.setAttribute('aria-expanded', open ? 'true' : 'false');
    fab.classList.toggle('is-open', open);
    fab.querySelector('.fab-icon i').className = open ? 'bi bi-x-lg' : 'bi bi-chat-dots-fill';
    fab.querySelector('.fab-label strong').textContent = open ? 'Close chat' : 'Ask EstateFlow AI';
    if (open) { if (!loaded) { loaded = true; loadHistory(); } input.focus(); }
  });
  form.addEventListener('submit', function (e) { e.preventDefault(); send(input.value); });
  if (chips) chips.querySelectorAll('button').forEach(function (b) { b.addEventListener('click', function () { send(b.textContent); }); });
})();
