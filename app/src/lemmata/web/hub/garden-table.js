/* Garden as a table (S50 demo): the same research and roots as the 3D garden, laid out like a Notion database.
   Two tables: Research (one row per research) and Roots (one row per root, nested). Click a header to sort, pick a
   "Group by", filter by text, and show or hide properties. Everything is read from GET /api/hub/garden; the only
   writes are the ones the garden already has (submission state, open a research, open a root). View choices are kept
   in localStorage (lemmata.garden.table). */
import { pctOn } from './pct.js';

const KIND = { method: 'Method', benchmark: 'Benchmark / metric', survey: 'Survey' };
const PHASES = [['ideation', 'Ideation'], ['developing', 'Developing'], ['drafting', 'Drafting'], ['review', 'Review'], ['revision', 'Revision'], ['accepted', 'Accepted']];
const PHASE_HINT = { ideation: 'The beginning', developing: 'Motivation thorough, idea fixed', drafting: 'Experiments mostly done, writing in LaTeX / Overleaf', review: 'Submitted', revision: 'Not accepted, being revised', accepted: 'Accepted' };
const SUBS = [['drafting', 'Not submitted'], ['submitted', 'Submitted'], ['rebuttal', 'Rebuttal'], ['accepted', 'Accepted'], ['rejected', 'Rejected']];
const AXW = { writing: 'Writing', experiments: 'Experiments', design: 'Design' };

const RCOLS = [
  { k: 'name', w: 'Research', always: true },
  { k: 'kind', w: 'Type', off: true },
  { k: 'phase', w: 'Phase' },
  { k: 'status', w: 'Status', off: true },
  { k: 'score', w: 'Completeness', pct: true },      // pct: a score number, left out while "% hidden" is on (S54)
  { k: 'writing', w: 'Writing', off: true, pct: true },
  { k: 'experiments', w: 'Experiments', off: true, pct: true },
  { k: 'design', w: 'Design', off: true, pct: true },
  { k: 'roots', w: 'Roots' },
  { k: 'due', w: 'Next due' },
  { k: 'activity', w: 'Last activity', off: true },
  { k: 'links', w: 'Open in', off: true },
];
const OCOLS = [
  { k: 'root', w: 'Root', always: true },
  { k: 'research', w: 'Research' },
  { k: 'count', w: 'Count' },
  { k: 'avg', w: 'Avg. completeness', pct: true },
  { k: 'due', w: 'Next due' },
  { k: 'state', w: 'State' },
];
const GROUPS = { research: [['', 'No grouping'], ['root', 'Root'], ['phase', 'Phase'], ['status', 'Status'], ['kind', 'Type']], roots: [['', 'No grouping'], ['top', 'Top-level root']] };

function load() {
  try { return Object.assign({ tab: 'research', sort: {}, group: {}, hide: {}, q: '' }, JSON.parse(localStorage.getItem('lemmata.garden.table') || '{}')); }
  catch (e) { return { tab: 'research', sort: {}, group: {}, hide: {}, q: '' }; }
}
const save = v => { try { localStorage.setItem('lemmata.garden.table', JSON.stringify(v)); } catch (e) { /* private mode */ } };

