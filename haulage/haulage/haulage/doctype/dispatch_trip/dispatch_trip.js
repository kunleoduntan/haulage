(function () {
  const c = velora.calc;

  function difference(start, end) {
    if (start == null || end == null || !c.numeric(start) || !c.numeric(end)) return null;
    const opening = c.n(start);
    const closing = c.n(end);
    return opening >= 0 && closing >= opening ? closing - opening : null;
  }

  function refresh(frm) {
    if (!c.draft(frm, 'Dispatch Trip')) return;
    const doc = frm.doc;
    c.set(frm, {
      distance_km: difference(doc.opening_odometer, doc.closing_odometer),
      net_weight_kg: difference(doc.tare_weight_kg, doc.gross_weight_kg)
    });
  }

  velora.ui.form.on('Dispatch Trip', {
    opening_odometer: refresh,
    closing_odometer: refresh,
    tare_weight_kg: refresh,
    gross_weight_kg: refresh
  });
})();
