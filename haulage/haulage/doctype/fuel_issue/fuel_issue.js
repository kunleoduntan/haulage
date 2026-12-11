(function () {
  const c = velora.calc;

  function refresh(frm) {
    if (!c.draft(frm, 'Fuel Issue')) return;
    const {litres_issued, rate_per_litre} = frm.doc;
    const valid = [litres_issued, rate_per_litre].every(value => c.numeric(value) && c.n(value) >= 0);
    c.set(frm, {total_cost: valid ? c.round(c.n(litres_issued) * c.n(rate_per_litre), 6) : null});
  }

  velora.ui.form.on('Fuel Issue', {litres_issued: refresh, rate_per_litre: refresh});
})();
