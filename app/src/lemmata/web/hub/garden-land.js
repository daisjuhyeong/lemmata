/* S78 the open land the garden stands in. Founder, 2026-12-26: "just a vast land ... to show that there are my world and space for me
   to work on my research". Calm mown grass on every side, woods far off at its edge, nothing between the plants.
   land(grp, w, d) adds it round a bed made by garden-roots.js ground(), in the bed's space (x across, z toward the viewer).
   Returns {front, cutaway}: front is the land before the garden (shown in the overview), cutaway the earth beside the
   roots' window (shown instead while a plant or a root is looked at). */
import * as THREE from '../vendor/three-garden.min.js';
import { rng, strataTexture } from './garden-roots.js';

const TAU = Math.PI * 2, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), lerp = (a, b, t) => a + (b - a) * t;
/* ------------------------------------------------------------------ small geometry kit: coloured parts merged into one mesh */
const M = (p, r, s) => new THREE.Matrix4().compose(new THREE.Vector3(...(p || [0, 0, 0])), new THREE.Quaternion().setFromEuler(new THREE.Euler(...(r || [0, 0, 0]), 'YXZ')), Array.isArray(s) ? new THREE.Vector3(...s) : new THREE.Vector3(s || 1, s || 1, s || 1));
// parts: [geometry, colour, matrix?, tint(x, y, z, colour)?]
function fuse(parts) {
  const pos = [], nor = [], col = [], c = new THREE.Color();
  for (const [g0, color, m, tint] of parts) {
    const g = g0.index ? g0.toNonIndexed() : g0.clone(); if (m) g.applyMatrix4(m);
    const p = g.attributes.position, n = g.attributes.normal, own = g.attributes.color;
    for (let i = 0; i < p.count; i++) {
      pos.push(p.getX(i), p.getY(i), p.getZ(i)); nor.push(n.getX(i), n.getY(i), n.getZ(i));
      if (own) c.setRGB(own.getX(i), own.getY(i), own.getZ(i)); else c.set(color);
      if (tint) tint(p.getX(i), p.getY(i), p.getZ(i), c, n.getY(i));
      col.push(c.r, c.g, c.b);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  return g;
}
const noise = (x, z, s) => 0.5 + 0.25 * Math.sin(x * 1.05 + s) * Math.cos(z * 1.2 - s * 1.7) + 0.25 * Math.sin(x * 0.55 - z * 0.8 + s * 2.3);

/* ------------------------------------------------------------------ the land */
const FIELD = { x: 25, back: 27, front: 24 };
function mown(R) {      // two shades of cut grass, two metres a square, with a fine grain
  const W = 1024, cv = document.createElement('canvas'); cv.width = cv.height = W; const x = cv.getContext('2d'), c = new THREE.Color(), h = W / 2;
  for (let i = 0; i < 2; i++) for (let j = 0; j < 2; j++) { x.fillStyle = (i + j) % 2 ? c.set(0x9ac075).getStyle() : c.set(0x94bb70).getStyle(); x.fillRect(i * h, j * h, h, h); }
  for (let i = 0; i < 42000; i++) { x.fillStyle = c.set(R() < 0.5 ? 0x6f9c50 : 0xb9d98f).getStyle(); x.globalAlpha = 0.1 + 0.16 * R(); x.fillRect(R() * W, R() * W, 1.5, 3 + R() * 6); }
  const t = new THREE.CanvasTexture(cv); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}
function tree(R, c0, c1, pine) {
  const parts = [], tr = new THREE.CylinderGeometry(0.09, 0.15, 1.1, 7); tr.translate(0, 0.55, 0); parts.push([tr, 0x73563c]);
  if (pine) for (let i = 0; i < 4; i++) { const g = new THREE.ConeGeometry(0.95 - i * 0.2, 1.15, 12, 3); g.translate(0, 1.25 + i * 0.58, 0); parts.push([g, i % 2 ? c0 : c1, null, (x, y, z, c) => c.multiplyScalar(0.72 + 0.35 * clamp((y - 0.7 - i * 0.58) / 1.1, 0, 1) + 0.05 * Math.sin(Math.atan2(z, x) * 9 + i))]); }
  else for (let i = 0; i < 7; i++) { const a = i * 2.4, s = i ? 0.55 + 0.2 * R() : 0.95, g = new THREE.SphereGeometry(s, 10, 7), rr = i ? 0.62 : 0, y = i ? 1.45 + 0.75 * R() : 1.85; parts.push([g, i % 2 ? c0 : c1, M([Math.cos(a) * rr, y, Math.sin(a) * rr]), (x, yy, z, c) => c.multiplyScalar(0.68 + 0.3 * clamp((yy - 0.9) / 1.9, 0, 1))]); }
  return fuse(parts);
}
export function land(grp, w, d) {
  const R = rng(11), z1 = d / 2, map = mown(R), c = new THREE.Color(), FX = Math.max(FIELD.x, w / 2 + 14), EX = FX + 40, EZ = 64;      // the field widens with the garden
  // how far outside the open field a point is (0 inside), with a wandering edge
  const out = (x, z) => { const cz = (FIELD.front - FIELD.back) / 2, rz = (FIELD.front + FIELD.back) / 2; return (Math.pow(Math.pow(Math.abs(x) / FX, 3) + Math.pow(Math.abs(z - cz) / rz, 3), 1 / 3) - 1) * 22 + 3.4 * (noise(x * 0.33, z * 0.33, 3) - 0.5); };
  const height = (x, z) => { const o = Math.max(0, out(x, z) + 6), near = Math.max(0, Math.max(Math.abs(x) - w / 2, -z - d / 2, z - d / 2) - 1.6); return Math.min(1, Math.max(0, Math.abs(z - z1) - 1.3) / 5) * (Math.min(1, near / 9) * 0.35 * (noise(x * 0.3, z * 0.3, 2) - 0.5) + 0.05 * o + 0.0035 * o * o); };
  const lawn = new THREE.MeshStandardMaterial({ map, vertexColors: true, roughness: 1, side: THREE.DoubleSide });
  const sheet = (za, zb) => {
    const nx = 110, nz = Math.round(Math.abs(zb - za) * 0.9), pos = [], col = [], uv = [], idx = [];
    for (let j = 0; j <= nz; j++) for (let i = 0; i <= nx; i++) {
      const x = lerp(-EX, EX, i / nx), z = lerp(za, zb, j / nz), o = out(x, z);
      pos.push(x, height(x, z) + 0.004, z); uv.push(x / 4, z / 4);
      const k = 0.93 + 0.14 * noise(x * 0.22, z * 0.25, 5), shade = lerp(1, 0.55, clamp((o + 2.5) / 5, 0, 1)); c.setRGB(k * shade, k * shade * 1.01, k * shade * 0.96); col.push(c.r, c.g, c.b);
    }
    for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) { const a = j * (nx + 1) + i, b = a + nx + 1; idx.push(a, b, a + 1, b, b + 1, a + 1); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
    const m = new THREE.Mesh(g, lawn); m.receiveShadow = true; return m;
  };
  grp.add(sheet(-EZ, z1));
  const front = new THREE.Group(); grp.add(front);
  front.add(sheet(z1, EZ));
  const cutaway = new THREE.Group(); grp.add(cutaway);      // the earth on either side of the window
  const depth = 4.2, side = EX - w / 2, tex = strataTexture([0x6b5238, 0x86684a, 0xa3845e, 0xbb9d73, 0xcbb088], R, 3); tex.wrapS = THREE.RepeatWrapping; tex.repeat.set(side / 10, 1);
  for (const s of [-1, 1]) { const e = new THREE.Mesh(new THREE.PlaneGeometry(side, depth), new THREE.MeshStandardMaterial({ map: tex, roughness: 1 })); e.position.set(s * (w / 2 + side / 2), -depth / 2 + 0.003, z1 - 0.01); cutaway.add(e); }
  const below = new THREE.Mesh(new THREE.PlaneGeometry(EX * 2, 40), new THREE.MeshStandardMaterial({ color: 0xbb9d73, roughness: 1 })); below.position.set(0, -depth - 20, z1 - 0.02); cutaway.add(below);
  // woods round the edge, and a few lone trees well away from the plants
  const mat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }), kinds = [tree(R, 0x5d9450, 0x74aa5c), tree(R, 0x7fae58, 0x93bf66), tree(R, 0x3f7a52, 0x4d8a5c, true)], spots = [[], [], []], ahead = [[], [], []];
  for (let z = -EZ + 4; z < EZ - 4; z += 1.75) for (let x = -EX + 4; x < EX - 4; x += 1.75) {
    const px = x + (R() - 0.5) * 1.5, pz = z + (R() - 0.5) * 1.5, o = out(px, pz);
    if (o < 0.5 || o > 11 || Math.abs(pz - z1) < 1.2) continue;
    const s = (0.95 + 0.55 * R()) * (o < 2 ? 0.75 : 1), k = noise(px * 0.35, pz * 0.35, 8) > 0.56 ? 2 : R() < 0.35 ? 1 : 0;
    (pz > z1 ? ahead : spots)[k].push([px, pz, s]);
  }
  for (const [x, z, k] of [[-15, -13, 0], [-17, -11.6, 1], [16.5, -15, 0], [13, -20, 2], [-6, -20.5, 1], [19, -5, 1], [-20, 0, 0]]) if (Math.abs(x) > w / 2 + 3 || z < -d / 2 - 4) spots[k].push([x, z, 1.05 + 0.25 * R(), 1]);
  const blob = new THREE.CircleGeometry(1.35, 20); blob.rotateX(-Math.PI / 2); const dark = new THREE.MeshBasicMaterial({ color: 0x1c3318, transparent: true, opacity: 0.2, depthWrite: false });
  for (const [set, to] of [[spots, grp], [ahead, front]]) set.forEach((list, k) => {
    if (!list.length) return; const im = new THREE.InstancedMesh(kinds[k], mat, list.length);
    list.forEach((s, i) => { im.setMatrixAt(i, M([s[0], height(s[0], s[1]) - 0.05, s[1]], [0, R() * TAU, 0], [s[2], s[2] * (0.9 + 0.3 * R()), s[2]])); const v = 0.88 + 0.2 * R(); im.setColorAt(i, c.setRGB(v, v, v)); if (s[3]) { const b = new THREE.Mesh(blob, dark); b.position.set(s[0] - 0.7, height(s[0], s[1]) + 0.06, s[1] - 0.5); b.scale.setScalar(s[2]); to.add(b); } });
    im.frustumCulled = false; to.add(im);
  });
  return { front, cutaway };
}
