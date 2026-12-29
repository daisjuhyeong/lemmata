/* Lemmata's start screen, the research garden (S43-S46): a 3D garden of the researcher's work, a calendar of due dates
   and goals per research, and what is on-going with one click (or one key) to where it is done.
   Contract: GET/POST /api/hub/garden, POST /api/hub/garden/mark (hub/garden.py, engine/garden.py). Plain ES modules, no
   build step, nothing fetched from another site. In the desktop app (Tauri) external links open in the system's apps. */
import { createTable } from './garden-table.js';
import { healthOf } from './garden-health.js';

(function theme() { try { let v = JSON.parse(localStorage.getItem('lemmata.theme') || '"system"'); if (v !== 'light' && v !== 'dark') v = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'; document.documentElement.dataset.theme = v; } catch (e) { /* light */ } })();

const $ = id => document.getElementById(id);
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const k in attrs || {}) {
    const v = attrs[k];
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k === 'style') el.style.cssText = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(String(c)));
  return el;
}
const svgNS = 'http://www.w3.org/2000/svg';
function s(tag, attrs, ...kids) { const el = document.createElementNS(svgNS, tag); for (const k in attrs || {}) el.setAttribute(k, attrs[k]); for (const c of kids.flat()) if (c) el.append(c); return el; }
const clear = el => { while (el.firstChild) el.removeChild(el.firstChild); return el; };
const APP = !!(window.__TAURI__ || window.__TAURI_INTERNALS__) || /Lemmata|Tauri/i.test(navigator.userAgent);

async function api(method, path, body, ms) {
  const opt = { method, cache: 'no-store', headers: {} };
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const ac = ms ? new AbortController() : null, timer = ac && setTimeout(() => ac.abort(), ms);
  if (ac) opt.signal = ac.signal;
  let r;
  try { r = await fetch(path, opt); } catch (e) {
    if (ac && ac.signal.aborted) { const x = new Error('Lemmata took too long to answer. Reload the page to try again.'); x.timeout = true; throw x; }
    const x = new Error('Cannot reach Lemmata.'); x.network = true; throw x;
  } finally { clearTimeout(timer); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error((j.error && j.error.message) || (typeof j.error === 'string' ? j.error : 'HTTP ' + r.status)); e.status = r.status; throw e; }
  return j;
}
function toast(msg, action) {
  const t = $('g-toast'); clear(t).append(msg); t.hidden = false;
  if (action) t.append(h('button', { type: 'button', class: 'g-toast-act', onclick: () => { t.hidden = true; action.run(); } }, action.label));
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, action ? 6000 : 2600);
}

/* ---------- dates (local calendar days, ISO strings) ---------- */
const iso = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const parse = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const monday = d => addDays(d, -((d.getDay() + 6) % 7));
const DAY = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const MONTH = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const daysBetween = (a, b) => Math.round((parse(b) - parse(a)) / 864e5);

/* ---------- state ---------- */
const S = {
  data: null, garden: null, focus: null, drawerTab: 'overview', axisOpen: null,
  cal: { mode: localStorage.getItem('lemmata.garden.cal') || 'week', anchor: monday(new Date()), hidden: new Set(JSON.parse(localStorage.getItem('lemmata.garden.hidden') || '[]')), weekend: false },
};
const R = id => (S.data.research || []).find(r => r.id === id);

/* ---------- boot ----------
   S53, a faster first load. The 3D garden (garden3d.js and the 580 KB three.js) loads beside the request for the data
   instead of before it, and the garden as last seen (kept in this browser) is drawn at once while the hub answers; the
   hub's answer then updates it in place, without growing it again. */
let createGarden = null;
const G3D = import('./garden3d.js').then(m => { createGarden = m.createGarden; }, e => { console.warn('Lemmata: 3D garden unavailable', e); });
const LAST_DAYS = 14;      // an older copy is not worth showing first
async function firstPaint() {
  let last = null; try { last = JSON.parse(localStorage.getItem('lemmata.garden.last') || 'null'); } catch (e) { /* none */ }
  if (!last || !last.data || !(last.data.research || []).length || !(Date.now() - Date.parse(last.at) < LAST_DAYS * 864e5)) return;
  await G3D;
  if (S.data) return;      // the hub answered first
  S.data = last.data; S.early = true;
  render(); S.shown = true;
}

async function load(again) {
  if (!again) firstPaint();
  const slow = again ? 0 : setTimeout(() => { if (!S.data) $('g-loading').textContent = 'Reading your research. The first time after Lemmata starts can take a minute…'; }, 5000);
  try {
    S.data = await api('GET', '/api/hub/garden?today=' + iso(new Date()), undefined, 90000); S.early = false;
    try { localStorage.setItem('lemmata.garden.last', JSON.stringify({ at: new Date().toISOString(), data: S.data })); } catch (e) { /* full or private */ }
  } catch (e) {
    if (e.status === 401) { location.replace('/'); return; }
    if (again && S.data) return;      // a later poll failed: keep what is shown
    // offline (the hub is asleep, or Tailscale is off): show the garden as it was last seen, read-only
    let last = null; try { last = JSON.parse(localStorage.getItem('lemmata.garden.last') || 'null'); } catch (x) { /* none */ }
    if (!e.network || !last) { $('g-loading').textContent = e.message; S.data = S.data || { research: [], roots: [], suggested: [], calendar: [], ongoing: [], goals: [], pending: [], errors: [] }; renderCal(); renderOngoing(); return; }
    S.data = last.data; S.offline = last.at; S.early = false;
  } finally { clearTimeout(slow); }
  await G3D;
  render(!!S.shown); S.shown = true;
  if (S.offline) toast('Lemmata is not reachable. This is your garden as of ' + new Date(S.offline).toLocaleString() + '.');
  // research still being read on the hub: ask again in a few seconds, for up to about three minutes; research shown from
  // its last read while the hub reads it again ("refreshing"): ask again sooner
  const pend = (S.data.pending || []).length, refr = (S.data.refreshing || []).length;
  if ((pend || refr) && (S.polls = (S.polls || 0) + 1) < 45) setTimeout(() => load(true), pend ? 4000 : 1500);
}
function status() {
  const d = S.data || {}, el = $('g-status'), parts = [];
  const names = xs => xs.map(x => x.name || x.id).join(', ');
  if ((d.pending || []).length) parts.push('Still reading ' + names(d.pending) + '…');
  const refr = d.refreshing || [];
  const stale = (d.research || []).filter(r => r.stale && !refr.includes(r.id));
  if (stale.length) parts.push(names(stale) + ': shown as last read');
  if (S.early || refr.length) parts.push('Updating…');
  if ((d.errors || []).length) parts.push('Could not read ' + d.errors.map(x => (x.name || x.id) + ' (' + x.error + ')').join(', '));
  el.textContent = parts.join(' · '); el.hidden = !parts.length;
  const empty = !(d.research || []).length && !(d.pending || []).length && !(d.errors || []).length;
  const ld = $('g-loading');
  if (empty && !S.offline) { clear(ld).append('No research yet. ', h('a', { href: '/?projects=1' }, 'Add one in Projects')); ld.hidden = false; }
  else if (!(d.research || []).length && (d.pending || []).length) { ld.textContent = 'Reading your research. The first time after Lemmata starts can take a minute…'; ld.hidden = false; }
}
const whenWord = x => x.overdue ? 'overdue' : x.days === 0 ? 'today' : x.days === 1 ? 'tomorrow' : 'in ' + x.days + ' days';
function render(quiet) {
  hero(); chips(); renderGarden(quiet); renderTable(); renderCal(); renderOngoing(); status();
  if (S.focus && !(quiet && $('g-drawer').contains(document.activeElement))) openDrawer(S.focus);      // don't redraw a drawer being typed in
}

function hero() {
  const now = new Date();
  $('g-date').textContent = now.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' });
  const hour = now.getHours();
  const part = hour < 5 ? 'Still up' : hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
  clear($('g-hello')).append(part + '. Welcome back, ', h('em', null, 'let Lemmata assist you!'));
  const rows = S.data.research || [];
  const today = iso(now);
  const next = (S.data.calendar || []).filter(e => e.kind === 'deadline' && e.start >= today).sort((a, b) => a.start.localeCompare(b.start))[0];
  const sub = clear($('g-sub'));
  if (!rows.length) { sub.append('No research yet. ', h('a', { href: '/?projects=1' }, 'Add your first project'), ' and it will be planted here.'); return; }
  const review = rows.filter(r => r.phase === 'review').length;
  sub.append(rows.length + (rows.length === 1 ? ' research is' : ' research are') + ' growing' + (review ? ', ' + review + ' in review' : '') + '. ');
  if (next) {
    const d = daysBetween(today, next.start);
    sub.append('Next due: ', h('button', { type: 'button', onclick: () => { S.cal.anchor = monday(parse(next.start)); S.cal.mode = 'week'; renderCal(); $('g-cal-h').scrollIntoView({ behavior: 'smooth', block: 'center' }); } },
      next.title + ' (' + next.label + ')'), d === 0 ? ' today.' : d === 1 ? ' tomorrow.' : ' in ' + d + ' days.');
  }
}

// A research's name anywhere in Lemmata opens its project page in one click (S62). Clicking the plant itself
// still opens its panel here.
const projHref = r => ((r.links && r.links.lemmata) || '/p/' + encodeURIComponent(r.id) + '/') + '#go=digest';      // lands on the project's Home
function projLink(r, cls, ...kids) {
  return h('a', { class: cls, href: projHref(r), title: 'Open the ' + (r.short || r.name) + ' project', onclick: ev => ev.stopPropagation() }, ...kids);
}
function chips() {
  const el = clear($('g-plant-chips'));
  for (const r of S.data.research || []) {
    const b = projLink(r, 'g-chip', h('i'), r.short || r.name);
    b.setAttribute('aria-current', S.focus === r.id ? 'true' : 'false');
    b.addEventListener('mouseenter', () => S.garden && S.garden.highlight({ rids: [r.id], roots: [] }));
    b.addEventListener('mouseleave', () => pointAt());
    b.style.setProperty('--c', r.color);
    el.append(b);
  }
  const sug = (S.data.suggested || []).length;
  $('g-roots-btn').textContent = 'Roots' + (sug ? ' · ' + sug + ' suggested' : '');
  $('g-roots-btn').classList.toggle('your', !!sug);
}

function focusOn(rid) {
  S.focus = rid; if (rid) S.rootFocus = null;
  if (S.garden) { rid ? S.garden.select(rid) : S.garden.overview(); }
  else if (rid) openDrawer(rid);
  if (!rid) closeDrawer();
  chips(); pointAt();
}

