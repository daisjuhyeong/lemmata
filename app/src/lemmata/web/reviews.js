/* S49: Reviews. Paste a reviewer's review and work out how each point folds into the paper; and the soundness checklist on
   the paper's core claims and formulas (contradictions, notation, flow). Loaded after research.js and uses its helpers.
   ADR-016: rules split and match; Claude (your own, ADR-015) only proposes; you accept, change or dismiss each point, and a
   reply draft counts only after you confirm it. Everything here comes from /api/reviews. No inline scripts, no innerHTML. */
'use strict';
const RV_PART_SHORT = { weakness: 'W', question: 'Q', limitation: 'L', strength: 'S', summary: '', other: '' };
const RV_ACT_CLS = { revise: 'look', experiment: 'look', clarify: 'plain', disagree: 'fix', none: 'ign' };
const RV_ITEM_GLYPH = { done: ['ok', 'checked'], open: ['err', 'to look at'], unread: ['warn', 'not read yet'] };
async function rvLoad(force) {
  if (READONLY) { RX.reviews = { error: 'Reviews are not in snapshots.' }; return; }
  if (RX.reviews && !force) return;
  try { RX.reviews = await apiGet('/api/reviews'); }
  catch (e) { RX.reviews = { error: e.status === 404 || e.status === 501 ? 'This hub does not have the Reviews page yet.' : e.message }; }
}
async function rvPost(path, body, okMsg) {
  const r = await rxPost(path, body, okMsg);
  if (r) { RX.reviews = r; try { RX.tasks = await apiGet('/api/tasks'); RX.todo = await apiGet('/api/todo').catch(() => RX.todo); } catch (e) { /* the old lists stay */ } renderPage(true); renderLeft(); }
  return r;
}
function rvWhere(ws) {
  return (ws || []).filter(w => w && w.path).map(w => h('span', { class: 'rv2-q' }, rxWhere(w), w.quote ? h('q', null, trunc(w.quote, 90)) : null));
}
function rvTouches(p) {
  const t = (p.targets || []).map(x => { const n = IX.node && IX.node.get(x.node_id), loc = n && n.loc; return loc && loc.path ? h('button', { class: 'linkbtn', title: 'Show these lines of the paper', onclick: () => rxShowLines(n.repo || 'paper', loc) }, x.name) : rxNodeBtn(x.node_id, x.name); }), c = (p.claims || []).map(x => h('button', { class: 'linkbtn', onclick: () => rxOpenTarget({ view: 'claims', sel: x.id }) }, x.label));
  if (!t.length && !c.length) return h('div', { class: 'rv2-touch muted small' }, 'Lemmata could not tell what this point is about.');
  return h('div', { class: 'rv2-touch small' }, h('span', { class: 'muted' }, 'Touches '), [].concat(t, c).map((b, i) => [i ? ', ' : '', b]));
}
function rvPoint(D, p) {
  const P = p.proposal, open = p.state === 'open', acc = p.state === 'accepted';
  const label = (RV_PART_SHORT[p.part] || '') + p.n;
  const head = h('div', { class: 'rv2-ph' }, h('span', { class: 'rv2-n' }, label),
    p.kind ? plainChip('', D.kinds[p.kind] || p.kind, 'plain') : null,
    acc && p.action ? plainChip('', D.actions[p.action] || p.action, RV_ACT_CLS[p.action] || 'plain') : null,
    h('span', { class: 'grow' }),
    p.done ? plainChip('✓', p.state === 'dismissed' ? 'Dismissed' : 'Done', 'fine') : acc ? plainChip('', p.task_state === 'open' ? 'Task open' : 'Accepted', 'look') : null);
  const kids = [head, h('p', { class: 'rv2-text' }, p.text), rvTouches(p),
    (p.lines || []).length && !(P && open) ? h('div', { class: 'rv2-wh rv2-near' }, h('span', { class: 'muted small' }, 'Closest lines in the paper (shared words, not a reading)'), rvWhere(p.lines)) : null];
  if (P && open) {
    kids.push(h('div', { class: 'rv2-prop' }, h('div', { class: 'rv2-ph' }, h('span', { class: 'tag' }, 'Claude suggests'), h('b', null, D.actions[P.action] || P.action), h('span', { class: 'muted small' }, ' · ' + (D.kinds[P.kind] || P.kind))),
      P.why ? h('p', { class: 'small' }, P.why) : null, P.where && P.where.length ? h('div', { class: 'rv2-wh' }, rvWhere(P.where)) : null,
      P.reply ? h('div', { class: 'rv2-draft' }, h('span', { class: 'muted small' }, 'Reply draft (yours to rewrite)'), h('p', null, P.reply)) : null));
  }
  if (!READONLY && open) {
    kids.push(h('div', { class: 'btnrow' },
      P ? h('button', { class: 'btn sm primary', onclick: ev => { ev.currentTarget.disabled = true; rvPost('/api/reviews/point', { id: p.id, use_proposal: true }, 'Accepted. It is a task now.'); } }, 'Accept as suggested') : null,
      rvActionSelect(D, p, 'Accept as…'),
      h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/point', { id: p.id, state: 'dismissed' }) }, 'Nothing to do')));
  }
  if (!READONLY && acc) {
    const ta = h('textarea', { class: 'rx-ta rv2-reply', rows: '3', 'aria-label': 'Your reply to ' + label, placeholder: 'Your reply to the reviewer for ' + label + '. Only a reply you confirm goes into the rebuttal draft.' }, p.reply || '');
    kids.push(h('div', { class: 'rv2-acc' }, h('div', { class: 'btnrow' }, h('span', { class: 'muted small' }, 'What to do'), rvActionSelect(D, p), h('span', { class: 'grow' }),
      p.task ? h('button', { class: 'linkbtn small', onclick: () => openTab('tasks') }, 'Task ' + p.task + (p.task_state ? ' (' + p.task_state + ')' : '')) : null,
      h('button', { class: 'linkbtn small', onclick: () => rvPost('/api/reviews/point', { id: p.id, state: 'open' }) }, 'Undo')),
    p.action && p.action !== 'none' ? [ta, h('div', { class: 'btnrow' },
      p.reply_ok ? plainChip('✓', 'Reply confirmed', 'fine') : p.reply ? plainChip('', 'Draft, not confirmed', 'look') : null, h('span', { class: 'grow' }),
      h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/point', { id: p.id, reply: ta.value }, 'Saved as a draft.') }, 'Save draft'),
      h('button', { class: 'btn sm primary', onclick: () => rvPost('/api/reviews/point', { id: p.id, reply: ta.value, reply_ok: true }, 'Confirmed. It is in the rebuttal draft.') }, p.reply_ok ? 'Confirm again' : 'I have read it: confirm'))] : null));
  }
  if (!READONLY && p.state === 'dismissed' && p.part !== 'summary' && p.part !== 'strength') kids.push(h('div', { class: 'btnrow' }, h('button', { class: 'linkbtn small', onclick: () => rvPost('/api/reviews/point', { id: p.id, state: 'open' }) }, 'Reopen')));
  return h('div', { class: 'rv2-pt card' + (p.done ? ' done' : '') + (open ? ' open' : ''), id: 'rv-' + p.id }, kids);
}
function rvActionSelect(D, p, first) {
  const s = h('select', { class: 'rv2-sel', 'aria-label': 'What to do about ' + p.id },
    first ? h('option', { value: '' }, first) : null, Object.keys(D.actions).map(k => h('option', { value: k, selected: !first && p.action === k ? '' : null }, D.actions[k])));
  s.addEventListener('change', () => { if (s.value) rvPost('/api/reviews/point', first ? { id: p.id, state: 'accepted', action: s.value } : { id: p.id, action: s.value }); });
  return s;
}
function rvReview(D, r) {
  const c = r.counts, meta = Object.keys(r.meta || {}).map(k => h('span', { class: 'tag', title: k }, k + ': ' + r.meta[k]));
  const hideDone = RX.rvHideDone !== false, pts = r.points.filter(p => !(hideDone && p.done)), hidden = r.points.length - pts.length;
  return h('section', { class: 'dsec rv2-rev' }, h('h3', null, r.reviewer, h('span', { class: 'hm-n' }, c.open + ' open'), meta,
    h('span', { class: 'grow' }), READONLY ? null : h('button', { class: 'linkbtn small', title: 'Remove this review and its points (their tasks stay)', onclick: () => rvPost('/api/reviews/remove', { id: r.id }, 'Removed.') }, 'Remove')),
  h('p', { class: 'muted small' }, c.points + ' points · ' + c.accepted + ' accepted · ' + c.replies + ' of ' + c.to_reply + ' replies confirmed · pasted ' + dmon(r.created)),
  pts.map(p => rvPoint(D, p)),
  hidden ? h('button', { class: 'linkbtn small', onclick: () => { RX.rvHideDone = false; renderPage(true); } }, 'Show ' + hidden + ' done or dismissed') : null);
}
function rvPaste() {
  const ta = h('textarea', { rows: '8', class: 'rx-ta', id: 'rv-text', 'aria-label': 'The review', placeholder: 'Paste a review as the reviewer wrote it, headings included, e.g.\nWeaknesses:\n1. Eq. (3) uses x for two things.\n2. Section 4 claims more than Table 2 shows.\nQuestions:\n- How is the threshold chosen?\nRating: 4' });
  const who = h('input', { type: 'text', id: 'rv-who', 'aria-label': 'Who wrote it', placeholder: 'Who wrote it, e.g. Reviewer 2 (or Advisor)' });
  return h('div', { class: 'card rv2-paste' }, ta, h('div', { class: 'btnrow' }, who, h('button', { class: 'btn primary', id: 'rv-add', onclick: async ev => {
    if (!ta.value.trim()) return;
    ev.currentTarget.disabled = true;
    const btn = ev.currentTarget;
    RX.rvPasteOpen = false;
    const r = await rvPost('/api/reviews', { text: ta.value, reviewer: who.value.trim() || null }, 'Split into points.');
    if (!r) btn.disabled = false;
  } }, 'Split into points')), h('p', { class: 'muted small' }, 'Lemmata splits it by heading and bullet and finds the sections, equations, tables and claims each point names. Nothing becomes a task until you accept it.'));
}
function rvIssue(it) {
  const st = it.state;
  return h('div', { class: 'hm-row rv2-is' + (st !== 'open' ? ' done' : '') },
    h('span', { class: 'hm-turn' }, h('i', { class: 'hm-sd ' + (st === 'open' ? 'err' : 'ok'), 'aria-hidden': 'true' }), st === 'open' ? (it.source === 'Claude' ? 'Claude' : 'rules') : st === 'fixed' ? 'fixed' : 'not a problem'),
    h('span', { class: 'hm-line rv2-isl' }, rxMathText(it.text), h('span', { class: 'rv2-wh' }, rvWhere(it.where))),
    h('span', { class: 'hm-act' }, READONLY ? null : st === 'open'
      ? [h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/sound', { id: it.id, state: 'fixed' }) }, 'Fixed'), h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/sound', { id: it.id, state: 'fine' }) }, 'Not a problem')]
      : h('button', { class: 'linkbtn small', onclick: () => rvPost('/api/reviews/sound', { id: it.id, state: 'open' }) }, 'Reopen')));
}
// symbols in a sentence ($x$) are drawn with KaTeX when it is there, as plain text otherwise
function rxMathText(t) {
  const parts = String(t || '').split(/(\$[^$]{1,80}\$)/);
  return parts.map(s => { if (!/^\$.*\$$/.test(s)) return s; const el = h('span', { class: 'rv2-m' }); try { if (window.katex) { katex.render(s.slice(1, -1), el, { throwOnError: false }); return el; } } catch (e) { /* plain */ } el.textContent = s.slice(1, -1); return el; });
}
function rvSound(S) {
  RX.rvOpen = RX.rvOpen || {};
  const claude = agRun('soundness', {}, S.read_at ? 'Ask Claude to read it again' : 'Ask Claude to read the paper');
  const hp = rxHelp('rv-sound', 'Three checks on the core claims and formulas. Notation is checked by rules (the Notation glossary). Contradicting numbers and symbols used before they are introduced are found by rules too; statements that contradict each other and places where the argument does not follow need a reader, so your own Claude reads the paper and proposes them, each with quotes Lemmata checks. You mark each one fixed or not a problem.');
  return h('section', { class: 'dsec rv2-sound' }, h('h3', null, 'Is the paper sound?', h('span', { class: 'hm-n' }, S.counts.done + ' of ' + S.counts.items), hp[0]), hp[1],
  h('div', { class: 'btnrow' }, claude, h('span', { class: 'muted small' }, S.read_at ? 'Claude last read it ' + absTime(S.read_at) + '.' : 'Claude has not read the paper for this yet; until then the first and third items show only what rules find.')),
  S.items.map(it => {
    const g = RV_ITEM_GLYPH[it.state], isOpen = RX.rvOpen[it.id] !== undefined ? RX.rvOpen[it.id] : it.open > 0;
    return h('details', { class: 'rv2-item', open: isOpen ? '' : null, ontoggle: ev => { RX.rvOpen[it.id] = ev.target.open; } },
      h('summary', null, h('i', { class: 'hm-sd ' + g[0], 'aria-hidden': 'true' }), h('b', null, it.label), h('span', { class: 'muted small' }, ' · ' + it.sub), h('span', { class: 'grow' }),
        h('span', { class: 'hm-n' }, it.open ? it.open + ' open' : g[1])),
      it.issues.length ? it.issues.map(rvIssue) : h('div', { class: 'muted hm-none' }, it.state === 'unread' ? 'Rules found nothing. Ask Claude to read the paper for the rest.' : 'Nothing found.'));
  }));
}
function pageReviews() {
  const nr = rxNotReady('Reviews'); if (nr) return nr;
  S.outline = [];
  if (RX.reviews === undefined || RX.reviews === null) { rvLoad().then(() => { const t = S.tabs[S.active]; if (t && t.k === 'reviews') { renderPage(true); renderLeft(); } }); return doc(h('h1', { class: 'ptitle' }, 'Reviews'), h('p', { class: 'muted' }, 'Reading your reviews…')); }
  const D = RX.reviews;
  if (D.error) return doc(h('h1', { class: 'ptitle' }, 'Reviews'), emptyState('!', 'Not available', D.error, [h('button', { class: 'btn', onclick: async () => { RX.reviews = null; await rvLoad(true); renderPage(true); } }, 'Try again')]));
  const c = D.counts, S2 = D.soundness;
  const ans = [c.points ? [rxB(c.open), c.open === 1 ? ' point waits for you, ' : ' points wait for you, ', rxB(c.accepted), ' accepted, ', rxB(c.replies), ' of ', rxB(c.to_reply), ' replies confirmed. '] : 'No review yet. ',
    S2.counts.open ? [rxB(S2.counts.open), S2.counts.open === 1 ? ' soundness issue is open.' : ' soundness issues are open.'] : 'No soundness issue is open.'];
  const root = doc(rxPageHead('How do the reviews fold into the paper?', ans), rxBehindNote());
  root.classList.add('wide');
  if (!READONLY) {
    if (!c.points || RX.rvPasteOpen) root.append(rvPaste());
    else root.append(h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => { RX.rvPasteOpen = true; renderPage(true); } }, '+ Paste another review')));
  }
  if (c.points && !READONLY) {
    const run = agRun('reviews', {}, c.proposed ? 'Ask Claude again for the open points' : 'Ask Claude for a plan');
    root.append(h('div', { class: 'btnrow rv2-claude' }, run, h('span', { class: 'muted small' }, c.proposed ? c.proposed + ' open point' + (c.proposed === 1 ? ' has' : 's have') + ' a suggestion from Claude. ' : '', 'Claude suggests what to do, where in the paper, and a reply draft; you decide.')));
  }
  D.reviews.slice().reverse().forEach(r => root.append(rvReview(D, r)));
  root.append(rvSound(S2));
  if (c.accepted) root.append(rxSection('Rebuttal draft', c.replies, null, h('p', { class: 'small' }, 'Only replies you confirmed, by reviewer. ', h('a', { class: 'btn sm', href: apiUrl('/api/rebuttal.md') }, '↓ rebuttal-draft.md'))));
  return root;
}
RX_PAGES.reviews = pageReviews;
RX_TABS.reviews = ['↩', 'Reviews'];
RX_Q.reviews = 'How do the reviews fold into the paper?';
RX_SHORT.reviews = 'Reviews';
// the sidebar's count needs the data before the page is opened: load it with the other research views
const rvBaseLoad = rxLoad;
rxLoad = async function () { await rvBaseLoad(); if (!READONLY && RX.loaded && !RX.error) await rvLoad(true); };      // eslint-disable-line no-func-assign
