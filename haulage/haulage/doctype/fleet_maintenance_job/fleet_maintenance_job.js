(function () {
  const c = velora.calc;

  function cost(quantity, rate) {
    const values = [quantity ?? 0, rate ?? 0];
    if (!values.every(value => c.numeric(value) && c.n(value) >= 0)) return null;
    return c.round(c.n(values[0]) * c.n(values[1]), 6);
  }

  function refresh(frm) {
    if (!c.draft(frm, 'Fleet Maintenance Job')) return;
    let parts = 0;
    let valid = true;
    c.rows(frm, 'parts_used').forEach((row, index) => {
      const amount = cost(row.quantity, row.unit_cost);
      c.setRow(frm, 'parts_used', index, {total_cost: amount});
      if (amount === null) valid = false;
      else parts += amount;
    });
    const labour = cost(frm.doc.labour_hours, frm.doc.labour_rate);
    c.set(frm, {
      parts_cost: valid ? c.round(parts, 6) : null,
      labour_cost: labour,
      total_cost: valid && labour !== null ? c.round(parts + labour, 6) : null
    });
  }

  velora.ui.form.on('Fleet Maintenance Job', {
    parts_used: refresh, labour_hours: refresh, labour_rate: refresh
  });
  velora.ui.form.on('Parts Used Line', {quantity: refresh, unit_cost: refresh});
})();
