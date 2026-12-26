/* S78 what grows on the lawn between the research plants, so the ground never reads as empty.
   cover(grp, w, d, kind): fills a bed made by garden-roots.js ground(), in the bed's space (x across, z toward the viewer).
     meadow    tall grasses and drifts of wildflowers
     cottage   a stepping-stone path, flower borders, clipped shrubs and a low picket fence at the back
     woodland  moss, ferns, stones, mushrooms and a fallen log
   horizon(grp, w, d): the lawn runs on past the bed to hills and a line of trees, so the view has no edge.
   Everything is instanced and low where a research plant stands behind it (grp.userData.keepOut: [x, z, radius]). */
import * as THREE from '../vendor/three-garden.min.js';
import { rng, strataTexture } from './garden-roots.js';

const TAU = Math.PI * 2, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), lerp = (a, b, t) => a + (b - a) * t;
export const COVERS = ['meadow', 'cottage', 'woodland'];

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
// a leaf or blade that leaves the ground along +z, rises and arches over; the base is darker
function leaf(len, wid, rise, arch, c0, c1, U = 4) {
  const pos = [], col = [], idx = [], a = new THREE.Color(c0), b = new THREE.Color(c1), c = new THREE.Color();
  for (let i = 0; i <= U; i++) {
    const u = i / U, w = wid * Math.pow(Math.sin(Math.PI * clamp(u * 0.86 + 0.1, 0, 1)), 0.8), y = (rise * u - arch * u * u) * len, z = u * len * Math.max(0.12, 1 - rise * 0.45);
    for (const v of [-1, 0, 1]) { pos.push(v * w, y + Math.abs(v) * w * 0.35, z); c.copy(a).lerp(b, u); if (!v) c.multiplyScalar(0.88); col.push(c.r, c.g, c.b); }
  }
  for (let i = 0; i < U; i++) for (let j = 0; j < 2; j++) { const k = i * 3 + j; idx.push(k, k + 3, k + 1, k + 1, k + 3, k + 4); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.setIndex(idx); g.computeVertexNormals();
  return g;
}
const rosette = (R, n, len, wid, rise, arch, c0, c1, U) => Array.from({ length: n }, (_, i) => [leaf(len * (0.7 + 0.5 * R()), wid, rise * (0.8 + 0.4 * R()), arch, c0, c1, U), 0, M(null, [0, i / n * TAU + R() * 0.6, 0])]);
const stem = (h, r, color, x = 0, z = 0, tilt = [0, 0]) => { const g = new THREE.CylinderGeometry(r * 0.7, r, h, 4, 1, true); g.translate(0, h / 2, 0); return [g, color, M([x, 0, z], [tilt[0], 0, tilt[1]])]; };
const tipOf = (h, x, z, t) => { const v = new THREE.Vector3(0, h, 0).applyEuler(new THREE.Euler(t[0], 0, t[1], 'YXZ')); return [v.x + x, v.y, v.z + z]; };
function daisy(R, petal, eye, n = 9, size = 0.06, h = 0.3) {      // two or three flower heads on thin stems over a few leaves
  const parts = rosette(R, 5, 0.15, 0.022, 0.9, 0.5, 0x3f6b35, 0x79a355, 3);
  for (let k = 0; k < 3; k++) {
    const x = (R() - 0.5) * 0.12, z = (R() - 0.5) * 0.12, t = [(R() - 0.5) * 0.4, (R() - 0.5) * 0.4], hh = h * (0.7 + 0.5 * R()), top = tipOf(hh, x, z, t), s = size * (0.8 + 0.35 * R());
    parts.push(stem(hh, 0.006, 0x5f8a45, x, z, t));
    const face = [t[0] + 0.35, 0, t[1]];
    for (let i = 0; i < n; i++) { const g = new THREE.CircleGeometry(s * 0.5, 6); g.rotateX(-Math.PI / 2); g.scale(0.62, 1, 1.15); g.translate(0, s * 0.12, s * 0.62); g.rotateY(i / n * TAU); parts.push([g, petal, M(top, face), (x2, y2, z2, c) => c.multiplyScalar(0.92 + 0.08 * (i % 2))]); }
    const e = new THREE.SphereGeometry(s * 0.34, 7, 4, 0, TAU, 0, Math.PI / 2); e.scale(1, 0.7, 1); e.translate(0, s * 0.12, 0); parts.push([e, eye, M(top, face)]);
  }
  return fuse(parts);
}
function poppy(R, color, h = 0.4) {
  const parts = rosette(R, 6, 0.17, 0.02, 1.1, 0.6, 0x49703c, 0x86a862, 3);
  for (let k = 0; k < 3; k++) {
    const x = (R() - 0.5) * 0.14, z = (R() - 0.5) * 0.14, t = [(R() - 0.5) * 0.35, (R() - 0.5) * 0.35], hh = h * (0.65 + 0.5 * R()), top = tipOf(hh, x, z, t);
    parts.push(stem(hh, 0.006, 0x6b8f4e, x, z, t));
    const cup = new THREE.SphereGeometry(0.062, 10, 4, 0, TAU, Math.PI * 0.5, Math.PI * 0.42); cup.scale(1, 0.85, 1); cup.translate(0, 0.045, 0);
    parts.push([cup, color, M(top, [t[0] + 0.3, 0, t[1]]), (a, y, b, c) => c.multiplyScalar(0.7 + 3.2 * clamp(y - top[1], 0, 0.1))]);
    parts.push([new THREE.SphereGeometry(0.02, 6, 4), 0x2c2a22, M([top[0], top[1] + 0.02, top[2]])]);
  }
  return fuse(parts);
}
function spikes(R, color, n = 9, h = 0.42) {      // lavender, salvia, lupin: stems with a spike of florets
  const parts = rosette(R, 9, 0.2, 0.012, 1.3, 0.5, 0x5b7a55, 0x93ab84, 3);
  for (let k = 0; k < n; k++) {
    const a = k * 2.4, rr = 0.09 * Math.sqrt(k / n), t = [Math.sin(a) * rr * 2.4 + (R() - 0.5) * 0.12, -Math.cos(a) * rr * 2.4 + (R() - 0.5) * 0.12], hh = h * (0.75 + 0.35 * R());
    parts.push(stem(hh, 0.005, 0x7d9a68, Math.cos(a) * rr, Math.sin(a) * rr, t));
    for (let i = 0; i < 6; i++) { const y = hh * (0.55 + 0.085 * i), p = tipOf(y, Math.cos(a) * rr, Math.sin(a) * rr, t), s = 0.021 * (1 - i * 0.1); parts.push([new THREE.IcosahedronGeometry(s, 0), color, M(p, [i, i * 2, 0], [1, 1.1, 1]), (x, y2, z, c) => c.offsetHSL(0, 0, (i % 2 ? 0.03 : -0.02) + i * 0.012)]); }
  }
  return fuse(parts);
}
function tallGrass(R, h, c0, c1, heads) {
  const parts = [];
  for (let i = 0; i < 20; i++) parts.push([leaf(h * (0.7 + 0.5 * R()), 0.011, 1.7, 0.75, c0, c1, 5), 0, M([(R() - 0.5) * 0.06, 0, (R() - 0.5) * 0.06], [0, R() * TAU, 0])]);
  for (let k = 0; heads && k < 6; k++) {
    const t = [(R() - 0.5) * 0.5, (R() - 0.5) * 0.5], hh = h * (0.95 + 0.3 * R()), g = new THREE.SphereGeometry(0.014, 6, 5); g.scale(1, 5, 1);
    parts.push(stem(hh, 0.004, 0xb5a874, 0, 0, t), [g, heads, M(tipOf(hh, 0, 0, t), [t[0], 0, t[1]])]);
  }
  return fuse(parts);
}
const herb = (R, c0, c1) => fuse([...rosette(R, 9, 0.17, 0.034, 0.75, 0.45, c0, c1, 3), ...rosette(R, 5, 0.11, 0.026, 1.4, 0.4, c0, c1, 3)]);
function shrub(R, rad, tall, c0, c1, bloom, leaves = 330) {      // a mound of leaves, darker inside; bloom: a colour for flower heads
  const core = new THREE.SphereGeometry(rad * 0.86, 12, 8); core.scale(1, tall, 1); core.translate(0, rad * tall * 0.72, 0);
  const parts = [[core, c0, null, (x, y, z, c) => c.multiplyScalar(0.8)]], lf = leaf(rad * 0.3, rad * 0.085, 0.35, 0.4, c0, c1, 2), up = new THREE.Vector3(0, 0, 1);
  const on = (y0) => { const y = lerp(y0, 1, R()), a = R() * TAU, s = Math.sqrt(1 - y * y), k = 0.9 + 0.14 * R(); return [new THREE.Vector3(Math.cos(a) * s, y, Math.sin(a) * s), k]; };
  for (let i = 0; i < leaves; i++) {
    const [n, k] = on(-0.65), q = new THREE.Quaternion().setFromUnitVectors(up, n.clone().add(new THREE.Vector3((R() - 0.5) * 1.5, (R() - 0.2) * 1.2, (R() - 0.5) * 1.5)).normalize());
    const m = new THREE.Matrix4().compose(new THREE.Vector3(n.x * rad * k * 0.86, rad * tall * 0.72 + n.y * rad * tall * k * 0.86, n.z * rad * k * 0.86), q, new THREE.Vector3(1, 1, 1)), l = 1.05 + 0.5 * R() + 0.3 * n.y;
    parts.push([lf, 0, m, (x, y, z, c) => c.multiplyScalar(l)]);
  }
  for (let i = 0; bloom && i < 16; i++) {
    const [n] = on(-0.05), s = rad * (0.17 + 0.08 * R()), p = [n.x * rad, rad * tall * 0.72 + n.y * rad * tall, n.z * rad];
    for (let j = 0; j < 9; j++) { const b = on(-0.4)[0]; parts.push([new THREE.IcosahedronGeometry(s * 0.42, 0), bloom, M([p[0] + b.x * s * 0.7, p[1] + b.y * s * 0.6, p[2] + b.z * s * 0.7], [j, j * 2, 0]), (x, y, z, c) => c.offsetHSL(0, 0, (j % 3 - 1) * 0.035)]); }
  }
  return fuse(parts);
}
function fern(R, len, c0, c1) {
  const parts = [];
  for (let f = 0; f < 9; f++) {
    const yaw = f / 9 * TAU + R() * 0.4, L = len * (0.75 + 0.4 * R()), base = M(null, [0, yaw, 0]);
    parts.push([leaf(L, 0.007, 1.7, 1.2, c0, c0, 6), 0, base.clone().multiply(M(null, null, [1, 1, 0.42 / 0.235]))]);
    for (let i = 1; i < 12; i++) {
      const u = i / 12, y = (1.7 * u - 1.2 * u * u) * L, z = u * L * 0.42, wl = L * 0.27 * Math.sin(Math.PI * (0.14 + 0.8 * u));
      for (const s of [-1, 1]) parts.push([leaf(wl, L * 0.034, 0.12, 0.35, c0, c1, 2), 0, base.clone().multiply(M([0, y, z], [0, s * 1.25, 0]))]);
    }
  }
  return fuse(parts);
}
function rock(R, moss) {
  const g = new THREE.IcosahedronGeometry(1, 3), p = g.attributes.position, a = R() * 9, b = R() * 9;
  for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), k = 0.85 + 0.13 * Math.sin(x * 2.3 + a) * Math.cos(z * 2.7 + b) + 0.07 * Math.sin(y * 5 + x * 4 + a) + 0.03 * Math.sin(z * 11 + x * 9); p.setXYZ(i, x * k * 1.15, y * k * 0.62, z * k * 0.92); }
  g.computeVertexNormals();
  const mc = new THREE.Color(0x6f8f45);
  return fuse([[g, 0x9b968b, null, (x, y, z, c, ny) => { c.multiplyScalar(0.86 + 0.14 * Math.sin(x * 7 + z * 9 + y * 13)); if (moss) c.lerp(mc, clamp((ny + 0.25 * Math.sin(x * 6 + z * 5) - 0.55) * 3, 0, 0.95)); }]]);
}
function mushrooms(R, cap) {
  const parts = [];
  for (let k = 0; k < 4; k++) {
    const h = 0.1 + 0.11 * R(), s = 0.045 + 0.035 * R(), x = (R() - 0.5) * 0.22, z = (R() - 0.5) * 0.22;
    const st = new THREE.CylinderGeometry(s * 0.2, s * 0.32, h, 8); st.translate(0, h / 2, 0);
    const c = new THREE.SphereGeometry(s, 14, 7, 0, TAU, 0, Math.PI * 0.55); c.scale(1, 0.78, 1);
    parts.push([st, 0xf0e6d2, M([x, 0, z])], [c, cap, M([x, h * 0.93, z], [(R() - 0.5) * 0.3, 0, (R() - 0.5) * 0.3]), (a, y, b, cc) => cc.multiplyScalar(0.72 + 4 * clamp(y - h, 0, 0.08))]);
    for (let i = 0; i < 6; i++) { const a = i * 2.4, r = s * 0.75 * Math.sqrt((i + 0.4) / 6), y = Math.sqrt(Math.max(0, s * s - r * r)) * 0.79; parts.push([new THREE.SphereGeometry(s * 0.09, 5, 3), 0xfff4e2, M([x + Math.cos(a) * r, h * 0.93 + y, z + Math.sin(a) * r])]); }
  }
  return fuse(parts);
}
function log(R) {
  const g = new THREE.CylinderGeometry(0.17, 0.2, 1.7, 18, 14, false), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(z, x), k = 1 + 0.06 * Math.sin(a * 7 + y * 2) + 0.04 * Math.sin(a * 13 - y * 5); p.setXYZ(i, x * k + 0.05 * Math.sin(y * 2.2), y, z * k); }
  g.computeVertexNormals(); g.rotateZ(Math.PI / 2);
  const mc = new THREE.Color(0x7a9a48), end = new THREE.Color(0xcaa878);
  return fuse([[g, 0x6d5138, null, (x, y, z, c, ny) => { if (Math.abs(x) > 0.849) c.copy(end).multiplyScalar(0.82 + 0.18 * Math.sin(Math.hypot(y, z) * 90)); else { c.multiplyScalar(0.8 + 0.25 * Math.sin(Math.atan2(z, y) * 14)); c.lerp(mc, clamp((ny + 0.3 * Math.sin(x * 7) - 0.45) * 2.4, 0, 0.9)); } }]]);
}
function slabStone(R) {
  const n = 11, s = new THREE.Shape(); for (let i = 0; i < n; i++) { const a = i / n * TAU, r = 0.86 + 0.2 * R(); i ? s.lineTo(Math.cos(a) * r, Math.sin(a) * r * 0.8) : s.moveTo(Math.cos(a) * r, Math.sin(a) * r * 0.8); }
  const top = new THREE.ShapeGeometry(s, 6); top.rotateX(-Math.PI / 2); top.translate(0, 0.045, 0);
  const side = new THREE.CylinderGeometry(0.9, 0.98, 0.05, n); side.scale(1, 1, 0.8); side.translate(0, 0.018, 0);
  return fuse([[top, 0xd8cfbd, null, (x, y, z, c) => c.multiplyScalar(0.95 + 0.05 * Math.sin(x * 11 + z * 7))], [side, 0x978d7d]]);
}

