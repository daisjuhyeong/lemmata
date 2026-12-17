/* Garden looks (S68, founder 2026-12-17: "make the roots look a bit more realistic, up to 5 options of the garden, plant
   and root"). Look 0 is the garden as it was; looks 1-5 change three things together:
     ground  the soil as a cut-away bed: an opaque lawn on top, soil layers (strata) on the back and side walls, open at
             the front so the roots read against real-looking earth
     plant   planted in the ground with a mulch ring in the research colour (looks 1, 2, 4, 5) or in a pot sunk to the
             rim whose clay is see-through, so the root ball shows (look 3)
     roots   the plant's own roots branch, wander and taper like real roots (thick and dark at the crown, pale at the
             tips); the shared roots (themes) take a different form per look:
               1 natural    a thick wandering root from each plant to a gnarled knot, rootlets along the way
               2 fungal     each plant's roots meet in a pale fungal (mycorrhizal) network; a theme is a mushroom cluster
               3 sunken pot roots coil inside the pot and leave through the drainage hole to the theme knot
               4 rhizome    a theme is a tuber on a horizontal rhizome; plants sprout from it like ginger or iris
               5 root tree  the theme tree drawn as one upside-down tree: roots merge and thicken where research share a
                            theme, so the hierarchy reads at a glance
   Everything is seeded, so a garden keeps its shape between visits. */
import * as THREE from '../vendor/three-garden.min.js';

