/* S47-04: the growth record (founder, 2026-12-11, on the feature review's proposal: "very good, build it as it is"; he
   liked most that paper, code and runs each have their own line where every change can be found).
   The pot shows *where* something had an effect, the strip below shows *what happened when*:
     - four lanes: Paper, Code, Runs, Feedback and decisions (claims Lemmata or you changed sit on the last lane)
     - click an event: its claims (branches) and experiments (leaves) light up on the pot, and the panel lists what it touched
     - drag the date handle: the pot goes back to how the plant looked that day (branches and leaves born later are gone)
   Everything comes from /api/trail (RX.trail) and the project's own items; nothing new is stored. Loaded after research.js. */
const REC_LANES = [['paper', 'Paper'], ['code', 'Code'], ['runs', 'Runs'], ['talk', 'Feedback and decisions']];
const REC_NOTION = ['notes', 'Notion'];      // S54: a lane of its own, only when the project follows a Notion page
const recLane = k => k === 'paper' ? 'paper' : k === 'code' ? 'code' : k === 'runs' ? 'runs' : k === 'notes' ? 'notes' : 'talk';
const recDay = t => String(t || '').slice(0, 10);

/* Which branches (claims) and leaves (experiments) of the plant an entry touched. Claims: the entry's own target. Files:
   an experiment (leaf) is touched when one of the files behind it changed; its claim (branch) with it. */