/* ---------- garden ---------- */
// S69: the garden's light follows your clock ('auto'); the Light menu (or ?light=day|golden|night) pins one to preview
// it, kept in this browser.
const LIGHTS = ['auto', 'day', 'golden', 'night'];
function gardenLight() {
  const q = new URLSearchParams(location.search).get('light');
  if (LIGHTS.includes(q)) { try { localStorage.setItem('lemmata.garden.light', q); } catch (e) { /* private mode */ } return q; }
  let v = null; try { v = localStorage.getItem('lemmata.garden.light'); } catch (e) { /* private mode */ }
  return LIGHTS.includes(v) ? v : 'auto';
}
function lightMenu() {
  const sel = $('g-light');
  if (!sel) return;
  sel.value = gardenLight();
  sel.addEventListener('change', () => {
    try { localStorage.setItem('lemmata.garden.light', sel.value); } catch (e) { /* private mode */ }
    const u = new URL(location.href); u.searchParams.delete('light'); history.replaceState(null, '', u);
    if (S.garden) { S.garden.destroy(); S.garden = null; }
    const c = $('g-canvas'), fresh = c.cloneNode(false); c.replaceWith(fresh);      // a new WebGL context for the new light
    if (S.data) renderGarden();
  });
}
lightMenu();
function renderGarden(quiet) {
  $('g-loading').hidden = true;
  if (!S.garden) {
    S.garden = createGarden && createGarden($('g-canvas'), $('g-labels'), {
      onFocus: rid => { if (rid) { S.focus = rid; S.rootFocus = null; openDrawer(rid); } else { S.focus = null; if (!S.rootFocus) closeDrawer(); } chips(); pointAt(); },
      onBranch: (rid, b) => { S.focus = rid; S.drawerTab = 'branches'; S.branch = b.id; openDrawer(rid); },
      onLeaf: (rid, lf, b) => { S.focus = rid; S.drawerTab = 'branches'; S.branch = b && b.id; openDrawer(rid); },
      onRoot: root => { openRoots(root.id); pointAt({ roots: [root.id] }); },
      onHover: (u, ev) => tip(u, ev),
      onInteract: () => { $('g-hint').style.opacity = 0; },
      onCanClick: () => openWater(),
      onWater: rid => waterPlant(rid),
      onSign: ev => editSign(ev),
      onCarry: (rid, ev) => carryTip(rid, ev),
      onLight: night => { const st = $('g-stage'); if (st) st.classList.toggle('night', night > 0.5); },
    }, { light: gardenLight() });
    if (!S.garden) return fallback();
  }
  S.garden.build(S.data, { quiet });
  if (S.focus && !quiet) S.garden.select(S.focus);
  careSinceLastVisit();
}
// Work done since you last looked: water for what added something, pruning for what changed what was there.
function careSinceLastVisit() {
  let seen = {}; try { seen = JSON.parse(localStorage.getItem('lemmata.garden.seen') || '{}'); } catch (e) { /* none */ }
  const weekAgo = new Date(Date.now() - 7 * 864e5).toISOString();
  let delay = 300;
  for (const r of S.data.research || []) {
    const cs = r.care || [];
    if (!cs.length) continue;
    const since = seen[r.id] || weekAgo;
    const fresh = cs.filter(c => c.time > since);
    seen[r.id] = cs[0].time > (seen[r.id] || '') ? cs[0].time : seen[r.id];
    for (const act of ['water', 'prune']) {
      if (!fresh.some(c => c.act === act)) continue;
      setTimeout(() => S.garden && S.garden.care(r.id, act), delay); delay += 900;
    }
  }
  try { localStorage.setItem('lemmata.garden.seen', JSON.stringify(seen)); } catch (e) { /* private mode */ }
}
function tip(u, ev) {
  const t = $('g-tip');
  if (!u || !ev) { t.hidden = true; return; }
  const r = R(u.rid);
  let head = '', body = '';
  if (u.type === 'leaf') { head = u.leaf.name; body = (u.branch ? (u.branch.label + ' · ') : '') + (u.leaf.stale ? 'Older than a change it depends on' : u.leaf.state === 'loose' ? 'Not traced to a file yet' : u.leaf.kind === 'model' ? 'Surveyed model' : 'Experiment'); }
  else if (u.type === 'branch' && u.branch) { head = (u.branch.label ? u.branch.label + ': ' : '') + (u.branch.text || ''); body = stageWord(u.branch.stage) + ' · ' + (u.branch.leaves || []).length + ' ' + (r && r.kind === 'survey' ? 'models' : 'experiments'); }
  else if (u.type === 'stake') { head = 'Staked: ' + (u.branch && u.branch.label ? u.branch.label + ' ' : '') + 'needs ' + (u.stake.need || 'support'); body = u.stake.text || 'This claim has too little evidence to stand on its own.'; }
  else if (u.type === 'pest') { head = (u.pest.kind === 'check' ? 'Blight: a Lemmata check failed' : 'Pest: a reviewer comment is not answered') + (u.branch && u.branch.label ? ' (' + u.branch.label + ')' : ''); body = (u.pest.from ? u.pest.from + ': ' : '') + (u.pest.text || ''); }
  else if (u.type === 'dry' && r) { const hp = healthOf(r); head = hp.word + ': no change for ' + hp.days + ' days'; body = 'Any change (a run, a commit, new text) waters it again.'; }
  else if (u.type === 'can') { head = 'Watering can'; body = 'Click for your to-dos. Drag it onto a plant to work on that research.'; }
  else if (u.type === 'sign') { head = 'Your sign'; body = 'Click to change the name on it.'; }
  else if (u.type === 'root') { head = u.root.name; body = u.root.state === 'suggested' ? 'Suggested root, click to confirm' : 'Shared root of ' + (u.root.projects || []).length + ' research'; }
  else if (r) { head = r.name; body = (r.phase_word || stageWord(r.stage)) + ' · writing ' + r.axes.writing.score + ' · experiments ' + r.axes.experiments.score + ' · design ' + r.axes.design.score; }
  if (!head) { t.hidden = true; return; }
  clear(t).append(h('b', null, head.length > 110 ? head.slice(0, 108) + '…' : head), body);
  const b = $('g-stage').getBoundingClientRect();
  t.style.left = (ev.clientX - b.left) + 'px'; t.style.top = (ev.clientY - b.top) + 'px';
  t.hidden = false;
}
function stageWord(st) { return ({ seed: 'Seed', sprout: 'Sprout', leafing: 'Leafing', budding: 'Budding', blooming: 'Blooming', fruiting: 'Bearing fruit', hypothesis: 'Hypothesis', testing: 'Being tested', finding: 'Finding', refuted: 'Not supported', exploration: 'Exploration' })[st] || st || ''; }
function fallback() {
  const st = $('g-stage'); st.classList.add('fallback'); clear(st);
  st.append(h('p', { class: 'g-note' }, 'This browser cannot draw the 3D garden, so here is the same garden as a list.'));
  for (const r of S.data.research || []) {
    const row = h('button', { type: 'button', class: 'd-axis', style: 'width:100%', onclick: () => openDrawer(r.id) }, h('i', { style: 'background:' + r.color }), r.name + ' · ' + (r.phase_word || stageWord(r.stage)), h('b', null, r.score + '%'));
    st.append(row);
  }
  st.append(h('aside', { class: 'g-drawer', id: 'g-drawer', hidden: true }));
}

/* ---------- drawer: one research ---------- */
const AXC = { writing: 'var(--garden-leaf)', experiments: 'var(--garden-stem)', design: 'var(--garden-root)' };
function rings(r, size) {
  const svg = s('svg', { width: size, height: size, viewBox: '0 0 120 120', role: 'img', 'aria-label': 'Writing ' + r.axes.writing.score + ', experiments ' + r.axes.experiments.score + ', design ' + r.axes.design.score });
  [['writing', 50], ['experiments', 38], ['design', 26]].forEach(([a, rad]) => {
    const c = 2 * Math.PI * rad, v = r.axes[a].score / 100;
    svg.append(s('circle', { cx: 60, cy: 60, r: rad, fill: 'none', stroke: 'currentColor', 'stroke-opacity': '.1', 'stroke-width': 9 }));
    svg.append(s('circle', { cx: 60, cy: 60, r: rad, fill: 'none', style: 'stroke:' + AXC[a], 'stroke-width': 9, 'stroke-linecap': 'round', 'stroke-dasharray': (c * v) + ' ' + c, transform: 'rotate(-90 60 60)' }));
  });
  const t = s('text', { x: 60, y: 66, 'text-anchor': 'middle', 'font-size': 19, 'font-weight': 600, fill: 'currentColor' }); t.textContent = r.score + '%';
  svg.append(t);
  return svg;
}
const ICON = {
  vscode: 'M17 2l5 2.5v15L17 22 7.5 13.2 3.6 16.2 2 15.4V8.6l1.6-.8 3.9 3L17 2zm0 5.3L11.3 12 17 16.7V7.3z',
  github: 'M12 2a10 10 0 00-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.3-3.4-1.3-.4-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.3 1.1 2.9.8.1-.6.3-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5 0-1.1.4-2 1-2.7-.1-.3-.4-1.3.1-2.7 0 0 .8-.3 2.7 1a9.4 9.4 0 015 0c1.9-1.3 2.7-1 2.7-1 .5 1.4.2 2.4.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.7-4.6 5 .4.3.7.9.7 1.9v2.8c0 .3.2.6.7.5A10 10 0 0012 2z',
  overleaf: 'M12 3c4 2 7 5 7 9a7 7 0 01-14 0c0-2 1-4 3-5-1 2-1 4 1 5 0-4 1-7 3-9z',
  claude: 'M12 2l1.8 6.2L20 6l-4.2 4.6L22 12l-6.2 1.4L20 18l-6.2-2.2L12 22l-1.8-6.2L4 18l4.2-4.6L2 12l6.2-1.4L4 6l6.2 2.2z',
  lemmata: 'M4 20V4h3v13h9v3z', url: 'M10 14l4-4m-6 2l-2 2a3 3 0 004 4l2-2m2-6l2-2a3 3 0 00-4-4l-2 2',
};
const TWORD = { vscode: 'VS Code', github: 'GitHub', overleaf: 'Overleaf', claude: 'Claude', lemmata: 'Lemmata', url: 'Link', paper: 'Paper' };
function icon(k) { const p = s('path', { d: ICON[k] || ICON.url, fill: k === 'url' ? 'none' : 'currentColor', stroke: k === 'url' ? 'currentColor' : 'none', 'stroke-width': 2, 'stroke-linecap': 'round' }); return s('svg', { viewBox: '0 0 24 24', 'aria-hidden': 'true' }, p); }
function openLink(url) {
  if (!url) return;
  if (url.startsWith('/')) { location.href = url; return; }
  // In the desktop app the window may not open a new one: navigating hands the link to macOS (desktop server.rs), which
  // opens the browser for https and VS Code, Cursor or Claude for their own links. In a browser https opens a new tab.
  if (/^https:/.test(url) && !APP) { const w = window.open(url, '_blank', 'noopener'); if (w !== null) return; }
  location.href = url;
}
function target(k, url, label) {
  return h('a', { class: 'tg', href: url || '#', onclick: ev => { ev.preventDefault(); openLink(url); }, title: url || '' }, icon(k), label || TWORD[k] || k);
}

