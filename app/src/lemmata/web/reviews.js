/* S49: Reviews, S58: Feedback. Paste any feedback (S58: from a professor, a lab meeting, a co-author, a reviewer) or a reviewer's review and work out how each point folds into the paper; and the soundness checklist on
   the paper's core claims and formulas (contradictions, notation, flow). Loaded after research.js and uses its helpers.
   ADR-016: rules split and match; Claude (your own, ADR-015) only proposes; you accept, change or dismiss each point, and a
   reply draft counts only after you confirm it. Everything here comes from /api/reviews. No inline scripts, no innerHTML. */
'use strict';
const RV_PART_SHORT = { weakness: 'W', question: 'Q', limitation: 'L', strength: 'S', summary: '', other: '' };
const RV_ACT_CLS = { revise: 'look', experiment: 'look', clarify: 'plain', disagree: 'fix', none: 'ign' };
const RV_ITEM_GLYPH = { done: ['ok', 'checked'], open: ['err', 'to look at'], unread: ['warn', 'not read yet'] };
async function rvLoad(force) {
  if (READONLY) { RX.reviews = { error: 'Feedback is not in snapshots.' }; return; }
  if (RX.reviews && !force) return;
  try { RX.reviews = await apiGet('/api/reviews'); }
  catch (e) { RX.reviews = { error: e.status === 404 || e.status === 501 ? 'This hub does not have the Feedback page yet.' : e.message }; }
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
/* S58: Feedback, traced. For each point: where it lands (five lanes, rules + your Claude's checked places), your plan (your own
   steps: Lemmata never writes them), Lemmata's check of the plan against the research so far, and progress once accepted. */
const FB_LANE_GLYPH = { writing: '¶', tables: '▦', experiments: '⚗', code: '{ }', claims: '◆' };
const FB_STATE_CHIP = { changed: ['✓', 'Changed since the plan', 'fine'], 'not yet': ['', 'Not yet', 'look'], done: ['✓', 'Done', 'fine'], reply: ['', 'Answer in words', 'plain'] };
const FB_CLASH = { shared: 'Shared setting', decision: 'Earlier decision (from a commit)', wiki_decision: 'Earlier decision (wiki)', claim: 'Re-check', number: 'Key number', 'claude:gap': 'Claude: gap', 'claude:already_there': 'Claude: already there', 'claude:risk': 'Claude: risk' };
function fbSteps(p) { return ((p.plan || {}).steps || []).map(s => ({ id: s.id, lane: s.lane, text: s.text, places: (s.places || []).slice(), files: (s.files || []).slice() })); }
function fbSave(p, steps, msg) { return rvPost('/api/reviews/plan', { id: p.id, steps }, msg); }
function fbPlaceName(D, p, pid) {
  const all = ((p.trace && p.trace.lanes) || []).flatMap(l => l.places);
  const x = all.find(y => y.id === pid);
  return x ? x.name : pid.replace(/^[nlc]:/, '');
}
function fbOpenWiki(path) { if (typeof wkOpen === 'function') return wkOpen(path); goHome(); }
function fbOpen(x) {
  if (x.kind === 'wiki') return fbOpenWiki(x.wiki);
  if (x.kind === 'claim') return rxOpenTarget({ view: 'claims', sel: x.claim_id });
  if (x.path) return rxShowLines(x.repo || 'paper', { path: x.path, line: x.line || 1, end_line: x.end_line });
  if (x.node_id) return openNode(x.node_id);
}
function fbAddTo(D, p, x) {
  const steps = fbSteps(p);
  if (READONLY || !steps.length || (p.plan || {}).accepted) return null;
  const s = h('select', { class: 'rv2-sel fb-to', 'aria-label': 'Add ' + x.name + ' to a step of your plan' }, h('option', { value: '' }, '+ step'),
    steps.map((st, i) => h('option', { value: st.id, disabled: st.places.includes(x.id) ? '' : null }, (i + 1) + '. ' + trunc(st.text, 30))));
  s.addEventListener('change', () => { const st = steps.find(y => y.id === s.value); if (st) { st.places.push(x.id); fbSave(p, steps); } });
  return s;
}
function fbPlace(D, p, x, inPlan) {
  return h('div', { class: 'fb-pl' + (inPlan ? ' in' : '') + (x.source === 'Claude' ? ' claude' : '') + (x.kind === 'wiki' ? ' wiki' : '') },
    h('div', { class: 'fb-plh' }, h('button', { class: 'linkbtn fb-pln', title: 'Show it', onclick: () => fbOpen(x) }, x.name),
      x.source === 'Claude' ? h('span', { class: 'tag' }, 'Claude') : x.source === 'wiki' ? h('span', { class: 'tag' }, 'wiki') : null, inPlan ? h('span', { class: 'fb-inplan', title: 'A step of your plan changes it' }, '✓ in plan') : null,
      h('span', { class: 'grow' })),
    x.quote ? h('div', { class: 'fb-plq' }, rxMathText(trunc(x.quote, 110))) : null,
    h('div', { class: 'fb-plw muted' }, x.why), inPlan ? null : h('div', { class: 'fb-plt' }, fbAddTo(D, p, x)));
}
function fbMap(D, p, T, planned) {
  return [h('div', { class: 'fb-h' }, h('b', null, '1 · Where it lands'), h('span', { class: 'muted small' }, ' ' + T.count + ' place' + (T.count === 1 ? '' : 's'))), h('div', { class: 'fb-map' }, T.lanes.map(L => h('div', { class: 'fb-lane' + (L.places.length ? '' : ' empty') },
    h('div', { class: 'fb-lh' }, h('span', { class: 'fb-lg', 'aria-hidden': 'true' }, FB_LANE_GLYPH[L.id] || ''), h('b', null, L.label), h('span', { class: 'hm-n' }, String(L.places.length))),
    L.places.length ? L.places.map(x => fbPlace(D, p, x, planned.has(x.id))) : h('div', { class: 'muted small fb-none' }, 'Nothing found'))))];
}
function fbPlan(D, p) {
  const steps = fbSteps(p), acc = !!(p.plan || {}).accepted, prog = (p.trace && p.trace.progress) || [];
  const rows = steps.map((st, i) => {
    const pr = prog.find(y => y.step === st.id), chip = pr ? FB_STATE_CHIP[pr.state] : null;
    const lane = h('select', { class: 'rv2-sel', 'aria-label': 'Kind of step ' + (i + 1), disabled: READONLY || acc ? '' : null }, Object.keys(D.step_lanes).map(k => h('option', { value: k, selected: st.lane === k ? '' : null }, D.step_lanes[k])));
    lane.addEventListener('change', () => { st.lane = lane.value; fbSave(p, steps); });
    const txt = h('input', { type: 'text', class: 'fb-stt', value: st.text, 'aria-label': 'Step ' + (i + 1), disabled: READONLY || acc ? '' : null });
    txt.addEventListener('change', () => { if (txt.value.trim()) { st.text = txt.value.trim(); fbSave(p, steps); } });
    return h('div', { class: 'fb-step' }, h('span', { class: 'fb-sn' }, String(i + 1)), h('div', { class: 'fb-sb' },
      h('div', { class: 'btnrow' }, lane, txt, chip ? plainChip(chip[0], chip[1], chip[2]) : null,
        READONLY || acc ? null : h('button', { class: 'linkbtn small', title: 'Remove this step', onclick: () => fbSave(p, steps.filter(y => y !== st)) }, 'Remove')),
      h('div', { class: 'fb-chips small' }, st.places.length ? st.places.map(pid => h('span', { class: 'fb-chip' }, fbPlaceName(D, p, pid),
        READONLY || acc ? null : h('button', { class: 'linkbtn', 'aria-label': 'Take it out of this step', onclick: () => { st.places = st.places.filter(y => y !== pid); fbSave(p, steps); } }, '×'))) :
        h('span', { class: 'muted' }, st.lane === 'reply' ? 'Changes nothing in the files.' : 'Pick the places this step changes from the map above (+ step).'),
      pr && pr.changed.length ? h('span', { class: 'muted' }, ' · changed: ' + pr.changed.join(', ')) : null)));
  });
  const nl = h('select', { class: 'rv2-sel', 'aria-label': 'Kind of new step' }, Object.keys(D.step_lanes).map(k => h('option', { value: k }, D.step_lanes[k])));
  const nt = h('input', { type: 'text', class: 'fb-stt', placeholder: 'What you will do, in your words', 'aria-label': 'New step' });
  const add = () => { if (!nt.value.trim()) return; steps.push({ lane: nl.value, text: nt.value.trim(), places: [], files: [] }); fbSave(p, steps); };
  nt.addEventListener('keydown', ev => { if (ev.key === 'Enter') add(); });
  return h('div', { class: 'fb-plan' }, h('div', { class: 'fb-h' }, h('b', null, '2 · Your plan'), h('span', { class: 'muted small' }, acc ? ' accepted ' + dmon(p.plan.accepted) + '; each step is a task' : ' you decide what to do; Lemmata only checks it')),
    rows.length ? rows : h('p', { class: 'muted small' }, 'No plan yet. Write what you will do, one step at a time: change code, re-run, change a table, rewrite a paragraph, or answer in words.'),
    READONLY || acc ? null : h('div', { class: 'btnrow fb-new' }, nl, nt, h('button', { class: 'btn sm', onclick: add }, 'Add step')));
}
/* S62: the check, digested. One sentence, then each thing that needs the researcher as one line saying why, which opens to
   its fixes; one card per step; word-only matches folded. The engine decides what goes where by rules; the full lists stay
   one click away, so nothing Lemmata found is hidden. */
async function fbLeaveKeys(p, keys, note) { for (const k of keys.slice(0, -1)) await rxPost('/api/reviews/leave', { id: p.id, place: k, note: note || '' }); return rvPost('/api/reviews/leave', { id: p.id, place: keys[keys.length - 1], note: note || '' }, 'Noted.'); }
async function fbFix(D, p, n, f) {
  const steps = fbSteps(p);
  if (f.do === 'add_step') { steps.push({ lane: f.step.lane, text: f.step.text, places: [], files: [] }); await rxPost('/api/reviews/plan', { id: p.id, steps }); return fbLeaveKeys(p, [n.key], 'added a step'); }
  if (f.do === 'add_places') { const st = steps.find(s => s.id === f.step_id); if (!st) return; f.places.forEach(x => { if (!st.places.includes(x)) st.places.push(x); }); return fbSave(p, steps, 'Added to step ' + (steps.indexOf(st) + 1) + '.'); }
  if (f.do === 'leave') return fbLeaveKeys(p, (f.places || []).concat([n.key]));
  if (f.do === 'open') { if (f.wiki) return fbOpenWiki(f.wiki); const w = (f.where || [])[0]; if (w && w.path) return rxShowLines(w.repo || 'code', { path: w.path, line: w.line || 1 }); }
}
function fbNeed(D, p, n, T) {
  RX.fbNeed = RX.fbNeed || {};
  const id = p.id + n.key, open = !!RX.fbNeed[id], ro = READONLY || (p.plan || {}).accepted;
  const all = Object.fromEntries(((T.lanes || []).flatMap(l => l.places)).concat(T.check.digest.weak).map(x => [x.id, x]));
  const row = h('button', { class: 'fb-nr' + (open ? ' open' : ''), 'aria-expanded': open ? 'true' : 'false', onclick: () => { RX.fbNeed[id] = !open; renderPage(true); } },
    h('span', { class: 'fb-nd ' + (n.kind === 'claude' ? 'warn' : ''), 'aria-hidden': 'true' }), h('span', { class: 'fb-nw' }, n.why), h('span', { class: 'fb-go' }, open ? 'Close' : 'Fix ›'));
  if (!open) return row;
  const body = [n.detail && n.detail !== n.why ? h('div', { class: 'fb-nx' }, n.detail) : null, rvWhere(n.where).length ? h('div', { class: 'fb-nx' }, rvWhere(n.where)) : null];
  const places = n.fixes.find(f => f.do === 'places');
  if (places) body.push(h('div', { class: 'fb-np' }, places.places.map(pid => { const x = all[pid]; if (!x) return null;
    return h('div', { class: 'fb-row' }, h('button', { class: 'linkbtn', onclick: () => fbOpen(x) }, x.name), h('span', { class: 'muted small grow' }, x.why), ro ? null : fbAddTo(D, p, x),
      ro ? null : h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/leave', { id: p.id, place: x.id }, 'Left as is.') }, 'Leave as is')); })));
  const btns = n.fixes.filter(f => f.do !== 'places' && !(ro && f.do !== 'open'));
  if (btns.length) body.push(h('div', { class: 'btnrow fb-nb' }, btns.map((f, i) => h('button', { class: 'btn sm' + (i === 0 && f.do !== 'open' ? ' primary' : ''), onclick: ev => { ev.currentTarget.disabled = true; fbFix(D, p, n, f); } }, f.label))));
  return h('div', { class: 'fb-nopen' }, row, h('div', { class: 'fb-nbody' }, body));
}
function fbCard(D, p, c) {
  const words = Object.entries(c.moves).map(([k, v]) => v + ' ' + k + (v === 1 ? '' : 's'));
  const chips = c.todo.map(r => h('span', { class: 'fb-ln todo', title: 'Not in your plan; moves because of ' + r.because }, r.name));
  const ro = READONLY || (p.plan || {}).accepted;
  return h('div', { class: 'fb-card' }, h('div', { class: 'fb-ch' }, h('b', null, 'To-do ' + c.n), h('span', { class: 'muted' }, ' · ' + trunc(c.text, 90))),
    h('div', { class: 'fb-cr' }, h('span', { class: 'fb-ck2' }, 'Changes'), h('span', null, c.changes.length ? c.changes.map(x => h('span', { class: 'fb-ln ok' }, x)) : h('span', { class: 'muted' }, 'nothing named yet'))),
    h('div', { class: 'fb-cr' }, h('span', { class: 'fb-ck2' }, 'Also moves'), h('span', null, words.length ? words.join(', ') : h('span', { class: 'muted' }, 'nothing downstream'),
      c.rows.length ? h('details', { class: 'fb-cmore' }, h('summary', null, 'show'), h('div', { class: 'fb-chain' }, c.rows.map(r => h('span', { class: 'fb-ln ' + (r.covered ? 'ok' : 'todo'), title: 'Moves because of ' + r.because + (r.quote ? ': ' + r.quote : '') }, (r.covered ? '✓ ' : '! ') + r.name)))) : null)),
    chips.length ? h('div', { class: 'fb-cr' }, h('span', { class: 'fb-ck2' }, 'Not in plan'), h('span', null, chips, ro ? null : h('button', { class: 'btn sm', onclick: () => { const steps = fbSteps(p), st = steps.find(s => s.id === c.step); c.todo.forEach(r => { if (!st.places.includes(r.id)) st.places.push(r.id); }); fbSave(p, steps, 'Added to step ' + c.n + '.'); } }, 'Add to to-do ' + c.n))) : null,
    c.watch ? h('div', { class: 'fb-cr' }, h('span', { class: 'fb-ck2' }, 'Watch out'), h('span', null, c.watch + ' of the things above')) : null,
    c.recheck.length ? h('div', { class: 'fb-cr' }, h('span', { class: 'fb-ck2' }, 'Re-check'), h('span', null, c.recheck.join(', ') + ' after the change')) : null);
}
function fbCheck(D, p, T) {
  const C = T.check; if (!C) return null;
  const G = C.digest, ro = READONLY || (p.plan || {}).accepted, nn = G.needs.length;
  const lead = h('p', { class: 'fb-lead' }, 'Your plan has ' + G.cards.length + ' step' + (G.cards.length === 1 ? '' : 's') + ' and changes ' + G.files + ' file' + (G.files === 1 ? '' : 's') + '. ',
    h('b', null, nn ? nn + (nn === 1 ? ' thing needs' : ' things need') + ' you before you accept it.' : 'Nothing in the research so far needs you before you accept it.'));
  const left = Object.keys(C.left || {});
  const needs = h('div', { class: 'fb-needs' }, h('div', { class: 'fb-ckh' }, 'Needs you', h('span', { class: 'hm-n' }, String(nn))),
    nn ? G.needs.map(n => fbNeed(D, p, n, T)) : h('div', { class: 'muted small' }, 'All clear.'),
    left.length ? h('details', { class: 'fb-done small' }, h('summary', null, left.length + ' handled'), left.map(k => h('div', { class: 'fb-row' }, h('span', { class: 'hm-sd ok', 'aria-hidden': 'true' }),
      h('span', { class: 'grow' }, k.startsWith('k:') ? k.split(':').slice(1, 2)[0].replace('dec', 'earlier decision').replace('num', 'quoted numbers').replace('miss', 'places outside the plan') + ((C.left[k] || {}).note ? ' · ' + C.left[k].note : '') : fbPlaceName(D, p, k) + ' left as is'),
      READONLY ? null : h('button', { class: 'linkbtn small', onclick: () => rvPost('/api/reviews/leave', { id: p.id, place: k, undo: true }) }, 'Undo')))) : null);
  const cards = h('div', { class: 'fb-cards' }, G.cards.map(c => fbCard(D, p, c)));
  const weak = G.weak.length ? h('details', { class: 'fb-weak' }, h('summary', null, h('b', null, G.weak.length + ' weaker match' + (G.weak.length === 1 ? '' : 'es') + ' folded'),
    ': they only share words with the comment (' + G.weak.map(x => x.name).join(', ') + '). None is on a path from your steps, quotes a number, or carries a claim.'),
    G.weak.map(x => h('div', { class: 'fb-row' }, h('button', { class: 'linkbtn', onclick: () => fbOpen(x) }, x.name), h('span', { class: 'muted small grow' }, x.why), ro ? null : fbAddTo(D, p, x),
      ro ? null : h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/leave', { id: p.id, place: x.id }, 'Left as is.') }, 'Leave as is')))) : null;
  const full = h('details', { class: 'fb-full small' }, h('summary', null, 'Show everything Lemmata found (' + G.total + ' places, ' + C.clashes.length + ' clashes)'), fbCheckAll(D, p, T));
  return h('div', { class: 'fb-check' }, h('div', { class: 'fb-h' }, h('b', null, '3 · Lemmata checks your plan')), lead, needs, cards, weak, full,
    ro ? null : h('div', { class: 'btnrow' }, h('button', { class: 'btn primary', onclick: ev => { ev.currentTarget.disabled = true; rvPost('/api/reviews/accept', { id: p.id }, 'Plan accepted: each step is a task now.'); } }, 'Accept plan: make each step a task'),
      h('span', { class: 'muted small' }, nn ? nn + ' still need' + (nn === 1 ? 's' : '') + ' you; you can accept anyway.' : 'Ready.')));
}
function fbCheckAll(D, p, T) {
  const C = T.check; if (!C) return null;
  const steps = fbSteps(p), idx = Object.fromEntries(steps.map((s, i) => [s.id, i + 1]));
  const missed = C.missed.map(x => h('div', { class: 'fb-row' }, h('span', { class: 'hm-sd err', 'aria-hidden': 'true' }), h('span', { class: 'fb-lg small', title: D.lanes[x.lane] }, FB_LANE_GLYPH[x.lane]),
    h('button', { class: 'linkbtn', onclick: () => fbOpen(x) }, x.name), h('span', { class: 'muted small grow' }, x.why),
    fbAddTo(D, p, x), READONLY || (p.plan || {}).accepted ? null : h('button', { class: 'btn sm', title: 'It needs no change; say why if you like', onclick: () => rvPost('/api/reviews/leave', { id: p.id, place: x.id }, 'Left as is.') }, 'Leave as is')));
  const left = Object.keys(C.left || {}).map(k => h('div', { class: 'fb-row done' }, h('span', { class: 'hm-sd ok', 'aria-hidden': 'true' }), h('span', null, fbPlaceName(D, p, k)), h('span', { class: 'muted small grow' }, 'left as is'),
    READONLY ? null : h('button', { class: 'linkbtn small', onclick: () => rvPost('/api/reviews/leave', { id: p.id, place: k, undo: true }) }, 'Undo')));
  const moves = C.moves.filter(m => m.rows.length).map(m => h('div', { class: 'fb-mv' }, h('div', { class: 'small' }, h('b', null, 'Step ' + idx[m.step]), ' · ', trunc((steps.find(s => s.id === m.step) || {}).text || '', 70)),
    h('div', { class: 'fb-chain' }, m.rows.map((r, i) => [i ? h('span', { class: 'fb-arr', 'aria-hidden': 'true' }, '→') : null,
      h('span', { class: 'fb-ln ' + (r.covered ? 'ok' : 'todo'), title: (r.covered ? 'In your plan. ' : 'Not in your plan. ') + 'Moves because of ' + r.because + (r.quote ? ': ' + r.quote : '') }, r.covered ? '✓ ' : '! ', r.name)]))));
  const clashes = C.clashes.map(x => h('div', { class: 'fb-row' }, h('span', { class: 'hm-sd ' + (x.kind.startsWith('claude') ? 'warn' : x.kind === 'claim' ? 'warn' : 'err'), 'aria-hidden': 'true' }),
    h('span', { class: 'tag' }, FB_CLASH[x.kind] || x.kind), x.step ? h('span', { class: 'muted small' }, 'step ' + idx[x.step]) : null,
    h('span', { class: 'small grow' }, x.text, x.stale ? h('span', { class: 'muted' }, ' (written before your last change to the plan)') : null),
    (x.where || []).filter(w => w.path && w.line).map(w => rxWhere(w, w.repo))));
  return h('div', { class: 'fb-all' },
    h('div', { class: 'fb-ck' }, h('div', { class: 'fb-ckh' }, 'Not in your plan', h('span', { class: 'hm-n' }, String(C.missed.length))),
      missed.length ? missed : h('div', { class: 'muted small' }, 'Every place on the map is in a step, or left as is.'), left),
    h('div', { class: 'fb-ck' }, h('div', { class: 'fb-ckh' }, 'What else moves, in the order you would redo it'),
      moves.length ? moves : h('div', { class: 'muted small' }, 'Nothing downstream of these steps.')),
    h('div', { class: 'fb-ck' }, h('div', { class: 'fb-ckh' }, 'Clashes with the research so far', h('span', { class: 'hm-n' }, String(C.clashes.length))),
      clashes.length ? clashes : h('div', { class: 'muted small' }, 'None found.')));
}
/* S61: step 0, is the premise right? From the research wiki (S59): the pages the point touches, and your Claude's verdict on
   what the comment takes for granted. A verdict counts only with a wiki page and a quote from the files behind it; a page out
   of date turns its verdict into "out of date". Lemmata never dismisses a comment. */
const FB_PREMISE = { holds: ['✓', 'Premise holds', 'fine'], addressed: ['', 'Already addressed: can a reader find it?', 'look'], conflicts: ['!', 'Premise conflicts with the research', 'fix'],
  unknown: ['', 'Not sure', 'plain'], stale: ['', 'Wiki page out of date: not used', 'ign'] };
function fbWikiState(st) { return st === 'stale' ? plainChip('', 'out of date', 'ign') : st === 'auto' ? plainChip('', 'changed, not seen', 'look') : null; }
function fbPremise(D, p) {
  const W = (p.trace || {}).wiki; if (!W) return null;
  const head = h('div', { class: 'fb-h' }, h('b', null, '0 · Is the premise right?'), h('span', { class: 'muted small' }, ' checked against your research wiki; you decide what to do with it'));
  if (!W.built) return h('div', { class: 'fb-prem' }, head, h('p', { class: 'muted small' }, 'This project has no research wiki yet. ', h('button', { class: 'linkbtn', onclick: () => goHome() }, 'Build it from the wiki card on Home'), ', then ask Claude to check the premises.'));
  const pages = W.pages.map(w => h('div', { class: 'fb-row' }, h('span', { class: 'tag' }, w.type), h('button', { class: 'linkbtn', onclick: () => fbOpenWiki(w.path) }, w.title || w.path), fbWikiState(w.state),
    h('span', { class: 'muted small grow' }, w.summary)));
  const pr = W.premise;
  const items = pr ? pr.items.map(it => { const c = FB_PREMISE[it.verdict] || FB_PREMISE.unknown; return h('div', { class: 'fb-pv' },
    h('div', { class: 'fb-row' }, plainChip(c[0], c[1], c[2]), h('b', { class: 'small' }, '“' + it.premise + '”'), it.was ? h('span', { class: 'muted small' }, ' (Claude said: ' + ((FB_PREMISE[it.was] || [])[1] || it.was) + ')') : null),
    it.why ? h('div', { class: 'small fb-pvw' }, it.why) : null,
    h('div', { class: 'fb-row small' }, it.pages.map(x => h('button', { class: 'linkbtn', onclick: () => fbOpenWiki(x) }, x)), (it.where || []).map(w => h('span', { class: 'rv2-q' }, rxWhere(w, w.repo), w.quote ? h('q', null, trunc(w.quote, 80)) : null)))); }) : [];
  return h('div', { class: 'fb-prem' }, head,
    pages.length ? [h('div', { class: 'fb-ckh' }, 'What your wiki says about this', h('span', { class: 'hm-n' }, String(pages.length))), pages] : h('p', { class: 'muted small' }, 'No wiki page is about this point.'),
    items.length ? [h('div', { class: 'fb-ckh' }, 'Claude on the premises', h('span', { class: 'muted small' }, pr.at ? ' ' + absTime(pr.at) : '')), items] :
      h('p', { class: 'muted small' }, 'Claude has not checked the premises yet: use "Ask Claude to read the code and check your plans" above.'));
}
function fbTrace(D, p) {
  const T = p.trace; if (!T) return null;
  if (T.error) return h('div', { class: 'muted small' }, 'Lemmata could not trace this point: ' + T.error);
  RX.fbOpen = RX.fbOpen || {};
  const planned = new Set(fbSteps(p).flatMap(s => s.places));
  const open = RX.fbOpen[p.id] !== undefined ? RX.fbOpen[p.id] : p.state !== 'dismissed';
  return h('details', { class: 'fb-trace', open: open ? '' : null, ontoggle: ev => { RX.fbOpen[p.id] = ev.target.open; } },
    h('summary', null, h('b', null, 'Premise, where it lands, your plan, the check'), h('span', { class: 'muted small' }, T.claude_at ? ' · Claude read it ' + absTime(T.claude_at) : '')),
    fbPremise(D, p), fbMap(D, p, T, planned), fbPlan(D, p), fbCheck(D, p, T));
}
function rvPoint(D, p, src) {
  const P = p.proposal, open = p.state === 'open', acc = p.state === 'accepted', isRev = (src || 'reviewer') === 'reviewer';
  const label = (RV_PART_SHORT[p.part] || '') + p.n;
  const head = h('div', { class: 'rv2-ph' }, h('span', { class: 'rv2-n' }, label),
    p.kind ? plainChip('', D.kinds[p.kind] || p.kind, 'plain') : null,
    acc && p.action ? plainChip('', D.actions[p.action] || p.action, RV_ACT_CLS[p.action] || 'plain') : null,
    h('span', { class: 'grow' }),
    p.done ? plainChip('✓', p.state === 'dismissed' ? 'Dismissed' : 'Done', 'fine') : acc ? plainChip('', p.task_state === 'open' ? 'Task open' : 'Accepted', 'look') : null);
  const kids = [head, h('p', { class: 'rv2-text' }, p.text), p.trace ? fbTrace(D, p) : rvTouches(p)];
  if (P && open && isRev) {
    kids.push(h('div', { class: 'rv2-prop' }, h('div', { class: 'rv2-ph' }, h('span', { class: 'tag' }, 'Claude suggests'), h('b', null, D.actions[P.action] || P.action), h('span', { class: 'muted small' }, ' · ' + (D.kinds[P.kind] || P.kind))),
      P.why ? h('p', { class: 'small' }, P.why) : null, P.where && P.where.length ? h('div', { class: 'rv2-wh' }, rvWhere(P.where)) : null,
      P.reply ? h('div', { class: 'rv2-draft' }, h('span', { class: 'muted small' }, 'Reply draft (yours to rewrite)'), h('p', null, P.reply)) : null));
  }
  if (!READONLY && open && isRev) {
    kids.push(h('div', { class: 'btnrow' },
      P ? h('button', { class: 'btn sm primary', onclick: ev => { ev.currentTarget.disabled = true; rvPost('/api/reviews/point', { id: p.id, use_proposal: true }, 'Accepted. It is a task now.'); } }, 'Accept as suggested') : null,
      rvActionSelect(D, p, 'Accept as…'),
      h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/point', { id: p.id, state: 'dismissed' }) }, 'Nothing to do')));
  }
  if (!READONLY && open && !isRev) kids.push(h('div', { class: 'btnrow' }, h('span', { class: 'grow' }), h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/point', { id: p.id, state: 'dismissed' }) }, 'Nothing to do')));
  if (!READONLY && acc && isRev) {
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
/* S63: Feedback, redesigned around three stages for each issue: 1 what they ask (issues = the weaknesses and questions that
   ask one thing, a plain "they ask" sentence, whether the criticism holds), 2 your answer (your words, citing the evidence
   Lemmata found with [@name]), 3 to-dos (from the "we will" sentences of your answer, edited by you) with Lemmata's check. */
const FB_IKIND_CLS = { justify: '', experiment: 'exp', correctness: 'fix', clarify: '', fix: 'fix', praise: '' };
const FB_TODO = { experiments: ['experiment', 'exp'], tables: ['table or figure', 'exp2'], writing: ['fix paper', 'fix'], code: ['code', ''], reply: ['explain', 'exp2'] };
const FB_SRC = { paper: 'paper', code: 'code', result: 'result', wiki: 'wiki', claim: 'claim' };
function fbIssues(r) { return r.points.filter(p => p.part !== 'summary' && p.part !== 'strength'); }
function fbStageOf(p) {
  RX.fbStage = RX.fbStage || {};
  if (RX.fbStage[p.id]) return RX.fbStage[p.id];
  if ((p.plan || {}).steps && p.plan.steps.length) return 3;
  if ((p.answer || {}).text) return 2;
  return 1;
}
function fbGo(p, n) { RX.fbStage = RX.fbStage || {}; RX.fbStage[p.id] = n; renderPage(true); const el = document.getElementById('fb-top-' + p.review); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'start' }); }
function fbStepper(p) {
  const st = fbStageOf(p), done = [true, !!(p.answer || {}).text, !!((p.plan || {}).steps || []).length];
  return h('div', { class: 'fb-stepper', role: 'tablist', 'aria-label': 'Stages' }, [['What they ask', 1], ['Your answer', 2], ['To-dos', 3]].map(([w, n]) =>
    h('button', { role: 'tab', class: 'fb-stp' + (st === n ? ' on' : done[n - 1] && n < st ? ' done' : ''), 'aria-selected': st === n ? 'true' : 'false', onclick: () => fbGo(p, n) },
      h('b', null, String(n)), w + (st !== n && done[n - 1] && n < st ? ' ✓' : ''))));
}
function fbNavItem(r, p, sel) {
  const steps = ((p.plan || {}).steps || []).length, ans = !!(p.answer || {}).text;
  const st = p.done ? 'done' : (p.plan || {}).accepted ? 'to-dos accepted' : steps ? steps + ' to-do' + (steps === 1 ? '' : 's') : ans ? 'answer written' : 'not started';
  return h('button', { class: 'fb-it' + (sel ? ' sel' : '') + (p.state === 'dismissed' ? ' dim' : ''), onclick: () => { RX.fbSel = RX.fbSel || {}; RX.fbSel[r.id] = p.id; renderPage(true); } },
    h('div', { class: 'fb-itt' }, p.title || trunc(p.text, 90)),
    h('div', { class: 'fb-itm' }, p.ikind ? h('span', { class: 'fb-tag ' + (FB_IKIND_CLS[p.ikind] || '') }, ((RX.reviews || {}).ikinds || {})[p.ikind] || p.ikind) : null,
      h('span', { class: 'fb-tag' }, p.label || ''), h('span', { class: 'fb-its' }, st)));
}
function fbMoveSel(r, p, part) {
  const others = fbIssues(r).filter(q => q.id !== p.id);
  if (READONLY || (p.parts || []).length < 2 && !others.length) return null;
  const s = h('select', { class: 'rv2-sel fb-mv', 'aria-label': 'Move ' + part.label + ' to another issue' }, h('option', { value: '' }, 'Move to…'),
    others.map(q => h('option', { value: q.id }, (q.label || '') + ' · ' + trunc(q.title || q.text, 40))), (p.parts || []).length > 1 ? h('option', { value: '_own' }, 'Its own issue') : null);
  s.addEventListener('change', () => {
    if (!s.value) return;
    const g = s.value === '_own' ? [{ parts: [part.label] }] : [{ parts: (others.find(q => q.id === s.value).parts || []).map(x => x.label).concat([part.label]) }];
    rvPost('/api/reviews/group', { review: r.id, groups: g }, 'Moved.');
  });
  return s;
}
function fbEditIssue(r, p) {
  const t = h('input', { type: 'text', class: 'fb-in', value: p.title || '', 'aria-label': 'Issue title' });
  const a = h('textarea', { class: 'rx-ta fb-ina', rows: '3', 'aria-label': 'What they ask' }, p.ask || '');
  const k = h('select', { class: 'rv2-sel', 'aria-label': 'Kind of issue' }, Object.keys(RX.reviews.ikinds || {}).filter(x => x !== 'praise').map(x => h('option', { value: x, selected: p.ikind === x ? '' : null }, RX.reviews.ikinds[x])));
  return h('div', { class: 'fb-edit' }, t, a, h('div', { class: 'btnrow' }, k, h('span', { class: 'grow' }), h('button', { class: 'btn sm', onclick: () => { RX.fbEdit = null; renderPage(true); } }, 'Cancel'),
    h('button', { class: 'btn sm primary', onclick: () => { RX.fbEdit = null; rvPost('/api/reviews/group', { review: r.id, groups: [{ parts: (p.parts || []).map(x => x.label), title: t.value, ask: a.value, kind: k.value }] }, 'Saved.'); } }, 'Save')));
}
const FB_VERD = { holds: ['g', 'The criticism holds.'], addressed: ['o', 'Partly or already addressed.'], conflicts: ['r', 'Your research says otherwise.'], unknown: ['n', 'Not sure.'], stale: ['n', 'Wiki page out of date: not used.'] };
function fbVerdicts(D, p) {
  const W = (p.trace || {}).wiki || {}, pr = W.premise;
  if (!W.built) return h('p', { class: 'muted small' }, 'Lemmata checks the criticism against your research wiki. This project has none yet: ', h('button', { class: 'linkbtn', onclick: () => goHome() }, 'build it from the wiki card on Home'), '.');
  if (!pr || !pr.items.length) return h('p', { class: 'muted small' }, 'Not checked yet. Press “Ask Claude to read the review” above: it checks each criticism against your wiki and the files behind it, with quotes Lemmata verifies.');
  return pr.items.map(it => { const v = FB_VERD[it.verdict] || FB_VERD.unknown;
    return h('div', { class: 'fb-verd' }, h('span', { class: 'fb-dot ' + v[0], 'aria-hidden': 'true' }), h('div', null,
      h('div', null, h('b', null, v[1] + ' '), it.why || ''), h('div', { class: 'muted small' }, '“' + it.premise + '”'),
      h('div', { class: 'fb-vw small' }, (it.where || []).map(w => h('span', { class: 'rv2-q' }, rxWhere(w, w.repo), w.quote ? h('q', null, trunc(w.quote, 70)) : null)),
        it.pages.map(x => h('button', { class: 'linkbtn', onclick: () => fbOpenWiki(x) }, 'wiki: ' + x))))); });
}
function fbStage1(D, r, p, i, n) {
  const ro = READONLY;
  return h('div', { class: 'fb-main' }, h('div', { class: 'muted small' }, 'Issue ' + (i + 1) + ' of ' + n + (p.issue_by && p.issue_by !== 'rules' ? ' · named by ' + p.issue_by : '')),
    RX.fbEdit === p.id ? fbEditIssue(r, p) : [h('h2', { class: 'fb-h2' }, p.title || trunc(p.text, 120), ro ? null : h('button', { class: 'linkbtn small fb-ed', onclick: () => { RX.fbEdit = p.id; renderPage(true); } }, 'Edit')),
      p.ask ? h('div', { class: 'fb-ask' }, p.ask) : h('div', { class: 'fb-ask empty muted' }, 'In plain words, what do they want? Ask Claude to read the review, or write it yourself with Edit.')],
    h('div', { class: 'fb-lbl' }, 'What the reviewer wrote'),
    (p.parts || [{ label: p.label, text: p.text }]).map(x => h('div', { class: 'fb-quote' }, h('span', { class: 'fb-src' }, x.label), h('div', { class: 'fb-qt' }, h('div', null, rxMathText(x.text)), fbMoveSel(r, p, x)))),
    h('div', { class: 'fb-lbl' }, 'Is the criticism right? ', h('span', { class: 'fb-lbls' }, 'checked against your research')), fbVerdicts(D, p),
    h('div', { class: 'fb-foot' }, ro || p.state === 'dismissed' ? (p.state === 'dismissed' && !ro ? h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/point', { id: p.id, state: 'open' }) }, 'Reopen') : h('span')) :
      h('button', { class: 'btn sm', title: 'Nothing to answer or do for this issue', onclick: () => rvPost('/api/reviews/point', { id: p.id, state: 'dismissed' }) }, 'Nothing to do'),
      h('button', { class: 'btn primary', onclick: () => fbGo(p, 2) }, 'Write my answer ›')));
}
function fbInsert(ta, tok) {
  const a = ta.selectionStart != null ? ta.selectionStart : ta.value.length, b = ta.selectionEnd != null ? ta.selectionEnd : a;
  const pre = ta.value.slice(0, a), sp = pre && !/\s$/.test(pre) ? ' ' : '';
  ta.value = pre + sp + tok + ta.value.slice(b); ta.focus(); const c = a + sp.length + tok.length; try { ta.setSelectionRange(c, c); } catch (e) { /* old browsers */ }
  ta.dispatchEvent(new Event('input'));
}
function fbAnswerView(text, ev) {
  const by = Object.fromEntries((ev || []).map(e => [e.name, e]));
  return String(text || '').split(/(\[@[^\]\n]{1,160}\])/).map(sg => { const m = sg.match(/^\[@(.+)\]$/); if (!m) return sg;
    const e = by[m[1].trim()]; return h('button', { class: 'fb-cite' + (e ? '' : ' bad'), title: e ? (e.quote || e.why || '') : 'Lemmata has no evidence by this name', onclick: () => e && fbOpenEv(e) }, m[1]); });
}
function fbOpenEv(e) {
  if (e.wiki) return fbOpenWiki(e.wiki);
  if (e.claim_id) return rxOpenTarget({ view: 'claims', sel: e.claim_id });
  if (e.path) return rxShowLines(e.repo || 'paper', { path: e.path, line: e.line || 1 });
  if (e.node_id) return openNode(e.node_id);
}
function fbEvCard(e, ta, used) {
  return h('div', { class: 'fb-ev' + (used ? ' used' : '') }, h('div', { class: 'fb-evh' }, h('span', null, h('span', { class: 'fb-evk' }, (FB_SRC[e.src] || e.src) + (e.type ? ' · ' + e.type : '') + (e.state === 'stale' ? ' · out of date' : '')),
    h('button', { class: 'linkbtn fb-evn', onclick: () => fbOpenEv(e) }, e.name)), READONLY ? null : used ? h('span', { class: 'fb-used' }, '✓ used') : h('button', { class: 'btn sm', onclick: () => fbInsert(ta, '[@' + e.name + ']') }, 'Cite')),
    e.quote ? h('div', { class: 'fb-evq' }, rxMathText(trunc(e.quote, 180))) : null, e.why ? h('div', { class: 'fb-evw' }, e.why) : null);
}
/* S71: rebuttal mode. Stage 2 is where the researcher thinks: their own notes (never compiled, never sent to Claude), questions
   Lemmata asks from what it found, their answer, and the evidence in three groups: what the comment affects, writing in the
   paper they can reuse, and settings that are only in the code. "Challenge my reply" sends the answer (not the notes) to their
   own Claude, which may only ask follow-up questions. Lemmata never writes a sentence of the reply. */
function fbQuoteIn(ta, md) { fbInsert(ta, '\n> ' + String(md || '').replace(/\n/g, '\n> ') + '\n'); }
async function fbCopy(text, what) { try { await navigator.clipboard.writeText(text); toast((what || 'Text') + ' copied.'); } catch (e) { toast('Copy did not work here; select the text and copy it.'); } }
function fbNotes(p) {
  const ta = h('textarea', { class: 'rx-ta fb-notes', rows: '5', 'aria-label': 'My notes on this issue', placeholder: 'Anything: half-sentences, doubts, what to check, what not to claim yet. Only you see this; it is never compiled or sent to Claude.', disabled: READONLY ? '' : null }, (RX.fbNotes || {})[p.id] != null ? RX.fbNotes[p.id] : (p.notes || ''));
  const st = h('span', { class: 'muted small' }, p.notes_at ? 'saved ' + absTime(p.notes_at) : '');
  let tm = null;
  const save = async () => { clearTimeout(tm); try { const r = await apiPost('/api/reviews/notes', { id: p.id, text: ta.value }); RX.reviews = r; if (RX.fbNotes) delete RX.fbNotes[p.id]; st.textContent = 'saved just now'; } catch (e) { st.textContent = 'not saved: ' + (e.message || 'error'); } };
  ta.addEventListener('input', () => { RX.fbNotes = RX.fbNotes || {}; RX.fbNotes[p.id] = ta.value; st.textContent = 'not saved yet'; clearTimeout(tm); tm = setTimeout(save, 1500); });
  ta.addEventListener('blur', () => { if ((RX.fbNotes || {})[p.id] != null) save(); });
  return [h('div', { class: 'fb-lbl' }, 'My notes ', h('span', { class: 'fb-lbls' }, 'free text, never compiled, only you see it')), ta, h('div', { class: 'fb-nst' }, st)];
}
function fbQuestions(D, r, p, R, open) {
  const qs = (R && R.questions) || [];
  if (!qs.length) return null;
  return [h('div', { class: 'fb-lbl' }, 'Questions to think about ', h('span', { class: 'fb-lbls' }, 'Lemmata asks; you decide')),
    h('div', { class: 'fb-qs' }, qs.map((q, i) => h('div', { class: 'fb-qr' }, h('span', { class: 'fb-qn' }, String(i + 1)),
      h('div', null, h('div', null, q.q), q.why ? h('div', { class: 'muted small' }, q.why) : null),
      q.point ? h('button', { class: 'btn sm', onclick: () => { const o = (RX.reviews.reviews || []).find(x => x.points.some(y => y.id === q.point)); if (o) { RX.fbSel = RX.fbSel || {}; RX.fbSel[o.id] = q.point; renderPage(true); const el = document.getElementById('fb-top-' + o.id); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'start' }); } } }, 'Open') :
        (q.show || []).length ? h('button', { class: 'btn sm', onclick: () => open(q.show) }, 'Show') : h('span'))))];
}
function fbChallenge(D, r, p, R) {
  if ((r.source || 'reviewer') !== 'reviewer') return null;
  const ch = R && R.challenge, has = !!((p.answer || {}).text);
  const run = has ? agRun('challenge', { target: p.id }, ch ? 'Challenge my reply again' : 'Challenge my reply') : null;
  return h('div', { class: 'fb-chal' }, h('div', { class: 'btnrow' }, run || h('span', { class: 'muted small' }, has ? 'Connect your Claude on Home to use “Challenge my reply”.' : 'Save an answer first, then you can ask your Claude to challenge it.'),
    h('span', { class: 'muted small' }, 'Sends your answer, never your notes, to your own Claude. It answers as this reviewer with follow-up questions only and never rewrites your text.')),
    ch ? h('div', { class: 'fb-chq' }, h('div', { class: 'small' }, h('b', null, 'What the reviewer could ask next'), h('span', { class: 'muted' }, ' · ' + absTime(ch.at) + (ch.stale ? ' · written for an earlier version of your answer' : ''))),
      ch.questions.length ? ch.questions.map(q => h('div', { class: 'fb-chr' }, h('span', { class: 'fb-qn' }, '?'), h('div', null, q.q, q.why ? h('div', { class: 'muted small' }, q.why) : null))) : h('div', { class: 'muted small' }, 'No questions: Claude found nothing to ask.')) : null);
}
function fbEvGroup(title, sub, items, render, empty) {
  return [h('div', { class: 'fb-grp' }, h('b', null, title), h('span', { class: 'muted small' }, ' ' + (sub ? sub + ' · ' : '') + items.length)),
    items.length ? items.map(render) : h('p', { class: 'muted small fb-none' }, empty)];
}
function fbStage2(D, r, p) {
  const T = p.trace || {}, R = p.rebuttal || {}, ev = T.evidence || [], a = p.answer || {}, isRev = (r.source || 'reviewer') === 'reviewer';
  const all = ev.concat(R.repo || [], R.reuse || []);
  const limit = ((D.rebuttal || {}).settings || {}).limit || 5000;
  const draft = (RX.fbDraft || {})[p.id];
  const ta = h('textarea', { class: 'rx-ta fb-ta', rows: '10', 'aria-label': 'Your answer', placeholder: 'Your answer, in your words. Markdown; math in $…$. What do you agree with, what is already in the paper, what will you do?\nSay what you will do as “We will …”: each such sentence becomes a to-do.\nPress “Cite” on a piece of evidence to cite it where the cursor is.', disabled: READONLY ? '' : null }, draft != null ? draft : (a.text || ''));
  const prev = h('div', { class: 'fb-prev' }, fbAnswerView(ta.value, all));
  const blk = ((D.rebuttal || {}).blocks || []).find(b => b.review === r.id);
  const cnt = h('span', { class: 'muted small' });
  const count = () => { cnt.textContent = ta.value.length + ' characters' + (isRev ? ' · ' + (blk ? blk.chars : 0) + ' of ' + limit + ' in ' + r.reviewer + '’s reply so far (saved answers)' : ''); };
  const evBox = h('div', { class: 'fb-evs' });
  const openIds = ids => { const x = all.find(e => ids.includes(e.id)) || ((T.lanes || []).flatMap(l => l.places)).find(y => ids.includes(y.id)); if (x) { if (x.markdown !== undefined || x.group === 'repo') fbOpenEv(x); else fbOpen(x); } };
  const drawEv = () => { clear(evBox); const used = e => ta.value.includes('[@' + e.name + ']');
    const aff = (R.affected || ev.filter(e => e.strong)), weak = (R.weak || ev.filter(e => !e.strong));
    evBox.append(...[].concat(
      fbEvGroup('Affected parts', 'what the comment touches', aff.slice(0, 8), e => fbEvCard(e, ta, used(e)), 'Nothing yet. Ask Claude to read the review: it adds places the rules missed.'),
      aff.length > 8 ? [h('details', { class: 'fb-weak' }, h('summary', null, (aff.length - 8) + ' more'), aff.slice(8).map(e => fbEvCard(e, ta, used(e))))] : [],
      weak.length ? [h('details', { class: 'fb-weak' }, h('summary', null, weak.length + ' weaker match' + (weak.length === 1 ? '' : 'es') + ' (shared words only)'), weak.map(e => fbEvCard(e, ta, used(e))))] : [],
      fbEvGroup('Writing you can reuse', 'already in the paper', R.reuse || [], e => h('div', { class: 'fb-ev reuse' + (used(e) ? ' used' : '') }, h('div', { class: 'fb-evh' }, h('span', null, h('span', { class: 'fb-evk' }, 'paper'), h('button', { class: 'linkbtn fb-evn', onclick: () => fbOpenEv(e) }, e.name))),
        h('div', { class: 'fb-evq' }, rxMathText(trunc(e.markdown || e.quote, 220))), h('div', { class: 'fb-evw' }, e.why),
        READONLY ? null : h('div', { class: 'btnrow fb-eva' }, h('button', { class: 'btn sm', onclick: () => fbQuoteIn(ta, e.markdown || e.quote) }, 'Quote in answer'), h('button', { class: 'btn sm', onclick: () => fbCopy(e.markdown || e.quote, 'Sentence') }, 'Copy as Markdown'), h('button', { class: 'btn sm', onclick: () => fbInsert(ta, '[@' + e.name + ']') }, 'Cite'))), 'No sentence in the paper shares enough words with this question.'),
      fbEvGroup('Only in the repo', 'not in the paper', R.repo || [], e => h('div', { class: 'fb-ev repo' + (used(e) ? ' used' : '') }, h('div', { class: 'fb-evh' }, h('span', null, h('span', { class: 'fb-evk' }, 'code'), h('button', { class: 'linkbtn fb-evn', onclick: () => fbOpenEv(e) }, e.name)),
        READONLY ? null : used(e) ? h('span', { class: 'fb-used' }, '✓ cited') : h('button', { class: 'btn sm', onclick: () => fbInsert(ta, '[@' + e.name + ']') }, 'Cite')),
        h('div', { class: 'fb-evq mono' }, trunc(e.quote, 160)), h('div', { class: 'fb-evw' }, e.why)), 'Every setting Lemmata found for this issue is stated in the paper.'))); };
  ta.addEventListener('input', () => { RX.fbDraft = RX.fbDraft || {}; RX.fbDraft[p.id] = ta.value; clear(prev); prev.append(...[].concat(fbAnswerView(ta.value, all))); drawEv(); count(); });
  drawEv(); count();
  const save = async (extra, msg) => { const r2 = await rvPost('/api/reviews/answer', Object.assign({ id: p.id, text: ta.value }, extra || {}), msg); if (r2 && RX.fbDraft) delete RX.fbDraft[p.id]; return r2; };
  return h('div', { class: 'fb-main' }, h('div', { class: 'fb-ask' }, p.ask || p.title || trunc(p.text, 200)),
    R.error ? h('p', { class: 'small fb-warn' }, 'Lemmata could not prepare the rebuttal view for this issue: ' + R.error) : null,
    h('div', { class: 'fb-cols' }, h('div', null, fbNotes(p), fbQuestions(D, r, p, R, openIds),
      h('div', { class: 'fb-lbl' }, isRev ? 'My reply ' : 'Your idea, in your words ', h('span', { class: 'fb-lbls' }, 'Markdown, math in $…$ · [@…] cites evidence')), ta,
      h('div', { class: 'btnrow' }, cnt),
      h('div', { class: 'fb-lbl' }, 'How it reads ', h('span', { class: 'fb-lbls' }, 'citations open the file')), prev,
      a.unknown && a.unknown.length ? h('p', { class: 'small fb-warn' }, 'These citations name no evidence: ' + a.unknown.join(', ')) : null,
      READONLY ? null : h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => save(null, 'Saved.') }, 'Save'),
        isRev ? h('button', { class: 'btn sm', title: 'Marks this answer as your reply; it is compiled for OpenReview at the bottom of the page either way', onclick: () => save({ reply: true }, 'Marked as your reply.') }, p.reply_ok ? 'Update my reply' : 'Mark as my reply') : null,
        p.reply_ok ? plainChip('✓', 'Reply', 'fine') : null),
      fbChallenge(D, r, p, R)),
    evBox),
    h('div', { class: 'fb-foot' }, h('button', { class: 'btn sm', onclick: () => fbGo(p, 1) }, '‹ What they ask'),
      READONLY ? null : h('button', { class: 'btn primary', onclick: async ev2 => { ev2.currentTarget.disabled = true; const ok = await save(); if (ok) { const t2 = await rxPost('/api/reviews/todos', { id: p.id }); if (t2) { RX.reviews = t2; } } fbGo(p, 3); } }, 'Turn my answer into to-dos ›')));
}
function fbTodoRow(D, p, st, i, steps, acc, prog) {
  const pr = prog.find(y => y.step === st.id), chip = pr ? FB_STATE_CHIP[pr.state] : null, k = FB_TODO[st.lane] || [st.lane, ''];
  const kind = h('select', { class: 'rv2-sel fb-tk ' + k[1], 'aria-label': 'Kind of to-do ' + (i + 1), disabled: READONLY || acc ? '' : null }, Object.keys(FB_TODO).map(x => h('option', { value: x, selected: st.lane === x ? '' : null }, FB_TODO[x][0])));
  kind.addEventListener('change', () => { st.lane = kind.value; fbSave(p, steps); });
  const txt = h('input', { type: 'text', class: 'fb-tt', value: st.text, 'aria-label': 'To-do ' + (i + 1), disabled: READONLY || acc ? '' : null });
  txt.addEventListener('change', () => { if (txt.value.trim()) { st.text = txt.value.trim(); fbSave(p, steps); } });
  return h('div', { class: 'fb-todo' }, kind, h('div', null, txt, h('div', { class: 'fb-tf' }, st.places.length ? st.places.map(pid => h('span', { class: 'fb-chip' }, fbPlaceName(D, p, pid),
    READONLY || acc ? null : h('button', { class: 'linkbtn', 'aria-label': 'Take it out of this to-do', onclick: () => { st.places = st.places.filter(y => y !== pid); fbSave(p, steps); } }, '×'))) :
    h('span', { class: 'muted' }, st.lane === 'reply' ? 'changes no file' : 'no place yet: add one from “Where it lands” below'), pr && pr.changed.length ? h('span', { class: 'muted' }, ' · changed: ' + pr.changed.join(', ')) : null)),
    chip ? plainChip(chip[0], chip[1], chip[2]) : READONLY || acc ? h('span') : h('button', { class: 'linkbtn small', onclick: () => fbSave(p, steps.filter(y => y !== st)) }, 'Remove'));
}
function fbStage3(D, r, p) {
  const T = p.trace || {}, steps = fbSteps(p), acc = !!(p.plan || {}).accepted, prog = T.progress || [];
  const nl = h('select', { class: 'rv2-sel', 'aria-label': 'Kind of new to-do' }, Object.keys(FB_TODO).map(x => h('option', { value: x }, FB_TODO[x][0])));
  const nt = h('input', { type: 'text', class: 'fb-tt', placeholder: 'Another to-do, in your words', 'aria-label': 'New to-do' });
  const add = () => { if (!nt.value.trim()) return; steps.push({ lane: nl.value, text: nt.value.trim(), places: [], files: [] }); fbSave(p, steps); };
  nt.addEventListener('keydown', ev => { if (ev.key === 'Enter') add(); });
  const C = T.check, G = C && C.digest, planned = new Set(steps.flatMap(s => s.places));
  return h('div', { class: 'fb-main' }, h('div', { class: 'fb-lbl', style: 'margin-top:0' }, acc ? 'Your to-dos, accepted ' + dmon(p.plan.accepted) + ' (each is a task)' : 'Your to-dos for this issue ', acc ? null : h('span', { class: 'fb-lbls' }, 'from your answer; edit freely')),
    steps.length ? steps.map((st, i) => fbTodoRow(D, p, st, i, steps, acc, prog)) : h('p', { class: 'muted small' }, 'No to-dos yet. Write “We will …” sentences in your answer and turn them into to-dos, or add them here.'),
    READONLY || acc ? null : h('div', { class: 'btnrow fb-new' }, nl, nt, h('button', { class: 'btn sm', onclick: add }, 'Add')),
    G ? [h('div', { class: 'fb-lbl' }, 'Lemmata checks these to-dos ', h('span', { class: 'fb-lbls' }, G.needs.length ? G.needs.length + ' need' + (G.needs.length === 1 ? 's' : '') + ' you' : 'nothing needs you')),
      h('div', { class: 'fb-needs' }, G.needs.length ? G.needs.map(n => fbNeed(D, p, n, T)) : h('div', { class: 'muted small' }, 'All clear.'))] : null,
    T.lanes ? h('details', { class: 'fb-full small' }, h('summary', null, 'Where it lands, per to-do, and everything Lemmata found'), fbMap(D, p, T, planned), G ? h('div', { class: 'fb-cards' }, G.cards.map(c => fbCard(D, p, c))) : null, C ? fbCheckAll(D, p, T) : null) : null,
    h('div', { class: 'fb-foot' }, h('button', { class: 'btn sm', onclick: () => fbGo(p, 2) }, '‹ Your answer'),
      READONLY || acc || !steps.length ? h('span') : h('button', { class: 'btn primary', onclick: ev => { ev.currentTarget.disabled = true; rvPost('/api/reviews/accept', { id: p.id }, 'Each to-do is a task now.'); } }, 'Accept: add ' + steps.length + ' to-do' + (steps.length === 1 ? '' : 's') + ' to Tasks')));
}
function rvReview(D, r) {
  const iss = fbIssues(r), strengths = r.points.filter(p => p.part === 'strength'), m = r.meta || {};
  RX.fbSel = RX.fbSel || {};
  const order = iss.filter(p => p.state !== 'dismissed').concat(iss.filter(p => p.state === 'dismissed'));
  const sel = order.find(p => p.id === RX.fbSel[r.id]) || order[0];
  const short = v => String(v || '').split(':')[0].trim();
  const meta = [m.rating ? 'rating ' + short(m.rating) : '', m.confidence ? 'confidence ' + short(m.confidence) : '', 'pasted ' + dmon(r.created)].filter(Boolean).join(' · ');
  const done = iss.filter(p => p.done || (p.plan || {}).accepted).length;
  const head = h('div', { class: 'fb-top', id: 'fb-top-' + r.id }, h('h2', { class: 'fb-rt' }, r.reviewer), h('span', { class: 'fb-tag' }, (D.sources || {})[r.source] || 'Reviewer'), h('span', { class: 'muted small' }, meta),
    h('span', { class: 'grow' }), h('span', { class: 'muted small' }, done + ' of ' + iss.length + ' issues done'),
    READONLY ? null : h('button', { class: 'linkbtn small', title: 'Remove this review and its points (their tasks stay)', onclick: () => rvPost('/api/reviews/remove', { id: r.id }, 'Removed.') }, 'Remove'));
  if (!sel) return h('section', { class: 'dsec fb-rev' }, head, h('p', { class: 'muted' }, 'Nothing to answer in this feedback.'));
  const i = order.indexOf(sel), st = fbStageOf(sel);
  const nav = h('div', { class: 'fb-nav' }, h('div', { class: 'muted small fb-navh' }, iss.length + ' issue' + (iss.length === 1 ? '' : 's') + ', from ' + iss.reduce((a, p) => a + (p.parts || [1]).length, 0) + ' weaknesses and questions'),
    order.map(p => fbNavItem(r, p, p === sel)),
    strengths.length ? h('div', { class: 'muted small fb-str' }, 'Strengths they named: ' + strengths.map(p => trunc(p.text, 80)).join(' · ')) : null);
  return h('section', { class: 'dsec fb-rev' }, head, fbStepper(sel),
    h('div', { class: 'fb-grid' }, nav, st === 1 ? fbStage1(D, r, sel, i, order.length) : st === 2 ? fbStage2(D, r, sel) : fbStage3(D, r, sel)));
}
function rvPaste() {
  const ta = h('textarea', { rows: '8', class: 'rx-ta', id: 'rv-text', 'aria-label': 'The review', placeholder: 'Paste the feedback as it was given: a professor\'s comment, lab-meeting notes, or a review with its headings, e.g.\nWeaknesses:\n1. Eq. (3) uses x for two things.\n2. Section 4 claims more than Table 2 shows.\nQuestions:\n- How is the threshold chosen?\nRating: 4' });
  const who = h('input', { type: 'text', id: 'rv-who', 'aria-label': 'Who wrote it', placeholder: 'Who wrote it, e.g. Reviewer 2 (or Advisor)' });
  const src = h('select', { id: 'rv-src', class: 'rv2-sel', 'aria-label': 'Where it comes from' }, [['professor', 'Professor or advisor'], ['lab', 'Lab meeting'], ['coauthor', 'Co-author'], ['reviewer', 'Reviewer'], ['self', 'Myself']].map(([k, w]) => h('option', { value: k }, w)));
  return h('div', { class: 'card rv2-paste' }, ta, h('div', { class: 'btnrow' }, src, who, h('button', { class: 'btn primary', id: 'rv-add', onclick: async ev => {
    if (!ta.value.trim()) return;
    ev.currentTarget.disabled = true;
    const btn = ev.currentTarget;
    RX.rvPasteOpen = false;
    const r = await rvPost('/api/reviews', { text: ta.value, reviewer: who.value.trim() || null, source: src.value }, 'Split into issues.');
    if (!r) btn.disabled = false;
  } }, 'Split into issues')), rvFiles(), h('p', { class: 'muted small' }, 'Lemmata splits it into issues. For each: what they ask, your answer with the evidence Lemmata finds, then your to-dos, which Lemmata checks against the research. Nothing becomes a task until you accept it.'));
}
/* S71: reviews as text files, one per reviewer (as copied from OpenReview); the file name names the reviewer */
function rvFiles() {
  const inp = h('input', { type: 'file', multiple: '', accept: '.txt,.md,.markdown,text/plain,text/markdown', class: 'fb-file', 'aria-label': 'Review files' });
  const st = h('span', { class: 'muted small' });
  inp.addEventListener('change', async () => {
    const files = Array.from(inp.files || []);
    if (!files.length) return;
    let n = 0, last = null;
    for (const f of files) {
      if (f.size > 60000) { toast(f.name + ' is too large (60 KB at most).'); continue; }
      st.textContent = 'Reading ' + f.name + '…';
      const text = await f.text();
      if (!text.trim()) continue;
      let who = f.name.replace(/\.(txt|md|markdown)$/i, '').replace(/[_-]+/g, ' ').trim() || 'Reviewer';
      who = who.charAt(0).toUpperCase() + who.slice(1);
      last = await rxPost('/api/reviews', { text, reviewer: who.slice(0, 80), source: 'reviewer' });      // files are reviews (OpenReview)
      if (last) n++;
    }
    st.textContent = '';
    if (last) { RX.rvPasteOpen = false; RX.reviews = last; toast(n + ' review' + (n === 1 ? '' : 's') + ' read and split into issues.'); renderPage(true); renderLeft(); }
  });
  return h('div', { class: 'btnrow fb-files' }, h('span', { class: 'small' }, 'Or choose review files'), inp, st, h('span', { class: 'muted small' }, 'one .txt or .md per reviewer, as copied from OpenReview; the file name names the reviewer'));
}
/* S71: compile for OpenReview. Settings, then per reviewer the reply as OpenReview shows it and as Markdown, what Lemmata
   changed (form only; the words stay), and what needs the researcher. */
function fbOpenIssue(pid) {
  const o = ((RX.reviews || {}).reviews || []).find(x => x.points.some(y => y.id === pid));
  if (!o) return;
  RX.fbSel = RX.fbSel || {}; RX.fbSel[o.id] = pid; RX.fbStage = RX.fbStage || {}; RX.fbStage[pid] = 2; renderPage(true);
  const el = document.getElementById('fb-top-' + o.id); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'start' });
}
function fbMdShow(md, unescape) {
  const inline = s => String(s).split(/(\$\$[^$]+\$\$|\$[^$\n]+\$|\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)/).map(x => {
    if (/^\$\$[\s\S]+\$\$$/.test(x) || /^\$[^$]+\$$/.test(x)) { const disp = x.startsWith('$$'); let m = x.slice(disp ? 2 : 1, disp ? -2 : -1); if (unescape) m = m.replace(/\\\\/g, '\u0000').replace(/\\([_*])/g, '$1').replace(/\u0000/g, '\\');
      const el = h('span', { class: 'fb-mm' + (disp ? ' disp' : '') }); try { if (window.katex) { katex.render(m, el, { throwOnError: false, displayMode: disp }); return el; } } catch (e) { /* plain */ } el.textContent = m; return el; }
    if (/^\*\*.+\*\*$/.test(x)) return h('b', null, x.slice(2, -2));
    if (/^\*.+\*$/.test(x)) return h('i', null, x.slice(1, -1));
    if (/^`.+`$/.test(x)) return h('code', null, x.slice(1, -1));
    return x.replace(/\\([_*\\])/g, '$1');
  });
  return String(md || '').split(/\n{2,}/).map(b => {
    const ls = b.split('\n');
    if (ls.every(l => l.startsWith('>'))) return h('blockquote', null, inline(ls.map(l => l.replace(/^>\s?/, '')).join(' ')));
    if (ls.every(l => /^(- |\d+\. )/.test(l))) return h(/^\d/.test(ls[0]) ? 'ol' : 'ul', null, ls.map(l => h('li', null, inline(l.replace(/^(- |\d+\. )/, '')))));
    return h('p', null, inline(b.replace(/\n/g, ' ')));
  });
}
function fbSettings(D) {
  const S = (D.rebuttal || {}).settings || {};
  const f = (k, attrs) => { const el = h('input', Object.assign({ type: 'text', value: S[k] == null ? '' : String(S[k]), 'aria-label': k, disabled: READONLY ? '' : null }, attrs || {})); return el; };
  const venue = f('venue', { placeholder: 'e.g. WWW 2026 (OpenReview)' }), closes = f('closes', { placeholder: '2027-01-13' }), limit = f('limit', { type: 'number', min: '500', max: '100000', step: '100' });
  const links = h('select', { class: 'rv2-sel', 'aria-label': 'Evidence citations in the reply', disabled: READONLY ? '' : null }, [['drop', 'removed'], ['words', 'kept as words, e.g. (build.py:164)']].map(([k, w]) => h('option', { value: k, selected: S.links === k ? '' : null }, w)));
  const esc = h('input', { type: 'checkbox', checked: S.escape !== false ? '' : null, 'aria-label': 'Escape math for Markdown', disabled: READONLY ? '' : null });
  const save = () => rvPost('/api/reviews/rebuttal', { venue: venue.value, closes: closes.value, limit: +limit.value || 5000, links: links.value, escape: esc.checked }, 'Saved.');
  return h('details', { class: 'fb-set', open: RX.fbSetOpen ? '' : null, ontoggle: ev => { RX.fbSetOpen = ev.target.open; } }, h('summary', null, h('b', null, 'Rebuttal settings'), h('span', { class: 'muted small' }, ' · ' + [S.venue, S.closes ? 'closes ' + S.closes : '', (S.limit || 5000) + ' characters per reply'].filter(Boolean).join(' · '))),
    h('div', { class: 'fb-setg' }, h('label', null, 'Venue'), venue, h('label', null, 'Rebuttal closes'), closes, h('label', null, 'Characters per reply'), h('div', null, limit, h('span', { class: 'muted small' }, ' OpenReview’s comment field takes 5,000 unless the venue says otherwise')),
      h('label', null, 'Evidence citations'), links, h('label', null, 'Math'), h('label', { class: 'small' }, esc, ' escape backslashes and _ inside $…$ (OpenReview’s Markdown fields need it; untick if the preview on OpenReview shows doubled backslashes)')),
    READONLY ? null : h('div', { class: 'btnrow' }, h('button', { class: 'btn sm primary', onclick: save }, 'Save settings')));
}
function fbCompile(D) {
  const C = D.rebuttal; if (!C) return null;
  if (C.error) return rxSection('Compile for OpenReview', null, null, h('p', { class: 'small fb-warn' }, 'Lemmata could not compile the replies: ' + C.error));
  const blocks = C.blocks || [];
  if (!blocks.length && !C.general) return null;
  RX.fbTab = RX.fbTab || (blocks[0] ? blocks[0].review : 'general');
  const tabs = blocks.map(b => ({ id: b.review, label: b.reviewer + ' · ' + b.chars.toLocaleString() + ' chars' + (b.parts.length > 1 ? ', split in ' + b.parts.length : ''), b })).concat([{ id: 'general', label: 'General comment' }]);
  const cur = tabs.find(x => x.id === RX.fbTab) || tabs[0];
  const view = RX.fbView || 'show';
  const errs = C.checks.filter(x => x.level === 'err').length, warns = C.checks.length - errs;
  const checks = h('div', { class: 'fb-cchk' }, h('div', { class: 'fb-ckh' }, 'Needs you', h('span', { class: 'hm-n' }, String(C.checks.length))),
    C.checks.length ? C.checks.map(x => h('div', { class: 'fb-crow' }, h('span', { class: 'fb-dot ' + (x.level === 'err' ? 'r' : 'o'), 'aria-hidden': 'true' }), h('span', { class: 'small grow' }, x.text),
      x.point ? h('button', { class: 'btn sm', onclick: () => fbOpenIssue(x.point) }, x.kind === 'promise' ? 'Open to-dos' : 'Open') : null)) : h('div', { class: 'muted small' }, 'Nothing: every answer checks out.'),
    h('div', { class: 'fb-ckh', style: 'margin-top:12px' }, 'What Lemmata changed ', h('span', { class: 'muted small' }, 'form only; your words stay')),
    C.changes.length ? C.changes.map(x => h('div', { class: 'fb-crow' }, h('span', { class: 'fb-dot g', 'aria-hidden': 'true' }), h('span', { class: 'small grow' }, h('b', null, x.what), ' ', h('span', { class: 'mono' }, trunc(x.from, 50)), x.to ? [' → ', h('span', { class: 'mono' }, trunc(x.to, 50))] : null, x.n > 1 ? h('span', { class: 'muted' }, ' ×' + x.n) : null))) : h('div', { class: 'muted small' }, 'Nothing needed changing.'));
  let body;
  if (cur.id === 'general') {
    const g = h('textarea', { class: 'rx-ta', rows: '6', 'aria-label': 'General comment to all reviewers', placeholder: 'Optional: a comment to all reviewers, in your words (Markdown, math in $…$).', disabled: READONLY ? '' : null }, (C.settings || {}).general || '');
    body = [g, READONLY ? null : h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/rebuttal', { general: g.value }, 'Saved.') }, 'Save')),
      C.general ? [h('div', { class: 'muted small' }, C.general.chars.toLocaleString() + ' of ' + C.limit.toLocaleString() + ' characters'), h('div', { class: 'fb-mdv' }, view === 'show' ? fbMdShow(C.general.markdown, C.settings.escape !== false) : h('pre', { class: 'fb-raw' }, C.general.markdown)),
        h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => fbCopy(C.general.markdown, 'General comment') }, 'Copy'))] : null];
  } else {
    const b = cur.b;
    const op = h('textarea', { class: 'rx-ta', rows: '2', 'aria-label': 'Opening lines to ' + b.reviewer, placeholder: 'Optional opening lines to ' + b.reviewer + ', in your words.', disabled: READONLY ? '' : null }, b.opening || '');
    body = [h('div', { class: 'btnrow' }, op, READONLY ? null : h('button', { class: 'btn sm', onclick: () => rvPost('/api/reviews/rebuttal', { review: b.review, opening: op.value }, 'Saved.') }, 'Save')),
      h('div', { class: 'muted small' }, b.answered + ' of ' + b.issues + ' issues answered'),
      b.parts.length ? b.parts.map((pt, i) => h('div', { class: 'fb-part' }, h('div', { class: 'btnrow' }, h('b', { class: 'small' }, b.parts.length > 1 ? 'Comment ' + (i + 1) + ' of ' + b.parts.length : 'One comment'),
        h('span', { class: 'muted small grow' }, pt.chars.toLocaleString() + ' of ' + C.limit.toLocaleString() + ' characters'), h('button', { class: 'btn sm', onclick: () => fbCopy(pt.markdown, 'Comment') }, 'Copy')),
        h('div', { class: 'fb-meter' }, h('i', { style: 'width:' + Math.min(100, Math.round(100 * pt.chars / C.limit)) + '%', class: pt.chars > C.limit ? 'over' : '' })),
        h('div', { class: 'fb-mdv' }, view === 'show' ? fbMdShow(pt.markdown, C.settings.escape !== false) : h('pre', { class: 'fb-raw' }, pt.markdown)))) :
        h('p', { class: 'muted small' }, 'No answer yet for ' + b.reviewer + '.')];
  }
  const head = h('div', { class: 'btnrow fb-ctabs' }, tabs.map(x => h('button', { class: 'fb-ctab' + (x === cur ? ' on' : ''), onclick: () => { RX.fbTab = x.id; renderPage(true); } }, x.label)));
  const vt = h('div', { class: 'fb-vt' }, [['show', 'How it shows on OpenReview'], ['md', 'Markdown']].map(([k, w]) => h('button', { class: 'fb-ctab' + (view === k ? ' on' : ''), onclick: () => { RX.fbView = k; renderPage(true); } }, w)));
  return h('section', { class: 'dsec fb-comp', id: 'fb-compile' }, h('h3', null, 'Compile for OpenReview', h('span', { class: 'hm-n' }, errs ? errs + ' to fix' : warns ? warns + ' to look at' : 'ready')),
    h('p', { class: 'muted small' }, 'Your answers, as written, in Markdown with LaTeX math that OpenReview shows. Lemmata writes out your paper’s macros, \\cite and \\ref, turns text commands into Markdown and makes the math safe; it changes no word. Your notes are never part of it.'),
    fbSettings(D), head, h('div', { class: 'fb-cgrid' }, checks, h('div', null, vt, body)),
    h('div', { class: 'btnrow' }, h('a', { class: 'btn sm primary', href: apiUrl('/api/rebuttal.md') }, '↓ rebuttal.md'), h('span', { class: 'muted small' }, 'All reviewers in one file, one heading per comment to paste.')));
}
/* S74: the topic board. Reviewers share topics and ask different things about them. One row per topic; its status is the first
   of five checks that has not passed (understood, my position, answers the ask, proven, consistent) and is computed, never set
   by hand. Everything comes from D.board (engine/topics.py); every change is one POST to /api/reviews/topics. */
function tbPost(body, msg) { return rvPost('/api/reviews/topics', body, msg); }
function tbSelect(label, opts, cur, onpick, cls) {
  const s = h('select', { class: 'rv2-sel ' + (cls || ''), 'aria-label': label, disabled: READONLY ? '' : null }, opts.map(([k, w]) => h('option', { value: k == null ? '' : k, selected: (cur || '') === (k || '') ? '' : null }, w)));
  s.addEventListener('change', () => onpick(s.value || null));
  return s;
}
function tbInput(label, value, ph, save, area) {
  const el = h(area ? 'textarea' : 'input', { type: area ? null : 'text', rows: area ? '2' : null, class: area ? 'rx-ta tb-ta' : 'fb-in', 'aria-label': label, placeholder: ph, disabled: READONLY ? '' : null, value: area ? null : value || '' }, area ? value || '' : null);
  el.addEventListener('change', () => { if (el.value.trim() !== (value || '')) save(el.value.trim()); });
  return el;
}
const TB_SIG = [['high', 'High'], ['medium', 'Medium'], ['low', 'Low']];
function tbDots(B, t) {
  return h('span', { class: 'tb-dots' }, B.checks.map(c => { const k = t.checks[c.id];
    return h('span', { class: 'tb-dot' + (k.ok ? ' ok' : t.at_check === c.id ? ' at' : ''), role: 'img', title: c.label + ': ' + (k.ok ? 'passed' : k.todo || 'not yet'), 'aria-label': c.label + (k.ok ? ' passed' : ' not passed') }, k.ok ? '✓' : ''); }));
}
function tbStep(t, B, i, body) {
  const c = B.checks[i], k = t.checks[c.id];
  return h('div', { class: 'tb-step' + (k.ok ? ' ok' : '') }, h('div', { class: 'tb-sh' }, h('span', { class: 'tb-dot' + (k.ok ? ' ok' : t.at_check === c.id ? ' at' : '') , 'aria-hidden': 'true' }, k.ok ? '✓' : String(i + 1)), h('b', null, c.label),
    h('span', { class: 'muted small' }, k.ok ? 'passed' : k.todo || '')), body);
}
function tbAsks(D, B, t) {
  const others = B.topics.filter(x => x.id !== t.id);
  const rows = t.asks.map(a => h('div', { class: 'tb-ask' + (a.aside ? ' dim' : '') }, h('div', { class: 'tb-aw' }, h('b', null, a.reviewer), ' ', h('span', { class: 'fb-tag' }, a.part), h('div', { class: 'tb-q' }, rxMathText(a.text))),
    h('div', null, a.aside ? h('p', { class: 'muted small' }, 'You marked this as nothing to do.') : null,
      h('label', { class: 'tb-l' }, 'In plain words, they ask'), tbInput('What ' + a.reviewer + ' ' + a.part + ' asks', a.ask, 'What do they want to know or see?', v => tbPost({ op: 'ask', id: t.id, ask_id: a.id, ask: v }), true),
      h('label', { class: 'tb-l' }, 'What would settle it'), tbInput('What settles ' + a.reviewer + ' ' + a.part, a.settles, 'A reason, a number, a run, a sentence in the paper', v => tbPost({ op: 'ask', id: t.id, ask_id: a.id, settles: v })),
      READONLY ? null : h('div', { class: 'btnrow' }, a.ok ? plainChip('', 'understood', 'fine') : h('button', { class: 'btn sm primary', disabled: a.ask ? null : '', title: a.ask ? '' : 'Write it in plain words first', onclick: () => tbPost({ op: 'ask', id: t.id, ask_id: a.id, ok: true }) }, 'Yes, that is what they ask'),
        a.by === 'Claude' && !a.ok ? h('span', { class: 'tag' }, 'Claude’s wording') : null, h('span', { class: 'grow' }),
        others.length ? tbSelect('Move this ask to another topic', [[null, 'Move to…']].concat(others.map(o => [o.id, trunc(o.title, 40)])), null, v => v && tbPost({ op: 'ask', id: t.id, ask_id: a.id, to: v }, 'Moved.')) : null,
        h('button', { class: 'linkbtn small', title: 'Takes it out of this topic; the comment stays in the review', onclick: () => tbPost({ op: 'ask', id: t.id, ask_id: a.id, remove: true }) }, 'Take out')))));
  const add = READONLY ? null : tbSelect('Add a comment to this topic', [[null, '+ Add a comment to this topic…']].concat(B.parts.map(x => [x.review + '|' + x.label, x.reviewer + ' ' + x.label])), null, v => { if (v) { const [r, p] = v.split('|'); tbPost({ op: 'add_ask', id: t.id, review: r, part: p }); } });
  return [rows, add ? h('div', { class: 'btnrow' }, add, h('span', { class: 'muted small' }, 'A comment that asks two things can be in two topics.')) : null];
}
function tbPosition(B, t) {
  return h('div', null, h('div', { class: 'btnrow' }, Object.keys(B.stances).map(k => h('button', { class: 'fb-ctab' + (t.stance === k ? ' on' : ''), 'aria-pressed': t.stance === k ? 'true' : 'false', disabled: READONLY ? '' : null, onclick: () => tbPost({ op: 'topic', id: t.id, stance: k }) }, B.stances[k]))),
    tbInput('My position on ' + t.title, t.position, 'In one sentence, before you look for evidence: what do you think, and why? Claude never sees this.', v => tbPost({ op: 'topic', id: t.id, position: v }), true));
}
function tbAnswers(B, t) {
  return [t.asks.filter(a => !a.aside).map(a => { const ss = B.answers[a.point] || [];
    return h('div', { class: 'tb-an' }, h('div', null, h('b', null, a.reviewer), ' ', h('span', { class: 'fb-tag' }, a.part), h('div', { class: 'small' }, a.ask || h('span', { class: 'muted' }, trunc(a.text, 120)))),
      h('div', null, ss.length ? tbSelect('The sentence that answers ' + a.reviewer + ' ' + a.part, [[null, a.moved ? 'You edited that sentence; pick it again…' : 'Which sentence of your reply answers this?']].concat(ss.map(s => [s, trunc(s.replace(/\s+/g, ' '), 110)])), a.linked ? a.sentence : null, v => tbPost({ op: 'ask', id: t.id, ask_id: a.id, sentence: v || '' }), 'tb-wide') : h('span', { class: 'muted small' }, 'No reply yet.'),
        h('button', { class: 'linkbtn small', onclick: () => fbOpenIssue(a.point) }, ss.length ? 'Open the reply' : 'Write the reply'))); }),
    t.checks.answers.slow.length ? h('p', { class: 'small tb-tip' }, 'Verdict first: ' + t.checks.answers.slow.map(pid => { const a = t.asks.find(x => x.point === pid); return a ? 'the reply to ' + a.reviewer + ' ' + a.part : ''; }).filter(Boolean).join(', ') + ' opens with thanks or an introduction. A reader looks for yes or no in the first sentence.') : null];
}
/* S75: runs from the log (VS Code terminal, results watcher, coding agent) tied to a claim on the board */
const TB_ST = { failed: ['failed', 'fix'], uncommitted: ['uncommitted code', 'look'], 'not in github': ['commit not in GitHub', 'look'], gone: ['no longer in the log', 'ign'] };
function tbWhen(t) { return (t || '').slice(0, 16).replace('T', ' '); }
function tbNums(m) { return Object.entries(m || {}).slice(0, 6).map(([k, v]) => k + ' ' + (Number.isInteger(v) ? v : +v.toPrecision(4))).join(', '); }
function tbLogOpts(B, skip) { return B.log.filter(x => !skip.includes(x.id)).map(x => [x.id, tbWhen(x.time) + ' · ' + trunc(x.command, 60) + (x.state === 'failed' ? ' · failed' : tbNums(x.metrics) ? ' · ' + trunc(tbNums(x.metrics), 40) : '')]); }
function tbLogged(B, t, r) {
  const post = b => tbPost(Object.assign({ op: 'run', id: t.id, run_id: r.id }, b)), opts = tbLogOpts(B, r.logged || []);
  return h('div', { class: 'tb-logs' }, r.log.map(x => { const st = TB_ST[x.state];
    return h('div', { class: 'tb-log small' }, h('div', null, h('code', null, trunc(x.command || x.id, 110)), h('div', { class: 'muted' }, [tbWhen(x.time), x.host, x.sha && 'commit ' + x.sha, tbNums(x.metrics) || 'no numbers logged', x.files[0]].filter(Boolean).join(' · '))),
      st ? plainChip('', st[0], st[1]) : null, READONLY ? null : h('button', { class: 'linkbtn small', onclick: () => post({ unlink: x.id }) }, 'Unlink')); }),
  r.newer ? h('div', { class: 'small tb-tip' }, 'You ran this command again on ' + tbWhen(r.newer.time) + (tbNums(r.newer.metrics) ? ' (' + tbNums(r.newer.metrics) + ')' : '') + '. ', READONLY ? null : h('button', { class: 'linkbtn small', onclick: () => post({ link: r.newer.id }) }, 'Link it too')) : null,
  READONLY || !opts.length ? null : tbSelect('Link a logged run', [[null, r.log.length ? 'Link another logged run…' : 'Link a logged run…']].concat(opts), null, v => v && post({ link: v }), 'tb-wide'),
  !B.log.length && !r.log.length ? h('span', { class: 'muted small' }, 'No runs logged yet. The VS Code extension logs what you run in its terminal.') : null);
}
function tbRun(B, t, r) {
  const save = (k, v) => tbPost(Object.assign({ op: 'run', id: t.id, run_id: r.id }, { [k]: v }));
  const exc = tbInput('The exception', r.exception, 'Where does it not hold?', v => save('exception', v));
  return h('div', { class: 'tb-run' }, h('div', { class: 'tb-rg' }, h('label', null, 'Claim it tests'), tbInput('Claim it tests', r.claim, '', v => v && save('claim', v)), h('label', null, 'What would change my mind'), tbInput('What would change my mind', r.change_mind, 'Write it before you run it', v => save('change_mind', v)),
    h('label', null, 'From your run log'), tbLogged(B, t, r),
    h('label', null, 'Result'), tbInput('Result', r.result, 'File, table or run', v => save('result', v)), h('label', null, 'Exception, if any'), exc,
    h('label', null, 'Does the conclusion survive?'), h('div', { class: 'btnrow' }, tbSelect('Verdict', [[null, 'Not known yet']].concat(Object.entries(B.verdicts)), r.verdict, v => tbPost({ op: 'run', id: t.id, run_id: r.id, verdict: v, exception: exc.value.trim() })),
      READONLY ? null : h('button', { class: 'linkbtn small', onclick: () => tbPost({ op: 'run', id: t.id, run_id: r.id, remove: true }) }, 'Remove'))));
}
/* one click: the run goes to the entry for the same sentence or table, or a new one; the verdict stays yours */
function tbLinkFound(t, r, a) {
  const claim = r.kind === 'table' ? 'Table in the reply to ' + (a ? a.reviewer + ' ' + a.part : 'a reviewer') : trunc(r.text, 280), same = t.runs.find(x => x.claim === claim);
  tbPost(Object.assign({ op: 'run', id: t.id, link: r.found.id }, same ? { run_id: same.id } : { claim }), 'Linked. Say whether the conclusion survives.');
}
function tbProof(B, t) {
  const need = t.proof.filter(r => !r.label), have = t.proof.filter(r => r.label);
  const row = (r, who) => { const a = t.asks.find(x => x.point === r.point);
    return h('div', { class: 'tb-pr' + (r.label ? '' : ' need') }, h('div', null, h('div', { class: 'small' }, who === true ? h('span', { class: 'muted' }, (a ? a.reviewer + ' ' + a.part : '') + ' · ') : null, rxMathText(r.text)), r.why ? h('div', { class: 'small ' + (r.missing.length ? 'fb-warn' : 'muted') }, r.why) : null,
      r.found && !READONLY ? h('div', { class: 'small' }, (r.found.of > 1 ? r.found.n + ' of ' + r.found.of + ' numbers are' : 'Found') + ' in your log: ', h('code', null, trunc(r.found.command, 70)), ' ', h('button', { class: 'linkbtn small', onclick: () => tbLinkFound(t, r, a) }, 'Link this run')) : null),
      tbSelect('What this sentence rests on', [[null, r.auto ? 'Back to what Lemmata found' : 'Rests on…']].concat(Object.entries(B.proof_labels)), r.label, v => tbPost({ op: 'proof', point: r.point, key: r.key, label: v }))); };
  const claim = h('input', { type: 'text', class: 'fb-in', 'aria-label': 'New run: the claim it tests', placeholder: 'A new run: which claim does it test?' });
  const add = () => { if (claim.value.trim()) tbPost({ op: 'run', id: t.id, claim: claim.value.trim() }); };
  claim.addEventListener('keydown', ev => { if (ev.key === 'Enter') add(); });
  const by = [...new Set(need.map(r => r.point))].map(pid => [pid, need.filter(r => r.point === pid), t.asks.find(x => x.point === pid)]);
  const groups = by.map(([pid, rs, a]) => h('div', { class: 'tb-pg' }, h('div', { class: 'tb-pgh small' }, h('b', null, (a ? a.reviewer + ' ' + a.part : 'Reply') + ': ' + rs.length + ' with nothing behind ' + (rs.length === 1 ? 'it' : 'them')),
    rs.length > 1 ? tbSelect('What all of these rest on', [[null, 'All of these rest on…']].concat(Object.entries(B.proof_labels)), null, v => v && tbPost({ op: 'proof', point: pid, keys: rs.map(r => r.key), label: v })) : null), rs.map(r => row(r))));
  return [groups, have.length ? h('details', { class: 'fb-weak', open: need.length ? null : '' }, h('summary', null, have.length + ' sentence' + (have.length === 1 ? '' : 's') + ' with something behind ' + (have.length === 1 ? 'it' : 'them')), have.map(r => row(r, true))) : null,
    !t.proof.length ? h('p', { class: 'muted small' }, 'Once a reply is saved, each sentence that states a fact is listed here with what it rests on.') : null,
    h('div', { class: 'tb-l' }, 'Runs for this topic'), t.runs.map(r => tbRun(B, t, r)), READONLY ? null : h('div', { class: 'btnrow fb-new' }, claim, h('button', { class: 'btn sm', onclick: add }, 'Add run'))];
}
function tbDiff(f) {
  const side = s => h('div', { class: 'tb-side' }, h('button', { class: 'linkbtn small', onclick: () => fbOpenIssue(s.point) }, s.reviewer + ' ' + s.label), h('div', { class: 'tb-q' }, trunc(s.quote, 220)));
  return h('div', { class: 'tb-diff' + (f.seen ? ' dim' : '') }, h('div', { class: 'small' }, f.kind === 'claude' ? h('span', { class: 'tag' }, 'Claude') : null, ' ', h('b', null, f.text)), h('div', { class: 'tb-sides' }, side(f.a), side(f.b)),
    READONLY ? null : h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => tbPost({ op: 'seen', key: f.key, undo: f.seen }) }, f.seen ? 'Look at it again' : 'Both are right as they are')));
}
function tbPromise(p, short) {
  return h('div', { class: 'tb-pr' }, h('div', { class: 'small' }, p.point ? h('button', { class: 'linkbtn small', onclick: () => fbOpenIssue(p.point) }, p.reviewer + ' ' + p.label) : h('b', null, p.reviewer), ' ', rxMathText(p.text), !short && p.where.length ? h('div', { class: 'muted' }, 'Names ' + p.where.join(', ')) : null),
    READONLY ? null : h('label', { class: 'small tb-chk' }, h('input', { type: 'checkbox', checked: p.seen ? '' : null, onchange: () => tbPost({ op: 'seen', key: p.key, undo: p.seen }) }), ' in the paper'));
}
function tbConsistent(B, t) {
  const fs = B.differences.filter(f => t.findings.includes(f.key)), cs = B.promises.filter(p => t.claims_done.includes(p.key));
  return [fs.length ? fs.map(tbDiff) : h('p', { class: 'muted small' }, 'No difference found between these replies and the others. Rules compare lists and counts; “Compare my replies” above asks your Claude to look for the rest.'),
    cs.length ? [h('div', { class: 'tb-l' }, 'You say this is already done. Is it in the paper?'), cs.map(p => tbPromise(p, true))] : null];
}
function tbDetail(D, B, t) {
  const others = B.topics.filter(x => x.id !== t.id);
  return h('div', { class: 'tb-det' }, READONLY ? null : h('div', { class: 'btnrow' }, h('div', { class: 'grow' }, tbInput('Topic title', t.title, 'Topic', v => v && tbPost({ op: 'topic', id: t.id, title: v }))),
    others.length ? tbSelect('Merge this topic into another', [[null, 'Merge into…']].concat(others.map(o => [o.id, trunc(o.title, 50)])), null, v => { if (v) { RX.tbOpen = v; tbPost({ op: 'merge', id: t.id, into: v }, 'Merged.'); } }) : null,
    h('button', { class: 'linkbtn small', title: t.worked ? 'Its comments go back to “not in a topic”. Your position and runs in it are lost.' : 'Its comments go back to “not in a topic”', onclick: ev => { if (t.worked && !ev.target.dataset.sure) { ev.target.dataset.sure = '1'; ev.target.textContent = 'Remove with my work?'; return; } tbPost({ op: 'remove', id: t.id }); } }, 'Remove topic')),
  t.exceptions.length ? h('div', { class: 'tb-exc small' }, t.exceptions.map(e => h('div', null, h('b', null, 'Exception to keep in every reply on this topic: '), e.text))) : null,
  tbStep(t, B, 0, tbAsks(D, B, t)), tbStep(t, B, 1, tbPosition(B, t)), tbStep(t, B, 2, tbAnswers(B, t)), tbStep(t, B, 3, tbProof(B, t)), tbStep(t, B, 4, tbConsistent(B, t)));
}
function fbBoard(D) {
  const B = D.board; if (!B) return null;
  if (B.error) return h('section', { class: 'dsec' }, h('h3', null, 'Topics across reviewers'), h('p', { class: 'small fb-warn' }, 'Lemmata could not build the topic board: ' + B.error));
  const C = B.coverage, has = B.topics.length, left = C.missing, will = B.promises.filter(p => p.kind === 'will'), done = B.promises.filter(p => p.kind === 'done');
  const cov = h('div', { class: 'tb-cov small' }, h('span', null, h('b', null, C.placed + ' of ' + C.total), ' comments in a topic'), h('span', null, h('b', null, C.answered + ' of ' + C.total), ' answered'), has ? h('span', null, h('b', null, B.ready + ' of ' + has), ' topics ready to post') : null);
  const claude = agRun('topics', {}, has ? 'Ask Claude to sort the comments again' : 'Ask Claude to sort the comments into topics');
  const cmp = Object.keys(B.answers).length > 1 ? agRun('topics', { target: 'differences' }, 'Compare my replies') : null;
  const nt = h('input', { type: 'text', class: 'fb-in tb-new', 'aria-label': 'New topic', placeholder: 'New topic' });
  const add = () => { if (nt.value.trim()) tbPost({ op: 'new', title: nt.value.trim() }); };
  nt.addEventListener('keydown', ev => { if (ev.key === 'Enter') add(); });
  const P = B.proposal;
  const prop = P && !READONLY ? h('div', { class: 'tb-prop' }, h('b', null, 'Claude suggests ' + P.topics.length + ' topics'), h('ul', { class: 'small' }, P.topics.map(g => h('li', null, g.title, h('span', { class: 'muted' }, ' · ' + g.reviewers.join(', ') + ' · ' + g.asks + ' ask' + (g.asks === 1 ? '' : 's'))))),
    h('div', { class: 'btnrow' }, h('button', { class: 'btn sm primary', onclick: () => tbPost({ op: 'use_proposal' }, 'Topics added. Confirm what each comment asks.') }, 'Use these topics'), h('button', { class: 'btn sm', onclick: () => tbPost({ op: 'drop_proposal' }) }, 'No, thanks'), h('span', { class: 'muted small' }, 'Topics you worked on stay as they are.'))) : null;
  const rows = B.topics.flatMap(t => { const open = RX.tbOpen === t.id;
    return [h('div', { class: 'tb-row' + (open ? ' open' : ''), role: 'row' }, h('button', { class: 'tb-t', 'aria-expanded': open ? 'true' : 'false', onclick: () => { RX.tbOpen = open ? null : t.id; renderPage(true); } }, h('span', { class: 'tb-car', 'aria-hidden': 'true' }, open ? '▾' : '▸'), t.title),
      h('span', { class: 'tb-rv' }, t.reviewers.map(x => h('span', { class: 'fb-tag' }, x.replace(/^Reviewer\s+/i, '')))), tbSelect('Significance of ' + t.title, TB_SIG, t.significance, v => tbPost({ op: 'topic', id: t.id, significance: v }), 'tb-sig ' + t.significance),
      tbDots(B, t), h('span', { class: 'small tb-st' + (t.at_check ? '' : ' ok') }, t.status)), open ? tbDetail(D, B, t) : null]; });
  return h('section', { class: 'dsec tb', id: 'fb-topics' }, h('h3', null, 'Topics across reviewers', has ? h('span', { class: 'hm-n' }, String(has)) : null),
    h('p', { class: 'muted small' }, 'Reviewers often share a topic and ask different things about it. Each topic passes five checks before you post: you understand every ask, you know your position, every ask has its sentence, every fact has something behind it, and your replies agree.'),
    cov, READONLY ? null : h('div', { class: 'btnrow' }, claude, cmp, left.length ? h('button', { class: 'btn sm', onclick: () => tbPost({ op: 'start' }, 'One topic per issue. Merge the ones that belong together.') }, has ? 'Add the ' + left.length + ' left as topics' : 'Start with one topic per issue') : null, h('span', { class: 'grow' }), nt, h('button', { class: 'btn sm', onclick: add }, 'Add')),
    prop, has ? h('div', { class: 'tb-tab' }, h('div', { class: 'tb-row head', 'aria-hidden': 'true' }, h('span', null, 'Topic'), h('span', null, 'Reviewer'), h('span', null, 'Significance'), h('span', null, 'Checks'), h('span', null, 'What is missing')), rows) : null,
    has && left.length ? h('div', { class: 'tb-left' }, h('b', { class: 'small' }, left.length + ' comment' + (left.length === 1 ? ' is' : 's are') + ' in no topic'), left.map(x => h('div', { class: 'small' }, h('span', { class: 'fb-tag' }, x.reviewer.replace(/^Reviewer\s+/i, '') + ' ' + x.label), ' ', trunc(x.text, 130)))) : null,
    B.differences.length ? h('details', { class: 'fb-weak', open: RX.tbD ? '' : null, ontoggle: ev => { RX.tbD = ev.target.open; } }, h('summary', null, h('b', null, 'Differences between replies'), ' · ' + B.differences.filter(f => !f.seen).length + ' to look at'), B.differences.map(tbDiff)) : null,
    B.promises.length ? h('details', { class: 'fb-weak', open: RX.tbP ? '' : null, ontoggle: ev => { RX.tbP = ev.target.open; } }, h('summary', null, h('b', null, 'What you promised'), ' · ' + will.length + ' to do, ' + done.length + ' you say are done · ' + B.promises.filter(p => p.seen).length + ' ticked'),
      done.length ? [h('div', { class: 'tb-l' }, 'You say these are done'), done.map(p => tbPromise(p))] : null, will.length ? [h('div', { class: 'tb-l' }, 'You say you will do these'), will.map(p => tbPromise(p))] : null) : null);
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
  const nr = rxNotReady('Feedback'); if (nr) return nr;
  S.outline = [];
  if (RX.reviews === undefined || RX.reviews === null) { rvLoad().then(() => { const t = S.tabs[S.active]; if (t && t.k === 'reviews') { renderPage(true); renderLeft(); } }); return doc(h('h1', { class: 'ptitle' }, 'Feedback'), h('p', { class: 'muted' }, 'Reading your feedback…')); }
  const D = RX.reviews;
  if (D.error) return doc(h('h1', { class: 'ptitle' }, 'Feedback'), emptyState('!', 'Not available', D.error, [h('button', { class: 'btn', onclick: async () => { RX.reviews = null; await rvLoad(true); renderPage(true); } }, 'Try again')]));
  const c = D.counts, S2 = D.soundness;
  const ans = [c.points ? [rxB(c.open), c.open === 1 ? ' issue waits for your answer, ' : ' issues wait for your answer, ', rxB(c.accepted), ' accepted. ', c.to_reply ? [rxB(c.replies), ' of ', rxB(c.to_reply), ' reviewer replies confirmed. '] : ''] : 'No feedback yet. ',
    S2.counts.open ? [rxB(S2.counts.open), S2.counts.open === 1 ? ' soundness issue is open.' : ' soundness issues are open.'] : 'No soundness issue is open.'];
  const root = doc(rxPageHead('What does the feedback ask, and how will you answer it?', ans), rxBehindNote());
  root.classList.add('wide');
  if (!READONLY) {
    if (!c.points || RX.rvPasteOpen) root.append(rvPaste());
    else root.append(h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => { RX.rvPasteOpen = true; renderPage(true); } }, '+ Paste more feedback')));
  }
  if (c.points && !READONLY) {
    const run = D.reviews.some(r => (r.source || 'reviewer') === 'reviewer') ? agRun('reviews', {}, c.proposed ? 'Ask Claude again for reviewer replies' : 'Ask Claude for reviewer replies') : null;
    const tr = agRun('trace', {}, 'Ask Claude to read the review');
    root.append(h('div', { class: 'btnrow rv2-claude' }, tr, run, h('span', { class: 'muted small' }, c.proposed ? c.proposed + ' open point' + (c.proposed === 1 ? ' has' : 's have') + ' a suggestion from Claude. ' : '', 'Claude groups the review into issues, says in plain words what each asks, checks the criticism against your research, and adds evidence the rules missed, with quotes Lemmata checks. It never writes your answer or your to-dos.')));
  }
  const board = fbBoard(D);      // S74
  if (board) root.append(board);
  D.reviews.slice().reverse().forEach(r => root.append(rvReview(D, r)));
  const comp = fbCompile(D);      // S71: replaces the S49 rebuttal draft
  if (comp) root.append(comp);
  root.append(rvSound(S2));
  return root;
}
RX_PAGES.reviews = pageReviews;
RX_TABS.reviews = ['↩', 'Feedback'];
RX_Q.reviews = 'What does the feedback ask, and how will you answer it?';
RX_SHORT.reviews = 'Feedback';
// the sidebar's count needs the data before the page is opened: load it with the other research views
const rvBaseLoad = rxLoad;
rxLoad = async function () { await rvBaseLoad(); if (!READONLY && RX.loaded && !RX.error) await rvLoad(true); };      // eslint-disable-line no-func-assign