/* ------------------------------------------------------------------ planting */
const noise = (x, z, s) => 0.5 + 0.25 * Math.sin(x * 1.05 + s) * Math.cos(z * 1.2 - s * 1.7) + 0.25 * Math.sin(x * 0.55 - z * 0.8 + s * 2.3);
function planter(grp, w, d, seed) {
  const R = rng(seed), keep = grp.userData.keepOut || [], taken = [], mat = () => new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.82, side: THREE.DoubleSide });
  // room for something of radius r and height h: outside the pots, and nothing tall between the viewer and a plant's foot
  const free = (x, z, r, h, solid) => Math.abs(x) < w / 2 - r * 0.8 && Math.abs(z) < d / 2 - r * 0.8
    && !keep.some(k => { const dx = x - k[0], dz = z - k[1]; return Math.hypot(dx, dz) < (k[2] || 0.6) + r || (h > 0.3 && dz > 0 && dz < 1.6 + h && Math.abs(dx - dz * -0.33) < 0.5 + r); })
    && !taken.some(t => Math.hypot(x - t[0], z - t[1]) < t[2] + r * (solid ? 1 : 0.4));
  function put(geo, spots, shadow, tint) {      // spots: [x, z, scale, turn, y?, tiltx?, tiltz?]
    if (!spots.length) return null;
    const im = new THREE.InstancedMesh(geo, mat(), spots.length), c = new THREE.Color();
    spots.forEach((s, i) => { im.setMatrixAt(i, M([s[0], s[4] || 0, s[1]], [s[5] || 0, s[3], s[6] || 0], s[2])); const v = 0.88 + 0.22 * R(); im.setColorAt(i, tint ? tint(c, v, s) : c.setRGB(v, v, v * (0.92 + 0.1 * R()))); });
    im.castShadow = !!shadow; im.receiveShadow = true; im.frustumCulled = false; grp.add(im); return im;
  }
  // tries per square metre; accept(x, z) 0..1 is how willing the spot is
  function scatter(density, r, h, scale, accept, solid) {
    const out = [], n = Math.round(w * d * density);
    for (let i = 0; i < n; i++) {
      const x = (R() - 0.5) * w, z = (R() - 0.5) * d, s = lerp(scale[0], scale[1], R());
      if (accept && R() > accept(x, z)) continue;
      if (!free(x, z, r * s, h * s, solid)) continue;
      if (solid) taken.push([x, z, r * s]);
      out.push([x, z, s, R() * TAU]);
    }
    return out;
  }
  return { R, keep, taken, free, put, scatter };
}
const drift = (seed, from = 0.55, k = 5) => (x, z) => clamp((noise(x, z, seed) - from) * k, 0, 1);

