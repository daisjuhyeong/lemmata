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
  if (r) { RX.wiki = r; const open = RX.wkPage && RX.wkPage.path; RX.wkPage = null; renderPage(true); renderLeft(); if (open && body.path && (body.action === 'edit' || body.action === 'seen')) await wkOpen(open); else wkPanelRender(); }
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
/* S60-02 (founder, 2026-12-15: "having a separate wiki page doesn't match what Lemmata does; the background should be wiki-based"):
   a wiki page never gets its own sidebar page. It opens in a side panel from wherever it is named (Home, a claim, Thesis, Setup). */
async function wkOpen(path) {
  try { const d = await apiGet('/api/wiki/page?path=' + encodeURIComponent(path)); RX.wkPage = Object.assign(d, { path }); RX.wkEdit = null; wkPanelRender(); }
  catch (e) { toast('Could not open ' + path + ': ' + e.message); }
}
function wkPanelClose() { RX.wkPage = null; RX.wkEdit = null; wkPanelRender(); }
function wkPanelRender() {
  let pn = document.getElementById('wk-panel');
  if (!RX.wkPage) { if (pn) pn.remove(); return; }
  if (!pn) { pn = h('aside', { id: 'wk-panel', class: 'wk-panel', role: 'dialog', 'aria-label': 'Research page' }); document.body.append(pn); pn.addEventListener('keydown', e => { if (e.key === 'Escape') wkPanelClose(); }); }
  clear(pn); pn.append(wkPageView(RX.wkPage)); pn.scrollTop = 0;
  const b = pn.querySelector('.wk-close'); if (b) b.focus();
}
function wkShowSource(id) {
  const P = RX.wkPage && RX.wkPage.page, s = P && P.sources.find(x => x.id === id);
  const node = IX.node && IX.node.get(id);
  if (node && node.loc && node.loc.path) return rxShowLines(node.repo || 'paper', node.loc);
  toast(id + (s && s.name ? ' · ' + s.name : '') + (s && s.now !== 'same' ? ' (' + s.now + ' since this page was written)' : ''));
}
function wkPageView(D) {
  const P = D.page, pend = D.pending, root = h('div', { class: 'wk-panel-in' });
  root.append(h('div', { class: 'btnrow wk-panel-top' }, h('span', { class: 'muted small' }, 'From your research wiki'), h('button', { class: 'btn sm wk-close', onclick: wkPanelClose, 'aria-label': 'Close' }, 'Close ✕')));
  const title = (P && P.meta.title) || (pend && pend.title) || D.path;
  root.append(h('h2', { class: 'ptitle' }, title), h('div', { class: 'muted small mono' }, D.path));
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
      READONLY ? null : h('button', { class: 'btn sm', onclick: () => { RX.wkEdit = D.path; wkPanelRender(); } }, 'Edit')));
    if (P.state === 'stale') root.append(h('div', { class: 'flag', role: 'status' }, h('b', null, 'Stale: '), 'these sources changed since the page was written: ', (P.changed.concat(P.missing)).join(', '), '. Update wiki rewrites it.'));
    if (RX.wkEdit === D.path) {
      const ta = h('textarea', { class: 'wk-edit', rows: '24' }); ta.value = P.body;
      root.append(ta, h('div', { class: 'btnrow' }, h('button', { class: 'btn sm primary', onclick: async () => { RX.wkEdit = null; await wkPost({ action: 'edit', path: D.path, body: ta.value }, 'Saved as your text.'); } }, 'Save'),
        h('button', { class: 'btn sm', onclick: () => { RX.wkEdit = null; wkPanelRender(); } }, 'Cancel')));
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
RX_PAGES.wiki = () => RX_PAGES.digest();      // an old saved tab lands on Home: the wiki has no page of its own
RX_TABS.wiki = ['▤', 'Home'];
RX_Q.wiki = 'What does Lemmata know about my research?';
RX_SHORT.wiki = 'Wiki';
const wkBaseLoad = rxLoad;
rxLoad = async function () { await wkBaseLoad(); if (!READONLY && RX.loaded && !RX.error) await wkLoad(true); };      // eslint-disable-line no-func-assign

/* ---- S60: the wiki is the ground. Home, Thesis and Setup read the claims and the project map from wiki pages; this adds
   where each comes from, and the way to bring a confirmed map into the wiki. Pages open in the side panel. */
function wkGround() { return RX.wiki && !RX.wiki.error ? RX.wiki.ground || null : null; }
function wkOpenOverview() { const D = RX.wiki, ov = D && D.pages && D.pages.find(p => p.type === 'overview'); if (ov) wkOpen(ov.path); else toast('No overview page yet: press Update wiki on Home.'); }
function wkGroundBanner() {
  const G = wkGround(); if (!G || READONLY) return null;
  if (G.map_from_wiki) return h('div', { class: 'flag wk-ground', role: 'note' }, h('b', null, 'From your research wiki. '),
    G.claim_pages + ' claim page' + (G.claim_pages === 1 ? '' : 's') + ' and ' + G.experiment_pages + ' experiment page' + (G.experiment_pages === 1 ? '' : 's') + ' make this page. Open a claim to see or change its page; this page follows. ');
  if (G.can_migrate) return h('div', { class: 'flag wk-ground', role: 'note' }, h('b', null, 'Not in the wiki yet. '), 'Your confirmed project map can become the overview, claim and experiment pages; from then on this page reads them. ',
    h('button', { class: 'btn sm', onclick: () => wkPost({ action: 'migrate' }, 'Your confirmed map is now in the wiki.').then(() => rxRefresh()) }, 'Bring the map into the wiki'));
  if (G.active) return h('div', { class: 'flag wk-ground', role: 'note' }, h('b', null, 'Claims wait for you. '), 'Confirm the claim pages under “Waiting for you” on Home and this page will read them. ',
    h('button', { class: 'linkbtn', onclick: () => openTab('digest') }, 'Go to Home'));
  return null;
}
/* S72 (founder, 2026-12-21): "upload a markdown file to Lemmata, it reads it, organizes it and updates the project, and the
   LLM-wiki as well". Notes are kept as files on the hub; your Claude reads new and changed ones on the next wiki run and
   folds them into the claim, experiment, decision, method and dataset pages they are about (claims and decisions wait for you). */
const WK_NOTE_STATE = { new: ['Not read yet', 'look'], changed: ['Changed, not read yet', 'look'], waiting: ['A page waits for you', 'look'], read: ['In the wiki', 'fine'] };
async function wkAddNotes(files) {
  const list = Array.from(files || []).filter(f => /\.(md|markdown|txt|csv)$/i.test(f.name));
  if (!list.length) { toast('Pick Markdown files (.md, .markdown or .txt) or a table (.csv).'); return; }
  let ok = 0, last = null;
  for (const f of list) {
    if (f.size > 1024 * 1024) { toast(f.name + ' is over 1 MB; split it into several files.'); continue; }
    const text = await f.text();
    const r = await rxPost('/api/wiki/notes', { action: 'add', name: f.name, text }, null);
    if (r) { ok++; last = r; }
  }
  if (last) { RX.wiki = last; if (typeof atLoad === 'function') await atLoad(); renderPage(true); renderLeft(); }
  if (ok) toast(ok === 1 ? 'Note added. Claude reads it on the next wiki update.' : ok + ' notes added. Claude reads them on the next wiki update.');
}
function wkNotesBox(D) {
  const N = D.notes || [], unread = N.filter(n => n.state === 'new' || n.state === 'changed').length;
  const help = rxHelp('wk-notes', 'Drop Markdown notes here: meeting notes, ideas, a summary of a paper, an exported Notion page. Lemmata keeps each file on your hub (replacing a file with the same name). When the wiki updates (the button, or each night), your own Claude reads every new or changed note and works it into the pages it is about: a result or open issue into that claim or experiment, a choice and its reason into a decision page. Claim and decision pages still wait for you. Where a note disagrees with the paper, code or results, the page says both; it does not pick one.');
  const input = h('input', { type: 'file', accept: '.md,.markdown,.txt,.csv,text/markdown,text/plain,text/csv', multiple: 'multiple', class: 'wk-note-input', style: 'display:none', onchange: ev => { wkAddNotes(ev.target.files); ev.target.value = ''; } });
  const drop = h('div', { class: 'wk-drop', tabindex: '0', role: 'button', 'aria-label': 'Add Markdown notes',
    onclick: () => input.click(), onkeydown: ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); input.click(); } },
    ondragover: ev => { ev.preventDefault(); ev.currentTarget.classList.add('over'); }, ondragleave: ev => ev.currentTarget.classList.remove('over'),
    ondrop: ev => { ev.preventDefault(); ev.currentTarget.classList.remove('over'); wkAddNotes(ev.dataTransfer.files); } },
    h('b', null, 'Drop .md or .csv files here'), h('span', { class: 'muted small' }, ' or click to pick them'), input);
  const rows = N.map(n => {
    const st = WK_NOTE_STATE[n.state] || WK_NOTE_STATE.new;
    return h('tr', null, h('td', null, h('b', null, n.title), h('div', { class: 'muted small mono' }, n.file + (n.updated_at ? ' · ' + absTime(n.updated_at) : ''))),
      h('td', { class: 'small' }, n.pages.length ? n.pages.map((p, i) => [i ? ', ' : '', h('button', { class: 'linkbtn', onclick: () => wkOpen(p.path) }, p.title), p.waiting ? h('span', { class: 'muted' }, ' (waits for you)') : null]) : h('span', { class: 'muted' }, '—')),
      h('td', null, plainChip('', st[0], st[1])),
      h('td', null, h('button', { class: 'linkbtn small', title: 'Remove this note; the pages built on it are rewritten on the next update', onclick: async () => {
        const r = await rxPost('/api/wiki/notes', { action: 'remove', name: n.file }, 'Note removed. The pages that cited it are rewritten on the next update.');
        if (r) { RX.wiki = r; renderPage(true); renderLeft(); }
      } }, 'Remove')));
  });
  return rxSection('Your notes', N.length || null, help, drop,
    N.length ? h('table', { class: 'wk-table wk-notes' }, h('tr', null, h('th', null, 'Note'), h('th', null, 'Pages it feeds'), h('th', null, ''), h('th', null, '')), rows) : null,
    unread ? h('div', { class: 'btnrow' }, agRun('wiki', {}, 'Read ' + (unread === 1 ? 'this note' : 'these ' + unread + ' notes') + ' now'),
      h('span', { class: 'muted small' }, unread + ' not read yet · otherwise tonight\'s update reads ' + (unread === 1 ? 'it' : 'them'))) : null);
}
/* Home: what this research is, what waits for you, what changed, and every page (folded) */
function wkKnowsCard() {
  const D = RX.wiki; if (!D || D.error || READONLY) return null;
  const c = D.counts, ov = D.pages.find(p => p.type === 'overview');
  const open = p => h('button', { class: 'linkbtn', onclick: () => wkOpen(p.path) }, p.title || p.path);
  const sec = h('section', { class: 'dsec wk-knows' }, h('h3', null, 'What this research is'),
    ov ? h('p', null, open(ov), ov.summary ? ' · ' + ov.summary : '') : h('p', { class: 'muted small' }, D.built ? 'No overview page yet.' : 'Lemmata has not read this research yet. Your own Claude reads the code, paper, runs and folders; Lemmata checks every citation and quote.'),
    h('div', { class: 'btnrow' }, agRun('wiki', {}, D.built ? 'Update wiki' : 'Read my research'),
      h('span', { class: 'muted small' }, D.built ? c.pages + ' pages · ' + c.stale + ' stale · ' + c.unseen + ' changed, not checked' + (c.unlinked ? ' · ' + c.unlinked + ' experiment page' + (c.unlinked === 1 ? '' : 's') + ' not linked to result files yet' : '') + ' · also updates each night' : '')));
  if (D.pending.length) sec.append(h('h4', null, 'Waiting for you ', h('span', { class: 'hm-n' }, String(D.pending.length))),
    h('ul', { class: 'wk-list' }, D.pending.map(p => h('li', null, open(p), h('span', { class: 'muted small' }, ' · ' + (p.remove ? 'remove' : (p.problems && p.problems.length ? p.problems[0] : WK_TYPE[p.type] || p.type)))))),
    h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => wkPost({ action: 'confirm_all' }, 'All confirmed.') }, 'Confirm all')));
  sec.append(wkNotesBox(D));
  if (D.history && D.history.length) sec.append(h('h4', null, 'What changed'), h('ul', { class: 'wk-list small' }, D.history.slice(0, 5).map(x => h('li', null, absTime(x.at) + ' · ' + x.message))));
  if (D.pages.length) {
    const by = {}; D.pages.forEach(p => { (by[p.type] = by[p.type] || []).push(p); });
    const all = h('details', { class: 'wk-all' }, h('summary', null, 'Every page Lemmata keeps (' + D.pages.length + ')'),
      Object.keys(WK_TYPE).filter(t => by[t]).map(t => h('div', null, h('h4', null, WK_TYPE[t]), h('table', { class: 'wk-table wk-pages' }, by[t].map(p => {
        const st = WK_STATE[p.state] || WK_STATE.confirmed;
        return h('tr', null, h('td', null, open(p)), h('td', { class: 'muted small' }, p.summary), h('td', null, plainChip(st[0], st[1], st[2]), p.pending ? plainChip('…', 'Proposal waits', 'look') : null));
      })))),
      c.unseen ? h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => wkPost({ action: 'seen' }, 'All changed pages marked as checked.') }, 'Mark all changed pages as checked')) : null,
      wkLocations(D));
    sec.append(all);
  } else sec.append(wkLocations(D));
  const G = wkGround(); if (G && (G.map_from_wiki || G.can_migrate)) sec.append(wkGroundBanner());
  return sec;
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
    if (c && c.wiki) el.append(h('div', { class: 'wk-from small' }, h('button', { class: 'linkbtn', onclick: () => wkOpen(c.wiki) }, 'Open its page ↗'), h('span', { class: 'muted' }, ' ' + c.wiki)));
    return el;
  };
})();
