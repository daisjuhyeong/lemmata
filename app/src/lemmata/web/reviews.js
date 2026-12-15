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
function fbOpenWiki(path) { if (typeof wkOpen === 'function') return wkOpen(path); openTab('wiki'); }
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
  return h('div', { class: 'fb-card' }, h('div', { class: 'fb-ch' }, h('b', null, 'Step ' + c.n), h('span', { class: 'muted' }, ' · ' + trunc(c.text, 90))),
    h('div', { class: 'fb-cr' }, h('span', { class: 'fb-ck2' }, 'Changes'), h('span', null, c.changes.length ? c.changes.map(x => h('span', { class: 'fb-ln ok' }, x)) : h('span', { class: 'muted' }, 'nothing named yet'))),
    h('div', { class: 'fb-cr' }, h('span', { class: 'fb-ck2' }, 'Also moves'), h('span', null, words.length ? words.join(', ') : h('span', { class: 'muted' }, 'nothing downstream'),
      c.rows.length ? h('details', { class: 'fb-cmore' }, h('summary', null, 'show'), h('div', { class: 'fb-chain' }, c.rows.map(r => h('span', { class: 'fb-ln ' + (r.covered ? 'ok' : 'todo'), title: 'Moves because of ' + r.because + (r.quote ? ': ' + r.quote : '') }, (r.covered ? '✓ ' : '! ') + r.name)))) : null)),
    chips.length ? h('div', { class: 'fb-cr' }, h('span', { class: 'fb-ck2' }, 'Not in plan'), h('span', null, chips, ro ? null : h('button', { class: 'btn sm', onclick: () => { const steps = fbSteps(p), st = steps.find(s => s.id === c.step); c.todo.forEach(r => { if (!st.places.includes(r.id)) st.places.push(r.id); }); fbSave(p, steps, 'Added to step ' + c.n + '.'); } }, 'Add to step ' + c.n))) : null,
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
  if (!W.built) return h('div', { class: 'fb-prem' }, head, h('p', { class: 'muted small' }, 'This project has no research wiki yet. ', h('button', { class: 'linkbtn', onclick: () => openTab('wiki') }, 'Build it on the Research wiki page'), ', then ask Claude to check the premises.'));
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
function rvReview(D, r) {
  const c = r.counts, meta = Object.keys(r.meta || {}).map(k => h('span', { class: 'tag', title: k }, k + ': ' + r.meta[k]));
  const hideDone = RX.rvHideDone !== false, pts = r.points.filter(p => !(hideDone && p.done)), hidden = r.points.length - pts.length;
  return h('section', { class: 'dsec rv2-rev' }, h('h3', null, r.reviewer, h('span', { class: 'tag' }, (D.sources || {})[r.source] || 'Reviewer'), h('span', { class: 'hm-n' }, c.open + ' open'), meta,
    h('span', { class: 'grow' }), READONLY ? null : h('button', { class: 'linkbtn small', title: 'Remove this review and its points (their tasks stay)', onclick: () => rvPost('/api/reviews/remove', { id: r.id }, 'Removed.') }, 'Remove')),
  h('p', { class: 'muted small' }, c.points + ' point' + (c.points === 1 ? '' : 's') + ' · ' + c.accepted + ' accepted' + ((r.source || 'reviewer') === 'reviewer' ? ' · ' + c.replies + ' of ' + c.to_reply + ' replies confirmed' : '') + ' · pasted ' + dmon(r.created)),
  pts.map(p => rvPoint(D, p, r.source)),
  hidden ? h('button', { class: 'linkbtn small', onclick: () => { RX.rvHideDone = false; renderPage(true); } }, 'Show ' + hidden + ' done or dismissed') : null);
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
    const r = await rvPost('/api/reviews', { text: ta.value, reviewer: who.value.trim() || null, source: src.value }, 'Split into points.');
    if (!r) btn.disabled = false;
  } }, 'Split into points')), h('p', { class: 'muted small' }, 'Lemmata splits it into points and, for each, finds where it lands: the writing, tables and figures, experiments, code and settings, and claims. You write the plan; Lemmata checks it. Nothing becomes a task until you accept it.'));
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
  const ans = [c.points ? [rxB(c.open), c.open === 1 ? ' point waits for your plan, ' : ' points wait for your plan, ', rxB(c.accepted), ' accepted. ', c.to_reply ? [rxB(c.replies), ' of ', rxB(c.to_reply), ' reviewer replies confirmed. '] : ''] : 'No feedback yet. ',
    S2.counts.open ? [rxB(S2.counts.open), S2.counts.open === 1 ? ' soundness issue is open.' : ' soundness issues are open.'] : 'No soundness issue is open.'];
  const root = doc(rxPageHead('Where does the feedback land, and does your plan cover it?', ans), rxBehindNote());
  root.classList.add('wide');
  if (!READONLY) {
    if (!c.points || RX.rvPasteOpen) root.append(rvPaste());
    else root.append(h('div', { class: 'btnrow' }, h('button', { class: 'btn sm', onclick: () => { RX.rvPasteOpen = true; renderPage(true); } }, '+ Paste more feedback')));
  }
  if (c.points && !READONLY) {
    const run = D.reviews.some(r => (r.source || 'reviewer') === 'reviewer') ? agRun('reviews', {}, c.proposed ? 'Ask Claude again for reviewer replies' : 'Ask Claude for reviewer replies') : null;
    const tr = agRun('trace', {}, 'Ask Claude to read the code and check your plans');
    root.append(h('div', { class: 'btnrow rv2-claude' }, tr, run, h('span', { class: 'muted small' }, c.proposed ? c.proposed + ' open point' + (c.proposed === 1 ? ' has' : 's have') + ' a suggestion from Claude. ' : '', 'Claude adds places the rules missed and says where a plan falls short, with quotes Lemmata checks. It never writes your plan.')));
  }
  D.reviews.slice().reverse().forEach(r => root.append(rvReview(D, r)));
  root.append(rvSound(S2));
  if (c.accepted) root.append(rxSection('Rebuttal draft', c.replies, null, h('p', { class: 'small' }, 'Only replies you confirmed, by reviewer. ', h('a', { class: 'btn sm', href: apiUrl('/api/rebuttal.md') }, '↓ rebuttal-draft.md'))));
  return root;
}
RX_PAGES.reviews = pageReviews;
RX_TABS.reviews = ['↩', 'Feedback'];
RX_Q.reviews = 'Where does the feedback land, and does your plan cover it?';
RX_SHORT.reviews = 'Feedback';
// the sidebar's count needs the data before the page is opened: load it with the other research views
const rvBaseLoad = rxLoad;
rxLoad = async function () { await rvBaseLoad(); if (!READONLY && RX.loaded && !RX.error) await rvLoad(true); };      // eslint-disable-line no-func-assign