export function createTable(box, ctx) {
  const { h, clear, onResearch, onRoot, onStatus, onPhase, onHover } = ctx;
  let SEL = { rids: [], roots: [] };
  const V = load();
  let D = null;

  /* ---------- derived data ---------- */
  const today = () => (D && D.today) || new Date().toISOString().slice(0, 10);
  const roots = () => (D.roots || []).map(r => Object.assign({ ok: true }, r))
    .concat((D.suggested || []).filter(s => !(D.roots || []).some(c => c.id === s.id)).map(s => Object.assign({ ok: false }, s)));
  const byId = () => Object.fromEntries(roots().map(r => [r.id, r]));
  const path = (r, m) => { const out = []; const seen = new Set(); let x = r; while (x && !seen.has(x.id)) { out.unshift(x.name || x.id); seen.add(x.id); x = x.parent && m[x.parent]; } return out; };
  const rootsOf = rid => roots().filter(x => x.ok && (x.projects || []).includes(rid));
  const nextDue = rid => (D.calendar || []).filter(e => e.research === rid && !e.done && (e.end || e.start) >= today()).sort((a, b) => a.start.localeCompare(b.start))[0] || null;
  const lastAct = r => (r.care || []).map(c => c.time).sort().pop() || r.last_sync || null;
  const days = d => Math.round((Date.parse(d) - Date.parse(today())) / 864e5);
  const dueWord = e => { if (!e) return ''; const n = days(e.start); return n <= 0 ? (n === 0 ? 'today' : 'now') : n === 1 ? 'tomorrow' : 'in ' + n + ' d'; };
  const ago = t => { if (!t) return ''; const m = Math.round((Date.now() - Date.parse(t)) / 6e4); return m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' d ago'; };

  const rval = (r, k) => ({
    name: (r.short || r.name || '').toLowerCase(), kind: KIND[r.kind] || r.kind, phase: PHASES.findIndex(p => p[0] === r.phase),
    status: SUBS.findIndex(s => s[0] === ((r.submission || {}).state || 'drafting')), score: r.score || 0,
    writing: ((r.axes || {}).writing || {}).score || 0, experiments: ((r.axes || {}).experiments || {}).score || 0, design: ((r.axes || {}).design || {}).score || 0,
    roots: rootsOf(r.id).length, due: (nextDue(r.id) || {}).start || '9999', activity: lastAct(r) || '', links: 0,
  })[k];

  /* ---------- cells ---------- */
  const bar = (n, c) => h('span', { class: 'tb-bar', title: n + '%' }, h('i', { style: '--v:' + n + '%' + (c ? ';--c:' + c : '') }), h('b', null, n + '%'));
  const tag = (txt, cls, c) => { const t = h('span', { class: 'tb-tag' + (cls ? ' ' + cls : '') }, txt); if (c) t.style.setProperty('--c', c); return t; };
  function rcell(r, k) {
    const sub = r.submission || {};
    switch (k) {
      case 'name': {
        const b = h('button', { type: 'button', class: 'tb-name', onclick: () => onResearch(r.id) }, h('i'), h('span', null, h('b', null, r.short || r.name), r.title ? h('small', null, r.title) : null));
        b.style.setProperty('--c', r.color); return b;
      }
      case 'kind': return tag(KIND[r.kind] || r.kind, 'k-' + r.kind);
      case 'phase': {
        const auto = r.phase_auto || r.phase, mine = r.phase !== auto;
        const sel = h('select', { class: 'tb-sel ph-' + r.phase + (mine ? ' mine' : ''), title: r.phase_why || '', 'aria-label': 'Phase of ' + (r.short || r.name) },
          h('option', { value: '' }, 'Auto: ' + ((PHASES.find(p => p[0] === auto) || [0, auto])[1])),
          PHASES.map(([v, w]) => h('option', { value: v, title: PHASE_HINT[v], selected: mine && r.phase === v }, w)));
        sel.onchange = () => onPhase(r, sel.value);
        return sel;
      }
      case 'status': {
        const sel = h('select', { class: 'tb-sel s-' + (sub.state || 'drafting'), 'aria-label': 'Status of ' + (r.short || r.name) }, SUBS.map(([v, w]) => h('option', { value: v, selected: (sub.state || 'drafting') === v }, w)));
        sel.onchange = () => onStatus(r, sel.value);
        return sel;
      }
      case 'score': return bar(r.score || 0, r.color);
      case 'writing': case 'experiments': case 'design': return bar(((r.axes || {})[k] || {}).score || 0);
      case 'roots': {
        const m = byId();
        return h('span', { class: 'tb-tags' }, rootsOf(r.id).map(x => h('button', { type: 'button', class: 'tb-tag root', title: path(x, m).join(' › '), onclick: () => onRoot(x.id) }, x.name || x.id)));
      }
      case 'due': { const e = nextDue(r.id); return e ? h('span', { class: 'tb-due' + (days(e.start) <= 2 ? ' soon' : '') }, h('b', null, e.title), h('small', null, e.start.slice(5).replace('-', '/') + ' · ' + dueWord(e))) : h('span', { class: 'tb-none' }, '—'); }
      case 'activity': { const t = lastAct(r); const c = (r.care || [])[0]; return t ? h('span', { class: 'tb-due' }, h('b', null, ago(t)), c ? h('small', null, c.what) : null) : h('span', { class: 'tb-none' }, '—'); }
      case 'links': {
        const L = r.links || {}; const out = h('span', { class: 'tb-links' });
        for (const [key, w] of [['lemmata', 'Lemmata'], ['github', 'GitHub'], ['vscode', 'VS Code'], ['overleaf', 'Overleaf'], ['claude', 'Claude']])
          if (L[key]) out.append(h('a', { href: L[key], target: key === 'lemmata' ? null : '_blank', rel: 'noopener' }, w));
        return out;
      }
    }
    return '';
  }

  /* ---------- toolbar ---------- */
  function toolbar(cols) {
    const g = GROUPS[V.tab];
    const grp = h('select', { 'aria-label': 'Group by' }, g.map(([v, w]) => h('option', { value: v, selected: (V.group[V.tab] || '') === v }, w)));
    grp.onchange = () => { V.group[V.tab] = grp.value; save(V); draw(); };
    const q = h('input', { type: 'search', placeholder: 'Filter…', value: V.q, 'aria-label': 'Filter rows' });
    q.oninput = () => { V.q = q.value; save(V); drawBody(); };
    const props = h('details', { class: 'tb-props' }, h('summary', null, 'Properties'),
      h('div', null, cols.filter(c => !c.always && (pctOn() || !c.pct)).map(c => {
        const hid = (V.hide[V.tab] || defHide(cols)).includes(c.k);
        const cb = h('input', { type: 'checkbox', checked: !hid });
        cb.onchange = () => { const s = new Set(V.hide[V.tab] || defHide(cols)); cb.checked ? s.delete(c.k) : s.add(c.k); V.hide[V.tab] = [...s]; save(V); draw(); };
        return h('label', null, cb, c.w);
      })));
    const tabs = h('div', { class: 'g-seg', role: 'tablist' }, [['research', 'Research'], ['roots', 'Roots']].map(([k, w]) =>
      h('button', { type: 'button', role: 'tab', 'aria-pressed': V.tab === k ? 'true' : 'false', onclick: () => { V.tab = k; save(V); draw(); } }, w)));
    return h('div', { class: 'tb-tool' }, tabs, h('span', { class: 'g-grow' }), q, h('label', { class: 'tb-grp' }, 'Group by ', grp), props);
  }
  const defHide = cols => cols.filter(c => c.off).map(c => c.k);
  const shown = cols => { const hid = V.hide[V.tab] || defHide(cols); return cols.filter(c => (c.always || !hid.includes(c.k)) && (pctOn() || !c.pct)); };

  function head(cols) {
    const s = V.sort[V.tab] || {};
    return h('thead', null, h('tr', null, cols.map(c => {
      const on = s.k === c.k;
      return h('th', { scope: 'col', 'aria-sort': on ? (s.dir > 0 ? 'ascending' : 'descending') : 'none' },
        h('button', { type: 'button', onclick: () => { V.sort[V.tab] = { k: c.k, dir: on ? -s.dir : (['score', 'activity', 'count', 'avg', 'writing', 'experiments', 'design'].includes(c.k) ? -1 : 1) }; save(V); drawBody(); } },
          c.w, h('span', { class: 'tb-arrow' }, on ? (s.dir > 0 ? '↑' : '↓') : '')));
    })));
  }

  /* ---------- research table ---------- */
  function researchRows() {
    const q = V.q.trim().toLowerCase();
    let rows = (D.research || []).filter(r => !q || [r.name, r.short, r.title, r.kind, r.phase_word, (r.submission || {}).word, ...rootsOf(r.id).map(x => x.name)].join(' ').toLowerCase().includes(q));
    const s = V.sort.research;
    if (s && s.k) rows = rows.slice().sort((a, b) => { const x = rval(a, s.k), y = rval(b, s.k); return (x > y ? 1 : x < y ? -1 : 0) * s.dir; });
    return rows;
  }
  function groupsOf(rows) {
    const g = V.group.research || '';
    if (!g) return [[null, rows]];
    if (g === 'root') {
      const m = byId(); const out = [];
      for (const x of roots().filter(x => x.ok)) { const rs = rows.filter(r => (x.projects || []).includes(r.id)); if (rs.length) out.push([path(x, m).join(' › '), rs]); }
      const none = rows.filter(r => !rootsOf(r.id).length); if (none.length) out.push(['No root', none]);
      return out;
    }
    const key = r => g === 'phase' ? (r.phase_word || r.phase) : g === 'status' ? ((r.submission || {}).word || 'Not submitted') : (KIND[r.kind] || r.kind);
    const order = g === 'phase' ? PHASES.map(p => p[1]) : g === 'status' ? SUBS.map(s => s[1]) : null;
    const keys = [...new Set(rows.map(key))].sort((a, b) => order ? order.indexOf(a) - order.indexOf(b) : String(a).localeCompare(String(b)));
    return keys.map(k => [k, rows.filter(r => key(r) === k)]);
  }

  /* ---------- roots table ---------- */
  function rootRows() {
    const all = roots(); const m = byId(); const R = id => (D.research || []).find(r => r.id === id);
    const q = V.q.trim().toLowerCase();
    const depth = x => path(x, m).length - 1;
    // tree order: parents first, children right under them
    const ordered = []; const seen = new Set();
    const walk = (pid, d) => { for (const x of all.filter(x => (x.parent || '') === pid && (pid === '' ? !m[x.parent] : true))) { if (seen.has(x.id)) continue; seen.add(x.id); ordered.push(x); walk(x.id, d + 1); } };
    walk('', 0); for (const x of all) if (!seen.has(x.id)) ordered.push(x);
    let rows = ordered.map(x => {
      const rs = (x.projects || []).map(R).filter(Boolean);
      const due = rs.map(r => nextDue(r.id)).filter(Boolean).sort((a, b) => a.start.localeCompare(b.start))[0] || null;
      return { x, rs, depth: depth(x), count: rs.length, avg: rs.length ? Math.round(rs.reduce((s, r) => s + (r.score || 0), 0) / rs.length) : 0, due, top: path(x, m)[0] };
    }).filter(o => !q || [o.x.name, ...o.rs.map(r => r.short || r.name)].join(' ').toLowerCase().includes(q));
    const s = V.sort.roots;
    if (s && s.k && s.k !== 'root') {
      const val = o => ({ research: o.count, count: o.count, avg: o.avg, due: (o.due || {}).start || '9999', state: o.x.ok ? 0 : 1 })[s.k];
      rows = rows.slice().sort((a, b) => { const x = val(a), y = val(b); return (x > y ? 1 : x < y ? -1 : 0) * s.dir; });
    } else if (s && s.k === 'root' && s.dir < 0) rows = rows.slice().reverse();
    return rows;
  }
  function ocell(o, k) {
    switch (k) {
      case 'root': return h('button', { type: 'button', class: 'tb-root' + (o.x.ok ? '' : ' sug'), style: '--d:' + (V.sort.roots && V.sort.roots.k && V.sort.roots.k !== 'root' ? 0 : o.depth), onclick: () => onRoot(o.x.id) }, o.x.name || o.x.id);
      case 'research': return h('span', { class: 'tb-tags' }, o.rs.map(r => { const b = h('button', { type: 'button', class: 'tb-tag r', onclick: () => onResearch(r.id) }, h('i'), r.short || r.name); b.style.setProperty('--c', r.color); return b; }));
      case 'count': return h('span', { class: 'tb-num' }, String(o.count));
      case 'avg': return o.count ? bar(o.avg) : h('span', { class: 'tb-none' }, '—');
      case 'due': return o.due ? h('span', { class: 'tb-due' + (days(o.due.start) <= 2 ? ' soon' : '') }, h('b', null, o.due.title), h('small', null, o.due.label + ' · ' + dueWord(o.due))) : h('span', { class: 'tb-none' }, '—');
      case 'state': return o.x.ok ? tag('Confirmed', 'ok') : tag('Suggested by Lemmata', 'sug');
    }
    return '';
  }

  /* ---------- draw ---------- */
  let tbody = null, table = null, foot = null;
  function draw() {
    if (!D) return;
    clear(box);
    const cols = shown(V.tab === 'research' ? RCOLS : OCOLS);
    box.append(toolbar(V.tab === 'research' ? RCOLS : OCOLS));
    table = h('table', { class: 'tb' + (V.tab === 'roots' ? ' roots' : '') }, head(cols));
    tbody = h('tbody'); table.append(tbody);
    foot = h('div', { class: 'tb-foot' });
    box.append(h('div', { class: 'tb-wrap' }, table), foot);
    drawBody();
  }
  function drawBody() {
    if (!tbody) return;
    const cols = shown(V.tab === 'research' ? RCOLS : OCOLS);
    clear(tbody);
    table.replaceChild(head(cols), table.tHead);
    if (V.tab === 'research') {
      const rows = researchRows();
      for (const [g, rs] of groupsOf(rows)) {
        if (g !== null) tbody.append(h('tr', { class: 'tb-group' }, h('th', { colspan: cols.length, scope: 'rowgroup' }, g, h('small', null, String(rs.length)))));
        for (const r of rs) tbody.append(row(h('tr', { 'data-rid': r.id }, cols.map(c => h('td', { class: 'c-' + c.k }, rcell(r, c.k)))), () => onResearch(r.id), { rids: [r.id], roots: rootsOf(r.id).map(x => x.id) }));
      }
      foot.textContent = rows.length + ' of ' + (D.research || []).length + ' research · click a row to find it in the garden';
    } else {
      const rows = rootRows(); const g = V.group.roots || '';
      const groups = g === 'top' ? [...new Set(rows.map(o => o.top))].map(t => [t, rows.filter(o => o.top === t)]) : [[null, rows]];
      for (const [t, os] of groups) {
        if (t !== null) tbody.append(h('tr', { class: 'tb-group' }, h('th', { colspan: cols.length, scope: 'rowgroup' }, t, h('small', null, String(os.length)))));
        for (const o of os) tbody.append(row(h('tr', { class: o.x.ok ? '' : 'sug', 'data-root': o.x.id }, cols.map(c => h('td', { class: 'c-' + c.k }, ocell(o, c.k)))), () => onRoot(o.x.id), { rids: o.rs.map(r => r.id), roots: [o.x.id] }));
      }
      foot.textContent = (D.roots || []).length + ' confirmed, ' + rows.filter(o => !o.x.ok).length + ' suggested · click a row to find the root in the garden';
    }
    mark();
  }

  // a whole row picks its research or root; hovering a row points at it in the garden
  function row(tr, pick, point) {
    tr.classList.add('pick');
    tr.addEventListener('click', ev => { if (ev.target.closest('select, a, button, input')) return; pick(); });
    tr.addEventListener('mouseenter', () => onHover && onHover(point));
    tr.addEventListener('mouseleave', () => onHover && onHover(null));
    return tr;
  }
  // mark what the garden has picked: its rows light up, the tab follows a picked root, the row scrolls into view
  function select(sel, scroll) {
    SEL = sel || { rids: [], roots: [] };
    if (SEL.roots.length && !SEL.rids.length && V.tab !== 'roots') { V.tab = 'roots'; draw(); }
    mark(scroll);
  }
  function mark(scroll) {
    if (!tbody) return;
    const any = SEL.rids.length || SEL.roots.length;
    let first = null;
    for (const tr of tbody.querySelectorAll('tr.pick')) {
      const on = tr.dataset.rid ? SEL.rids.includes(tr.dataset.rid) : SEL.roots.includes(tr.dataset.root);
      tr.classList.toggle('sel', !!on);
      tr.classList.toggle('dim', !!(any && !on));
      if (on && !first) first = tr;
    }
    if (scroll && first) { const w = box.querySelector('.tb-wrap'); const b = first.getBoundingClientRect(), c = w.getBoundingClientRect(); if (b.top < c.top || b.bottom > c.bottom) w.scrollTop += b.top - c.top - 40; }
  }

  window.addEventListener('lemmata:pct', () => draw());
  return { update(data) { D = data; draw(); }, select };
}