function openDrawer(rid) {
  const r = R(rid); const d = $('g-drawer');
  if (!r || !d) return;
  d.hidden = false; clear(d);
  d.append(h('div', { class: 'd-head' }, h('div', null, h('div', { class: 'd-kind' }, ({ method: 'Method paper', benchmark: 'Benchmark or metric paper', survey: 'Survey' })[r.kind] || r.kind),
    h('h3', null, projLink(r, 'd-title', r.name, h('span', { class: 'd-go', 'aria-hidden': 'true' }, '↗')))), h('button', { class: 'g-icon d-x', type: 'button', 'aria-label': 'Close', onclick: () => focusOn(null) }, '✕')));
  if (r.core) d.append(h('p', { class: 'd-core' }, r.core));
  const tabs = h('div', { class: 'd-tabs', role: 'tablist' });
  for (const [k, w] of [['overview', 'Overview'], ['checklist', 'Checklist'], ['branches', r.kind === 'survey' ? 'Taxonomy' : 'Claims'], ['settings', 'Settings']])
    tabs.append(h('button', { type: 'button', role: 'tab', 'aria-selected': S.drawerTab === k ? 'true' : 'false', onclick: () => { S.drawerTab = k; openDrawer(rid); } }, w));
  d.append(tabs);
  ({ overview: tabOverview, checklist: tabChecklist, branches: tabBranches, settings: tabSettings })[S.drawerTab](d, r);
}
function closeDrawer() { const d = $('g-drawer'); if (d) d.hidden = true; S.drawerTab = 'overview'; S.branch = null; if (S.rootFocus) { S.rootFocus = null; pointAt(); } }

function tabOverview(d, r) {
  if (r.alert) d.append(h('div', { class: 'd-due' + (r.alert.urgent ? ' urgent' : '') }, h('b', null, '★ Coming up'),
    h('ul', null, r.alert.items.slice(0, 4).map(x => h('li', null, x.title + ' · ', h('span', { class: x.overdue ? 'od' : '' }, whenWord(x)))))));
  d.append(submissionBlock(r), venueBlock(r));
  const axes = h('div', { class: 'd-axes' });
  for (const a of ['writing', 'experiments', 'design']) {
    const ax = r.axes[a];
    axes.append(h('button', { type: 'button', class: 'd-axis', title: 'The ' + ax.review + ' score of the NeurIPS review form', onclick: () => { S.drawerTab = 'checklist'; S.axisOpen = a; openDrawer(r.id); } }, h('i', { style: 'background:' + AXC[a] }), ax.word + ' · ' + ax.done + '/' + ax.total, h('b', null, ax.score)));
  }
  d.append(h('div', { class: 'd-rings' }, rings(r, 112), axes));
  d.append(h('p', { class: 'g-note', style: 'margin:10px 0 0' }, h('span', { class: 'd-stage', title: r.phase_why || '' }, r.phase_word || stageWord(r.stage)),
    ' Each ring is one score of the NeurIPS review form (presentation, soundness, contribution), counted from published checklist items that pass. The flower opens when the paper is submitted, the fruit when it is accepted.'));
  if ((r.aspects || []).length) {
    d.append(h('div', { class: 'd-sec' }, 'What a reviewer reads for'),
      h('div', { class: 'd-aspects' }, r.aspects.map(x => h('span', { class: 'd-asp' + (x.score < 50 ? ' thin' : ''), title: x.done + ' of ' + x.total + ' items pass' }, x.aspect, h('b', null, x.score)))),
      h('p', { class: 'g-note' }, 'Aspects of the ACL review form, as ', h('a', { href: 'https://arxiv.org/abs/2102.00176', target: '_blank', rel: 'noopener' }, 'ReviewAdvisor'), ' annotates reviews.'));
  }
  healthBlock(d, r);
  const nexts = ['design', 'experiments', 'writing'].map(a => r.axes[a].next && Object.assign({ a }, r.axes[a].next)).filter(Boolean);
  if (nexts.length) d.append(h('div', { class: 'd-next' }, h('b', null, 'Next to grow: '), nexts[0].label, h('div', { class: 'g-note' }, r.axes[nexts[0].a].word)));
  const L = r.links || {};
  d.append(h('div', { class: 'd-sec' }, 'Open'), h('div', { class: 'd-open' },
    target('lemmata', L.lemmata, 'In Lemmata'), L.vscode && target('vscode', L.vscode), L.github && target('github', L.github), L.overleaf && target('overleaf', L.overleaf),
    !L.overleaf && L.paper && target('github', L.paper, 'Paper'), L.claude && target('claude', L.claude)));
  if ((r.care || []).length) {
    const day = x => x ? new Date(x).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '';
    d.append(h('div', { class: 'd-sec' }, 'Recent care'), h('ul', { class: 'd-care' }, r.care.slice(0, 5).map(c =>
      h('li', { class: c.act }, h('b', null, c.act === 'water' ? 'Watered' : 'Pruned'), ' ' + c.what + (c.subject ? ': ' + c.subject : ''), h('span', { class: 'g-note' }, ' · ' + day(c.time))))),
      h('p', { class: 'g-note' }, 'Adding something (a run, new files, new text) waters the plant; changing what is there prunes it.'));
  }
  const mine = (S.data.roots || []).filter(x => (x.projects || []).includes(r.id));
  if (mine.length) d.append(h('div', { class: 'd-sec' }, 'Roots'), h('div', { class: 'g-chips' }, mine.map(x => h('button', { type: 'button', class: 'g-chip', onclick: () => openRoots(x.id) }, x.name))));
}

// S69: what is wrong with the plant, each with where to fix it
function healthBlock(d, r) {
  const hp = healthOf(r), BR = id => ((r.plant || {}).branches || []).find(b => b.id === id);
  const items = [];
  const go = (type, b) => () => S.garden && S.garden.inspect(r.id, type, b);
  if (hp.level) items.push(h('li', { class: 'dry', onclick: go('dry'), title: 'Show it in the garden' }, h('b', null, '☀ ' + hp.word), ' No change for ' + hp.days + ' days' + (hp.last ? ' (last: ' + new Date(hp.last).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) + ')' : '') + '. Any run, commit or new text waters it again.'));
  else if (hp.resting && r.stage !== 'seed') items.push(h('li', { class: 'rest' }, h('b', null, '❄ Resting'), ' Waiting on the reviews, so it does not dry out.'));
  for (const st of hp.stakes) { const b = BR(st.branch); items.push(h('li', { class: 'stake', onclick: go('stake', st.branch), title: 'Show it in the garden' }, h('b', null, '╿ Staked'), ' ' + (b ? (b.label ? b.label + ': ' : '') + (b.text || '') : st.branch) + ' · needs ' + (st.need || 'support') + (st.text ? '. ' + st.text : ''))); }
  for (const p of hp.pests) { const b = BR(p.branch); items.push(h('li', { class: p.kind === 'check' ? 'blight' : 'pest', onclick: go('pest', p.branch), title: 'Show it in the garden' }, h('b', null, p.kind === 'check' ? '● Blight' : '🐞 Pest'), ' ' + (b && b.label ? b.label + ' · ' : '') + (p.from ? p.from + ': ' : '') + (p.text || ''))); }
  if (!items.length) return;
  d.append(h('div', { class: 'd-sec' }, 'Plant health'), h('ul', { class: 'd-health' }, items),
    h('p', { class: 'g-note' }, 'Drying is about time (a week without changes). A stake marks a claim that needs more support. A pest or blight is a reviewer comment or failed check on one claim; it heals when you resolve it in Feedback.'));
}

function tabChecklist(d, r) {
  for (const a of ['writing', 'experiments', 'design']) {
    const ax = r.axes[a];
    const open = S.axisOpen ? S.axisOpen === a : a === 'writing';
    const head = h('button', { type: 'button', class: 'd-axis', style: 'width:100%;margin-top:8px', 'aria-expanded': open ? 'true' : 'false', onclick: () => { S.axisOpen = open ? '_' : a; openDrawer(r.id); } },
      h('i', { style: 'background:' + AXC[a] }), ax.word + ' · ' + ax.done + ' of ' + ax.total, h('b', null, ax.score));
    d.append(head);
    if (!open) continue;
    const ul = h('ul', { class: 'd-items' });
    for (const it of ax.items) {
      const acts = h('div', { class: 'acts' });
      if (it.state === 'you' || it.state === 'open' || it.state === 'part') acts.append(h('button', { class: 'g-btn sm', type: 'button', onclick: () => mark(r.id, it.id, 'yes') }, it.state === 'you' ? 'I have answered this' : 'Mark done'));
      if (it.state !== 'na' && it.state !== 'done' && !it.mark) acts.append(h('button', { class: 'g-btn ghost sm', type: 'button', onclick: () => mark(r.id, it.id, 'na') }, 'Does not apply'));
      if (it.mark) acts.append(h('button', { class: 'g-btn ghost sm', type: 'button', onclick: () => mark(r.id, it.id, 'clear') }, 'Undo my mark'));
      ul.append(h('li', { class: 'd-item' }, h('span', { class: 'st ' + it.state, 'aria-label': it.state }, it.state === 'done' ? '✓' : ''),
        h('div', null, h('div', null, it.label, it.by === 'you' ? h('span', { class: 'by' }, 'you') : null), h('div', { class: 'why' }, it.why),
          h('div', { class: 'basis' }, it.source ? h('a', { href: it.source, target: '_blank', rel: 'noopener' }, it.basis) : it.basis, it.aspect ? ' · ' + it.aspect : ''), acts.childNodes.length ? acts : null,
          it.children ? venueList(r, it, ax) : null)));
    }
    d.append(ul);
  }
}
/* The target venue's items, from Ready to submit? (founder 2026-12-11: the checklist is the garden's, Ready supports it).
   They count together as the one item above; a mark here is kept with Ready to submit?, so both pages agree. */
function venueList(r, it, ax) {
  const L = r.links || {}, ready = L.lemmata ? L.lemmata + '#go=ready' : null;
  if (!it.children.length) return h('div', { class: 'd-venue' }, h('p', { class: 'g-note' }, 'No target venue yet. ', ready ? h('a', { href: ready }, 'Name one on Ready to submit?') : 'Name one on Ready to submit?', ' and its requirements appear here.'));
  const label = id => { for (const a of ['writing', 'experiments', 'design']) { const x = (r.axes[a].items || []).find(i => i.id === id); if (x) return x.label; } return null; };
  const own = it.children.filter(c => !c.same_as), same = it.children.filter(c => c.same_as && label(c.same_as));
  const done = own.filter(c => c.state === 'done').length, live = own.filter(c => c.state !== 'na').length;
  return h('div', { class: 'd-venue' },
    h('div', { class: 'g-note' }, (it.venue || 'Your venue') + ': ' + done + ' of ' + live + ' done. Researched by your agent and confirmed by you on ', ready ? h('a', { href: ready }, 'Ready to submit?') : 'Ready to submit?', '.'),
    h('ul', { class: 'd-items d-sub' }, own.map(c => {
      const acts = h('div', { class: 'acts' });
      if (c.state === 'you' || c.state === 'open') acts.append(h('button', { class: 'g-btn sm', type: 'button', onclick: () => mark(r.id, c.id, 'yes') }, c.state === 'you' ? 'I have checked this' : 'Mark done'));
      if (c.state !== 'na' && c.state !== 'done' && !c.mark) acts.append(h('button', { class: 'g-btn ghost sm', type: 'button', onclick: () => mark(r.id, c.id, 'na') }, 'Does not apply'));
      if (c.mark) acts.append(h('button', { class: 'g-btn ghost sm', type: 'button', onclick: () => mark(r.id, c.id, 'clear') }, 'Undo my mark'));
      return h('li', { class: 'd-item' }, h('span', { class: 'st ' + c.state, 'aria-label': c.state }, c.state === 'done' ? '✓' : ''),
        h('div', null, h('div', null, c.label, c.by === 'you' ? h('span', { class: 'by' }, 'you') : null), c.why ? h('div', { class: 'why' }, c.why) : null,
          h('div', { class: 'basis' }, c.step ? c.step + ' · ' : '', c.source ? h('a', { href: c.source, target: '_blank', rel: 'noopener' }, 'the venue\u2019s page') : ''), acts.childNodes.length ? acts : null));
    })),
    same.length ? h('p', { class: 'g-note' }, 'Also asked by the venue, and already in this checklist: ' + [...new Set(same.map(c => label(c.same_as)))].join('; ') + '.') : null);
}
async function mark(rid, item, state) {
  try { S.data = await api('POST', '/api/hub/garden/mark', { research: rid, item, state }); S.garden && S.garden.build(S.data); S.garden && S.garden.select(rid); openDrawer(rid); chips(); }
  catch (e) { toast(e.message); }
}

