/* Home-loan EMI calculator on the property page (client-side maths: EMI = P*r*(1+r)^n / ((1+r)^n - 1)). */
(function () {
  'use strict';
  const box = document.getElementById('emiBox');
  if (!box) return;
  const price = parseFloat(box.dataset.price);
  const down = document.getElementById('emiDown'), rate = document.getElementById('emiRate'), years = document.getElementById('emiYears');
  const out = document.getElementById('emiOut'), loanOut = document.getElementById('emiLoan');
  const fmt = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
  function calc() {
    const loan = price * (1 - (parseFloat(down.value) || 0) / 100);
    const r = (parseFloat(rate.value) || 0) / 12 / 100, n = (parseFloat(years.value) || 0) * 12;
    let emi = 0;
    if (loan > 0 && n > 0) emi = r === 0 ? loan / n : loan * r * Math.pow(1 + r, n) / (Math.pow(1 + r, n) - 1);
    out.textContent = '₹' + fmt.format(emi) + ' / month';
    loanOut.textContent = 'Loan amount: ₹' + fmt.format(loan);
  }
  [down, rate, years].forEach(function (el) { el.addEventListener('input', calc); });
  calc();
})();
