/* Residential/Commercial <select data-seg-select> narrows the property-type <select data-type-select> in the same form. */
(function () {
  'use strict';
  document.querySelectorAll('form').forEach(function (form) {
    const seg = form.querySelector('[data-seg-select]');
    const type = form.querySelector('[data-type-select]');
    if (!seg || !type) return;
    function apply() {
      const s = seg.value;
      Array.from(type.options).forEach(function (o) {
        if (!o.value) return;
        const ok = !s || o.dataset.segment === s;
        o.hidden = !ok; o.disabled = !ok;
      });
      const sel = type.selectedOptions[0];
      if (sel && sel.disabled) type.value = '';
    }
    seg.addEventListener('change', apply);
    apply();
  });
})();