function meadow(grp, w, d) {
  const P = planter(grp, w, d, 78), { R, put, scatter } = P;
  put(tallGrass(R, 0.34, 0x4f7a3c, 0xa9c06a, 0), scatter(9, 0.12, 0.28, [0.7, 1.15]));
  put(tallGrass(R, 0.62, 0x5f8344, 0xc9c27c, 0xd9c48c), scatter(3.2, 0.16, 0.62, [0.75, 1.2], (x, z) => 0.25 + 0.75 * clamp(0.5 - z / d, 0, 1)), true);
  put(herb(R, 0x3c6a36, 0x7fae57), scatter(7, 0.12, 0.1, [0.8, 1.4]));
  put(daisy(R, 0xfdfbf2, 0xf2c230, 10, 0.066, 0.32), scatter(9, 0.08, 0.29, [0.85, 1.25], drift(0.4, 0.45)), true);
  put(daisy(R, 0xf5b8cc, 0xe8b23c, 8, 0.07, 0.36), scatter(8, 0.08, 0.29, [0.85, 1.25], drift(5.1, 0.55)), true);
  put(daisy(R, 0x6f8fe0, 0x3e4f96, 9, 0.055, 0.36), scatter(8, 0.08, 0.29, [0.85, 1.2], drift(2.7, 0.55)), true);
  put(daisy(R, 0xf7cf4a, 0x9a6420, 9, 0.06, 0.3), scatter(7, 0.08, 0.29, [0.85, 1.2], drift(7.9, 0.55)), true);
  put(poppy(R, 0xe4553a), scatter(8, 0.09, 0.4, [0.8, 1.15], drift(3.6, 0.56)), true);
  put(spikes(R, 0x8d74cf), scatter(5, 0.13, 0.42, [0.85, 1.3], drift(9.3, 0.56)), true);
}
function cottage(grp, w, d) {
  const P = planter(grp, w, d, 41), { R, keep, taken, free, put, scatter } = P;
  // the path comes in at the front between two plants, passes between the rows and leaves at the back
  const xs = keep.map(k => k[0]).sort((a, b) => a - b), mid = xs.length > 1 ? (xs[Math.floor((xs.length - 1) / 2)] + xs[Math.floor((xs.length - 1) / 2) + 1]) / 2 : 1.4;
  const way = new THREE.CatmullRomCurve3([[mid + 0.2, d / 2 - 0.3], [mid, d / 4], [mid + 1.0, 0.1], [mid + 0.2, -d / 4], [mid + 1.4, -d / 2 + 0.55]].map(p => new THREE.Vector3(p[0], 0, p[1])));
  const nS = Math.round(way.getLength() / 0.68), stones = [];
  for (let i = 0; i <= nS; i++) {
    const p = way.getPointAt(i / nS); p.x += (i % 2 ? 0.09 : -0.09);
    for (let k = 0; k < 8; k++) for (const o of keep) { const dx = p.x - o[0], dz = p.z - o[1], l = Math.hypot(dx, dz) || 1e-3, need = (o[2] || 0.56) + 0.42; if (l < need) { p.x += dx / l * (need - l); p.z += dz / l * (need - l); } }
    p.x = clamp(p.x, -w / 2 + 0.4, w / 2 - 0.4); stones.push([p.x, p.z, 0.34 + 0.05 * R(), R() * TAU, 0.075]); taken.push([p.x, p.z, 0.5]);
  }
  put(slabStone(R), stones, false);
  // a low picket fence along the back, with a gap where the path leaves
  const post = new THREE.BoxGeometry(0.1, 0.62, 0.03), cap = new THREE.ConeGeometry(0.0707, 0.09, 4); cap.rotateY(Math.PI / 4); cap.scale(1, 1, 0.3); post.translate(0, 0.31, 0); cap.translate(0, 0.665, 0);
  const picket = fuse([[post, 0xf2ece0], [cap, 0xf2ece0]]), gate = stones[stones.length - 1][0], pk = [];
  for (let x = -w / 2 + 0.12; x < w / 2 - 0.05; x += 0.19) if (Math.abs(x - gate) > 0.55) pk.push([x, -d / 2 + 0.14, 1, 0]);
  put(picket, pk, true);
  for (const y of [0.2, 0.46]) for (const [a, b] of [[-w / 2 + 0.05, gate - 0.5], [gate + 0.5, w / 2 - 0.05]]) if (b - a > 0.2) { const r = new THREE.Mesh(new THREE.BoxGeometry(b - a, 0.05, 0.025), new THREE.MeshStandardMaterial({ color: 0xe6dfd0, roughness: 0.8 })); r.position.set((a + b) / 2, y, -d / 2 + 0.11); r.castShadow = true; grp.add(r); }
  // flower borders: shrubs first, then everything that fits around them; tallest at the back
  const back = (x, z) => clamp(0.55 - z / d * 1.5, 0.1, 1), low = () => 1;
  put(shrub(R, 0.42, 0.95, 0x548546, 0x98bf70, 0x8fa8e6), scatter(1.1, 0.42, 0.7, [0.8, 1.15], (x, z) => back(x, z) * 0.55, true), true);
  put(shrub(R, 0.42, 0.95, 0x5a8a48, 0xa3c474, 0xf0b4c4), scatter(1.1, 0.42, 0.7, [0.75, 1.1], (x, z) => back(x, z) * 0.5, true), true);
  put(shrub(R, 0.3, 0.95, 0x4f8042, 0x93ba62, 0), scatter(1.6, 0.31, 0.28, [0.75, 1.05], low, true), true);
  put(spikes(R, 0x8b78cc, 11, 0.4), scatter(9, 0.17, 0.42, [0.9, 1.25], drift(1.2, 0.42), true), true);
  put(spikes(R, 0xe48fb4, 9, 0.5), scatter(6, 0.17, 0.5, [0.85, 1.15], drift(6.2, 0.45), true), true);
  put(daisy(R, 0xfdfbf2, 0xf2c230, 10, 0.07, 0.3), scatter(16, 0.11, 0.29, [0.9, 1.25], drift(3.3, 0.4), true), true);
  put(daisy(R, 0xf4a25a, 0x8f4a1c, 9, 0.07, 0.28), scatter(12, 0.11, 0.29, [0.9, 1.2], drift(8.1, 0.45), true), true);
  put(herb(R, 0x44753c, 0x93bd68), scatter(16, 0.12, 0.1, [0.8, 1.35]));
  // creeping thyme between the stones and around the pots
  const th = []; for (const k of keep) for (let i = 0; i < 22; i++) { const a = R() * TAU, r = (k[2] || 0.56) + 0.13 + 0.12 * R(); const x = k[0] + Math.cos(a) * r, z = k[1] + Math.sin(a) * r; if (Math.abs(x) < w / 2 - 0.1 && Math.abs(z) < d / 2 - 0.1) th.push([x, z, 0.35 + 0.2 * R(), R() * TAU]); }
  put(spikes(R, 0xcf9ad6, 9, 0.28), th);
}
function woodland(grp, w, d) {
  const P = planter(grp, w, d, 23), { R, put, scatter, free, taken } = P;
  // a fallen log on the first clear stretch toward the back
  for (let i = 0; i < 400; i++) { const x = (R() - 0.5) * (w - 2.4), z = lerp(-d / 2 + 0.5, d / 8, R()); if (free(x, z, 0.95, 0.4, true)) { const t = (R() - 0.5) * 0.7; put(log(R), [[x, z, 1, t, 0.15]], true); for (const o of [-0.6, 0, 0.6]) taken.push([x + Math.cos(t) * o, z - Math.sin(t) * o, 0.33]); break; } }
  put(fern(R, 1.05, 0x5a8f45, 0xa9d070), scatter(0.8, 0.4, 0.42, [0.75, 1.1], (x, z) => 0.35 + 0.65 * clamp(0.5 - z / d, 0, 1), true), true);
  put(fern(R, 0.62, 0x64984a, 0xb4d878), scatter(1.6, 0.24, 0.24, [0.8, 1.2], null, true), true);
  put(rock(R, true), scatter(0.9, 1.05, 0.6, [0.14, 0.36], null, true).map(s => (s[4] = s[2] * 0.2, s)), true);
  put(rock(R, true), scatter(1.6, 1.05, 0.6, [0.07, 0.15], null, true).map(s => (s[4] = s[2] * 0.2, s)), true);
  // moss cushions: low domes that swallow the lawn
  const dome = new THREE.SphereGeometry(1, 16, 6, 0, TAU, 0, Math.PI / 2); dome.scale(1, 0.34, 1);
  const moss = fuse([[dome, 0x6e8f3e, null, (x, y, z, c) => c.multiplyScalar(0.62 + 1.1 * y + 0.12 * Math.sin(x * 23) * Math.sin(z * 19))]]);
  put(moss, scatter(8, 0.95, 0.3, [0.14, 0.42]));
  put(mushrooms(R, 0xc4472f), scatter(0.7, 0.14, 0.2, [0.7, 1.15], null, true), true);
  put(mushrooms(R, 0xc99a62), scatter(1.4, 0.14, 0.2, [0.7, 1.1], null, true), true);
  put(herb(R, 0x2f5a31, 0x6a9a50), scatter(9, 0.12, 0.1, [0.7, 1.3]));
  put(daisy(R, 0xf4f4ff, 0xe8d48a, 6, 0.045, 0.18), scatter(9, 0.08, 0.2, [0.8, 1.2], drift(4.4, 0.5)));
  // fallen leaves
  const c = new THREE.Color(), cols = [0xb9743a, 0xd19a4a, 0x9a5a34, 0xc9b25a];
  put(leaf(0.13, 0.034, 0.12, 0.2, 0xe8e0d8, 0xffffff, 3), scatter(9, 0.07, 0.05, [0.7, 1.2]).map(s => { s[4] = 0.1 + 0.05 * R(); s[5] = (R() - 0.5) * 0.6; s[6] = (R() - 0.5) * 0.6; return s; }), false, (cc, v) => cc.set(cols[Math.floor(R() * 4)]).multiplyScalar(v));
}
export function cover(grp, w, d, kind) { ({ meadow, cottage, woodland })[kind] && ({ meadow, cottage, woodland })[kind](grp, w, d); }

