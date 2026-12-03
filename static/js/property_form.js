/* Dealer property form: type list follows Residential/Commercial, fields appear only where they make sense,
   and chosen photos are previewed before upload. The server validates everything again. */
(function () {
  'use strict';
  const seg = document.getElementById('id_segment');
  const cat = document.getElementById('id_category');
  if (!seg || !cat) return;
  const bathLabel = document.querySelector('label[for="id_bathrooms"]');
  const bathText = bathLabel ? bathLabel.textContent.replace(/\s*\*\s*$/, '') : 'Bathrooms';

  function filterTypes() {
    const s = seg.value;
    let first = null;
    Array.from(cat.options).forEach(function (o) {
      if (!o.value) return;
      const ok = o.dataset.segment === s;
      o.hidden = !ok; o.disabled = !ok;
      if (ok && !first) first = o;
    });
    const sel = cat.selectedOptions[0];
    if (!sel || sel.disabled || !sel.value) cat.value = first ? first.value : '';
    toggleFields();
  }

  function toggleFields() {
    const o = cat.selectedOptions[0];
    const rooms = !!o && o.dataset.rooms === '1';
    const land = !!o && o.dataset.land === '1';
    const commercial = seg.value === 'commercial';
    document.querySelectorAll('[data-rooms-field]').forEach(function (el) { el.classList.toggle('d-none', !rooms); });
    document.querySelectorAll('[data-bath-field]').forEach(function (el) { el.classList.toggle('d-none', land || (!rooms && !commercial)); });
    document.querySelectorAll('[data-furnish-field]').forEach(function (el) { el.classList.toggle('d-none', land); });
    if (bathLabel) bathLabel.textContent = commercial ? 'Washrooms' : bathText;
    const beds = document.getElementById('id_bedrooms');
    if (beds) beds.required = rooms && seg.value === 'residential';
  }

  function preview(input, box, multiple) {
    input.addEventListener('change', function () {
      box.innerHTML = '';
      Array.from(input.files).forEach(function (f) {
        if (!f.type.startsWith('image/')) return;
        const img = document.createElement('img');
        img.alt = f.name; img.src = URL.createObjectURL(f);
        box.appendChild(img);
      });
    });
  }
  const main = document.getElementById('id_main_image'), extra = document.getElementById('id_images');
  if (main) preview(main, document.getElementById('mainPreview'));
  if (extra) preview(extra, document.getElementById('extraPreview'));

  seg.addEventListener('change', filterTypes);
  cat.addEventListener('change', toggleFields);
  filterTypes();
})();