function tabBranches(d, r) {
  const bs = (r.plant && r.plant.branches) || [];
  if (!bs.length) { d.append(h('p', { class: 'g-note' }, r.kind === 'survey' ? 'No confirmed taxonomy yet. Confirm the survey map in Lemmata and its categories grow here.' : 'No claims yet. Lemmata drafts them from the paper on the Claims page.')); return; }
  for (const b of bs) {
    const el = h('div', { class: 'd-branch', style: S.branch === b.id ? 'border-color:' + r.color + ';box-shadow:0 0 0 2px ' + r.color + '33' : '' },
      h('div', null, b.label ? h('b', null, b.label) : null, b.text), h('div', { class: 'g-note' }, stageWord(b.stage)),
      (b.leaves || []).length ? h('div', { class: 'lv' }, b.leaves.map(lf => h('span', { class: lf.stale ? 'stale' : '', title: lf.stale ? 'Older than a change it depends on' : '' }, lf.name))) : null);
    d.append(el);
    if (S.branch === b.id) setTimeout(() => el.scrollIntoView({ block: 'nearest', behavior: 'smooth' }), 50);
  }
  d.append(h('div', { class: 'd-open' }, target('lemmata', r.links.lemmata + (r.kind === 'survey' ? '#survey' : '#claims'), 'Open in Lemmata')));
}

const SUBMIT = [['drafting', 'Drafting'], ['submitted', 'Submitted, under review'], ['rebuttal', 'Rebuttal'], ['accepted', 'Accepted'], ['rejected', 'Rejected, revising']];
function submissionBlock(r) {
  const s = r.submission || { state: 'drafting', word: 'Drafting' };
  const fmt = x => parse(x).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  const line = s.state === 'drafting' ? (r.ready ? 'Ready to submit. Mark it submitted and it flowers.' : 'Not submitted yet. It flowers when you submit.')
    : [s.venue, s.date && 'submitted ' + fmt(s.date), s.due && (s.due_label || (s.state === 'rebuttal' ? 'rebuttal due' : 'next date')) + ' ' + fmt(s.due)].filter(Boolean).join(' · ');
  const box = h('div', { class: 'd-sub ' + s.state }, h('div', null, h('b', null, s.word), h('div', { class: 'g-note' }, line)));
  const btn = h('button', { class: 'g-btn ghost sm', type: 'button' }, s.state === 'drafting' ? 'I submitted it' : 'Update');
  box.append(btn);
  btn.onclick = () => {
    btn.remove();
    const st = h('select', null, SUBMIT.map(([k, w]) => h('option', { value: k }, w)));
    st.value = s.state === 'drafting' ? 'submitted' : s.state;
    const venue = h('input', { type: 'text', value: s.venue || (r.venue ? r.venue.key || r.venue.name + ' ' + r.venue.year : ''), placeholder: 'NeurIPS 2026', maxlength: 80 });
    const date = h('input', { type: 'date', value: s.date || iso(new Date()) });
    const due = h('input', { type: 'date', value: s.due || '' });
    const lab = h('input', { type: 'text', value: s.due_label || '', placeholder: 'Rebuttal due', maxlength: 60 });
    const f = h('form', { class: 'd-form', style: 'margin-top:10px;width:100%' }, h('label', null, 'Where it is', st), h('label', null, 'Venue', venue), h('label', null, 'Submitted on', date),
      h('label', null, 'Next date (on the calendar)', due), h('label', null, 'What that date is', lab), h('div', { class: 'd-open' }, h('button', { class: 'g-btn primary sm', type: 'submit' }, 'Save')));
    f.addEventListener('submit', async ev => {
      ev.preventDefault();
      try {
        S.data = await api('POST', '/api/hub/garden', { action: 'submission', research: r.id, state: st.value, venue: venue.value.trim() || null, date: st.value === 'drafting' ? null : (date.value || null), due: due.value || null, due_label: lab.value.trim() || null });
        render(); toast(st.value === 'accepted' ? 'Congratulations!' : 'Saved');
      } catch (e) { toast(e.message); }
    });
    box.append(f);
  };
  return box;
}

/* The venue this research aims at and its due dates (founder's ask, 2026-12-14). Lemmata looks the venue up in the open,
   community-kept ccf-deadlines data (engine/venues.py: a plain lookup, no model); the dates join the garden's calendar and
   the project's own calendar. Contract: POST /api/hub/garden/venue {research, name, year} or {research, clear: true}. */
const VKIND = { abstract: 'Abstract', paper: 'Full paper', decision: 'Notification', journal: 'Journal', milestone: 'Milestone' };
function venueDates(r) {
  const v = r.venue;
  return v && v.key ? (r.deadlines || []).filter(x => x.venue === v.key).sort((a, b) => a.date < b.date ? -1 : 1) : [];
}
function venueBlock(r) {
  const v = r.venue, today = S.data.today, rows = venueDates(r);
  const fmt = x => parse(x).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: x.slice(0, 4) !== today.slice(0, 4) ? 'numeric' : undefined });
  const box = h('div', { class: 'd-venue' });
  const head = h('div', { class: 'd-venue-h' }, h('div', null, h('b', null, v ? 'Target venue: ' + (v.key || (v.name + ' ' + v.year)) : 'No target venue yet'),
    v && v.full_name ? h('div', { class: 'g-note' }, v.full_name + (v.place ? ' · ' + v.place : '') + (v.when ? ' · ' + v.when : '')) : null,
    !v ? h('div', { class: 'g-note' }, 'Name the venue you aim for and its due dates appear here and on your calendars.') : null));
  const btn = h('button', { class: 'g-btn ghost sm', type: 'button' }, v ? 'Change' : 'Set target venue');
  head.append(btn); box.append(head);
  if (rows.length) box.append(h('ul', { class: 'd-vdates' }, rows.map(x => {
    const n = daysBetween(today, x.date);
    return h('li', { class: n < 0 ? 'past' : n <= 7 ? 'soon' : '' }, h('span', { class: 'k' }, VKIND[x.kind] || x.kind), h('span', { class: 'dt' }, fmt(x.date), x.time ? h('span', { class: 'g-note' }, ' ' + x.time + ' ' + (x.tz || '')) : null),
      h('span', { class: 'dd' }, n < 0 ? 'passed' : n === 0 ? 'today' : 'D-' + n));
  })));
  else if (v && v.note) box.append(h('p', { class: 'g-note' }, v.note));
  if (v && (v.link || v.source)) box.append(h('div', { class: 'g-note d-vsrc' }, v.link ? h('a', { href: v.link, target: '_blank', rel: 'noopener' }, 'Venue page') : null, v.link && v.source ? ' · ' : null,
    v.source ? h('a', { href: v.source, target: '_blank', rel: 'noopener', title: 'Community-kept data: check the venue page before you rely on a date' }, 'dates from ccf-deadlines') : null));
  btn.onclick = () => {
    btn.remove();
    const name = h('input', { type: 'text', value: v ? v.name : '', placeholder: 'ICML, KDD, NeurIPS…', maxlength: 60, required: true });
    const year = h('input', { type: 'number', min: 2020, max: 2100, value: String(v ? v.year : +today.slice(0, 4) + 1) });
    const f = h('form', { class: 'd-form', style: 'margin-top:10px' }, h('label', null, 'Venue (short name)', name), h('label', null, 'Year', year),
      h('div', { class: 'd-open' }, h('button', { class: 'g-btn primary sm', type: 'submit' }, 'Find dates and save'),
        v ? h('button', { class: 'g-btn ghost sm', type: 'button', onclick: () => send({ research: r.id, clear: true }, 'Target venue cleared') }, 'Clear target') : null));
    const send = async (body, ok) => {
      f.querySelectorAll('button').forEach(b => { b.disabled = true; });
      try { S.data = await api('POST', '/api/hub/garden/venue', body, 30000); render(); const n = R(r.id); toast(ok || (n && n.venue && n.venue.key && venueDates(n).length ? 'Saved with ' + venueDates(n).length + ' dates' : 'Saved. No dates found, add them on the Trail')); }
      catch (e) { toast(e.message); f.querySelectorAll('button').forEach(b => { b.disabled = false; }); }
    };
    f.addEventListener('submit', ev => { ev.preventDefault(); if (name.value.trim()) send({ research: r.id, name: name.value.trim(), year: +year.value }); });
    box.append(f); name.focus();
  };
  return box;
}

function tabSettings(d, r) {
  const L = (r.links || {});
  const f = h('form', { class: 'd-form' });
  const color = h('input', { type: 'color', value: r.color, 'aria-label': 'Colour', style: 'height:32px;padding:2px' });
  const short = h('input', { type: 'text', value: r.short || '', placeholder: r.name, maxlength: 24 });
  const vs = h('input', { type: 'text', value: L.vscode || '', placeholder: 'vscode://vscode-remote/ssh-remote+daissv2/home/you/repo' });
  const cl = h('input', { type: 'text', value: L.claude || '', placeholder: 'https://claude.ai/code/…' });
  const ol = h('input', { type: 'text', value: L.overleaf || '', placeholder: 'https://www.overleaf.com/project/…' });
  f.append(h('label', null, 'Colour', color), h('label', null, 'Short name', short), h('label', null, 'VS Code (a vscode:// link opens a remote folder)', vs),
    h('label', null, 'Claude (a Claude Code session for this research)', cl), h('label', null, 'Overleaf', ol),
    h('div', { class: 'd-open' }, h('button', { class: 'g-btn primary sm', type: 'submit' }, 'Save')));
  f.addEventListener('submit', async ev => {
    ev.preventDefault();
    try {
      S.data = await api('POST', '/api/hub/garden', { action: 'research', research: r.id, color: color.value, short: short.value.trim() || null, links: { vscode: vs.value.trim() || null, claude: cl.value.trim() || null, overleaf: ol.value.trim() || null } });
      render(); toast('Saved');
    } catch (e) { toast(e.message); }
  });
  d.append(f, S.data.folder ? h('p', { class: 'g-note', style: 'margin-top:14px' }, 'Saved on your Lemmata hub in ', h('code', null, S.data.folder + '/garden.json'), ', with a markdown copy of every research beside it.')
    : h('p', { class: 'g-note', style: 'margin-top:14px' }, 'Saved in your Lemmata account, with a markdown copy of every research.'));
}

/* ---------- roots ---------- */
/* S68: the watering can (founder, 2026-12-17: watering a plant = "I want to work on this research further"). A click
   opens the to-dos of every research here; dragging the can onto a plant opens that project page. */