/* ------------------------------------------------------------------ beyond the bed */
export function horizon(grp, w, d, lawnMap) {
  const R = rng(5), far = 60, wide = 75, z1 = d / 2, depth = 4.2;
  const height = (x, z) => { const ox = Math.max(0, Math.abs(x) - w / 2 - 1), oz = Math.max(0, -z - d / 2 - 1), o = Math.hypot(ox, oz); return Math.min(1, o / 12) * (1.1 * noise(x * 0.16, z * 0.18, 2) + 0.4 * noise(x * 0.5, z * 0.4, 6)) + Math.pow(clamp((oz - 14) / 40, 0, 1), 1.3) * (4 + 5 * noise(x * 0.09, z * 0.05, 4)) - 0.02; };
  // rolling lawn all round, open where the bed is
  const nx = 100, nz = 60, pos = [], col = [], uv = [], idx = [], c = new THREE.Color(), xs = [], zs = [];
  for (let i = 0; i <= nx; i++) { const t = i / nx * 2 - 1; xs.push(Math.sign(t) * (Math.abs(t) < 0.3 ? Math.abs(t) / 0.3 * w / 2 : w / 2 + Math.pow((Math.abs(t) - 0.3) / 0.7, 1.7) * (wide - w / 2))); }
  for (let j = 0; j <= nz; j++) { const t = j / nz; zs.push(t < 0.3 ? z1 - t / 0.3 * d : z1 - d - Math.pow((t - 0.3) / 0.7, 1.7) * far); }
  for (const z of zs) for (const x of xs) { pos.push(x, height(x, z), z); uv.push(x / 2, z / 2); c.setHSL(0.27 + 0.03 * noise(x * 0.3, z * 0.3, 1), 0.3, 0.72 + 0.16 * noise(x * 0.35, z * 0.4, 3)); col.push(c.r, c.g, c.b); }
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) { const x = (xs[i] + xs[i + 1]) / 2, z = (zs[j] + zs[j + 1]) / 2; if (Math.abs(x) < w / 2 && z > -d / 2) continue; const a = j * (nx + 1) + i, b = a + nx + 1; idx.push(a, a + 1, b, b, a + 1, b + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
  const land = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ map: lawnMap, vertexColors: true, roughness: 1, side: THREE.DoubleSide })); land.receiveShadow = true; grp.add(land);
  // the earth goes on either side of the window
  const tex = strataTexture([0x6b5238, 0x86684a, 0xa3845e, 0xbb9d73, 0xcbb088], R, 3); tex.wrapS = THREE.RepeatWrapping; tex.repeat.set((wide - w / 2) / 10, 1);
  for (const s of [-1, 1]) { const e = new THREE.Mesh(new THREE.PlaneGeometry(wide - w / 2, depth), new THREE.MeshStandardMaterial({ map: tex, roughness: 1 })); e.position.set(s * (w / 2 + (wide - w / 2) / 2), -depth / 2, z1 - 0.01); grp.add(e); }
  const below = new THREE.Mesh(new THREE.PlaneGeometry(wide * 2, 24), new THREE.MeshStandardMaterial({ color: 0xbb9d73, roughness: 1 })); below.position.set(0, -depth - 12, z1 - 0.02); grp.add(below);
  // trees and bushes: rounded crowns, thick at the back
  const crown = (c0, c1, tall) => { const parts = [], tr = new THREE.CylinderGeometry(0.1, 0.16, 1.4, 7); tr.translate(0, 0.7, 0); parts.push([tr, 0x6a4e36]); for (let i = 0; i < 9; i++) { const s = 0.55 + 0.4 * R(), b = new THREE.SphereGeometry(s, 12, 9), p = b.attributes.position; for (let k = 0; k < p.count; k++) { const q = 0.92 + 0.12 * Math.sin(p.getX(k) * 9 + i) * Math.sin(p.getY(k) * 8 + p.getZ(k) * 7); p.setXYZ(k, p.getX(k) * q, p.getY(k) * q, p.getZ(k) * q); } b.computeVertexNormals(); const y = 1.5 + tall * i / 9; parts.push([b, i % 2 ? c0 : c1, M([(R() - 0.5) * 1.3 * (1 - i / 14), y, (R() - 0.5) * 1.3 * (1 - i / 14)]), (x, yy, z, cc) => cc.multiplyScalar(0.66 + 0.2 * (yy - 1) / tall + 0.1 * Math.sin(x * 9 + z * 8 + yy * 7))]); } return fuse(parts); };
  const mat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 });
  for (const [c0, c1, tall, n] of [[0x5f8f4a, 0x7ba65a, 1.5, 150], [0x4b7a48, 0x678f55, 2.3, 150], [0x86a552, 0xa6b765, 1.3, 70], [0x6f9a4e, 0x8cb060, 0.6, 240]]) {
    const im = new THREE.InstancedMesh(crown(c0, c1, tall), mat, n); let k = 0;
    for (let i = 0; i < n * 6 && k < n; i++) { const x = (R() - 0.5) * wide * 1.9, z = -d / 2 - 11 - R() * 34; if (Math.abs(x) > w / 2 + 6 ? z > -d / 2 - 11 - 0 : false) continue; if (R() > 0.35 + 0.65 * noise(x * 0.3, z * 0.3, tall)) continue; const s = (tall < 1 ? 0.8 : 0.75) + 0.6 * R(); im.setMatrixAt(k, M([x, height(x, z) - (tall < 1 ? 1.25 : 0.5) * s, z], [0, R() * TAU, 0], [s, s * (0.9 + 0.3 * R()), s])); const v = 0.85 + 0.25 * R(); im.setColorAt(k++, c.setRGB(v, v, v)); }
    im.count = k; im.frustumCulled = false; grp.add(im);
  }
  // grass tufts and flowers so the near slopes are not bare either
  const tg = new THREE.InstancedMesh(tallGrass(R, 0.42, 0x54803f, 0xb4c574, 0), new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9, side: THREE.DoubleSide }), 4200);
  const fl = new THREE.InstancedMesh(daisy(R, 0xfdfbf2, 0xf2c230, 6, 0.09, 0.36), tg.material, 1600);
  for (const [im, n] of [[tg, 4200], [fl, 1600]]) { let k = 0; for (let i = 0; i < n * 4 && k < n; i++) { const x = (R() - 0.5) * (w + 30), z = z1 - 0.15 - R() * (d + 14); if (Math.abs(x) < w / 2 && z > -d / 2) continue; im.setMatrixAt(k++, M([x, height(x, z), z], [0, R() * TAU, 0], 0.7 + 0.7 * R())); } im.count = k; im.frustumCulled = false; grp.add(im); }
}

