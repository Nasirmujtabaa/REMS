/* Chart.js helpers with the EstateFlow palette. Data comes from {{ charts|json_script }} blocks. */
(function () {
  'use strict';
  if (!window.Chart) return;
  const C = { forest: '#263B36', sage: '#A9B8A5', sand: '#D6B98C', terracotta: '#B87554', charcoal: '#34383A', border: '#D9D5CC' };
  const palette = [C.forest, C.sand, C.sage, C.terracotta, C.charcoal, '#6f8a7b', '#e4cfa9', '#8c5a3f'];
  Chart.defaults.font.family = "'DM Sans', system-ui, sans-serif";
  Chart.defaults.color = C.charcoal;
  const grid = { color: 'rgba(217,213,204,.6)' };
  const intTicks = { precision: 0 };

  window.efChart = function (id, type, labels, datasets, extra) {
    const el = document.getElementById(id);
    if (!el) return;
    const isRound = type === 'doughnut' || type === 'pie';
    datasets = datasets.map(function (d, i) {
      const o = Object.assign({}, d);
      if (isRound) { o.backgroundColor = palette; o.borderWidth = 2; o.borderColor = '#fff'; }
      else if (type === 'line') { o.borderColor = o.borderColor || palette[i]; o.backgroundColor = (o.borderColor || palette[i]) + '22'; o.fill = true; o.tension = .35; o.pointRadius = 3; }
      else { o.backgroundColor = o.backgroundColor || palette[i]; o.borderRadius = 5; }
      return o;
    });
    new Chart(el, {
      type: type, data: { labels: labels, datasets: datasets },
      options: Object.assign({
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: isRound || datasets.length > 1, position: 'bottom' } },
        scales: isRound ? {} : { y: { beginAtZero: true, ticks: intTicks, grid: grid }, x: { grid: { display: false } } }
      }, extra || {})
    });
  };
})();