const TAU = Math.PI * 2;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
export function hash(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
export function rng(seed) { let a = seed >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

export const LOOKS = [
  { id: 0, name: 'Now' },
  { id: 1, name: 'Natural roots', soil: [0x33241a, 0x4b3424, 0x664830, 0x80603f, 0x987a55], root: [0x4a3322, 0xd9c3a0], ground: true },
  { id: 2, name: 'Fungal network', soil: [0x1d1610, 0x251c14, 0x2c2219, 0x33281d, 0x3a2e22], root: [0x4a3322, 0xcdb28c], thread: 0xefe6cf, ground: true },
  { id: 3, name: 'Sunken pots', soil: [0x6b5238, 0x86684a, 0xa3845e, 0xbb9d73, 0xcbb088], root: [0x5a3f28, 0xf2e6cf], ground: false },
  { id: 4, name: 'Rhizomes', soil: [0x3e2c1f, 0x57402c, 0x6f553a, 0x86694a, 0x9c805c], root: [0x4a3322, 0xd6bf98], rhizome: 0xc9a46c, ground: true },
  { id: 5, name: 'Root tree', soil: [0x2e2016, 0x3f2d1f, 0x55402b, 0x6c5339, 0x836a4b], root: [0x3b281a, 0xcfb48c], ground: true },
];
let LOOK = 0;
export function setLook(n) { LOOK = clamp(+n || 0, 0, LOOKS.length - 1); }
export const look = () => LOOK;
export const inGround = () => !!(LOOKS[LOOK] && LOOKS[LOOK].ground);

/* ------------------------------------------------------------------ geometry helpers */
const css = n => new THREE.Color(n).getStyle();      // a canvas colour from a palette number (colours as numbers, like garden3d.js)
// a tapered tube whose colour runs from dark (thick) to pale (thin), so a root looks old at the crown and young at the tip
function rootGeo(pts, r0, r1, cols, rRef, seg, radial = 6) {
  const curve = new THREE.CatmullRomCurve3(pts, false, 'catmullrom', 0.5);
  seg = seg || Math.max(6, Math.min(40, Math.round(curve.getLength() * 14)));
  const g = new THREE.TubeGeometry(curve, seg, 1, radial, false);
  const pos = g.attributes.position, n = g.attributes.normal, sp = curve.getSpacedPoints(seg);
  const col = new Float32Array(pos.count * 3), c = new THREE.Color();
  for (let i = 0; i <= seg; i++) {
    const t = i / seg, r = lerp(r0, r1, Math.pow(t, 0.8)), p = sp[i];
    c.copy(cols[1]).lerp(cols[0], clamp(Math.pow(r / rRef, 0.6), 0, 1));
    for (let j = 0; j <= radial; j++) {
      const k = i * (radial + 1) + j;
      pos.setXYZ(k, p.x + n.getX(k) * r, p.y + n.getY(k) * r, p.z + n.getZ(k) * r);
      col[k * 3] = c.r; col[k * 3 + 1] = c.g; col[k * 3 + 2] = c.b;
    }
  }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  return g;
}
// many tubes as one mesh (one draw call per plant)
function merge(geos) {
  let nv = 0, ni = 0;
  for (const g of geos) { nv += g.attributes.position.count; ni += g.index.count; }
  const P = new Float32Array(nv * 3), C = new Float32Array(nv * 3), I = new Uint32Array(ni);
  let ov = 0, oi = 0;
  for (const g of geos) {
    P.set(g.attributes.position.array, ov * 3); C.set(g.attributes.color.array, ov * 3);
    const ix = g.index.array; for (let k = 0; k < ix.length; k++) I[oi + k] = ix[k] + ov;
    ov += g.attributes.position.count; oi += ix.length; g.dispose();
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.BufferAttribute(P, 3)); out.setAttribute('color', new THREE.BufferAttribute(C, 3));
  out.setIndex(new THREE.BufferAttribute(I, 1)); out.computeVertexNormals();
  return out;
}
const rootMat = (opts) => new THREE.MeshStandardMaterial(Object.assign({ vertexColors: true, roughness: 0.92, metalness: 0 }, opts || {}));
const cols = () => LOOKS[LOOK].root.map(h => new THREE.Color(h));

/* One root that grows: it heads in `dir`, bends down with gravity, wobbles, and splits into side roots, which split
   again (levels). Returns strands {pts, r0, r1}. */
function grow(R, p0, dir, len, r, levels, o, out) {
  const segs = 7, pts = [p0.clone()];
  const d = dir.clone().normalize(), p = p0.clone();
  for (let i = 1; i <= segs; i++) {
    d.x += (R() - 0.5) * o.wig; d.z += (R() - 0.5) * o.wig; d.y += (R() - 0.5) * o.wig * 0.4 - o.grav;
    d.normalize();
    p.addScaledVector(d, len / segs);
    if (p.y > o.ceil) p.y = o.ceil;
    pts.push(p.clone());
  }
  const r1 = r * 0.16;
  out.push({ pts, r0: r, r1 });
  if (levels <= 0) return out;
  const kids = o.kids[0] + Math.floor(R() * (o.kids[1] - o.kids[0] + 1));
  const curve = new THREE.CatmullRomCurve3(pts);
  for (let j = 0; j < kids; j++) {
    const t = 0.18 + 0.7 * ((j + R() * 0.7) / kids);
    const bp = curve.getPoint(t), tan = curve.getTangent(t);
    const side = new THREE.Vector3(R() - 0.5, (R() - 0.5) * 0.3, R() - 0.5).cross(tan).normalize();
    const cd = side.multiplyScalar(0.9).addScaledVector(tan, 0.35).add(new THREE.Vector3(0, -0.25, 0));
    grow(R, bp, cd, len * (0.38 + 0.25 * R()) * (1 - t * 0.4), Math.max(0.0035, lerp(r, r1, t) * 0.62), levels - 1, o, out);
  }
  return out;
}
// fine root hairs near the tips: short pale lines
function hairs(R, strands, count, color) {
  const v = [];
  for (const s of strands) {
    if (s.r0 > 0.012) continue;
    const curve = new THREE.CatmullRomCurve3(s.pts);
    for (let k = 0; k < count; k++) {
      const t = 0.35 + 0.65 * R(), p = curve.getPoint(t);
      const d = new THREE.Vector3(R() - 0.5, R() - 0.6, R() - 0.5).normalize().multiplyScalar(0.03 + 0.05 * R());
      v.push(p.x, p.y, p.z, p.x + d.x, p.y + d.y, p.z + d.z);
    }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.5 }));
}
// a path from a to b that sags, wanders sideways and never comes up through the lawn
function wanderPath(R, a, b, n, sag, wob) {
  const pts = [], side = new THREE.Vector3().subVectors(b, a).cross(new THREE.Vector3(0, 1, 0)).normalize();
  for (let i = 0; i <= n; i++) {
    const t = i / n, p = a.clone().lerp(b, t), bell = Math.sin(Math.PI * t);
    p.y -= sag * bell;
    if (i && i < n) { p.addScaledVector(side, (R() - 0.5) * wob * bell); p.x += (R() - 0.5) * wob * 0.5 * bell; p.y += (R() - 0.5) * wob * 0.4 * bell; p.z += (R() - 0.5) * wob * 0.6 * bell; }
    if (p.y > -0.06) p.y = -0.06;
    pts.push(p);
  }
  return pts;
}
// a knotted lump of root where a theme sits
function knotGeo(R, size, stretch) {
  const g = new THREE.IcosahedronGeometry(size, 3), p = g.attributes.position, v = new THREE.Vector3();
  const f = [R() * 9, R() * 9, R() * 9];
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i);
    const k = 1 + 0.22 * Math.sin(v.x * 18 + f[0]) * Math.sin(v.y * 15 + f[1]) + 0.12 * Math.sin(v.z * 26 + f[2]);
    v.multiplyScalar(k); if (stretch) v.x *= stretch;
    p.setXYZ(i, v.x, v.y, v.z);
  }
  g.computeVertexNormals();
  return g;
}

