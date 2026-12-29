/* S85 a fence round the garden and a sign with the researcher's name. Founder, 2026-12-29: "add a fence around my research and
   have a sign that says my name on it". A low picket fence stands just outside the bed (garden-roots.js ground()), with a way in
   at the front beside the sign; the sign is low, so it stays clear of the plants from the usual view.
   fence(w, d, name) returns {group, front, sign}: in the bed's space (x across, z toward the viewer). front holds the front run and
   the sign; the garden hides it with the land in front while a plant or a root is looked at. sign lists the meshes to click. */
import * as THREE from '../vendor/three-garden.min.js';
import { rng } from './garden-roots.js';

const OUT = 1.0, GATE = 1.9, H = 0.78, STEP = 0.36;      // the fence stands OUT from the bed, on the flat part of the land
const WOOD = 0xfff3d6, POST = 0xf0d9ab;
const BOARD = { w: 4.6, h: 1.35, y: 1.0 };

function picket() {      // a flat board with a pointed top
  const s = new THREE.Shape(), b = 0.085;
  s.moveTo(-b, 0); s.lineTo(b, 0); s.lineTo(b, H - 0.11); s.lineTo(0, H); s.lineTo(-b, H - 0.11); s.closePath();
  const g = new THREE.ShapeGeometry(s, 1); g.translate(0, 0.05, 0.04); return g;      // the vendored three.js has no ExtrudeGeometry
}
const ink = hex => new THREE.Color(hex).getStyle();
function board(name) {      // the painted face: the name as large as fits, a small line under it
  const W = 1024, Hh = Math.round(W * BOARD.h / BOARD.w), cv = document.createElement('canvas'); cv.width = W; cv.height = Hh;
  const x = cv.getContext('2d'), R = rng(5), serif = '"Source Serif 4", Georgia, "Apple SD Gothic Neo", "Noto Sans KR", serif';
  x.fillStyle = ink(0xf3e7cf); x.fillRect(0, 0, W, Hh);
  for (let i = 0; i < 90; i++) { x.strokeStyle = R() < 0.5 ? ink(0xd8c39c) : ink(0xfbf3e2); x.globalAlpha = 0.25; x.lineWidth = 1 + 2 * R(); const y = R() * Hh; x.beginPath(); x.moveTo(0, y); x.bezierCurveTo(W / 3, y + 8 * R(), W * 2 / 3, y - 8 * R(), W, y + 4 * R()); x.stroke(); }
  x.globalAlpha = 1; x.strokeStyle = ink(0x6f8f58); x.lineWidth = 10; x.strokeRect(20, 20, W - 40, Hh - 40);
  x.fillStyle = ink(0x3b2b1c); x.textAlign = 'center'; x.textBaseline = 'middle';
  let size = 150; const font = () => { x.font = '600 ' + size + 'px ' + serif; };
  for (font(); size > 44 && x.measureText(name).width > W - 110; size -= 4) font();
  font(); let t = name; while (t.length > 1 && x.measureText(t).width > W - 110) t = t.slice(0, -2) + '…';
  x.fillText(t, W / 2, Hh * 0.43);
  x.fillStyle = ink(0x45602f); x.font = '600 62px ' + serif; x.fillText('Research garden', W / 2, Hh * 0.77);
  const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8; return tex;
}

export function fence(w, d, name) {
  const group = new THREE.Group(), front = new THREE.Group(), R = rng(23); group.add(front);
  const wood = new THREE.MeshStandardMaterial({ color: WOOD, roughness: 0.85, side: THREE.DoubleSide }), dark = new THREE.MeshStandardMaterial({ color: POST, roughness: 0.9 });
  const X = w / 2 + OUT, Z = d / 2 + OUT, pg = picket(), M = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), c = new THREE.Color();
  const box = (to, sx, sy, sz, x, y, z, mat) => { const m = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), mat); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; to.add(m); return m; };
  const post = (to, x, z, h) => { box(to, 0.17, h, 0.17, x, h / 2, z, dark); box(to, 0.24, 0.06, 0.24, x, h + 0.03, z, wood); };
  // one straight run from a to b, its pickets on the outside (turned by ang)
  const run = (to, ax, az, bx, bz, ang) => {
    const len = Math.hypot(bx - ax, bz - az), n = Math.max(1, Math.round(len / STEP)), im = new THREE.InstancedMesh(pg, wood, n);
    q.setFromAxisAngle(up, ang);
    for (let i = 0; i < n; i++) {
      const t = (i + 0.5) / n; M.compose(new THREE.Vector3(ax + (bx - ax) * t, 0, az + (bz - az) * t), q, new THREE.Vector3(1, 0.96 + 0.08 * R(), 1)); im.setMatrixAt(i, M);
      const v = 0.9 + 0.12 * R(); im.setColorAt(i, c.setRGB(v, v, v));
    }
    im.castShadow = im.receiveShadow = true; im.frustumCulled = false; to.add(im);
    for (const y of [0.27, 0.58]) { const r = box(to, len, 0.075, 0.05, (ax + bx) / 2, y, (az + bz) / 2, dark); r.rotation.y = ang; }
  };
  // the sign stands low in the middle of the front, where every screen shows it, and the way in just right of it
  const sx = -0.6, g0 = sx + BOARD.w / 2 + 0.25, g1 = g0 + GATE;
  run(group, -X, -Z, X, -Z, Math.PI);
  run(group, -X, -Z, -X, Z, -Math.PI / 2); run(group, X, -Z, X, Z, Math.PI / 2);
  for (const [x, z] of [[-X, -Z], [X, -Z], [-X, Z], [X, Z]]) post(group, x, z, H + 0.12);
  run(front, -X, Z, g0, Z, 0); run(front, g1, Z, X, Z, 0);
  post(front, g0, Z, H + 0.35); post(front, g1, Z, H + 0.35);
  const sign = [], S = new THREE.Group(); S.position.set(sx, 0, Z + 0.75); front.add(S);
  const pw = BOARD.w / 2 - 0.45;
  for (const s of [-1, 1]) sign.push(box(S, 0.16, BOARD.y + BOARD.h / 2 + 0.12, 0.14, s * pw, (BOARD.y + BOARD.h / 2 + 0.12) / 2, -0.1, dark));
  const map = board(name), face = new THREE.MeshStandardMaterial({ map, roughness: 0.8, emissive: 0xffffff, emissiveMap: map, emissiveIntensity: 0.14 });      // a little light of its own, so the name reads at night
  const b = new THREE.Mesh(new THREE.BoxGeometry(BOARD.w, BOARD.h, 0.1), [wood, wood, wood, wood, face, wood]); b.position.set(0, BOARD.y, 0.03); b.castShadow = true; S.add(b); sign.push(b);
  for (const m of sign) m.userData = { type: 'sign' };
  return { group, front, sign };
}
export function drop(f) {      // free a fence that is replaced (another size, another name)
  f.group.traverse(o => { if (o.geometry) o.geometry.dispose(); for (const m of [].concat(o.material || [])) { if (m.map) m.map.dispose(); m.dispose(); } });
}
