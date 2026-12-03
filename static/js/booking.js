/* Disables time slots that are already taken (server-checked via /bookings/slots/<id>/?date=...) */
(function () {
  'use strict';
  const dateInput = document.getElementById('id_date');
  const slotSelect = document.getElementById('id_time_slot');
  const url = document.body.dataset.slotsUrl;
  const hint = document.getElementById('slotHint');
  if (!dateInput || !slotSelect || !url) return;
  async function refresh() {
    if (!dateInput.value) return;
    try {
      const res = await fetch(url + '?date=' + encodeURIComponent(dateInput.value), { credentials: 'same-origin' });
      if (!res.ok) return;
      const data = await res.json();
      let free = 0;
      Array.from(slotSelect.options).forEach(function (opt) {
        if (!opt.value) return;
        const taken = data.taken.indexOf(opt.value) !== -1;
        opt.disabled = taken;
        if (!taken) free++;
        if (taken && opt.selected) slotSelect.value = '';
      });
      if (hint) hint.textContent = free ? free + ' slot(s) available on this date.' : 'No slots left on this date - please pick another day.';
    } catch (e) { /* the server still validates on submit */ }
  }
  dateInput.addEventListener('change', refresh);
  refresh();
})();