/* ------------------------------------------------------------------ ground */
function strataTexture(colors, R, wide) {
  const W = 1024, H = 512, cv = document.createElement('canvas'); cv.width = W; cv.height = H;
  const x = cv.getContext('2d');
  // wavy layers, top (humus) to bottom
  const bounds = [0, 0.1, 0.32, 0.55, 0.78, 1.01];
  for (let L = 0; L < colors.length; L++) {
    x.fillStyle = css(colors[L]); x.beginPath();
    const y0 = bounds[L] * H, y1 = bounds[L + 1] * H, ph = R() * 9, ph2 = R() * 9;
    x.moveTo(0, H);
    for (let i = 0; i <= 64; i++) { const px = i / 64 * W; x.lineTo(px, (L ? y0 + Math.sin(px / W * 7 * wide + ph) * 6 + Math.sin(px / W * 23 * wide + ph2) * 3 : 0)); }
    x.lineTo(W, H); x.closePath(); x.fill();
    if (y1 > H) break;
  }
  // grain, pebbles and old root fibres
  for (let i = 0; i < 9000; i++) { x.fillStyle = css(R() < 0.5 ? 0x000000 : 0xfff0dc); x.globalAlpha = 0.04 + 0.06 * R(); x.fillRect(R() * W, R() * H, 1 + R() * 2, 1 + R() * 2); }
  x.globalAlpha = 1;
  for (let i = 0; i < 70 * wide; i++) {
    const px = R() * W, py = (0.3 + 0.7 * R()) * H, rr = 2 + R() * 7 * (py / H);
    const gr = x.createRadialGradient(px - rr * 0.3, py - rr * 0.3, 0, px, py, rr);
    gr.addColorStop(0, css(0xe1d7c8)); gr.addColorStop(1, css(0x78695a));
    x.globalAlpha = LOOK === 2 ? 0.3 : 0.85; x.fillStyle = gr; x.beginPath(); x.ellipse(px, py, rr * 1.3, rr, R() * 3, 0, TAU); x.fill();
  }
  x.globalAlpha = 0.18; x.strokeStyle = css(0x140c06); x.lineWidth = 1;
  for (let i = 0; i < 40; i++) { let px = R() * W, py = R() * H * 0.5; x.beginPath(); x.moveTo(px, py); for (let k = 0; k < 6; k++) { px += (R() - 0.5) * 14; py += 6 + R() * 10; x.lineTo(px, py); } x.stroke(); }
  x.globalAlpha = 1;
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  return t;
}
function grassTexture(R, dark) {
  const W = 256, cv = document.createElement('canvas'); cv.width = W; cv.height = W;
  const x = cv.getContext('2d'); x.fillStyle = css(dark ? 0x6f9466 : 0x8fb37f); x.fillRect(0, 0, W, W);
  const blade = new THREE.Color();
  for (let i = 0; i < 6000; i++) { const g = (120 + R() * 70) / 255; x.fillStyle = blade.setRGB(g * 0.55, g, g * 0.5, THREE.SRGBColorSpace).getStyle(); x.globalAlpha = 0.25 + 0.3 * R(); x.fillRect(R() * W, R() * W, 1, 2 + R() * 3); }
  x.globalAlpha = 1;
  const t = new THREE.CanvasTexture(cv); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
  return t;
}
// the bed: lawn slab on top, soil walls (back, sides, floor) with layers, open at the front
export function ground(grp, w, d) {
  const L = LOOKS[LOOK], R = rng(11 + LOOK), depth = 4.2;
  const tb = strataTexture(L.soil, R, w / 8), ts = strataTexture(L.soil, R, d / 8);
  const wall = (tex, ww) => new THREE.MeshStandardMaterial({ map: tex, roughness: 1, side: THREE.DoubleSide });
  const back = new THREE.Mesh(new THREE.PlaneGeometry(w, depth), wall(tb, w)); back.position.set(0, -depth / 2, -d / 2); grp.add(back);
  for (const sx of [-1, 1]) { const s = new THREE.Mesh(new THREE.PlaneGeometry(d, depth), wall(ts, d)); s.rotation.y = Math.PI / 2; s.position.set(sx * w / 2, -depth / 2, 0); grp.add(s); }
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshStandardMaterial({ color: L.soil[4], roughness: 1 })); floor.rotation.x = -Math.PI / 2; floor.position.y = -depth; grp.add(floor);
  // lawn slab: grass on top, a band of topsoil at the cut
  const gt = grassTexture(R, LOOK === 2); gt.repeat.set(w / 2, d / 2);
  const slabH = 0.12;
  const edge = new THREE.MeshStandardMaterial({ color: L.soil[0], roughness: 1 });
  const top = new THREE.MeshStandardMaterial({ map: gt, roughness: 0.95 });
  const slab = new THREE.Mesh(new THREE.BoxGeometry(w, slabH, d), [edge, edge, top, edge, edge, edge]);
  slab.position.y = -slabH / 2; slab.receiveShadow = true; grp.add(slab);
  // grass blades along the front edge, so the cut reads as a lawn seen from the side
  const blade = new THREE.ConeGeometry(0.012, 0.11, 3); blade.translate(0, 0.055, 0);
  const nb = Math.round(w * 70);
  const im = new THREE.InstancedMesh(blade, new THREE.MeshStandardMaterial({ color: LOOK === 2 ? 0x5f8a58 : 0x7fa86e, roughness: 0.9 }), nb);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler();
  for (let i = 0; i < nb; i++) {
    e.set((R() - 0.5) * 0.5, R() * 3, (R() - 0.5) * 0.5); q.setFromEuler(e);
    const s = 0.6 + 0.9 * R();
    m.compose(new THREE.Vector3((R() - 0.5) * w, 0, d / 2 - R() * 0.25), q, new THREE.Vector3(1, s, 1)); im.setMatrixAt(i, m);
  }
  grp.add(im);
  const shadowCatch = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.ShadowMaterial({ opacity: 0.22 }));
  shadowCatch.rotation.x = -Math.PI / 2; shadowCatch.position.y = 0.003; shadowCatch.receiveShadow = true; grp.add(shadowCatch);
  if (LOOK === 3) {      // a glass pane on the open side, like a root-observation box
    const glass = new THREE.Mesh(new THREE.PlaneGeometry(w, depth + slabH), new THREE.MeshStandardMaterial({ color: 0xdfefff, transparent: true, opacity: 0.08, roughness: 0.05, metalness: 0.1, depthWrite: false }));
    glass.position.set(0, -(depth + slabH) / 2 + slabH, d / 2); grp.add(glass);
    const fr = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(w, depth + slabH, d)), new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.5 }));
    fr.position.y = -(depth + slabH) / 2 + slabH; grp.add(fr);
  }
}