const todoHref = r => ((r.links && r.links.lemmata) || '/p/' + encodeURIComponent(r.id) + '/') + '#go=todo';
function openWater() {
  const d = $('g-drawer'); if (!d || !S.data) return;
  if (S.garden) S.garden.overview();
  S.focus = null; S.rootFocus = null; chips();
  d.hidden = false; clear(d);
  d.append(h('div', { class: 'd-head' }, h('div', null, h('div', { class: 'd-kind' }, 'Watering can'), h('h3', null, 'What do you want to work on?')),
    h('button', { class: 'g-icon d-x', type: 'button', 'aria-label': 'Close', onclick: closeDrawer }, '✕')));
  d.append(h('p', { class: 'g-note' }, 'The to-dos of each research. Open one to work on it, or drag the can onto a plant to go to its project.'));
  for (const r of S.data.research || []) {
    const items = (r.todo || []).filter(t => !t.snoozed);
    const mine = items.filter(t => t.needs_you), rest = items.filter(t => !t.needs_you);
    const top = mine.concat(rest).slice(0, 3);
    const box = h('section', { class: 'w-r' });
    box.style.setProperty('--c', r.color);
    box.append(h('div', { class: 'w-head' }, h('i'), h('b', null, r.short || r.name), h('small', null, items.length ? items.length + ' to-do' + (items.length > 1 ? 's' : '') : 'nothing to do'),
      h('a', { class: 'g-btn ghost sm', href: todoHref(r), title: 'Open the to-do list of ' + (r.short || r.name) }, 'Open to-dos ↗')));
    if (top.length) box.append(h('ul', { class: 'w-list' }, top.map(t => h('li', null, t.needs_you ? h('span', { class: 'w-you', title: 'Only you can settle this' }, 'you') : null, t.text))));
    d.append(box);
  }
}
function waterPlant(rid) {
  const r = R(rid); if (!r) return;
  toast('Watering ' + (r.short || r.name) + '…');
  setTimeout(() => { location.href = projHref(r); }, 900);      // let the water fall first
}
function carryTip(rid, ev) {
  const t = $('g-tip'), r = rid && R(rid);
  if (!ev) { t.hidden = true; return; }
  clear(t).append(h('b', null, r ? 'Drop to water ' + (r.short || r.name) : 'Carry the can to a plant'), r ? 'Opens its project page' : 'Let go here to put it back');
  const b = $('g-stage').getBoundingClientRect();
  t.style.left = (ev.clientX - b.left) + 'px'; t.style.top = (ev.clientY - b.top) + 'px';
  t.hidden = false;
}

function openRoots(focusId) {
  const d = $('g-drawer'); if (!d) return;
  if (S.garden) S.garden.overview();
  S.focus = null; chips();
  d.hidden = false; clear(d);
  d.append(h('div', { class: 'd-head' }, h('div', null, h('div', { class: 'd-kind' }, 'Shared roots'), h('h3', null, 'What your research grows from')),
    h('button', { class: 'g-icon d-x', type: 'button', 'aria-label': 'Close', onclick: closeDrawer }, '✕')));
  d.append(h('p', { class: 'g-note' }, 'A root is a theme your research shares. Lemmata suggests some; add your own, tap a research to put it in or take it out, and remove a root you do not want.'));
  const rows = S.data.research || [];
  const confirmed = S.data.roots || [];
  const sug = S.data.suggested || [];
  // every research as a chip you can toggle: filled = grows from this root
  const picker = ids => {
    const box = h('div', { class: 'rp' });
    box.picked = new Set(ids || []);
    for (const r of rows) {
      const b = h('button', { type: 'button', class: 'g-chip', 'aria-pressed': box.picked.has(r.id) ? 'true' : 'false', title: 'Put in or take out' }, h('i'), r.short || r.name);
      b.style.setProperty('--c', r.color);
      b.onclick = () => { box.picked.has(r.id) ? box.picked.delete(r.id) : box.picked.add(r.id); b.setAttribute('aria-pressed', box.picked.has(r.id) ? 'true' : 'false'); };
      box.append(b);
    }
    return box;
  };
  // where a root sits: the roots you have as a tree (Lemmata's suggestions shown faint beside them); click a row to put
  // this root under it. A root cannot go under itself or one of its own branches.
  const under = (sel, skip, label) => {
    const box = h('div', { class: 'rt', role: 'tree', 'aria-label': 'Where it sits' });
    box.value = sel || '';
    const all = [...confirmed.map(c => Object.assign({ ok: true }, c)), ...sug.filter(s => !confirmed.some(c => c.id === s.id)).map(s => Object.assign({ ok: false }, s))];
    const kids = id => all.filter(x => (x.parent || '') === (id || '') && all.some(y => y.id === x.parent) === !!id);
    const below = new Set();
    if (skip) { const walk = id => { below.add(id); all.filter(x => x.parent === id).forEach(x => walk(x.id)); }; walk(skip); }
    const rows = [];
    const draw = () => {
      clear(box);
      const pick = (id, txt, depth, ok, why) => {
        const b = h('button', { type: 'button', role: 'treeitem', class: 'rt-row' + (box.value === id ? ' on' : '') + (ok ? '' : ' off'), 'aria-selected': box.value === id ? 'true' : 'false', style: '--d:' + depth, disabled: !ok, title: why || '' }, txt);
        if (ok) b.onclick = () => { box.value = id; draw(); };
        box.append(b);
        if (box.value === id && label) box.append(h('div', { class: 'rt-row ghost', style: '--d:' + (depth + 1) }, '+ ' + (label() || 'this root')));
      };
      pick('', 'Top level', 0, true);
      const walk = (id, depth) => kids(id).forEach(x => {
        const ok = x.ok && !below.has(x.id);
        pick(x.id, x.name + (x.ok ? '' : ' · suggested'), depth, ok, !x.ok ? 'Confirm this suggestion first' : below.has(x.id) ? 'It grows from this root' : '');
        walk(x.id, depth + 1);
      });
      walk(null, 1);
    };
    draw();
    box.redraw = draw;
    return box;
  };

  if (confirmed.length > 1) d.append(h('div', { class: 'd-sec' }, 'Arrange your roots'), h('p', { class: 'g-note' }, 'Drag a root onto another to put it under that one, or onto Top level. It saves when you let go, and its own roots move with it.'), arrangeRoots(confirmed));

  const nn = h('input', { type: 'text', class: 'g-in', placeholder: 'A root of your own, e.g. Concept drift', 'aria-label': 'New root name' });
  const np = picker([]), nu = under('', null, () => nn.value.trim());
  nn.addEventListener('input', () => nu.redraw());
  d.append(h('div', { class: 'd-sec' }, 'Add a root'), h('div', { class: 'd-root' }, nn, np, nu,
    h('div', { class: 'd-open' }, h('button', { class: 'g-btn primary sm', type: 'button', onclick: () => { if (!nn.value.trim()) { nn.focus(); return; } rootAct({ action: 'root_new', name: nn.value.trim(), projects: [...np.picked], parent: nu.value || null }); } }, 'Add root'))));

  d.append(h('div', { class: 'd-sec' }, 'Your roots'));
  if (!confirmed.length) d.append(h('p', { class: 'g-note' }, 'None yet. Confirm a suggestion below or add one above.'));
  for (const x of confirmed) {
    const nm = h('input', { type: 'text', class: 'g-in', value: x.name, 'aria-label': 'Root name' });
    const pk = picker(x.projects), pa = under(x.parent, x.id, () => nm.value.trim());
    d.append(h('div', { class: 'd-root', style: focusId === x.id ? 'border-color:var(--accent-dark)' : '' }, nm, pk, pa,
      h('div', { class: 'd-open' }, h('button', { class: 'g-btn sm', type: 'button', onclick: () => rootAct({ action: 'root_edit', id: x.id, name: nm.value, parent: pa.value || null, projects: [...pk.picked] }) }, 'Save'),
        h('button', { class: 'g-btn ghost sm danger', type: 'button', onclick: () => rootAct({ action: 'root_remove', id: x.id }) }, 'Delete'))));
  }
  if (sug.length) d.append(h('div', { class: 'd-sec' }, 'Suggested by Lemmata'));
  for (const x of sug) {
    const nm = h('input', { type: 'text', class: 'g-in', value: x.name, 'aria-label': 'Root name' });
    const pk = picker(x.projects), pa = under(x.parent && confirmed.some(c => c.id === x.parent) ? x.parent : '', x.id, () => nm.value.trim());
    d.append(h('div', { class: 'd-root suggested', style: focusId === x.id ? 'border-color:var(--accent-dark)' : '' }, nm, pk, pa,
      h('div', { class: 'd-open' }, h('button', { class: 'g-btn primary sm', type: 'button', onclick: () => rootAct({ action: 'root_confirm', id: x.id, name: nm.value, projects: [...pk.picked], parent: pa.value || null }) }, 'Confirm'),
        h('button', { class: 'g-btn ghost sm', type: 'button', onclick: () => rootAct({ action: 'root_dismiss', id: x.id }) }, 'Delete'))));
  }
}
async function rootAct(body, msg, undo) {
  try { S.data = await api('POST', '/api/hub/garden', body); chips(); S.garden && S.garden.build(S.data); openRoots(body.id); toast(msg || (body.action === 'root_dismiss' || body.action === 'root_remove' ? 'Deleted' : body.action === 'root_new' ? 'Added' : 'Saved'), undo); }
  catch (e) { toast(e.message); }
}

/* S72: the confirmed roots as one tree you rearrange by dragging (mouse, pen or touch). Drop a root on another row to put it
   under that root, or on Top level; it saves when you let go and can be undone from the toast. A root cannot be dropped on
   itself or on a root that grows from it (those rows turn red while you drag). Escape cancels. */
