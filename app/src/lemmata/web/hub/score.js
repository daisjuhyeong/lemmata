/* "How is the score evaluated?" (S54): the page behind the garden's percentage. The checklist itself comes from
   GET /api/hub/rubric (engine/garden.py catalogue(), the same RUBRIC that scores a project), so this page cannot drift
   from the numbers. Phases and plants mirror hub/garden.py phase() and garden3d.js growPlant(). */
import { pctButton } from './pct.js';

(function theme() { try { let v = JSON.parse(localStorage.getItem('lemmata.theme') || '"system"'); if (v !== 'light' && v !== 'dark') v = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'; document.documentElement.dataset.theme = v; } catch (e) { /* light */ } })();

const $ = id => document.getElementById(id);
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const k in attrs || {}) {
    const v = attrs[k];
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(String(c)));
  return el;
}
const clear = el => { while (el.firstChild) el.removeChild(el.firstChild); return el; };

$('g-theme').onclick = () => { const v = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = v; try { localStorage.setItem('lemmata.theme', JSON.stringify(v)); } catch (e) { /* private mode */ } };
$('sc-pct').append(pctButton('g-btn sm'), h('span', { class: 'g-note' }, 'Hiding them changes no plant.'));

/* ---------- phases: what Lemmata reads, and what the plant looks like ---------- */
const PHASES = [
  ['ideation', 'Ideation', 'A seed in a small pile of soil.', 'Fewer than 3 of the 4 motivation questions answered, and no confirmed core message.'],
  ['developing', 'Developing', 'A short stem, your core message, with one small leaf for each claim. A pale leaf is a claim with no test yet.', 'You confirmed the core message, or answered at least 3 of the 4 motivation questions.'],
  ['drafting', 'Drafting', 'The full plant, with a page of your paper beside the pot watering it. The more of the paper is written, the more leaves come out.', 'At least 2 of 4 main parts written (abstract, introduction, method, results) and at least 2 of 4 experiment items (run code, evaluation code, results table, claims tested).'],
  ['review', 'Review', 'The plant flowers.', 'You set the paper as submitted or in rebuttal.'],
  ['revision', 'Revision', 'A bud again, with a few yellowed leaves while the paper is revised.', 'You set the paper as rejected.'],
  ['accepted', 'Accepted', 'Flower and fruit.', 'You set the paper as accepted.'],
];
$('sc-phases').append(...PHASES.map(([k, w, look, when]) => h('figure', { class: 'sc-phase' },
  h('img', { src: '/img/stage/' + k + '.svg', alt: '', width: 120, height: 120, loading: 'lazy' }),
  h('figcaption', null, h('b', null, w), h('span', null, look), h('small', null, 'Lemmata picks it when: ' + when)))));

/* ---------- the checklist ---------- */
const KIND = { method: 'Method', benchmark: 'Benchmark or metric', survey: 'Survey' };
let CAT = null, kind = 'method';

function drawKinds() {
  const box = clear($('sc-kinds'));
  for (const k of (CAT && CAT.kinds) || Object.keys(KIND))
    box.append(h('button', { type: 'button', 'aria-pressed': k === kind ? 'true' : 'false', onclick: () => { kind = k; drawKinds(); drawItems(); } }, KIND[k] || k));
}
function drawItems() {
  const box = clear($('sc-items'));
  if (!CAT) return;
  for (const ax of CAT.axes) {
    const its = CAT.items.filter(i => i.axis === ax.id && (!i.kinds || i.kinds.includes(kind)));
    box.append(h('h3', { class: 'sc-ax ax-' + ax.id }, h('i'), ax.word, h('small', null, its.length + ' items · the ' + ax.review + ' score of the NeurIPS review form')));
    box.append(h('table', { class: 'sc-tab sc-list' },
      h('thead', null, h('tr', null, h('th', null, 'Item'), h('th', null, 'Source'), h('th', null, 'Checked by'))),
      h('tbody', null, its.map(i => h('tr', null,
        h('td', null, i.label, i.aspect ? h('small', null, 'Reviewer aspect: ' + i.aspect) : null),
        h('td', null, i.source ? h('a', { href: i.source, target: '_blank', rel: 'noopener' }, i.basis) : i.basis),
        h('td', null, i.by === 'you' ? 'You (mark it)' : 'Lemmata, from your files'))))));
  }
}
drawKinds();
fetch('/api/hub/rubric', { cache: 'no-store' })
  .then(r => r.ok ? r.json() : Promise.reject(r.status))
  .then(j => { CAT = j; drawKinds(); drawItems(); })
  .catch(st => { $('sc-items-note').textContent = st === 401 ? 'Sign in to Lemmata to see the full checklist.' : 'Lemmata could not load the checklist. Reload the page to try again.'; });