/* ------------------------------------------------------------------ the plant's base and own roots */
// planted in the ground: a mulch ring in the research colour instead of a pot
export function plantBase(grp, r, tint, picks) {
  const R = rng(hash(r.id + ':base'));
  if (LOOK === 3) {      // a pot sunk to its rim; the clay is see-through so the root ball shows
    const pts = [[0, 0], [0.3, 0], [0.33, 0.04], [0.42, 0.5], [0.47, 0.52], [0.48, 0.6], [0.43, 0.62], [0.41, 0.58], [0, 0.58]].map(p => new THREE.Vector2(p[0], p[1]));
    const potMat = new THREE.MeshStandardMaterial({ color: new THREE.Color(0xc98e6b).lerp(tint, 0.4), roughness: 0.8, transparent: true, opacity: 0.5, depthWrite: false, side: THREE.DoubleSide });
    const pot = new THREE.Mesh(new THREE.LatheGeometry(pts, 40), potMat); pot.position.y = -0.6; pot.userData = { type: 'plant', rid: r.id }; grp.add(pot); picks.push(pot);
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.455, 0.03, 8, 48), new THREE.MeshStandardMaterial({ color: tint, roughness: 0.5 })); rim.rotation.x = Math.PI / 2; rim.position.y = 0.0; grp.add(rim);
    const soil = new THREE.Mesh(new THREE.CircleGeometry(0.43, 32), new THREE.MeshStandardMaterial({ color: 0x3d2b1d, roughness: 1 })); soil.rotation.x = -Math.PI / 2; soil.position.y = 0.006; grp.add(soil);
    return 0.0;
  }
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.12, 0.42, 40, 2), new THREE.MeshStandardMaterial({ color: new THREE.Color(0x4a3424).lerp(tint, 0.35), roughness: 1 }));
  ring.rotation.x = -Math.PI / 2; ring.position.y = 0.006; ring.receiveShadow = true; ring.userData = { type: 'plant', rid: r.id }; grp.add(ring); picks.push(ring);
  // bark chips on the ring
  const chip = new THREE.BoxGeometry(0.05, 0.012, 0.025);
  const im = new THREE.InstancedMesh(chip, new THREE.MeshStandardMaterial({ color: new THREE.Color(0x7a5a3c).lerp(tint, 0.3), roughness: 1 }), 40);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion();
  for (let i = 0; i < 40; i++) { const a = R() * TAU, dd = 0.14 + 0.27 * R(); q.setFromEuler(new THREE.Euler(0, R() * 3, (R() - 0.5) * 0.3)); m.compose(new THREE.Vector3(Math.cos(a) * dd, 0.012, Math.sin(a) * dd), q, new THREE.Vector3(1, 1, 1)); im.setMatrixAt(i, m); }
  grp.add(im);
  return 0.0;
}