function arrangeRoots(roots) {
  const box = h('div', { class: 'rt arrange', role: 'tree', 'aria-label': 'Arrange your roots' });
  const byId = id => roots.find(x => x.id === id);
  const par = x => (x.parent && byId(x.parent)) ? x.parent : '';
  const kids = id => roots.filter(x => par(x) === id);
  const row = (id, txt, depth) => {
    const el = h('div', { class: 'rt-row' + (id ? ' drag' : ' top'), role: 'treeitem', style: '--d:' + depth, 'data-root': id, title: id ? 'Drag onto another root, or onto Top level' : 'Drop here to make it a top-level root' },
      id ? h('span', { class: 'rt-grip', 'aria-hidden': 'true' }, '⠿') : null, txt);
    box.append(el);
    if (id) el.addEventListener('pointerdown', ev => startDrag(ev, id, el));
  };
  row('', 'Top level', 0);
  const walk = (id, depth) => kids(id).forEach(x => { row(x.id, x.name, depth); walk(x.id, depth + 1); });
  walk('', 1);

  function startDrag(ev, id, el) {
    if (ev.button > 0) return;
    const below = new Set(); const mark = r => { below.add(r); kids(r).forEach(x => mark(x.id)); }; mark(id);
    const x0 = ev.clientX, y0 = ev.clientY; let ghost = null, over = null;
    const target = e => { const t = document.elementFromPoint(e.clientX, e.clientY); const r = t && t.closest && t.closest('.rt.arrange .rt-row'); return r && box.contains(r) ? r : null; };
    const clearOver = () => { if (over) over.classList.remove('drop', 'nodrop'); over = null; };
    const move = e => {
      if (!ghost) {
        if (Math.hypot(e.clientX - x0, e.clientY - y0) < 5) return;      // a click is not a drag
        ghost = h('div', { class: 'rt-ghost' }, byId(id).name); document.body.append(ghost);
        el.classList.add('lifting'); box.classList.add('dragging');
      }
      e.preventDefault();
      ghost.style.left = e.clientX + 12 + 'px'; ghost.style.top = e.clientY + 8 + 'px';
      const t = target(e); if (t === over) return;
      clearOver(); over = t;
      if (t) t.classList.add(below.has(t.dataset.root) ? 'nodrop' : 'drop');
    };
    const end = (e, cancel) => {
      window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', cc); window.removeEventListener('keydown', key);
      const t = over; clearOver();
      if (!ghost) return;
      ghost.remove(); el.classList.remove('lifting'); box.classList.remove('dragging');
      if (cancel || !t || below.has(t.dataset.root)) return;
      const to = t.dataset.root, r = byId(id), from = par(r);
      if (to === from) return;
      const name = x => x ? byId(x).name : 'Top level';
      rootAct({ action: 'root_edit', id, parent: to || null }, (to ? 'Moved ' + r.name + ' under ' + name(to) : 'Moved ' + r.name + ' to Top level'),
        { label: 'Undo', run: () => rootAct({ action: 'root_edit', id, parent: from || null }, 'Put back under ' + name(from)) });
    };
    const up = e => end(e, false), cc = e => end(e, true), key = e => { if (e.key === 'Escape') end(e, true); };
    window.addEventListener('pointermove', move, { passive: false }); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', cc); window.addEventListener('keydown', key);
  }
  return box;
}

