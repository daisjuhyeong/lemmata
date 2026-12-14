/* Show or hide the score numbers (S54). The founder (2026-12-12): "add a button where people can choose to look at the
   percentage or not". One choice for the whole hub, kept in localStorage (lemmata.garden.pct). When it is off, <html> has
   the class no-pct: CSS hides every .pct element, and the garden, the table and the drawer leave the numbers out. The
   plants never change with it: a plant follows the research phase, not the number. */
const KEY = 'lemmata.garden.pct';

export function pctOn() {
  try { return localStorage.getItem(KEY) !== 'off'; } catch (e) { return true; }
}

function apply(on) { document.documentElement.classList.toggle('no-pct', !on); }

export function setPct(on) {
  try { localStorage.setItem(KEY, on ? 'on' : 'off'); } catch (e) { /* private mode: this page only */ }
  apply(on);
  window.dispatchEvent(new CustomEvent('lemmata:pct', { detail: { on } }));
}

/* A switch button: aria-pressed says whether the numbers are shown. */
export function pctButton(cls) {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = cls || 'g-btn ghost sm';
  b.id = b.id || 'g-pct';
  const draw = () => {
    const on = pctOn();
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.textContent = on ? '% shown' : '% hidden';
    b.title = on ? 'Hide the score numbers. The plants stay the same.' : 'Show the score numbers';
  };
  b.addEventListener('click', () => { setPct(!pctOn()); });
  window.addEventListener('lemmata:pct', draw);
  draw();
  return b;
}

// another tab changed it
window.addEventListener('storage', e => { if (e.key === KEY) { apply(pctOn()); window.dispatchEvent(new CustomEvent('lemmata:pct', { detail: { on: pctOn() } })); } });
apply(pctOn());