// the plant's own roots; depth and spread still grow with the design score
export function ownRoots(grp, r, des, kind, trunkR) {
  const R = rng(hash(r.id + ':roots')), C = cols(), out = [];
  const o = { wig: 0.55, grav: 0.07, ceil: -0.05, kids: [2, 3] };
  const top = LOOK === 3 ? -0.08 : -0.03;
  if (LOOK === 3) {      // coiled inside the pot, then out through the hole
    const n = 4 + Math.round(4 * des);
    for (let k = 0; k < n; k++) {
      const pts = [], a0 = R() * TAU, turns = 0.8 + R() * 0.8;
      for (let i = 0; i <= 18; i++) { const t = i / 18, a = a0 + t * turns * TAU, rr = lerp(0.06, 0.36, Math.min(1, t * 1.6)); pts.push(new THREE.Vector3(Math.cos(a) * rr, lerp(top, -0.5, t) + (R() - 0.5) * 0.03, Math.sin(a) * rr)); }
      out.push({ pts, r0: 0.02, r1: 0.006 });
    }
    const hole = new THREE.Vector3(0, -0.6, 0);
    grow(R, hole, new THREE.Vector3(0, -1, 0), 0.5 + 0.9 * des, 0.022, 2, Object.assign({}, o, { ceil: -0.62 }), out);
  } else if (kind === 'cactus') {      // cacti: shallow and wide
    const n = 6 + Math.round(4 * des);
    for (let k = 0; k < n; k++) { const a = k * TAU / n + R() * 0.5; grow(R, new THREE.Vector3(0, top, 0), new THREE.Vector3(Math.cos(a), -0.25, Math.sin(a)), 0.7 + 0.6 * des, 0.03, 1, Object.assign({}, o, { grav: 0.02 }), out); }
  } else if (LOOK === 2 || kind === 'fern') {      // fibrous: many thin roots
    const n = 10 + Math.round(8 * des);
    for (let k = 0; k < n; k++) { const a = k * TAU / n + R() * 0.6; grow(R, new THREE.Vector3((R() - 0.5) * 0.08, top, (R() - 0.5) * 0.08), new THREE.Vector3(Math.cos(a) * 0.6, -1, Math.sin(a) * 0.6), 0.45 + 0.6 * des, 0.014, 1, Object.assign({}, o, { kids: [1, 2] }), out); }
  } else {      // a tree: a taproot plus spreading laterals, each splitting twice
    const tr = Math.max(0.03, trunkR || 0.06);
    grow(R, new THREE.Vector3(0, top, 0), new THREE.Vector3(0, -1, 0), 0.6 + 1.1 * des, tr * 0.8, 2, Object.assign({}, o, { grav: 0.12 }), out);
    const n = 3 + Math.round(3 * des);
    for (let k = 0; k < n; k++) { const a = k * TAU / n + R() * 0.7; grow(R, new THREE.Vector3(0, top, 0), new THREE.Vector3(Math.cos(a), -0.35, Math.sin(a)), 0.55 + 0.7 * des, tr * 0.55, 2, o, out); }
    if (LOOK !== 3) {      // root flare: the trunk widens where it meets the ground
      for (let k = 0; k < 5; k++) { const a = k * TAU / 5 + R() * 0.4; out.push({ pts: [new THREE.Vector3(0, 0.12, 0), new THREE.Vector3(Math.cos(a) * 0.08, 0.03, Math.sin(a) * 0.08), new THREE.Vector3(Math.cos(a) * 0.17, -0.04, Math.sin(a) * 0.17)], r0: tr * 0.55, r1: tr * 0.3 }); }
    }
  }
  const rRef = Math.max(...out.map(s => s.r0));
  const mesh = new THREE.Mesh(merge(out.map(s => rootGeo(s.pts, s.r0, s.r1, C, rRef, 0, s.r0 > 0.015 ? 7 : 4))), rootMat());
  mesh.castShadow = false; mesh.userData = { type: 'plant', rid: r.id };
  grp.add(mesh);
  if (LOOK === 1 || LOOK === 5 || LOOK === 3) grp.add(hairs(R, out, 4, LOOKS[LOOK].root[1]));
  return mesh;
}