/* ---------- calendar ---------- */
function calEvents() {
  const pv = S.cal.preview;      // a goal being dragged shows at its new days before anything is saved
  return (S.data.calendar || []).filter(e => !S.cal.hidden.has(e.research)).map(e => pv && e.id === pv.id ? Object.assign({}, e, { start: pv.start, end: pv.end, dragging: true }) : e);
}
function drawCal() { S.cal.mode === 'month' ? calMonth() : calWeek(); }
function renderCal() {
  const f = clear($('g-cal-filter'));
  for (const r of S.data.research || []) {
    const on = !S.cal.hidden.has(r.id);
    const b = h('button', { type: 'button', class: 'g-chip', 'aria-pressed': on ? 'true' : 'false', onclick: () => { on ? S.cal.hidden.add(r.id) : S.cal.hidden.delete(r.id); localStorage.setItem('lemmata.garden.hidden', JSON.stringify([...S.cal.hidden])); renderCal(); } }, h('i'), r.short || r.name);
    b.style.setProperty('--c', r.color); f.append(b);
  }
  f.append(h('button', { type: 'button', class: 'g-chip', 'aria-pressed': S.cal.weekend ? 'true' : 'false', onclick: () => { S.cal.weekend = !S.cal.weekend; renderCal(); } }, 'Weekend'));
  document.querySelectorAll('.g-cal .g-seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.mode === S.cal.mode ? 'true' : 'false'));
  S.cal.mode === 'month' ? calMonth() : calWeek();
}
function lanes(evs) {
  const ends = [];
  return evs.map(e => { let k = ends.findIndex(x => x < e.start); if (k < 0) { k = ends.length; ends.push(e.end); } else ends[k] = e.end; return k; });
}
function calWeek() {
  const n = S.cal.weekend ? 7 : 5;
  const start = S.cal.anchor, days = [...Array(n)].map((_, i) => addDays(start, i));
  const first = iso(days[0]), last = iso(days[n - 1]), today = iso(new Date());
  $('g-cal-title').textContent = MONTH[days[0].getMonth()] + ' ' + days[0].getDate() + ' – ' + (days[n - 1].getMonth() !== days[0].getMonth() ? MONTH[days[n - 1].getMonth()] + ' ' : '') + days[n - 1].getDate() + ', ' + days[n - 1].getFullYear();
  const body = clear($('g-cal-body'));
  const wrap = h('div', { class: 'cw', style: '--n:' + n });
  wrap.append(h('div', { class: 'cw-head' }, days.map(d => h('div', { class: iso(d) === today ? 'today' : '' }, DAY[(d.getDay() + 6) % 7], h('b', null, d.getDate())))));
  const cols = h('div', { class: 'cw-cols' }, days.map(d => h('div', { 'data-d': iso(d), class: (iso(d) === today ? 'today ' : '') + (d.getDay() % 6 === 0 ? 'weekend' : '') })));
  wrap.append(cols);
  const layer = h('div', { class: 'cw-layer' }); wrap.append(layer);
  body.append(wrap);
  const evs = calEvents().filter(e => e.end >= first && e.start <= last).sort((a, b) => a.start.localeCompare(b.start) || b.end.localeCompare(a.end));
  const ln = lanes(evs);
  const headH = () => wrap.querySelector('.cw-head').offsetHeight;
  cols.style.minHeight = Math.max(300, 14 + (Math.max(-1, ...ln) + 1) * 38 + 40) + 'px';
  const colW = 100 / n;
  evs.forEach((e, i) => {
    const s0 = Math.max(0, daysBetween(first, e.start)), s1 = Math.min(n - 1, daysBetween(first, e.end));
    const el = h('div', { class: 'ev ' + e.kind + (e.editable ? ' editable' : '') + (e.done ? ' done' : '') + (e.dragging ? ' dragging' : '') + (e.start < first ? ' cont-l' : '') + (e.end > last ? ' cont-r' : ''), tabindex: 0, role: 'button', 'aria-label': e.title + ', ' + e.label + ', ' + e.start + (e.end !== e.start ? ' to ' + e.end : '') },
      e.kind === 'deadline' ? '⚑' : null, h('span', { class: 'tt' }, e.title), s1 > s0 ? h('span', { class: 'rl' }, e.label) : null);
    el.title = e.title + ' · ' + e.label;
    el.style.setProperty('--c', e.color);
    el.style.left = `calc(${s0 * colW}% + 4px)`; el.style.width = `calc(${(s1 - s0 + 1) * colW}% - 8px)`;
    el.dataset.lane = ln[i];
    bindEvent(el, e);
    layer.append(el);
  });
  // one layout read for every event (reading the header height per event forced a layout each time)
  const hh = headH();
  for (const el of layer.children) el.style.top = (hh + 10 + Number(el.dataset.lane) * 38) + 'px';
  bindCreate(cols);
}

/* Editing like Google Calendar, in the week and the month: press a goal and drag it to other days, drag its left or right
   end to change when it starts or ends, click it for a quick view (edit, done, delete), press and drag across empty days
   (or click one) to add a goal. Delete or Backspace removes the focused goal; every change can be undone from the toast. */
const shiftDay = (d, k) => iso(addDays(parse(d), k));
function dayAt(x, y) { const el = document.elementFromPoint(x, y); const c = el && el.closest && el.closest('#g-cal-body [data-d]'); return c ? c.dataset.d : null; }
function bindEvent(el, e) {
  el.dataset.id = e.id;
  el.addEventListener('keydown', ev => {
    if (ev.key === 'Enter') quickView(e, el);
    else if ((ev.key === 'Delete' || ev.key === 'Backspace') && e.editable) { ev.preventDefault(); removeGoal(e); }
  });
  if (!e.editable) { el.addEventListener('click', ev => { ev.stopPropagation(); quickView(e, el); }); return; }
  if (!el.classList.contains('cont-l')) el.append(h('span', { class: 'grip gl', 'aria-hidden': 'true' }));
  if (!el.classList.contains('cont-r')) el.append(h('span', { class: 'grip gr', 'aria-hidden': 'true' }));
  el.addEventListener('pointerdown', ev => {
    if (ev.button !== 0) return;
    ev.stopPropagation(); ev.preventDefault();
    $('g-pop').hidden = true;
    const mode = ev.target.classList.contains('gl') ? 'start' : ev.target.classList.contains('gr') ? 'end' : 'move';
    document.body.classList.add('cal-drag', 'cal-drag-' + mode);
    const d0 = dayAt(ev.clientX, ev.clientY) || e.start;
    let moved = false, cur = d0;
    const mv = m => {
      if (!moved && Math.hypot(m.clientX - ev.clientX, m.clientY - ev.clientY) < 4) return;
      moved = true;
      const d = dayAt(m.clientX, m.clientY);
      if (!d || d === cur) return;
      cur = d;
      const k = daysBetween(d0, d);
      let s = e.start, en = e.end;
      if (mode === 'move') { s = shiftDay(e.start, k); en = shiftDay(e.end, k); }
      else if (mode === 'start') { s = shiftDay(e.start, k); if (s > en) s = en; }
      else { en = shiftDay(e.end, k); if (en < s) en = s; }
      S.cal.preview = { id: e.id, start: s, end: en };
      drawCal();
    };
    const up = () => {
      window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up);
      document.body.classList.remove('cal-drag', 'cal-drag-move', 'cal-drag-start', 'cal-drag-end');
      const pv = S.cal.preview; S.cal.preview = null;
      if (!moved) { const bar = document.querySelector('#g-cal-body [data-id="' + CSS.escape(e.id) + '"]') || el; return quickView(e, bar); }
      if (!pv || (pv.start === e.start && pv.end === e.end)) return drawCal();
      goalAct({ action: 'goal_edit', id: e.id, start: pv.start, end: pv.end },
        { msg: mode === 'move' ? 'Moved to ' + fmtRange(pv.start, pv.end) : 'Now ' + fmtRange(pv.start, pv.end), undo: { action: 'goal_edit', id: e.id, start: e.start, end: e.end } });
    };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up); window.addEventListener('pointercancel', up);
  });
}
function bindCreate(box) {
  box.addEventListener('pointerdown', ev => {
    if (ev.button !== 0 || ev.target.closest('.ev, .mev')) return;
    const c = ev.target.closest('[data-d]'); if (!c) return;
    ev.preventDefault();
    const a = c.dataset.d; let b = a;
    const mark = () => { const [lo, hi] = [a, b].sort(); box.closest('#g-cal-body').querySelectorAll('[data-d]').forEach(x => x.classList.toggle('sel', x.dataset.d >= lo && x.dataset.d <= hi)); };
    mark();
    const mv = m => { const d = dayAt(m.clientX, m.clientY); if (d && d !== b) { b = d; mark(); } };
    const up = m => {
      window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up);
      const [lo, hi] = [a, b].sort();
      newGoal(lo, hi, m, () => document.querySelectorAll('#g-cal-body .sel').forEach(x => x.classList.remove('sel')));
    };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
  });
}
function fmtRange(a, b) {
  const f = x => parse(x).toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' });
  return a === b ? f(a) : f(a) + ' – ' + f(b);
}
function quickView(e, anchor) {
  const p = popAt(anchor);
  const r = R(e.research);
  p.append(h('div', { class: 'qv-head' }, h('i', { class: 'qv-dot' }), h('div', null, h('h4', null, (e.kind === 'deadline' ? '⚑ ' : '') + e.title),
    h('div', { class: 'g-note' }, fmtRange(e.start, e.end)), h('div', { class: 'g-note' }, r ? projLink(r, 'qv-proj', r.short || r.name) : e.label, (e.kind && e.kind !== 'deadline' ? ' · ' + e.kind : '')))));
  p.querySelector('.qv-dot').style.background = e.color;
  if (!e.editable) {
    p.append(h('p', { class: 'g-note' }, 'A deadline from the project or its submission. Change it in Lemmata.'),
      h('div', { class: 'acts' }, r ? target('lemmata', r.links.lemmata + '#trail', 'Open calendar') : null));
    return;
  }
  p.append(h('div', { class: 'acts' },
    h('button', { type: 'button', class: 'g-btn ghost sm danger', onclick: () => { p.hidden = true; removeGoal(e); } }, 'Delete'),
    h('button', { type: 'button', class: 'g-btn ghost sm', onclick: () => { p.hidden = true; goalAct({ action: 'goal_edit', id: e.id, done: !e.done }, { msg: e.done ? 'Not done' : 'Done', undo: { action: 'goal_edit', id: e.id, done: !!e.done } }); } }, e.done ? 'Not done' : 'Mark done'),
    h('button', { type: 'button', class: 'g-btn primary sm', onclick: () => editEvent(e, anchor) }, 'Edit')));
}
function removeGoal(e) {
  goalAct({ action: 'goal_remove', id: e.id }, { msg: 'Deleted "' + e.title + '"', undo: { action: 'goal_add', research: e.research, title: e.title, start: e.start, end: e.end, kind: e.kind || 'goal' } });
}
function calMonth() {
  const a = S.cal.anchor, m0 = new Date(a.getFullYear(), a.getMonth(), 1);
  if (a.getDate() !== 1) S.cal.anchor = m0;
  const start = monday(m0), today = iso(new Date());
  $('g-cal-title').textContent = MONTH[m0.getMonth()] + ' ' + m0.getFullYear();
  const body = clear($('g-cal-body'));
  const g = h('div', { class: 'cm' }, h('div', { class: 'cm-hd' }, DAY.map(d => h('div', null, d))));
  const evs = calEvents();
  const LANES = 3;
  for (let w = 0; w < 6; w++) {
    const w0 = addDays(start, w * 7);
    if (w >= 5 && w0.getMonth() !== m0.getMonth()) break;
    const first = iso(w0), last = iso(addDays(w0, 6));
    const row = h('div', { class: 'cm-wk' });
    const cells = h('div', { class: 'cm-days' });
    const inWeek = evs.filter(e => e.end >= first && e.start <= last).sort((x, y) => x.start.localeCompare(y.start) || y.end.localeCompare(x.end));
    const ln = lanes(inWeek);
    for (let i = 0; i < 7; i++) {
      const d = addDays(w0, i), k = iso(d);
      const cell = h('div', { class: (d.getMonth() !== m0.getMonth() ? 'out ' : '') + (k === today ? 'today' : ''), 'data-d': k }, h('span', { class: 'dn' }, d.getDate()));
      const hidden = inWeek.filter((e, j) => ln[j] >= LANES && e.start <= k && e.end >= k).length;
      if (hidden) cell.append(h('span', { class: 'cm-more' }, '+' + hidden));
      cells.append(cell);
    }
    const bars = h('div', { class: 'cm-bars' });
    inWeek.forEach((e, j) => {
      if (ln[j] >= LANES) return;
      const s0 = Math.max(0, daysBetween(first, e.start)), s1 = Math.min(6, daysBetween(first, e.end));
      const cls = 'mev ' + e.kind + (e.done ? ' done' : '') + (e.editable ? ' editable' : '') + (e.dragging ? ' dragging' : '') + (e.start < first ? ' cont-l' : '') + (e.end > last ? ' cont-r' : '');
      const m = h('div', { tabindex: 0, role: 'button', class: cls, title: e.title + ' · ' + e.label + ' · ' + e.start + (e.end !== e.start ? ' – ' + e.end : '') }, e.kind === 'deadline' ? '⚑ ' : '', e.title);
      m.style.setProperty('--c', e.color);
      m.style.left = `calc(${s0 * 100 / 7}% + 3px)`; m.style.width = `calc(${(s1 - s0 + 1) * 100 / 7}% - 6px)`; m.style.top = (24 + ln[j] * 21) + 'px';
      bindEvent(m, e);
      bars.append(m);
    });
    row.append(cells, bars);
    g.append(row);
  }
  body.append(g);
  bindCreate(g);
}
function popAt(anchor, ev, onClose) {
  const p = $('g-pop'); clear(p); p.hidden = false;
  if (popAt.closing) popAt.closing();
  popAt.closing = onClose || null;
  if (onClose) { const ob = new MutationObserver(() => { if (p.hidden) { ob.disconnect(); if (popAt.closing === onClose) popAt.closing = null; onClose(); } }); ob.observe(p, { attributes: true, attributeFilter: ['hidden'] }); }
  const b = anchor ? anchor.getBoundingClientRect() : { left: ev.clientX, bottom: ev.clientY, top: ev.clientY };
  const x = Math.min(window.innerWidth - 316, Math.max(8, b.left));
  const y = b.bottom + 300 > window.innerHeight ? Math.max(8, b.top - 310) : b.bottom + 6;
  p.style.left = x + 'px'; p.style.top = y + 'px';
  setTimeout(() => document.addEventListener('pointerdown', function off(ev2) { if (!p.contains(ev2.target)) { p.hidden = true; document.removeEventListener('pointerdown', off); } }), 0);
  return p;
}
// S85: the name on the garden's sign. Left empty, it goes back to the name of the GitHub account.
function editSign(ev) {
  const now = S.data.sign || {}, p = popAt(null, ev);
  const name = h('input', { type: 'text', value: now.name || '', maxlength: 40, placeholder: 'Your name' });
  const f = h('form', null, h('h4', null, 'Your sign'), h('label', null, 'Name on the sign', name), h('p', { class: 'g-note' }, 'Leave it empty to use your GitHub name.'),
    h('div', { class: 'acts' }, h('button', { type: 'button', class: 'g-btn ghost sm', onclick: () => { p.hidden = true; } }, 'Cancel'), h('button', { type: 'submit', class: 'g-btn primary sm' }, 'Save')));
  f.addEventListener('submit', async e => {
    e.preventDefault(); p.hidden = true;
    try { S.data = await api('POST', '/api/hub/garden', { action: 'sign', name: name.value.trim() || null }); render(true); toast('Saved'); }
    catch (x) { toast(x.message); }
  });
  p.append(f); name.focus(); name.select();
}
function researchSelect(val) { return h('select', null, (S.data.research || []).map(r => h('option', { value: r.id, selected: r.id === val }, r.short || r.name))); }
function newGoal(a, b, ev, onClose) {
  if (!(S.data.research || []).length) { onClose && onClose(); return toast('Add a research first.'); }
  const p = popAt(null, ev, onClose);
  const vis = (S.data.research || []).find(r => !S.cal.hidden.has(r.id));
  const title = h('input', { type: 'text', placeholder: 'e.g. Experiment A, Intro for B', maxlength: 120 });
  const rs = researchSelect(S.focus || (vis && vis.id));
  const kind = h('select', null, ['goal', 'milestone', 'task'].map(k => h('option', { value: k }, k[0].toUpperCase() + k.slice(1))));
  const sd = h('input', { type: 'date', value: a }), ed = h('input', { type: 'date', value: b });
  const f = h('form', null, h('h4', null, 'New goal'), h('div', { class: 'g-note', style: 'margin:-6px 0 8px' }, fmtRange(a, b)), h('label', null, 'What', title), h('label', null, 'Research', rs), h('div', { class: 'row' }, h('label', null, 'From', sd), h('label', null, 'To', ed)), h('label', null, 'Kind', kind),
    h('div', { class: 'acts' }, h('button', { type: 'button', class: 'g-btn ghost sm', onclick: () => { p.hidden = true; } }, 'Cancel'), h('button', { type: 'submit', class: 'g-btn primary sm' }, 'Add')));
  f.addEventListener('submit', async e => { e.preventDefault(); if (!title.value.trim()) return title.focus(); p.hidden = true; await goalAct({ action: 'goal_add', research: rs.value, title: title.value.trim(), start: sd.value, end: ed.value || sd.value, kind: kind.value }); });
  p.append(f); title.focus();
}
function editEvent(e, anchor) {
  const p = popAt(anchor);
  if (!e.editable) {
    const r = R(e.research);
    p.append(h('h4', null, '⚑ ' + e.title), h('p', { class: 'g-note' }, e.label + ' · ' + e.start), h('p', { class: 'g-note' }, 'A deadline from the project. Change it on the project\'s calendar in Lemmata.'),
      h('div', { class: 'acts' }, r ? target('lemmata', r.links.lemmata + '#trail', 'Open calendar') : null));
    return;
  }
  const title = h('input', { type: 'text', value: e.title, maxlength: 120 });
  const rs = researchSelect(e.research);
  const sd = h('input', { type: 'date', value: e.start }), ed = h('input', { type: 'date', value: e.end });
  const done = h('input', { type: 'checkbox', checked: !!e.done });
  const f = h('form', null, h('h4', null, 'Goal'), h('label', null, 'What', title), h('label', null, 'Research', rs), h('div', { class: 'row' }, h('label', null, 'From', sd), h('label', null, 'To', ed)),
    h('label', { class: 'chk' }, done, 'Done'),
    h('div', { class: 'acts' }, h('button', { type: 'button', class: 'g-btn ghost sm danger', onclick: () => { p.hidden = true; removeGoal(e); } }, 'Delete'),
      h('button', { type: 'submit', class: 'g-btn primary sm' }, 'Save')));
  f.addEventListener('submit', ev => { ev.preventDefault(); p.hidden = true; goalAct({ action: 'goal_edit', id: e.id, title: title.value.trim() || e.title, research: rs.value, start: sd.value, end: ed.value || sd.value, done: done.checked },
    { msg: 'Saved', undo: { action: 'goal_edit', id: e.id, title: e.title, research: e.research, start: e.start, end: e.end, done: !!e.done } }); });
  title.focus(); title.select();
  p.append(f);
}
// Calendar changes show at once (optimistic); the hub's answer replaces them, and a refusal puts the old calendar back.
async function goalAct(body, opts) {
  const before = S.data.calendar, cal = (S.data.calendar || []).map(e => Object.assign({}, e));
  const r = R(body.research);
  if (body.action === 'goal_remove') S.data.calendar = cal.filter(e => e.id !== body.id);
  else if (body.action === 'goal_edit') {
    S.data.calendar = cal.map(e => e.id !== body.id ? e : Object.assign(e, ['title', 'research', 'start', 'end', 'done', 'kind'].reduce((o, k) => (k in body ? Object.assign(o, { [k]: body[k] }) : o), {}),
      r ? { color: r.color, label: r.short || r.name } : {}));
  } else if (body.action === 'goal_add' && r) {
    cal.push({ id: 'tmp:' + Date.now(), research: r.id, title: body.title, start: body.start, end: body.end || body.start, kind: body.kind || 'goal', color: r.color, label: r.short || r.name, editable: false });
    S.data.calendar = cal;
  }
  S.data.calendar.sort((a, b) => (a.start + a.end) < (b.start + b.end) ? -1 : 1);
  renderCal();
  const seq = (goalAct.seq = (goalAct.seq || 0) + 1);
  try {
    const d = await api('POST', '/api/hub/garden', body);
    if (seq === goalAct.seq) { S.data = d; renderCal(); hero(); S.garden && S.garden.build(S.data); if (S.focus) S.garden.select(S.focus); }      // a later change is already on screen: keep it
    if (opts && opts.msg) toast(opts.msg, opts.undo ? { label: 'Undo', run: () => goalAct(opts.undo) } : null);
  } catch (e) { S.data.calendar = before; toast(e.message); renderCal(); }
}