/* ------------------------------------------------------------------ the open land (founder, 2026-12-26: "just a vast land ... my world and
   space for me to work on my research"). Calm mown grass on every side, woods far off at its edge, nothing between the plants.
   kind: open | plots (each research on its own marked plot, with free plots waiting) | world (land in front too; the
   earth opens when a plant is selected: hide the returned .front) */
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
  else for (let i = 0; i < 7; i++) { const a = i * 2.4, s = i ? 0.55 + 0.2 * R() : 0.95, g = new THREE.SphereGeometry(s, 14, 10), rr = i ? 0.62 : 0, y = i ? 1.45 + 0.75 * R() : 1.85; parts.push([g, i % 2 ? c0 : c1, M([Math.cos(a) * rr, y, Math.sin(a) * rr]), (x, yy, z, c) => c.multiplyScalar(0.68 + 0.3 * clamp((yy - 0.9) / 1.9, 0, 1))]); }
  return fuse(parts);
}
export function land(grp, w, d, kind) {
  const R = rng(11), z1 = d / 2, map = mown(R), c = new THREE.Color(), keep = grp.userData.keepOut || [], EX = 70, EZ = 70;
  // how far outside the open field a point is (0 inside), with a wandering edge
  const out = (x, z) => { const cz = (FIELD.front - FIELD.back) / 2, rz = (FIELD.front + FIELD.back) / 2; return (Math.pow(Math.pow(Math.abs(x) / FIELD.x, 3) + Math.pow(Math.abs(z - cz) / rz, 3), 1 / 3) - 1) * 22 + 3.4 * (noise(x * 0.33, z * 0.33, 3) - 0.5); };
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
  if (kind === 'world') front.add(sheet(z1, EZ));
  const cutaway = new THREE.Group(); grp.add(cutaway);      // the earth on either side of the window
  const depth = 4.2, side = EX - w / 2, tex = strataTexture([0x6b5238, 0x86684a, 0xa3845e, 0xbb9d73, 0xcbb088], R, 3); tex.wrapS = THREE.RepeatWrapping; tex.repeat.set(side / 10, 1);
  for (const s of [-1, 1]) { const e = new THREE.Mesh(new THREE.PlaneGeometry(side, depth), new THREE.MeshStandardMaterial({ map: tex, roughness: 1 })); e.position.set(s * (w / 2 + side / 2), -depth / 2 + 0.003, z1 - 0.01); cutaway.add(e); }
  const below = new THREE.Mesh(new THREE.PlaneGeometry(EX * 2, 40), new THREE.MeshStandardMaterial({ color: 0xbb9d73, roughness: 1 })); below.position.set(0, -depth - 20, z1 - 0.02); cutaway.add(below);
  // woods round the edge, and a few lone trees well away from the plants
  const mat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }), kinds = [tree(R, 0x5d9450, 0x74aa5c), tree(R, 0x7fae58, 0x93bf66), tree(R, 0x3f7a52, 0x4d8a5c, true)], spots = [[], [], []], ahead = [[], [], []];
  for (let z = -EZ + 4; z < EZ - 4; z += 1.75) for (let x = -EX + 4; x < EX - 4; x += 1.75) {
    const px = x + (R() - 0.5) * 1.5, pz = z + (R() - 0.5) * 1.5, o = out(px, pz);
    if (o < 0.5 || o > 17 || (kind !== 'world' && pz > z1 - 1.5) || (kind === 'world' && Math.abs(pz - z1) < 1.2)) continue;
    const s = (0.95 + 0.55 * R()) * (o < 2 ? 0.75 : 1), k = noise(px * 0.35, pz * 0.35, 8) > 0.56 ? 2 : R() < 0.35 ? 1 : 0;
    (pz > z1 ? ahead : spots)[k].push([px, pz, s]);
  }
  for (const [x, z, k] of [[-15, -13, 0], [-17, -11.6, 1], [16.5, -15, 0], [13, -20, 2], [-6, -20.5, 1], [19, -5, 1], [-20, 0, 0]]) spots[k].push([x, z, 1.05 + 0.25 * R(), 1]);
  const blob = new THREE.CircleGeometry(1.35, 20); blob.rotateX(-Math.PI / 2); const dark = new THREE.MeshBasicMaterial({ color: 0x1c3318, transparent: true, opacity: 0.2, depthWrite: false });
  for (const [set, to] of [[spots, grp], [ahead, front]]) set.forEach((list, k) => {
    if (!list.length) return; const im = new THREE.InstancedMesh(kinds[k], mat, list.length);
    list.forEach((s, i) => { im.setMatrixAt(i, M([s[0], height(s[0], s[1]) - 0.05, s[1]], [0, R() * TAU, 0], [s[2], s[2] * (0.9 + 0.3 * R()), s[2]])); const v = 0.88 + 0.2 * R(); im.setColorAt(i, c.setRGB(v, v, v)); if (s[3]) { const b = new THREE.Mesh(blob, dark); b.position.set(s[0] - 0.7, height(s[0], s[1]) + 0.06, s[1] - 0.5); b.scale.setScalar(s[2]); to.add(b); } });
    im.frustumCulled = false; to.add(im);
  });
  // plots: a pale mown margin with a peg at each corner; the free ones wait, fainter
  if (kind === 'plots' && keep.length) {
    const pw = 3.1, pd = 2.7, line = (o) => new THREE.MeshStandardMaterial({ color: 0xf0ead6, roughness: 1, transparent: true, opacity: o, depthWrite: false }), soilM = (o) => new THREE.MeshStandardMaterial({ color: 0xd3e6a8, roughness: 1, transparent: true, opacity: o, depthWrite: false }), pegG = new THREE.CylinderGeometry(0.045, 0.05, 0.2, 8), pegM = new THREE.MeshStandardMaterial({ color: 0xb08a5e, roughness: 0.9 });
    const LM = line(0.9), LF = line(0.42), FM = soilM(0.4), FF = soilM(0.16);
    const plot = (x, z, used) => {
      const y = height(x, z), g = new THREE.Group(); g.position.set(x, y, z); grp.add(g);
      const add = (a, b, cx, cz, m, yy) => { const q = new THREE.Mesh(new THREE.PlaneGeometry(a, b), m); q.rotation.x = -Math.PI / 2; q.position.set(cx, yy, cz); q.receiveShadow = true; g.add(q); };
      add(pw, pd, 0, 0, used ? FM : FF, 0.02); const t = 0.07, m = used ? LM : LF;
      add(pw, t, 0, -pd / 2, m, 0.03); add(pw, t, 0, pd / 2, m, 0.03); add(t, pd - t, -pw / 2, 0, m, 0.03); add(t, pd - t, pw / 2, 0, m, 0.03);
      for (const sx of [-1, 1]) for (const sz of [-1, 1]) { const p = new THREE.Mesh(pegG, pegM); p.position.set(sx * pw / 2, 0.1, sz * pd / 2); p.castShadow = true; g.add(p); }
    };
    const xs = keep.map(k => k[0]), zs = keep.map(k => k[1]), taken = [];
    // plots of one row share a line, so the field reads as a grid; the front one stops at the cut
    for (const k of keep) { const z = Math.min(k[1], z1 - pd / 2 - 0.12); plot(k[0], z, true); taken.push([k[0], z]); }
    const x0 = Math.min(...xs), z0 = Math.min(...zs);
    for (let r = 0; r < 4; r++) for (let i = -2; i < 5; i++) { const x = x0 + i * 3.8 + (r % 2 ? 0 : 0.0), z = z1 - pd / 2 - 0.12 - r * 3.4; if (z > 2 || Math.abs(x) > 17) continue; if (taken.some(t => Math.abs(t[0] - x) < pw + 0.2 && Math.abs(t[1] - z) < pd + 0.15)) continue; if (r === 0 && x > Math.max(...xs)) continue; plot(x, z, false); }
  }
  return { front, cutaway };
}