/* ------------------------------------------------------------------ shared roots (themes) */
/* all: confirmed + suggested roots; pos: id -> Vector3 for the theme; plants: [{r, base}]. Adds meshes to world and
   returns the nodes for labels and picking: [{mesh, root}]. */
export function sharedRoots(world, all, pos, plants, picks) {
  const C = cols(), nodes = [], L = LOOK;
  const add = (o, x, pick) => { o.userData = { type: 'root', root: x, shared: true }; world.add(o); if (pick) picks.push(o); return o; };
  const ghost = { transparent: true, opacity: 0.38, depthWrite: false };
  // how many research grow from a theme (with its children): for the root tree's thickness
  const below = {};
  const count = x => { if (below[x.id] != null) return below[x.id]; const s = new Set(x.projects || []); all.filter(y => y.parent === x.id).forEach(y => { count(y); (y._p || []).forEach(p => s.add(p)); }); x._p = [...s]; return (below[x.id] = s.size); };
  all.forEach(count);
  for (const x of all) {
    if (!pos[x.id]) continue;
    const R = rng(hash(x.id + ':shared:' + L)), sug = x.state === 'suggested';
    const P = pos[x.id], strands = [];
    let node;
    // --- the theme itself
    if (L === 2) {
      node = new THREE.Group();
      const core = new THREE.Mesh(new THREE.SphereGeometry(sug ? 0.1 : 0.14, 16, 12), new THREE.MeshStandardMaterial({ color: 0xf2ead6, emissive: 0xf2ead6, emissiveIntensity: sug ? 0.1 : 0.25, roughness: 0.8, transparent: true, opacity: sug ? 0.5 : 0.95 }));
      node.add(core);
      for (let k = 0; k < 18; k++) { const b = new THREE.Mesh(new THREE.SphereGeometry(0.025 + 0.03 * R(), 8, 6), core.material); b.position.set((R() - 0.5) * 0.4, (R() - 0.5) * 0.25, (R() - 0.5) * 0.4); node.add(b); }
      node.position.copy(P); add(node, x, false); picks.push(core); core.userData = { type: 'root', root: x, shared: true };
      // mushrooms on the lawn above the theme: what you see of a fungal network
      if (!sug) for (let k = 0; k < 3; k++) {
        const mg = new THREE.Group(), h = 0.12 + 0.1 * R();
        mg.add(new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.024, h, 8), new THREE.MeshStandardMaterial({ color: 0xf1e8d6, roughness: 0.8 })));
        const cap = new THREE.Mesh(new THREE.SphereGeometry(0.07 + 0.03 * R(), 16, 8, 0, TAU, 0, Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0xb3774a, roughness: 0.6 }));
        cap.scale.y = 0.6; cap.position.y = h / 2; mg.add(cap); mg.children[0].position.y = 0;
        mg.position.set(P.x + (R() - 0.5) * 0.5, h / 2, P.z + 0.35 + (R() - 0.5) * 0.3); mg.rotation.z = (R() - 0.5) * 0.3;
        add(mg, x, false);
      }
    } else if (L === 4) {
      const g = knotGeo(R, sug ? 0.1 : 0.15, 2.0);
      node = new THREE.Mesh(g, new THREE.MeshStandardMaterial(Object.assign({ color: LOOKS[4].rhizome, roughness: 0.75 }, sug ? ghost : {})));
      node.position.copy(P); add(node, x, true);
      for (let k = -2; k <= 2; k++) { const band = new THREE.Mesh(new THREE.TorusGeometry(0.13 * Math.cos(k * 0.45), 0.008, 6, 24), new THREE.MeshStandardMaterial({ color: 0x8a6a3e, roughness: 0.9 })); band.rotation.y = Math.PI / 2; band.position.set(k * 0.1, 0, 0); node.add(band); }
    } else if (L === 5) {
      const r = 0.07 + 0.05 * Math.sqrt(below[x.id] || 1);
      node = new THREE.Mesh(knotGeo(R, r * 1.25, 1), new THREE.MeshStandardMaterial(Object.assign({ color: C[0].clone().lerp(C[1], 0.15), roughness: 0.9 }, sug ? ghost : {})));
      node.position.copy(P); add(node, x, true);
    } else {
      node = new THREE.Mesh(knotGeo(R, sug ? 0.11 : 0.17, 1.15), new THREE.MeshStandardMaterial(Object.assign({ color: C[0].clone().lerp(C[1], 0.12), roughness: 0.95 }, sug ? ghost : {})));
      node.position.copy(P); add(node, x, true);
    }
    nodes.push({ mesh: node, root: x });
    if (L === 5 && !x.parent && !sug) {      // the root tree's own taproot: the broadest theme keeps going down
      const s = [];
      grow(R, P.clone(), new THREE.Vector3(0, -1, 0), 0.9, 0.06 + 0.045 * Math.sqrt(below[x.id] || 1), 2, { wig: 0.25, grav: 0.1, ceil: -0.06, kids: [2, 3] }, s);
      add(new THREE.Mesh(merge(s.map(q => rootGeo(q.pts, q.r0, q.r1, C, 0.15, 0, q.r0 > 0.02 ? 9 : 4))), rootMat()), x, false);
    }
    // --- what joins each research to the theme, and the theme to its parent
    const links = [];
    for (const pid of x.projects || []) {
      const p = plants.find(q => q.r.id === pid);
      if (!p) continue;
      const from = p.base.clone().add(new THREE.Vector3(0, L === 3 ? -0.62 : -0.25, 0));
      links.push({ a: from, b: P.clone(), w: 1 });
    }
    if (x.parent && pos[x.parent]) links.push({ a: P.clone(), b: pos[x.parent].clone(), w: below[x.id] || 1, parent: true });
    for (const k of links) {
      if (L === 2) {      // a bundle of fine pale threads that wander apart and meet again
        const thr = [];
        for (let s = 0; s < (sug ? 3 : 7); s++) {
          const pts = wanderPath(R, k.a.clone().add(new THREE.Vector3((R() - 0.5) * 0.15, 0, (R() - 0.5) * 0.15)), k.b.clone().add(new THREE.Vector3((R() - 0.5) * 0.15, 0, (R() - 0.5) * 0.15)), 16, 0.3 + 0.2 * R(), 0.55);
          thr.push({ pts, r0: 0.006, r1: 0.004 });
          // hyphae spurs
          const cv = new THREE.CatmullRomCurve3(pts);
          for (let h = 0; h < 4; h++) { const t = R(), bp = cv.getPoint(t); thr.push({ pts: [bp, bp.clone().add(new THREE.Vector3((R() - 0.5) * 0.35, (R() - 0.5) * 0.25, (R() - 0.5) * 0.35))], r0: 0.004, r1: 0.002 }); }
        }
        const th = LOOKS[2].thread, tc = [new THREE.Color(th), new THREE.Color(th)];
        const m = new THREE.Mesh(merge(thr.map(s => rootGeo(s.pts, s.r0, s.r1, tc, 0.006, 0, 3))), rootMat({ emissive: new THREE.Color(th), emissiveIntensity: sug ? 0.1 : 0.35, transparent: true, opacity: sug ? 0.35 : 0.85, depthWrite: false }));
        add(m, x, true);
      } else if (L === 4) {      // a rhizome: drop a little, then run level to the tuber; a parent link is a thick runner
        const a = k.a, b = k.b;
        const pts = k.parent ? wanderPath(R, a, b, 8, 0.15, 0.12) : [a, a.clone().add(new THREE.Vector3(0, -0.35, 0)), new THREE.Vector3(lerp(a.x, b.x, 0.5), b.y + 0.05, lerp(a.z, b.z, 0.5) + (R() - 0.5) * 0.3), b];
        const rr = k.parent ? 0.07 : 0.055;
        const rc = [new THREE.Color(LOOKS[4].rhizome).multiplyScalar(0.8), new THREE.Color(LOOKS[4].rhizome)];
        const m = new THREE.Mesh(rootGeo(pts, rr, rr * 0.85, rc, rr, 0, 9), rootMat(sug ? ghost : {}));
        add(m, x, true);
        // ring scars and rootlets hanging down from the rhizome
        const cv = new THREE.CatmullRomCurve3(pts), rl = [];
        for (let h = 0; h < 9; h++) {
          const t = (h + 0.5) / 9, bp = cv.getPoint(t);
          const band = new THREE.Mesh(new THREE.TorusGeometry(rr * 1.02, 0.006, 5, 18), new THREE.MeshStandardMaterial({ color: 0x8a6a3e, roughness: 0.9 }));
          band.position.copy(bp); band.lookAt(bp.clone().add(cv.getTangent(t))); add(band, x, false);
          grow(R, bp, new THREE.Vector3((R() - 0.5) * 0.4, -1, (R() - 0.5) * 0.4), 0.25 + 0.25 * R(), 0.01, 1, { wig: 0.6, grav: 0.1, ceil: -0.06, kids: [1, 2] }, rl);
        }
        add(new THREE.Mesh(merge(rl.map(s => rootGeo(s.pts, s.r0, s.r1, C, 0.012, 0, 4))), rootMat(sug ? ghost : {})), x, false);
      } else {      // natural / sunken pot / root tree: one living root with rootlets
        const thick = L === 5 ? (k.parent ? 0.06 + 0.045 * Math.sqrt(k.w) : 0.045) : (k.parent ? 0.055 : 0.042);
        const r0 = sug ? thick * 0.45 : thick, r1 = L === 5 ? r0 * (k.parent ? 1.05 : 1.25) : r0 * 0.7;     // the root tree thickens downward
        const pts = L === 5 ? (k.parent ? wanderPath(R, k.a, k.b, 8, 0.0, 0.08) : [k.a, ...wanderPath(R, k.a.clone().add(new THREE.Vector3(0, -0.35, 0)), k.b, 9, 0.0, 0.14)]) : wanderPath(R, k.a, k.b, 12, 0.28, 0.32);
        const s = [{ pts, r0, r1 }];
        const cv = new THREE.CatmullRomCurve3(pts);
        const nr = L === 5 ? 10 : 6;
        for (let h = 0; h < nr; h++) {
          const t = 0.1 + 0.85 * R(), bp = cv.getPoint(t), tan = cv.getTangent(t);
          const side = new THREE.Vector3(R() - 0.5, 0, R() - 0.5).cross(tan).normalize();
          grow(R, bp, side.add(new THREE.Vector3(0, -0.6, 0)), 0.25 + 0.35 * R(), lerp(r0, r1, t) * 0.35, 1, { wig: 0.6, grav: 0.08, ceil: -0.06, kids: [1, 2] }, s);
        }
        const m = new THREE.Mesh(merge(s.map(q => rootGeo(q.pts, q.r0, q.r1, C, Math.max(r0, r1), 0, q.r0 > 0.02 ? 8 : 4))), rootMat(sug ? ghost : {}));
        add(m, x, true);
        if (!sug && (L === 1 || L === 5)) add(hairs(R, s, 3, LOOKS[L].root[1]), x, false);
      }
    }
  }
  return nodes;
}