/* ---------- on-going ---------- */
function renderOngoing() {
  const list = clear($('g-on-list'));
  const items = (S.data.ongoing || []).filter(o => !S.cal.hidden.has(o.research));
  if (!items.length) { list.append(h('p', { class: 'on-empty' }, 'Nothing on-going. Add what you are working on, and where it is done.')); return; }
  items.forEach((o, i) => {
    const r = R(o.research) || { links: {} };
    const extra = [];
    if (o.target !== 'github' && r.links.github) extra.push(target('github', r.links.github));
    if (o.target !== 'vscode' && r.links.vscode && (o.target === 'lemmata' || o.target === 'github')) extra.push(target('vscode', r.links.vscode));
    const row = h('div', { class: 'on-row' }, h('span', { class: 'k', 'aria-hidden': 'true' }, i < 9 ? String(i + 1) : ''),
      R(o.research) ? projLink(R(o.research), 'rs', h('i'), o.label) : h('span', { class: 'rs' }, h('i'), o.label),
      h('div', { class: 'tx' }, h('div', null, o.title), h('small', null, o.by === 'you' ? 'Added by you' : (o.why && o.why !== o.title ? o.why : 'Lemmata: waiting on you') + (o.due ? ' · due ' + o.due : ''))),
      h('div', { class: 'go' }, target(o.target, o.url), extra, o.by === 'you' ? h('button', { class: 'g-icon', type: 'button', 'aria-label': 'Done', title: 'Done', onclick: () => ongoingAct({ action: 'ongoing_done', id: o.id }) }, '✓') : null));
    row.style.setProperty('--c', o.color);
    list.append(row);
  });
}
async function ongoingAct(body) {
  const before = S.data.ongoing;
  if (body.action === 'ongoing_remove' || body.action === 'ongoing_done') { S.data.ongoing = (S.data.ongoing || []).filter(o => o.id !== body.id); renderOngoing(); }
  try { S.data = await api('POST', '/api/hub/garden', body); renderOngoing(); } catch (e) { S.data.ongoing = before; renderOngoing(); toast(e.message); }
}
function addOngoing(ev) {
  if (!(S.data.research || []).length) return toast('Add a research first.');
  const p = popAt(ev.currentTarget);
  const title = h('input', { type: 'text', placeholder: "e.g. A's experiment", maxlength: 120 });
  const rs = researchSelect(S.focus);
  const tg = h('select', null, ['vscode', 'github', 'overleaf', 'claude', 'lemmata', 'url'].map(k => h('option', { value: k }, TWORD[k])));
  const url = h('input', { type: 'text', placeholder: 'Leave empty to use the research\'s own link' });
  const f = h('form', null, h('h4', null, 'On-going'), h('label', null, 'What', title), h('label', null, 'Research', rs), h('label', null, 'Opens in', tg), h('label', null, 'Link (optional)', url),
    h('div', { class: 'acts' }, h('button', { type: 'button', class: 'g-btn ghost sm', onclick: () => { p.hidden = true; } }, 'Cancel'), h('button', { type: 'submit', class: 'g-btn primary sm' }, 'Add')));
  f.addEventListener('submit', async e => { e.preventDefault(); if (!title.value.trim()) return title.focus(); p.hidden = true; await ongoingAct({ action: 'ongoing_add', research: rs.value, title: title.value.trim(), target: tg.value, url: url.value.trim() || null }); });
  p.append(f); title.focus();
}

/* ---------- command palette ---------- */
function palette() {
  const pal = $('g-pal'), inp = $('g-pal-in'), ul = $('g-pal-list');
  pal.hidden = false; inp.value = ''; inp.focus();
  let sel = 0, items = [];
  const all = () => [
    ...(S.data.research || []).map(r => ({ label: r.name, hint: (r.phase_word || stageWord(r.stage)) + ' · ' + r.score + '%', c: r.color, run: () => { focusOn(r.id); $('g-garden-h').scrollIntoView({ behavior: 'smooth', block: 'start' }); } })),
    ...(S.data.ongoing || []).map(o => ({ label: o.title, hint: o.label + ' · ' + TWORD[o.target], c: o.color, run: () => openLink(o.url) })),
    { label: 'Add a goal', hint: 'Calendar', run: () => newGoal(iso(new Date()), iso(new Date()), { clientX: innerWidth / 2 - 150, clientY: 140 }) },
    { label: 'Roots', hint: 'Shared themes', run: () => openRoots() },
    { label: 'Change the name on the sign', hint: 'Garden', run: () => editSign({ clientX: innerWidth / 2 - 150, clientY: 140 }) },
    { label: 'Whole garden', hint: 'G', run: () => focusOn(null) },
    { label: 'All projects', hint: 'Projects page', run: () => { location.href = '/?projects=1'; } },
  ];
  const draw = () => {
    const q = inp.value.toLowerCase().trim();
    items = all().filter(i => !q || (i.label + ' ' + i.hint).toLowerCase().includes(q)).slice(0, 12);
    sel = Math.min(sel, Math.max(0, items.length - 1));
    clear(ul).append(...items.map((it, k) => { const li = h('li', { role: 'option', 'aria-selected': k === sel ? 'true' : 'false', onclick: () => go(k) }, h('i'), it.label, h('small', null, it.hint)); if (it.c) li.style.setProperty('--c', it.c); return li; }));
  };
  const close = () => { pal.hidden = true; inp.onkeydown = inp.oninput = null; };
  const go = k => { const it = items[k]; close(); it && it.run(); };
  inp.oninput = () => { sel = 0; draw(); };
  inp.onkeydown = ev => {
    if (ev.key === 'ArrowDown') { sel = Math.min(items.length - 1, sel + 1); draw(); ev.preventDefault(); }
    else if (ev.key === 'ArrowUp') { sel = Math.max(0, sel - 1); draw(); ev.preventDefault(); }
    else if (ev.key === 'Enter') go(sel);
    else if (ev.key === 'Escape') close();
  };
  pal.onclick = ev => { if (ev.target === pal) close(); };
  draw();
}

/* ---------- table view (S50 demo): the same research and roots as a Notion-style database ---------- */
function renderTable() {
  if (!S.table) S.table = createTable($('g-table'), {
    h, clear,
    onResearch: rid => { focusOn(rid); },
    onRoot: id => { openRoots(id); pointAt({ roots: [id] }); },
    onHover: o => { if (S.garden) S.garden.highlight(o || selection()); },
    onStatus: async (r, st) => {
      const sub = r.submission || {};
      try { S.data = await api('POST', '/api/hub/garden', { action: 'submission', research: r.id, state: st, venue: sub.venue || null, date: st === 'drafting' ? null : (sub.date || null), due: sub.due || null, due_label: sub.due_label || null }); render(); toast((r.short || r.name) + ': ' + (R(r.id) || r).submission.word); }
      catch (e) { toast(e.message); renderTable(); }
    },
    onPhase: async (r, ph) => {
      try { S.data = await api('POST', '/api/hub/garden', { action: 'phase', research: r.id, phase: ph || null }); render(); toast((r.short || r.name) + ': ' + (R(r.id) || r).phase_word); }
      catch (e) { toast(e.message); renderTable(); }
    },
  });
  S.table.update(S.data);
  S.table.select(selection());
}
/* what is picked, in garden and table alike: a research (and its roots) or a root (and its research) */
function selection() {
  if (S.focus) return { rids: [S.focus], roots: (S.data.roots || []).filter(x => (x.projects || []).includes(S.focus)).map(x => x.id) };
  if (S.rootFocus) { const x = [...(S.data.roots || []), ...(S.data.suggested || [])].find(y => y.id === S.rootFocus); return { rids: x ? x.projects || [] : [], roots: [S.rootFocus] }; }
  return { rids: [], roots: [] };
}
function pointAt(o) {
  if (o && o.roots && o.roots.length && !(o.rids || []).length) S.rootFocus = o.roots[0];
  const sel = selection();
  if (S.garden) S.garden.highlight(sel);
  if (S.table) S.table.select(sel, true);
}

/* ---------- wiring ---------- */
document.querySelectorAll('.g-cal .g-seg button').forEach(b => b.addEventListener('click', () => { S.cal.mode = b.dataset.mode; localStorage.setItem('lemmata.garden.cal', S.cal.mode); if (S.cal.mode === 'week') { const t = new Date(); S.cal.anchor = (t.getMonth() === S.cal.anchor.getMonth() && t.getFullYear() === S.cal.anchor.getFullYear()) ? monday(t) : monday(S.cal.anchor); } renderCal(); }));
$('g-cal-prev').onclick = () => { S.cal.anchor = S.cal.mode === 'month' ? new Date(S.cal.anchor.getFullYear(), S.cal.anchor.getMonth() - 1, 1) : addDays(S.cal.anchor, -7); renderCal(); };
$('g-cal-next').onclick = () => { S.cal.anchor = S.cal.mode === 'month' ? new Date(S.cal.anchor.getFullYear(), S.cal.anchor.getMonth() + 1, 1) : addDays(S.cal.anchor, 7); renderCal(); };
$('g-cal-today').onclick = () => { S.cal.anchor = S.cal.mode === 'month' ? new Date(new Date().getFullYear(), new Date().getMonth(), 1) : monday(new Date()); renderCal(); };
$('g-overview').onclick = () => focusOn(null);
$('g-roots-btn').onclick = () => openRoots();
$('g-on-add').onclick = addOngoing;
$('g-palette').onclick = palette;
$('g-theme').onclick = () => { const v = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = v; try { localStorage.setItem('lemmata.theme', JSON.stringify(v)); } catch (e) { /* private mode */ } };
document.addEventListener('keydown', ev => {
  const typing = /^(INPUT|SELECT|TEXTAREA)$/.test((ev.target.tagName || '')) || ev.target.isContentEditable;
  if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 'k') { ev.preventDefault(); return palette(); }
  if (typing || ev.metaKey || ev.ctrlKey || ev.altKey || !S.data) return;
  if (/^[1-9]$/.test(ev.key)) { const o = (S.data.ongoing || []).filter(x => !S.cal.hidden.has(x.research))[Number(ev.key) - 1]; if (o) { ev.preventDefault(); toast('Opening ' + o.title); openLink(o.url); } }
  else if (ev.key === 'Escape') { $('g-pop').hidden = true; focusOn(null); }
  else if (ev.key === 'g') focusOn(null);
  else if (ev.key === '[' || ev.key === ']') { const rs = S.data.research || []; if (!rs.length) return; const i = rs.findIndex(r => r.id === S.focus); focusOn(rs[(i + (ev.key === ']' ? 1 : -1) + rs.length) % rs.length].id); }
});
if (navigator.platform && !/Mac/.test(navigator.platform)) document.querySelector('#g-palette kbd').textContent = 'Ctrl K';
load();
