/* S59: Research wiki. What Lemmata "knows" about this research, as pages the researcher can read and check: an overview,
   claims, experiments, methods, datasets, decisions. Your own Claude writes them (ADR-015) from the sources Lemmata tracks;
   rules check every citation and quote; claim and decision pages wait for you, the rest apply with a "changed" badge
   (founder, 2026-12-15). When a cited source changes, its pages turn "stale" by rules alone, and Update wiki (or the nightly
   run on the hub) rewrites only those. Loaded after research.js and uses its helpers. No innerHTML: markdown is built as nodes. */
'use strict';
const WK_STATE = { stale: ['!', 'Stale', 'look'], auto: ['●', 'Changed', 'look'], confirmed: ['✓', 'Checked', 'fine'] };
const WK_TYPE = { overview: 'Overview', claim: 'Claims', experiment: 'Experiments', method: 'Methods', dataset: 'Datasets', decision: 'Decisions', note: 'Notes' };
async function wkLoad(force) {
  if (READONLY) { RX.wiki = { error: 'The wiki is not in snapshots.' }; return; }
  if (RX.wiki && !force) return;
  try { RX.wiki = await apiGet('/api/wiki'); }
  catch (e) { RX.wiki = { error: e.status === 404 || e.status === 501 ? 'This hub does not have the research wiki yet.' : e.message }; }
}
async function wkPost(body, okMsg) {
  const r = await rxPost('/api/wiki', body, okMsg);
  if (r) { RX.wiki = r; RX.wkPage = null; renderPage(true); renderLeft(); }
  return r;
}
/* ---- markdown -> nodes (headings, lists, tables, code, bold, code spans, links, [src:ID] citations) */
function wkInline(text) {
  const out = [], re = /(\[src:[^\]\s]+\])|(\*\*[^*]+\*\*)|(`[^`]+`)|(\[[^\]]+\]\([^)\s]+\))/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (m[1]) { const id = t.slice(5, -1), P = RX.wkPage && RX.wkPage.page, s = P && P.sources.find(x => x.id === id), nm = (s && s.name) || id.replace(/^[a-z]+:/, ''); out.push(h('button', { class: 'wk-src', title: 'Source: ' + id, onclick: () => wkShowSource(id) }, '[' + trunc(nm, 28) + ']')); }
    else if (m[2]) out.push(h('b', null, t.slice(2, -2)));
    else if (m[3]) out.push(h('code', null, t.slice(1, -1)));
    else {
      const lab = t.slice(1, t.indexOf('](')), href = t.slice(t.indexOf('](') + 2, -1);
      if (/\.md$/.test(href) && !/^[a-z]+:/i.test(href)) out.push(h('button', { class: 'linkbtn', onclick: () => wkOpen(wkResolve(RX.wkPage && RX.wkPage.path, href)) }, lab));
      else if (/^https?:\/\//.test(href)) out.push(h('a', { href, target: '_blank', rel: 'noopener noreferrer' }, lab));
      else out.push(lab);
    }
    last = m.index + t.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
function wkResolve(from, href) {
  const parts = (from || '').split('/').slice(0, -1);
  href.split('/').forEach(p => { if (p === '..') parts.pop(); else if (p !== '.') parts.push(p); });
  return parts.join('/');
}
function wkMarkdown(md) {
  const lines = String(md || '').split('\n'), out = [];
  let i = 0;
  while (i < lines.length) {
    const ln = lines[i];
    if (!ln.trim()) { i++; continue; }
    if (/^```/.test(ln)) { const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++; out.push(h('pre', { class: 'wk-pre' }, buf.join('\n'))); continue; }
    const hd = /^(#{1,4})\s+(.*)$/.exec(ln);
    if (hd) { out.push(h('h' + Math.min(6, hd[1].length + 2), { class: 'wk-h' }, wkInline(hd[2]))); i++; continue; }
    if (/^\|/.test(ln)) {
      const rows = []; while (i < lines.length && /^\|/.test(lines[i])) rows.push(lines[i++]);
      const cells = r => r.replace(/^\||\|$/g, '').split('|').map(c => c.trim());
      const body = rows.filter((r, k) => !(k === 1 && /^\|?\s*:?-{2,}/.test(r)));
      out.push(h('table', { class: 'wk-table' }, body.map((r, k) => h('tr', null, cells(r).map(c => h(k === 0 && rows.length > 1 && /^\|?\s*:?-{2,}/.test(rows[1]) ? 'th' : 'td', null, wkInline(c)))))));
      continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(ln)) {
      const ordered = /^\s*\d+\./.test(ln), items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ''));
      out.push(h(ordered ? 'ol' : 'ul', { class: 'wk-list' }, items.map(t => h('li', null, wkInline(t)))));
      continue;
    }
    const buf = []; while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\||```|\s*([-*]|\d+\.)\s)/.test(lines[i])) buf.push(lines[i++]);
    out.push(h('p', null, wkInline(buf.join(' '))));
  }
  return h('div', { class: 'wk-md' }, out);
}
/* ---- one page */
async function wkOpen(path) {
  try { const d = await apiGet('/api/wiki/page?path=' + encodeURIComponent(path)); RX.wkPage = Object.assign(d, { path }); renderPage(true); window.scrollTo(0, 0); }
  catch (e) { toast('Could not open ' + path + ': ' + e.message); }
}
function wkShowSource(id) {
  const P = RX.wkPage && RX.wkPage.page, s = P && P.sources.find(x => x.id === id);
  const node = IX.node && IX.node.get(id);
  if (node && node.loc && node.loc.path) return rxShowLines(node.repo || 'paper', node.loc);
  toast(id + (s && s.name ? ' · ' + s.name : '') + (s && s.now !== 'same' ? ' (' + s.now + ' since this page was written)' : ''));
}
function wkPageView(D) {
  const P = D.page, pend = D.pending, root = doc();
  root.classList.add('wide');
  root.append(h('div', { class: 'btnrow' }, h('button', { class: 'linkbtn', onclick: () => { RX.wkPage = null; renderPage(true); } }, '← All wiki pages')));
  const title = (P && P.meta.title) || (pend && pend.title) || D.path;
  root.append(h('h1', { class: 'ptitle' }, title), h('div', { class: 'muted small mono' }, D.path));
  if (pend) {
    const why = pend.remove ? 'Claude proposes removing this page.' : (pend.problems && pend.problems.length ? 'Lemmata found problems: ' + pend.problems.join('; ') : 'Claim and decision pages wait for you.');
    root.append(h('div', { class: 'flag wk-pend', role: 'status' }, h('b', null, 'Waiting for you. '), why,
      READONLY ? null : h('span', { class: 'btnrow' }, h('button', { class: 'btn sm primary', onclick: () => wkPost({ action: 'confirm', path: D.path }, 'Confirmed.') }, pend.remove ? 'Remove it' : 'Confirm'),
        h('button', { class: 'btn sm', onclick: () => wkPost({ action: 'reject', path: D.path }, 'Rejected; the page stays as it was.') }, 'Reject'))));
    if (!pend.remove) root.append(h('section', { class: 'dsec' }, h('h3', null, P ? 'Proposed new text' : 'Proposed page'), wkMarkdown(pend.body)));
  }
  if (P) {
    const st = WK_STATE[P.state] || WK_STATE.confirmed;
    root.append(h('div', { class: 'btnrow' }, plainChip(st[0], st[1], st[2]), h('span', { class: 'muted small' },
      (P.meta.written_by ? 'Written by ' + P.meta.written_by : '') + (P.meta.written_at ? ' ' + absTime(P.meta.written_at) : '') + (P.meta.confirmed_by ? ' · checked by ' + P.meta.confirmed_by : '')),
      P.state === 'auto' && !READONLY ? h('button', { class: 'btn sm', onclick: () => wkPost({ action: 'seen', path: D.path }, 'Marked as checked.') }, 'Looks right') : null,
      READONLY ? null : h('button', { class: 'btn sm', onclick: () => { RX.wkEdit = D.path; renderPage(true); } }, 'Edit')));
    if (P.state === 'stale') root.append(h('div', { class: 'flag', role: 'status' }, h('b', null, 'Stale: '), 'these sources changed since the page was written: ', (P.changed.concat(P.missing)).join(', '), '. Update wiki rewrites it.'));
    if (RX.wkEdit === D.path) {
      const ta = h('textarea', { class: 'wk-edit', rows: '24' }); ta.value = P.body;
      root.append(ta, h('div', { class: 'btnrow' }, h('button', { class: 'btn sm primary', onclick: async () => { RX.wkEdit = null; await wkPost({ action: 'edit', path: D.path, body: ta.value }, 'Saved as your text.'); } }, 'Save'),
        h('button', { class: 'btn sm', onclick: () => { RX.wkEdit = null; renderPage(true); } }, 'Cancel')));
    } else root.append(h('section', { class: 'dsec' }, wkMarkdown(P.body)));
    root.append(rxSection('Sources', P.sources.length, null, h('table', { class: 'wk-table' }, P.sources.map(s => h('tr', null,
      h('td', null, h('button', { class: 'linkbtn mono small', onclick: () => wkShowSource(s.id) }, s.id)), h('td', { class: 'muted small' }, s.name || ''),
      h('td', null, s.now === 'same' ? '' : plainChip('!', s.now, 'look')))))));
  }
  if (D.history && D.history.length) root.append(rxSection('History', D.history.length, null, h('ul', { class: 'wk-list small' }, D.history.map(x => h('li', null, absTime(x.at) + ' · ' + x.message)))));
  return root;
}
/* ---- the list */
function wkLocations(D) {
  const L = D.locations || [];
  const help = rxHelp('wk-loc', 'Folders besides GitHub that the wiki reads: a NAS share, the GPU server, a local folder, as the hub machine sees them. They are added on the hub machine only, with `lemmata hub location add <project> --id nas --path /Volumes/...` (or --remote host:/folder to copy over ssh). Big files are fingerprinted by size and time, never read; nothing is ever written there.');
  return rxSection('Where your research lives', L.length, help,
    L.length ? h('ul', { class: 'wk-list small' }, L.map(l => h('li', null, h('b', null, l.id), ' · ' + l.role + ' · ', h('span', { class: 'mono' }, l.path || l.remote), ' · ' + l.files + ' files', l.note ? ' · ' + l.note : ''))) :
      h('p', { class: 'muted small' }, 'Only the GitHub code and paper so far. Add the NAS or GPU-server folders where results and logs live (see ?).'),
    (D.warnings || []).map(w => h('div', { class: 'rx-warn small' }, w.location + ': ' + w.message)));
}
function pageWiki() {
  const nr = rxNotReady('Research wiki'); if (nr) return nr;
  S.outline = [];
  if (RX.wiki === undefined || RX.wiki === null) { wkLoad().then(() => { const t = S.tabs[S.active]; if (t && t.k === 'wiki') { renderPage(true); renderLeft(); } }); return doc(h('h1', { class: 'ptitle' }, 'Research wiki'), h('p', { class: 'muted' }, 'Reading the wiki…')); }
  const D = RX.wiki;
  if (D.error) return doc(h('h1', { class: 'ptitle' }, 'Research wiki'), emptyState('!', 'Not available', D.error, [h('button', { class: 'btn', onclick: async () => { RX.wiki = null; await wkLoad(true); renderPage(true); } }, 'Try again')]));
  if (RX.wkPage) return wkPageView(RX.wkPage);
  const c = D.counts;
  const ans = !D.built ? ['Not built yet. Lemmata tracks ', rxB(c.sources), ' sources your Claude can write it from.'] :
    [rxB(c.pages), ' pages. ', c.stale ? [rxB(c.stale), ' stale, '] : 'None stale, ', rxB(c.pending), ' waiting for you, ', rxB(c.unseen), ' changed and not checked yet.'];
  const root = doc(rxPageHead('What does Lemmata know about my research?', ans), rxBehindNote());
  root.classList.add('wide');
  if (!READONLY) {
    const run = agRun('wiki', {}, D.built ? 'Update wiki' : 'Build the wiki');
    root.append(h('div', { class: 'btnrow' }, run || h('span', { class: 'muted small' }, 'Claude is not available here: add Claude Code on the hub machine, or your own API key under Account.'),
      h('span', { class: 'muted small' }, D.built ? (c.queue ? c.stale + ' stale page' + (c.stale === 1 ? '' : 's') + ' and ' + c.candidates + ' uncited source' + (c.candidates === 1 ? '' : 's') + ' to look at. ' : 'Nothing has changed since the last update. ') + 'Also runs each night on the hub.' :
        'Your own Claude reads the code, paper, runs and folders and writes the pages; Lemmata checks every citation and quote.')));
  }
  if (D.pending.length) {
    root.append(rxSection('Waiting for you', D.pending.length, null,
      h('div', { class: 'btnrow' }, READONLY ? null : h('button', { class: 'btn sm', onclick: () => wkPost({ action: 'confirm_all' }, 'All confirmed.') }, 'Confirm all')),
      h('ul', { class: 'wk-list' }, D.pending.map(p => h('li', null, h('button', { class: 'linkbtn', onclick: () => wkOpen(p.path) }, p.title || p.path), h('span', { class: 'muted small' }, ' · ' + (p.remove ? 'remove' : (p.problems && p.problems.length ? p.problems[0] : WK_TYPE[p.type] || p.type))))))));
  }
  const by = {};
  D.pages.forEach(p => { (by[p.type] = by[p.type] || []).push(p); });
  Object.keys(WK_TYPE).forEach(t => {
    const rows = by[t]; if (!rows) return;
    root.append(rxSection(WK_TYPE[t], rows.length, null, h('table', { class: 'wk-table wk-pages' }, rows.map(p => {
      const st = WK_STATE[p.state] || WK_STATE.confirmed;
      return h('tr', null, h('td', null, h('button', { class: 'linkbtn', onclick: () => wkOpen(p.path) }, p.title)), h('td', { class: 'muted small' }, p.summary),
        h('td', null, plainChip(st[0], st[1], st[2]), p.pending ? plainChip('…', 'Proposal waits', 'look') : null));
    }))));
  });
  if (D.built && c.unseen && !READONLY) root.append(h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => wkPost({ action: 'seen' }, 'All changed pages marked as checked.') }, 'Mark all changed pages as checked')));
  root.append(wkLocations(D));
  if (D.history && D.history.length) root.append(rxSection('Recent changes', D.history.length, null, h('ul', { class: 'wk-list small' }, D.history.map(x => h('li', null, absTime(x.at) + ' · ' + x.message)))));
  return root;
}
RX_PAGES.wiki = pageWiki;
RX_TABS.wiki = ['▤', 'Research wiki'];
RX_Q.wiki = 'What does Lemmata know about my research?';
RX_SHORT.wiki = 'Wiki';
const wkBaseLoad = rxLoad;
rxLoad = async function () { await wkBaseLoad(); if (!READONLY && RX.loaded && !RX.error) await wkLoad(true); };      // eslint-disable-line no-func-assign

/* ---- S60: the wiki is the ground. Home, Thesis and Setup read the claims and the project map from wiki pages; this adds
   where each comes from, and the way to bring a confirmed map into the wiki. The page list above stays as the wiki's browser. */
function wkGround() { return RX.wiki && !RX.wiki.error ? RX.wiki.ground || null : null; }
function wkGroundBanner() {
  const G = wkGround(); if (!G || READONLY) return null;
  if (G.map_from_wiki) return h('div', { class: 'flag wk-ground', role: 'note' }, h('b', null, 'From your research wiki. '),
    G.claim_pages + ' claim page' + (G.claim_pages === 1 ? '' : 's') + ' and ' + G.experiment_pages + ' experiment page' + (G.experiment_pages === 1 ? '' : 's') + ' make this page. Change a claim or an experiment in its wiki page; this page follows. ',
    h('button', { class: 'linkbtn', onclick: () => { RX.wkPage = null; openTab('wiki'); } }, 'Open the wiki'));
  if (G.can_migrate) return h('div', { class: 'flag wk-ground', role: 'note' }, h('b', null, 'Not in the wiki yet. '), 'Your confirmed project map can become the wiki’s overview, claim and experiment pages; from then on this page reads them. ',
    h('button', { class: 'btn sm', onclick: () => wkPost({ action: 'migrate' }, 'Your confirmed map is now in the wiki.').then(() => rxRefresh()) }, 'Bring the map into the wiki'));
  if (G.active) return h('div', { class: 'flag wk-ground', role: 'note' }, h('b', null, 'Wiki pages wait. '), 'The wiki has experiment pages; confirm its claim pages and this page will read them. ',
    h('button', { class: 'linkbtn', onclick: () => openTab('wiki') }, 'Open the wiki'));
  return null;
}
function wkKnowsCard() {
  const D = RX.wiki; if (!D || D.error || READONLY) return null;
  const c = D.counts, ov = D.pages.find(p => p.type === 'overview');
  return h('section', { class: 'dsec wk-knows' }, h('h3', null, 'What Lemmata knows about this research', h('span', { class: 'hm-n' }, String(c.pages))),
    ov ? h('p', null, h('button', { class: 'linkbtn', onclick: () => wkOpen(ov.path).then(() => openTab('wiki')) }, ov.title), ov.summary ? ' · ' + ov.summary : '') : h('p', { class: 'muted small' }, D.built ? 'No overview page yet.' : 'Not built yet: your own Claude writes it from the code, paper, runs and folders.'),
    h('p', { class: 'small' }, rxB(c.pending), ' waiting for you · ', rxB(c.stale), ' stale · ', rxB(c.unseen), ' changed, not checked · ',
      h('button', { class: 'linkbtn', onclick: () => { RX.wkPage = null; openTab('wiki'); } }, 'All wiki pages')),
    h('div', { class: 'btnrow' }, agRun('wiki', {}, D.built ? 'Update wiki' : 'Build the wiki')), wkGroundBanner());
}
(function () {
  const after = (el, node) => { if (el && node) { const head = el.querySelector('.pghead') || el.firstChild; if (head && head.nextSibling) el.insertBefore(node, head.nextSibling); else el.append(node); } return el; };
  const home = RX_PAGES.digest, thesis = RX_PAGES.experiments, setup = RX_PAGES.setup;
  RX_PAGES.digest = () => after(home(), wkKnowsCard());
  RX_PAGES.experiments = () => after(thesis(), wkGroundBanner());
  RX_PAGES.setup = () => after(setup(), wkGroundBanner());
  const card = rxClaimCard;
  rxClaimCard = function (c) {      // eslint-disable-line no-func-assign
    const el = card(c);
    if (c && c.wiki) el.append(h('div', { class: 'wk-from small' }, h('button', { class: 'linkbtn', onclick: () => wkOpen(c.wiki).then(() => openTab('wiki')) }, 'Wiki page ↗'), h('span', { class: 'muted' }, ' ' + c.wiki)));
    return el;
  };
})();