function recTouched(e, branches) {
  const out = { branches: new Set(), leaves: new Set() };
  const sel = e.target && e.target.sel ? String(e.target.sel) : '';
  const files = [];
  if (e.detail && e.detail.files) Object.values(e.detail.files).forEach(fs => (fs || []).forEach(f => files.push(String(f))));
  for (const b of branches) {
    const bid = String(b.id), tail = bid.split(':').pop();
    if (sel && (sel === bid || sel.replace(/^[qxic]:/, '') === tail || sel.endsWith(':' + tail))) out.branches.add(bid);
    for (const lf of b.leaves || []) {
      if (!files.length) continue;
      const it = M.byId.get(lf.id);
      const paths = it ? it.ev.map(x => IX.node.get(x.id)).filter(Boolean).map(pathOf) : [];
      if (it && it.node && it.node.loc && it.node.loc.path) paths.push(it.node.loc.path);
      if (paths.some(p => files.some(f => p === f || p.endsWith('/' + f) || f.endsWith('/' + p)))) { out.leaves.add(String(lf.id)); out.branches.add(bid); }
    }
  }
  return out;
}
/* The day each branch and leaf first appears in the record (or the first day, when the record never names it). */
function recBirths(D, branches) {
  const first = recDay(D.first || D.today), born = new Map();
  const es = D.entries.slice().sort((a, b) => a.t < b.t ? -1 : 1);
  for (const e of es) {
    const t = recTouched(e, branches), d = recDay(e.t);
    t.branches.forEach(id => { if (!born.has(id)) born.set(id, d); });
    t.leaves.forEach(id => { if (!born.has(id)) born.set(id, d); });
  }
  for (const b of branches) { if (!born.has(String(b.id))) born.set(String(b.id), first); for (const lf of b.leaves || []) if (!born.has(String(lf.id))) born.set(String(lf.id), born.get(String(b.id))); }
  return born;
}
function recStrip(D) {
  const P = typeof POT !== 'undefined' ? POT.row : null;
  const branches = P && P.plant ? P.plant.branches || [] : [];
  const es = (D.entries || []).filter(e => e.t);
  if (!es.length) return null;
  const t0 = Date.parse(recDay(D.first || es[es.length - 1].t) + 'T00:00:00Z'), t1 = Date.parse(recDay(D.today) + 'T23:59:59Z');
  const span = Math.max(1, t1 - t0), x = t => Math.max(0, Math.min(100, (Date.parse(t) - t0) / span * 100));
  const sel = RX.recSel != null ? es[RX.recSel] : null;
  const at = RX.recAt || null;
  const lanes = (es.some(e => e.kind === 'notes') ? REC_LANES.concat([REC_NOTION]) : REC_LANES).map(([k, label]) => {
    const mine = es.map((e, i) => [e, i]).filter(([e]) => recLane(e.kind) === k);
    return h('div', { class: 'rec-lane rec-' + k }, h('span', { class: 'rec-ln' }, label, h('small', null, mine.length || '')),
      h('div', { class: 'rec-track' }, mine.map(([e, i]) => h('button', {
        class: 'rec-ev k-' + e.kind + (RX.recSel === i ? ' on' : '') + (e.decision ? ' dec' : '') + (at && recDay(e.t) > at ? ' later' : ''),
        style: 'left:' + x(e.t).toFixed(2) + '%', title: dmon(e.t) + ' · ' + (TR_KIND[e.kind] || e.kind) + ': ' + e.title,
        'aria-label': dmon(e.t) + ', ' + (TR_KIND[e.kind] || e.kind) + ': ' + e.title, 'aria-pressed': String(RX.recSel === i),
        onclick: () => { RX.recSel = RX.recSel === i ? null : i; renderPage(true); } }))));
  });
  // the axis: one tick per week, and the date handle
  const ticks = [];
  for (let d = new Date(weekStart(new Date(t0).toISOString()) + 'T00:00:00Z'); d.getTime() <= t1; d.setUTCDate(d.getUTCDate() + 7)) {
    const iso = d.toISOString(); if (Date.parse(iso) >= t0) ticks.push(h('span', { class: 'rec-tick', style: 'left:' + x(iso).toFixed(2) + '%' }, dmon(iso)));
  }
  const days = Math.max(1, Math.round(span / 864e5));
  const pos = at ? Math.round((Date.parse(at + 'T12:00:00Z') - t0) / 864e5) : days;
  const slider = h('input', { type: 'range', class: 'rec-at', min: '0', max: String(days), step: '1', value: String(Math.min(days, pos)), 'aria-label': 'Show the plant as it was on this day' });
  const dayOf = v => new Date(t0 + (+v) * 864e5).toISOString().slice(0, 10);
  slider.addEventListener('input', () => { const d = dayOf(slider.value); RX.recAt = d >= recDay(D.today) ? null : d; const l = document.querySelector('.rec-atl'); if (l) l.textContent = RX.recAt ? 'The plant on ' + dmon(RX.recAt) : 'The plant today'; recPot(D); });
  slider.addEventListener('change', () => renderPage(true));
  const box = h('section', { class: 'rec', 'aria-label': 'Growth record' },
    h('div', { class: 'rec-head' }, h('b', null, 'What happened when'), h('span', { class: 'muted small' }, 'Click an event to light what it touched on your plant. Drag the handle to see the plant on that day.'),
      h('span', { class: 'grow' }), h('span', { class: 'rec-atl' }, at ? 'The plant on ' + dmon(at) : 'The plant today'),
      at ? h('button', { class: 'linkbtn small', onclick: () => { RX.recAt = null; renderPage(true); } }, 'Back to today') : null),
    h('div', { class: 'rec-lanes' }, lanes, h('div', { class: 'rec-axis' }, ticks), at ? h('div', { class: 'rec-now', style: 'left:' + x(at + 'T12:00:00Z').toFixed(2) + '%' }) : null),
    h('div', { class: 'rec-slide' }, h('span', null), slider));
  if (sel) box.append(recPanel(sel, recTouched(sel, branches), branches));
  setTimeout(() => recPot(D), 0);
  return box;
}
function recPanel(e, touched, branches) {
  const can = e.target && (e.target.view !== 'commit' || e.target.url) && !(e.kind === 'notes' && !rxSurvey());
  const bl = branches.filter(b => touched.branches.has(String(b.id)));
  const leaves = []; branches.forEach(b => (b.leaves || []).forEach(lf => { if (touched.leaves.has(String(lf.id))) leaves.push([b, lf]); }));
  const files = e.detail && e.detail.files ? Object.values(e.detail.files).reduce((a, f) => a.concat(f || []), []) : [];
  const stale = leaves.filter(([, lf]) => lf.stale);
  return h('div', { class: 'rec-panel' },
    h('div', { class: 'rec-ph' }, h('span', { class: 'tag tr-k' }, TR_KIND[e.kind] || e.kind), h('b', null, e.title), h('span', { class: 'muted small' }, dmon(e.t) + ' ' + e.t.slice(11, 16) + (e.by && e.by.name ? ' · ' + e.by.name : '') + (e.ref ? ' · ' + e.ref : '')),
      h('span', { class: 'grow' }), can ? h('button', { class: 'btn sm', onclick: () => rxOpenTarget(Object.assign({}, e.target, { at: e.at })) }, 'Open') : null,
      h('button', { class: 'linkbtn small', onclick: () => { RX.recSel = null; renderPage(true); } }, 'Close')),
    e.why ? h('p', { class: 'muted small rec-why' }, e.why) : null,
    e.detail && e.detail.notion ? recNotion(e.detail.notion) : null,
    e.kind === 'notes' ? null : h('div', { class: 'rec-hit' },
      h('div', null, h('small', null, 'Claims (branches)'), bl.length ? bl.map(b => h('button', { class: 'chip-btn', onclick: () => { RX.sel = b.id; openTab('experiments'); } }, b.label + ' · ' + trunc(b.text || '', 60))) : h('span', { class: 'muted small' }, 'No claim')),
      h('div', null, h('small', null, 'Experiments (leaves)'), leaves.length ? leaves.map(([b, lf]) => h('span', { class: 'rec-leaf' + (lf.stale ? ' stale' : '') }, lf.name + (lf.stale ? ' · older than its code' : ''))) : h('span', { class: 'muted small' }, 'No experiment')),
      files.length ? h('div', null, h('small', null, 'Files'), h('span', { class: 'mono small' }, files.slice(0, 8).join(', ') + (files.length > 8 ? ' +' + (files.length - 8) : ''))) : null),
    stale.length ? h('p', { class: 'small rec-warn' }, plural(stale.length, 'result') + ' behind ' + plural(bl.length, 'claim') + ' may now be out of date: re-run or mark as fine on Review.') : null);
}
/* S54: what a Notion change was, in a few lines (the Changes page has all of it). */
function recNotion(d) {
  const out = [];
  (d.tables || []).forEach(t => {
    out.push(h('div', { class: 'small' }, h('b', null, t.title), ': ' + [t.added ? t.added + ' added' : '', t.removed ? t.removed + ' removed' : '', t.changed ? t.changed + ' edited' : ''].filter(Boolean).join(', ')));
    (t.rows || []).forEach(r => out.push(h('div', { class: 'small muted' }, r.title + ' · ' + r.fields.map(f => f.col + ': ' + (f.old || '∅') + ' → ' + (f['new'] || '∅')).join('; '))));
  });
  (d.pages || []).forEach(p => out.push(h('div', { class: 'small' }, h('b', null, p.title), ': ' + plural(p.n, 'line') + ' changed')));
  return h('div', { class: 'rec-hit' }, out);
}
/* Tell the pot: light what the selected event touched, and grow it back to the chosen day. */
function recPot(D) {
  if (typeof POT === 'undefined' || !POT.ctl || !POT.row) return;
  const branches = POT.row.plant ? POT.row.plant.branches || [] : [];
  const es = (D.entries || []).filter(e => e.t);
  const sel = RX.recSel != null ? es[RX.recSel] : null;
  const t = sel ? recTouched(sel, branches) : null;
  POT.ctl.atDate(RX.recAt || null, RX.recAt ? recBirths(D, branches) : null);
  POT.ctl.highlight(t ? [...t.branches, ...t.leaves] : []);
}
