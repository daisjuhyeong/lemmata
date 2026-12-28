/* S76: The survey atlas. A survey's taxonomy as every source tells it: the table exported from Notion or a spreadsheet, the
   Markdown wiki, the model list on GitHub and the confirmed map, lined up model by model (founder, 2026-12-25: "the llm-wiki
   that I have formulated, which I want sophisticated organization in Lemmata, along with the taxonomy of papers").
   It sits on the survey's Thesis page (no page of its own: the wiki is the background, 2026-12-15). Everything comes from
   /api/survey/atlas, by rules alone. Loaded after wiki.js and uses its helpers. No innerHTML. */
'use strict';
const AT = { tab: 'map', rows: null, cols: null, all: false, model: null };
const AT_KIND = { table: 'table', notes: 'notes', list: 'model list', paper: 'paper' };
async function atLoad() { if (READONLY || !rxSurvey()) { RX.atlas = null; return; } try { RX.atlas = await apiGet('/api/survey/atlas'); } catch (e) { RX.atlas = null; /* older hubs have no atlas */ } }
async function atMark(r, state, msg) { const d = await rxPost('/api/survey/atlas', { action: 'mark', row: r.key, state }, msg); if (d) { RX.atlas = d; renderPage(true); } }
const atModel = name => RX.atlas.models.find(m => m.name === name);
const atOpen = name => { AT.model = name; atPanel(); };
function atChip(name) {
  const m = atModel(name), wait = RX.atlas.unwritten.some(r => r.model === name && !r.mark);
  return h('button', { class: 'tag at-m' + (wait ? ' new' : ''), title: (m && m.paper ? m.paper + (m.year ? ' (' + m.year + ')' : '') : name) + (wait ? '. Not in your notes yet.' : ''), onclick: () => atOpen(name) }, name);
}
const atChips = names => h('span', { class: 'at-ms' }, names.map(atChip));
const atLoc = (file, line) => file + (line ? ':' + line : '');
function atBtns(r) {
  if (r.mark) return h('button', { class: 'btn sm', title: 'Put this back in the list', onclick: () => atMark(r, 'open') }, 'Undo');
  return [h('button', { class: 'btn sm', title: 'You dealt with it', onclick: () => atMark(r, 'fixed', 'Marked done.') }, 'Done'), h('button', { class: 'btn sm', title: 'It is right the way it is', onclick: () => atMark(r, 'leave') }, 'Leave as is')];
}
/* ---- the map: any axis against any other */
function atMap(D) {
  const names = D.axes.map(a => a.name), rows = names.includes(AT.rows) ? AT.rows : names[0], cols = names.includes(AT.cols) && AT.cols !== rows ? AT.cols : names.find(n => n !== rows);
  const scoped = D.scope && D.scope.values.length && D.models.some(m => !m.excluded && !m.scope), inView = m => !m.excluded && (AT.all || !scoped || m.scope);
  const pick = (label, cur, other, fn) => { const s = h('select', { 'aria-label': label }, names.filter(n => n !== other).map(n => h('option', { value: n, selected: n === cur }, n))); s.addEventListener('change', () => { fn(s.value); renderPage(true); }); return h('label', { class: 'at-pick' }, h('span', { class: 'muted small' }, label), s); };
  const vals = a => D.axes.find(x => x.name === a).values.map(v => v.name).filter(v => D.models.some(m => inView(m) && (m.values[a] || []).includes(v)));
  const R = vals(rows), C = vals(cols), at = (r, c) => D.models.filter(m => inView(m) && (m.values[rows] || []).includes(r) && (m.values[cols] || []).includes(c)).map(m => m.name);
  const tog = h('input', { type: 'checkbox', checked: AT.all }); tog.addEventListener('change', () => { AT.all = tog.checked; renderPage(true); });
  return [h('div', { class: 'at-bar' }, pick('Rows', rows, cols, v => { AT.rows = v; AT.cols = cols; }), pick('Columns', cols, rows, v => { AT.cols = v; AT.rows = rows; }),
      h('button', { class: 'btn sm', title: 'Swap rows and columns', onclick: () => { AT.rows = cols; AT.cols = rows; renderPage(true); } }, '⇄ Swap'),
      scoped ? h('label', { class: 'small' }, tog, ' Also show the kinds your notes have no pages for') : null),
    h('div', { class: 'at-scroll' }, h('table', { class: 'at-grid' }, h('thead', null, h('tr', null, h('th', { scope: 'col' }, ''), C.map(c => h('th', { scope: 'col' }, c)))),
      h('tbody', null, R.map(r => h('tr', null, h('th', { scope: 'row' }, r), C.map(c => { const ms = at(r, c); return h('td', { class: ms.length ? '' : 'none' }, ms.length ? [h('span', { class: 'at-n' }, String(ms.length)), atChips(ms)] : h('span', { class: 'muted small' }, 'no model')); })))))),
    h('p', { class: 'muted small' }, h('span', { class: 'tag at-m new' }, 'dashed'), ' in the table, not in your notes yet. A model with two values stands in both cells. An empty cell is a combination none of your papers covers.')];
}
/* ---- what waits for the researcher */
function atRow(r, word, tone, body, sub) {
  return h('div', { class: 'hm-row at-row' + (r.mark ? ' done' : '') }, h('span', { class: 'hm-turn' }, h('i', { class: 'hm-sd ' + (r.mark ? 'ok' : tone), 'aria-hidden': 'true' }), r.mark === 'fixed' ? 'done' : r.mark === 'leave' ? 'left as is' : word),
    h('span', { class: 'hm-line' }, h('div', null, body), sub ? h('div', { class: 'muted small' }, sub) : null), h('span', { class: 'hm-act' }, atBtns(r)));
}
function atGroup(id, title, help, list, row) {
  if (!list.length) return null;
  const open = list.filter(r => !r.mark), done = list.filter(r => r.mark);
  const first = open.length > 8 ? open.slice(0, 6) : open, rest = open.slice(first.length);
  return rxSection(title, open.length, rxHelp('at-' + id, help), first.map(row), rest.length ? h('details', { class: 'details' }, h('summary', null, plural(rest.length, 'more row')), rest.map(row)) : null, done.length ? h('details', { class: 'details' }, h('summary', null, plural(done.length, 'row') + ' dealt with'), done.map(row)) : null);
}
function atSettle(D) {
  const vals = r => Object.keys(r.values).map(a => r.values[a].join(' and ')).join(' · ');
  const places = r => r.places && r.places.length ? [' · paper ', r.places.join(', ')] : '';
  const counts = D.recheck.filter(r => r.kind === 'count'), sentences = D.recheck.filter(r => r.kind !== 'count');
  let last = null;
  const out = [
    atGroup('unwritten', 'In your table, not in your notes', 'Models your table places in the taxonomy that your notes do not describe yet. "Needs a page": your notes have a page for each model of this kind, but not for this one. "Needs a row": your notes only list this kind in a table, and it is not there.', D.unwritten,
      r => atRow(r, r.need === 'row' ? 'needs a row' : 'needs a page', 'warn', [atChip(r.model), ' ', r.paper || ''], vals(r) + (r.year ? ' · ' + r.year : ''))),
    atGroup('sentence', 'Sentences to read again', 'Sentences in your notes with words such as "only", "every", "no model" or "the three models", about a category that has gained models since. Lemmata does not say they are wrong; it says who joined.', sentences,
      r => atRow(r, 'read again', 'warn', h('span', { class: 'serif' }, '“' + r.text + '”'), [r.about.length ? ['Joined ', r.about.map(x => x.value).join(' + '), ' since: '] : 'New since: ', atChips(r.new), ' · ', h('span', { class: 'mono' }, atLoc(r.file, r.line)), r.section ? ' · ' + r.section : '', places(r)])),
    atGroup('count', 'Counts that moved', 'Numbers written in your notes that no longer match the table.', counts,
      r => atRow(r, 'moved', 'warn', r.counts.map(c => h('span', { class: 'at-c' }, c.value + ' ', h('del', null, String(c.was)), ' → ', h('ins', null, String(c.now)))), [h('span', { class: 'mono' }, atLoc(r.file, r.line)), r.section ? ' · ' + r.section : '', places(r), r.new.length ? [' · new: ', r.new.join(', ')] : ''])),
    atGroup('differs', 'Sources that disagree', 'Two of your sources put the same model in different categories. Both are shown with their line; you decide which one is right.', D.differs,
      r => atRow(r, r.mark ? '' : 'differs', 'err', [atChip(r.model), ' ', r.axis], r.says.map((s, i) => [i ? ' · ' : '', h('b', null, s.values.join(', ')), ' in ', h('span', { class: 'mono' }, atLoc(s.source, s.line))]))),
    atGroup('unplaced', 'Papers with no place yet', 'Rows of your table with one or more axes still empty.', D.unplaced,
      r => atRow(r, 'to place', 'warn', [atChip(r.model), ' ', (atModel(r.model) || {}).paper || ''], r.all ? 'No axis filled in yet.' : 'Empty: ' + r.missing.join(', '))),
    atGroup('flags', 'Problems you noted yourself', 'The open problems listed in your own notes (a section named Flags, Open questions, To check).', D.flags,
      r => { const g = r.group && r.group !== last ? h('h4', { class: 'at-g' }, r.group) : null; last = r.group; return [r.mark ? null : g, atRow(r, 'open', 'err', [r.title ? h('b', null, r.title + '. ') : null, r.text], [h('span', { class: 'mono' }, atLoc(r.file, r.line)), r.models.length ? [' · ', atChips(r.models)] : ''])]; }),
    D.naming.length ? rxSection('One value, two spellings', D.naming.length, rxHelp('at-naming', 'Lemmata reads these as the same category. If they are not, give them names that differ by more than an ending.'),
      h('ul', { class: 'wk-list' }, D.naming.map(n => h('li', null, n.axis + ': ', h('b', null, n.use), ' is also written ', n.also.map((x, i) => [i ? ', ' : '', h('b', null, x)]))))) : null].filter(Boolean);
  return out.length ? out : [h('p', { class: 'muted' }, 'Nothing to settle: your sources agree.')];
}
function atTable(D) {
  const live = D.models.filter(m => !m.excluded), ax = D.axes.map(a => a.name), gone = D.models.length - live.length;
  return [h('div', { class: 'at-scroll' }, h('table', { class: 'wk-table at-all' }, h('tr', null, h('th', null, 'Model'), h('th', null, 'Year'), ax.map(a => h('th', null, a))),
    live.map(m => h('tr', null, h('td', null, atChip(m.name)), h('td', null, m.year || ''), ax.map(a => h('td', null, (m.values[a] || []).join(', ') || h('span', { class: 'muted' }, '—'))))))),
    gone ? h('p', { class: 'muted small' }, plural(gone, 'paper') + ' you marked as deleted in the table ' + (gone === 1 ? 'is' : 'are') + ' left out.') : null];
}
/* ---- one model, from every source, in the side panel */
function atPanelClose() { AT.model = null; atPanel(); }
function atPanel() {
  let pn = document.getElementById('at-panel');
  const D = RX.atlas, m = D && AT.model ? atModel(AT.model) : null;
  if (!m) { if (pn) pn.remove(); return; }
  if (!pn) { pn = h('aside', { id: 'at-panel', class: 'wk-panel at-panel', role: 'dialog', 'aria-label': 'Model' }); document.body.append(pn); pn.addEventListener('keydown', e => { if (e.key === 'Escape') atPanelClose(); }); }
  clear(pn);
  const close = h('button', { class: 'btn sm', onclick: atPanelClose, 'aria-label': 'Close' }, 'Close ✕');
  const main = D.axes.slice(0, 2).map(a => a.name), same = D.models.filter(x => x !== m && !x.excluded && main.every(a => m.values[a] && x.values[a] && x.values[a].some(v => m.values[a].includes(v)))).map(x => x.name);
  const flags = D.flags.filter(f => f.models.includes(m.name)), diff = D.differs.filter(r => r.model === m.name), again = D.recheck.filter(r => r.kind !== 'count' && !r.mark && r.new.includes(m.name));
  pn.append(h('div', { class: 'btnrow wk-panel-top' }, h('span', { class: 'muted small' }, 'From ' + m.in.join(' and ')), close),
    h('h2', { class: 'ptitle' }, m.name), h('p', { class: 'muted' }, [m.paper, m.venue, m.year].filter(Boolean).join(' · ')),
    h('table', { class: 'wk-table' }, D.axes.map(a => { const d = diff.find(r => r.axis === a.name); return h('tr', null, h('th', { scope: 'row' }, a.name), h('td', null, (m.values[a.name] || []).join(', ') || h('span', { class: 'muted' }, 'not filled in'),
      d ? h('div', { class: 'small' }, 'Sources disagree: ', d.says.map((s, i) => [i ? '; ' : '', s.values.join(', ') + ' in ' + atLoc(s.source, s.line)])) : null)); })),
    m.pages.length ? m.pages.map(p => h('section', { class: 'dsec' }, h('h3', null, 'Your page'), h('div', { class: 'muted small mono' }, atLoc(p.file, p.line)), wkMarkdown(p.body.replace(/^\s*---\s*$/gm, '')), p.cut ? h('p', { class: 'muted small' }, 'The page goes on in the file.') : null))
      : h('div', { class: 'flag' }, h('b', null, 'No page in your notes yet. '), 'Add one under a heading with this model’s name, in any Markdown file you drop here.'),
    flags.length ? rxSection('Problems you noted', flags.length, null, h('ul', { class: 'wk-list' }, flags.map(f => h('li', null, f.title ? h('b', null, f.title + '. ') : null, f.text)))) : null,
    again.length ? rxSection('Sentences it may change', again.length, null, h('ul', { class: 'wk-list' }, again.map(r => h('li', null, h('span', { class: 'serif' }, '“' + r.text + '”'), h('div', { class: 'muted small mono' }, atLoc(r.file, r.line)))))) : null,
    same.length ? rxSection('In the same place', same.length, null, h('p', { class: 'muted small' }, main.map(a => m.values[a].join(' and ')).join(' · ')), atChips(same)) : null,
    m.mentions.length ? rxSection('Also named in your notes', m.mentions.length, null, h('ul', { class: 'wk-list' }, m.mentions.map(x => h('li', null, x.section ? h('b', null, x.section + ': ') : null, trunc(x.text, 260), h('div', { class: 'muted small mono' }, atLoc(x.file, x.line)))))) : null);
  pn.scrollTop = 0; close.focus();
}
function atSection() {
  const D = RX.atlas; if (!D || EMBED) return null;
  const input = h('input', { type: 'file', accept: '.md,.markdown,.txt,.csv', multiple: 'multiple', class: 'at-input', style: 'display:none', onchange: ev => { wkAddNotes(ev.target.files); ev.target.value = ''; } });
  const add = h('button', { class: 'btn sm', onclick: () => input.click() }, 'Add notes or a table');
  const help = rxHelp('at', 'Drop your survey wiki (.md) and your paper table (.csv; in Notion: ••• → Export → Markdown & CSV). Lemmata lines them up with your model list and the paper’s confirmed map, and shows where they part. Rules only: nothing is rewritten, and it never picks a side.');
  if (D.state !== 'ok') return rxSection('Your taxonomy', null, help, h('p', { class: 'muted' }, 'Add your table of papers (.csv) and your notes (.md). Each model gets one place where everything you wrote about it comes together.'), h('div', { class: 'btnrow' }, add, input));
  const tab = (k, label, n) => h('button', { 'aria-pressed': String(AT.tab === k), onclick: () => { AT.tab = k; renderPage(true); } }, label, n ? h('span', { class: 'hm-n' }, String(n)) : null);
  return h('section', { class: 'dsec at' }, h('h3', null, 'Your taxonomy', help[0]), help[1],
    h('div', { class: 'at-src small' }, D.sources.map(s => h('span', null, h('b', null, s.name), ' ' + AT_KIND[s.kind] + ', ' + plural(s.models, 'model') + (s.pages ? ', ' + plural(s.pages, 'page') : '') + (s.reference ? ' (counts follow this one)' : ''))), add, input),
    h('div', { class: 'rx-seg', role: 'group', 'aria-label': 'View' }, tab('map', 'Map'), tab('settle', 'To settle', D.counts.open), tab('table', 'All models')),
    AT.tab === 'settle' ? atSettle(D) : AT.tab === 'table' ? atTable(D) : atMap(D));
}
function atHome() {
  const D = RX.atlas; if (!D || D.state !== 'ok' || EMBED) return null;
  const c = D.counts, bits = [c.unwritten && plural(c.unwritten, 'model') + ' not in your notes', c.recheck && plural(c.recheck, 'line') + ' to read again', c.differs && plural(c.differs, 'disagreement') + ' between sources', c.unplaced && plural(c.unplaced, 'paper') + ' with no place yet', c.flags && plural(c.flags, 'problem') + ' you noted'].filter(Boolean);
  return h('div', { class: 'hm-row sv-home' }, h('span', { class: 'hm-turn' }, h('i', { class: 'hm-sd ' + (c.open ? 'warn' : 'ok'), 'aria-hidden': 'true' }), c.open ? 'to settle' : 'in step'),
    h('span', { class: 'hm-line' }, bits.length ? ['Your taxonomy: ', bits.join(', '), '.'] : 'Your taxonomy: every source agrees.'), h('span', { class: 'hm-act' }, h('button', { class: 'btn sm', onclick: () => { AT.tab = 'settle'; openTab('experiments'); } }, 'Taxonomy')));
}
(function () {
  const load = rxLoad; rxLoad = async function () { await load(); if (RX.loaded && !RX.error) await atLoad(); };      // eslint-disable-line no-func-assign
  const put = (el, node) => { if (el && node && RX.loaded && !RX.error) { const at = el.querySelector('.st-line') || el.querySelector('.pghead'); if (at && at.parentNode === el) at.after(node); else el.append(node); } return el; };
  ['experiments', 'svmap'].forEach(k => { const page = RX_PAGES[k]; RX_PAGES[k] = () => { const el = page(); return rxSurvey() ? put(el, atSection()) : el; }; });
  const home = RX_PAGES.digest; RX_PAGES.digest = () => { const el = home(); if (!rxSurvey()) return el; const row = atHome(), last = [...el.querySelectorAll('.sv-home')].pop(); if (row && last) { last.after(row); return el; } return put(el, row); };
})();
