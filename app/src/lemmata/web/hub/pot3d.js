/* The pot beside every project page (S47). The same plant the research garden draws (garden3d.js growPlant), alone in
   its pot, turning slowly. Each page of the project is a part of the plant (roots = design logic, stem and branches =
   experiments, leaves and flowers = writing; see SPOTS in app.js), and focus() turns the camera to that part and puts a
   pulsing marker on it: "you are here". The founder asked for it "for fun", so it stays light: one small canvas, drawn
   only while something moves, and still when the computer asks for less motion.

   createPot(canvas, row, hooks) -> { focus(spot), resize(), destroy(), highlight(ids), atDate(day, births) } or null without WebGL.
     row   one research as GET /api/hub/garden/plant returns it (the garden's row)
     spot  { part: 'plant'|'roots'|'stem'|'branch'|'leaves'|'crown'|'pot', branch: <branch id or null> }
     hooks.onMark(x, y, visible)  where the marker is, in canvas pixels, after each frame
     hooks.onBranch(branch)       a branch was clicked */
import * as THREE from '../vendor/three-garden.min.js';
import { growPlant } from './garden3d.js';

const lerp = (a, b, t) => a + (b - a) * t;

export function createPot(canvas, row, hooks) {
  hooks = hooks || {};
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true }); } catch (e) { return null; }
  if (!renderer.getContext()) return null;
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(34, 1, 0.05, 60);
  scene.add(new THREE.HemisphereLight(0xf4f8ff, 0x6b5a45, 1.2));
  const sun = new THREE.DirectionalLight(0xfff4e0, 1.9);
  sun.position.set(3, 7, 4); sun.castShadow = true; sun.shadow.mapSize.set(512, 512); sun.shadow.bias = -0.001; sun.shadow.radius = 3;
  Object.assign(sun.shadow.camera, { left: -2, right: 2, top: 3, bottom: -2 });
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0xd8e6ff, 0.45); fill.position.set(-4, 2, -3); scene.add(fill);

  // the soil under the pot, cut away so the roots show (as in the garden)
  const soilMat = new THREE.MeshStandardMaterial({ color: 0x6b4f36, transparent: true, opacity: 0.1, roughness: 1, depthWrite: false });
  const soil = new THREE.Mesh(new THREE.CylinderGeometry(1.05, 1.05, 2.2, 40, 1, true), soilMat);
  soil.position.y = -1.12; scene.add(soil);
  const lawn = new THREE.Mesh(new THREE.CircleGeometry(1.05, 40), new THREE.MeshStandardMaterial({ color: 0x9bbf8e, roughness: 1, transparent: true, opacity: 0.55 }));
  lawn.rotation.x = -Math.PI / 2; lawn.position.y = -0.015; lawn.receiveShadow = true; scene.add(lawn);

  const glowMat = new THREE.MeshStandardMaterial({ color: 0xf2c94c, emissive: 0xf2c94c, emissiveIntensity: 1, transparent: true, opacity: 0.9, depthTest: false });
  const glow = new THREE.Group(); glow.renderOrder = 10; scene.add(glow);
  let lit = [], shownDay = null;
  let P = growPlant(row, {});
  let plant = P.group; scene.add(plant);
  plant.traverse(o => { if (o.isMesh) { o.castShadow = true; } });
  const H = P.height;

  // where each part is, in the plant group's own coordinates (scaled with it)
  let s = plant.scale.x;
  const tipOf = id => P.tips.find(t => t.branch && (t.branch.id === id)) || null;
  const anyTip = () => P.tips.length ? P.tips[Math.floor(P.tips.length / 2)] : null;
  function anchor(spot) {
    const v = new THREE.Vector3();
    if (P.seed && !['plant', 'roots', 'pot'].includes(spot.part)) return plant.localToWorld(v.copy(P.seed));      // a seed: every part is the seed
    switch (spot.part) {
      case 'roots': v.set(0.28, -0.75, 0.22); break;
      case 'stem': v.set(0, 0.38 + H * 0.22 / s, 0); break;
      case 'crown': v.set(0, H / s * 0.98, 0); break;
      case 'pot': v.set(0.47, 0.12, 0.12); break;
      case 'leaves': { const t = anyTip(); if (t) v.copy(t.local).multiplyScalar(0.82); else v.set(0.2, H / s * 0.6, 0); break; }
      case 'branch': { const t = (spot.branch && tipOf(spot.branch)) || anyTip(); if (t) v.copy(t.local); else v.set(0, H / s * 0.7, 0); break; }
      default: return null;                 // the whole plant: no marker
    }
    return plant.localToWorld(v);
  }
  // camera framing per part: target height and distance
  function frameFor(spot, at) {
    if (!at || spot.part === 'plant') return { ty: H * 0.36, dist: 5.2 + H * 1.1, el: 0.26 };
    if (spot.part === 'roots') return { ty: -0.35, dist: 4.4, el: 0.1 };
    if (spot.part === 'pot') return { ty: 0.3, dist: 4.2, el: 0.3 };
    return { ty: lerp(H * 0.36, at.y, 0.45), dist: 4.6 + H * 0.8, el: 0.24 };
  }

  const view = { az: -0.5, el: 0.26, dist: 5.2 + H * 1.1, ty: H * 0.36 };
  const goal = Object.assign({}, view);
  let mark = null, spot = { part: 'plant' }, width = 1, height = 1, raf = 0, alive = true, visible = true, lastUser = 0;
  let drag = null;

  function place() {
    camera.position.set(Math.sin(view.az) * Math.cos(view.el) * view.dist, view.ty + Math.sin(view.el) * view.dist, Math.cos(view.az) * Math.cos(view.el) * view.dist);
    camera.lookAt(0, view.ty, 0);
  }
  function resize() {
    const r = canvas.getBoundingClientRect();
    width = Math.max(1, r.width); height = Math.max(1, r.height);
    renderer.setSize(width, height, false); camera.aspect = width / height; camera.updateProjectionMatrix(); kick();
  }
  function reportMark() {
    if (!hooks.onMark) return;
    if (!mark) { hooks.onMark(0, 0, false); return; }
    const p = mark.clone().project(camera);
    hooks.onMark((p.x + 1) / 2 * width, (1 - p.y) / 2 * height, p.z < 1);
  }
  let last = performance.now();
  function frame(now) {
    raf = 0; if (!alive) return;
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    const k = reduce ? 1 : 1 - Math.pow(0.0015, dt);
    let moving = false;
    for (const key of ['az', 'el', 'dist', 'ty']) { const d = goal[key] - view[key]; if (Math.abs(d) > 1e-4) { view[key] += d * k; moving = true; } else view[key] = goal[key]; }
    const idle = !drag && now - lastUser > 2500;
    if (!reduce && idle) { goal.az += dt * 0.12; view.az += dt * 0.12; moving = true; }   // a slow turn, like a plant on a turntable
    if (!reduce) for (const w of P.sway) w.g.rotation.z = Math.sin(now / 1000 * 1.3 + w.phase) * w.amp;
    if (!reduce) for (const g of glow.children) if (g.userData.pulse) g.scale.setScalar(1 + 0.25 * Math.sin(now / 260));
    place(); renderer.render(scene, camera); reportMark();
    if ((moving || !reduce) && visible) raf = requestAnimationFrame(frame);
  }
  function kick() { if (!raf && alive) { last = performance.now(); raf = requestAnimationFrame(frame); } }

  function focus(sp) {
    spot = sp || { part: 'plant' };
    mark = anchor(spot);
    const f = frameFor(spot, mark);
    goal.ty = f.ty; goal.dist = f.dist; goal.el = f.el;
    if (mark && spot.part !== 'stem' && spot.part !== 'roots') {       // turn so the part faces us
      const a = Math.atan2(mark.x, mark.z);
      let d = a - goal.az; d = Math.atan2(Math.sin(d), Math.cos(d));
      goal.az += d * 0.85;
    }
    lastUser = performance.now();      // hold still a moment on arrival
    kick();
  }

  // drag to turn, click a branch to open its claim
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  function onDown(ev) { drag = { x: ev.clientX, y: ev.clientY, az: goal.az, el: goal.el, moved: false }; canvas.setPointerCapture(ev.pointerId); lastUser = performance.now(); kick(); }
  function onMove(ev) {
    if (!drag) return;
    const dx = ev.clientX - drag.x, dy = ev.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
    goal.az = drag.az - dx * 0.012; goal.el = Math.max(-0.1, Math.min(1.1, drag.el + dy * 0.008)); view.az = goal.az; view.el = goal.el;
    lastUser = performance.now(); kick();
  }
  function onUp(ev) {
    const d = drag; drag = null; lastUser = performance.now();
    if (!d || d.moved || !hooks.onBranch) return;
    const r = canvas.getBoundingClientRect();
    ndc.set((ev.clientX - r.left) / r.width * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObjects(P.picks, false).find(h => h.object.userData && h.object.userData.branch);
    if (hit) hooks.onBranch(hit.object.userData.branch);
  }
  canvas.addEventListener('pointerdown', onDown);
  canvas.addEventListener('pointermove', onMove);
  canvas.addEventListener('pointerup', onUp);
  const io = 'IntersectionObserver' in window ? new IntersectionObserver(es => { visible = es.some(e => e.isIntersecting); if (visible) kick(); }) : null;
  if (io) io.observe(canvas);
  const ro = new ResizeObserver(resize); ro.observe(canvas);
  const onVis = () => { if (!document.hidden) kick(); };
  document.addEventListener('visibilitychange', onVis);

  resize(); place(); focus(spot);
  /* S47-04, the growth record (record.js): light what an event touched, and grow the plant back to a day. */
  function highlight(ids) {
    lit = (ids || []).map(String);
    while (glow.children.length) glow.remove(glow.children[0]);
    const want = new Set(lit);
    for (const t of P.tips) {
      if (!t.branch) continue;
      const leaves = (t.branch.leaves || []).filter(lf => want.has(String(lf.id)));
      if (!want.has(String(t.branch.id)) && !leaves.length) continue;
      const at = plant.localToWorld(t.local.clone());
      const core = new THREE.Mesh(new THREE.SphereGeometry(0.07, 16, 12), glowMat); core.position.copy(at); glow.add(core);
      const halo = new THREE.Mesh(new THREE.SphereGeometry(0.16, 16, 12), new THREE.MeshStandardMaterial({ color: 0xf2c94c, emissive: 0xf2c94c, emissiveIntensity: 1, transparent: true, opacity: 0.25, depthTest: false }));
      halo.position.copy(at); halo.userData.pulse = true; glow.add(halo);
      leaves.forEach((lf, k) => {      // one small light per touched experiment, around the branch tip
        const a = k * 2.399963 + 0.6, m = new THREE.Mesh(new THREE.SphereGeometry(0.035, 10, 8), glowMat);
        m.position.copy(at).add(new THREE.Vector3(Math.cos(a) * 0.16, -0.08 - 0.03 * k, Math.sin(a) * 0.16)); glow.add(m);
      });
    }
    if (glow.children.length) { const c = glow.children[0].position; mark = c.clone(); } else mark = anchor(spot);
    kick();
  }
  function atDate(day, births) {
    if ((day || null) === shownDay) return;
    shownDay = day || null;
    let r = row;
    if (day && births) {
      const keep = id => (births.get(String(id)) || '') <= day;
      r = Object.assign({}, row, { plant: Object.assign({}, row.plant, { branches: (row.plant.branches || []).filter(b => keep(b.id)).map(b => Object.assign({}, b, { leaves: (b.leaves || []).filter(lf => keep(lf.id)) })) }) });
    }
    scene.remove(plant);
    P = growPlant(r, {}); plant = P.group; s = plant.scale.x; scene.add(plant);
    plant.traverse(o => { if (o.isMesh) o.castShadow = true; });
    highlight(lit);
  }
  return {
    focus, resize, highlight, atDate,
    destroy() {
      alive = false; if (raf) cancelAnimationFrame(raf);
      ro.disconnect(); if (io) io.disconnect(); document.removeEventListener('visibilitychange', onVis);
      canvas.removeEventListener('pointerdown', onDown); canvas.removeEventListener('pointermove', onMove); canvas.removeEventListener('pointerup', onUp);
      scene.traverse(o => { if (o.geometry && o.geometry.dispose) o.geometry.dispose(); if (o.material && o.material.dispose) o.material.dispose(); });
      renderer.dispose();
    },
  };
}

/* Still pictures of plants for the project list (S47): one renderer for all of them, so a long list does not open one
   WebGL context per card. snapshotPlants(rows, w, h) -> Map(id -> data URL); empty without WebGL. */
export function snapshotPlants(rows, w, h) {
  const out = new Map();
  const canvas = document.createElement('canvas');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true }); } catch (e) { return out; }
  if (!renderer.getContext()) return out;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2)); renderer.setSize(w, h, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight(0xf4f8ff, 0x6b5a45, 1.25));
  const sun = new THREE.DirectionalLight(0xfff4e0, 1.9); sun.position.set(3, 7, 4); scene.add(sun);
  const camera = new THREE.PerspectiveCamera(32, w / h, 0.05, 60);
  for (const r of rows) {
    if (!r || !r.plant) continue;
    const P = growPlant(r, {});
    scene.add(P.group);
    const H = P.height, dist = 4.2 + H * 1.9, ty = H * 0.3;
    camera.position.set(Math.sin(-0.5) * dist, ty + 0.25 * dist, Math.cos(-0.5) * dist); camera.lookAt(0, ty, 0);
    renderer.render(scene, camera);
    out.set(r.id, canvas.toDataURL('image/png'));
    scene.remove(P.group);
  }
  renderer.dispose();
  return out;
}
