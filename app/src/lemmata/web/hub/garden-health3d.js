/* S69: drawing plant health in the 3D garden (what each signal means: garden-health.js). Kept in the garden's style
   (soft, matte, low-poly but rounded), with the detail that makes each one read at a glance:
     drying  leaves cup and curl, brown from the edges in, branches sag, the soil pales and splits into plates,
             curled leaves lie on the ground
     stake   a bamboo cane with nodes and a cut top, pushed into the soil, twine wound round cane and branch,
             a paper tag hanging from it
     pest    a ladybird-like beetle (domed wing cases, spots, six legs) on a leaf it has bitten
     blight  brown spots with yellow halos on the yellowing leaves of the claim a check failed on */
import * as THREE from '../vendor/three-garden.min.js';
export { healthOf } from './garden-health.js';

const TAU = Math.PI * 2;
// green -> straw -> brown as it dries
const STRAW = new THREE.Color(0xc2ae62), BROWN = new THREE.Color(0x86643a);
export function dryColor(hex, dry) {
  const c = new THREE.Color(hex);
  if (dry <= 0) return c;
  return dry < 0.5 ? c.lerp(STRAW, dry * 1.5) : c.lerp(STRAW, 0.75).lerp(BROWN, (dry - 0.5) * 1.5);
}
export const BLIGHT = 0xcfbf52;

function leafOutline(bite) {
  const s = new THREE.Shape();
  s.moveTo(0, 0);
  if (bite) {
    s.bezierCurveTo(0.09, 0.05, 0.11, 0.12, 0.095, 0.15);
    s.quadraticCurveTo(0.035, 0.17, 0.075, 0.23);      // the bite out of the edge
    s.bezierCurveTo(0.06, 0.27, 0.03, 0.3, 0, 0.32);
  } else s.bezierCurveTo(0.09, 0.05, 0.11, 0.2, 0, 0.32);
  s.bezierCurveTo(-0.11, 0.2, -0.09, 0.05, 0, 0);
  if (bite) for (const [x, y, r] of [[-0.035, 0.12, 0.016], [-0.02, 0.21, 0.011], [0.03, 0.08, 0.009]]) { const p = new THREE.Shape(); p.absarc(x, y, r, 0, TAU, true); s.holes.push(p); }
  return s;
}
/* A leaf in the garden's frame (lies along +z, faces up), bent like a real one: a fold along the midrib, cupping
   toward the edges and a tip that hangs. `dry` 0..1 adds curl, droop and a brown rim (vertex colours, multiplied by
   the per-leaf colour). */
function bentLeaf(shape, dry, segs) {
  const g = new THREE.ShapeGeometry(shape, segs);
  const p = g.attributes.position, col = new Float32Array(p.count * 3);
  const rim = new THREE.Color(0xa07a4c), mid = new THREE.Color(0xffffff), c = new THREE.Color();
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i);      // x across, y along (0..0.32)
    const t = y / 0.32, half = Math.max(0.012, 0.105 * Math.sin(Math.PI * Math.min(1, t * 1.05)));
    const e = Math.min(1, Math.abs(x) / half);
    const fold = 0.12 + 0.45 * dry, droop = 0.25 + 0.6 * dry;
    let z = Math.abs(x) * fold + e * e * 0.03 * dry * 4 - droop * 0.35 * t * t * 0.32;      // fold, cup, hang
    const curl = dry * 0.55 * e * e;      // a dry edge rolls in toward the midrib
    p.setXYZ(i, x * (1 - curl * 0.3), y, z + curl * 0.02);
    const k = dry > 0 ? Math.min(1, Math.pow(e, 2.5) * (0.4 + 1.2 * dry) + Math.pow(t, 6) * dry) : 0;
    c.copy(mid).lerp(rim, k * 0.75); col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b;
  }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  g.rotateX(-Math.PI / 2); g.rotateY(Math.PI);
  g.computeVertexNormals();
  return g;
}
const _geo = {};
export function leafGeometry(kind, dry) {      // kind: 'leaf' | 'frond' | 'bite'; cached by kind and a rounded dryness
  const d = Math.round(dry * 6) / 6, key = kind + d;
  if (_geo[key]) return _geo[key];
  const g = bentLeaf(leafOutline(kind === 'bite'), d, 8);
  if (kind === 'frond') g.scale(0.55, 1, 0.6);
  return (_geo[key] = g);
}

/* Things drawn beside the plant. `at` = {branchId: {curve, off, branch}} (branch curves in plant space, `off` = plant
   position), `leafAt` = {branchId: [Matrix4]} (where its leaves were placed). */
export function decorate(grp, r, h, at, leafAt, picks, base, top) {
  const R = mulberry(hashStr(r.id + ':health'));
  const falling = [];
  if (h.level) { drySoil(grp, r, h, picks, base, R); fallingLeaves(grp, h, base, top || 1.6, R, falling); }
  for (const st of h.stakes) if (at[st.branch]) stake(grp, r, st, at[st.branch], picks, base, R);
  for (const p of h.pests) {
    const ls = leafAt[p.branch] || [];
    if (!ls.length) continue;
    const u = { type: 'pest', rid: r.id, pest: p, branch: at[p.branch] && at[p.branch].branch };
    if (p.kind === 'check') blight(grp, ls, u, picks, R);
    else if (at[p.branch]) beetle(grp, at[p.branch], u, picks);
  }
  return falling;
}

// leaves letting go of a dry plant and drifting down, turning as they fall (moved by stepFalling while the garden moves)
function fallingLeaves(grp, h, base, top, R, out) {
  const n = [0, 5, 7, 9][h.level];
  for (let k = 0; k < n; k++) {
    const m = new THREE.Mesh(leafGeometry('leaf', 0.4 + 0.4 * R()), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.9, vertexColors: true, color: dryColor(0x7fb889, 0.35 + 0.5 * R() + 0.05 * h.level) }));
    m.castShadow = true; m.userData.keep = true;
    const a = R() * TAU, d = 0.15 + 0.4 * R();
    m.userData.fall = { x: Math.cos(a) * d, z: Math.sin(a) * d, y0: base + top * (0.55 + 0.4 * R()), y1: base + 0.02, phase: R(), speed: 0.05 + 0.04 * R(), spin: (R() - 0.5) * 4, drift: 0.12 + 0.1 * R() };
    grp.add(m); out.push(m);
    stepFalling(out.slice(-1), 0);
  }
}
export function stepFalling(leaves, t) {
  for (const m of leaves) {
    const f = m.userData.fall, k = (f.phase + t * f.speed) % 1;
    m.position.set(f.x + Math.sin(k * 9 + f.phase * 6) * f.drift, f.y0 + (f.y1 - f.y0) * k, f.z + Math.cos(k * 7 + f.phase * 5) * f.drift * 0.6);
    m.rotation.set(Math.sin(k * 8) * 0.9, f.spin * k * 3, Math.cos(k * 6) * 0.7);
    m.scale.setScalar(k > 0.92 ? Math.max(0.01, (1 - k) / 0.08) : k < 0.05 ? k / 0.05 : 1);      // fades into the soil, appears at the top
  }
}

// --- sunlight: the soil dries into mud plates, painted per pixel into a texture (sharp hairline cracks need more detail
// than a mesh can carry): each plate a Voronoi cell, a little lighter where its rim curls up, dark gaps between plates,
// hairline and only near the stem when thirsty, wide everywhere when wilting. The patch fades into the soil around it.
const _mud = {};
function mudTexture(lv, dry, seed) {
  const key = lv + ':' + seed;
  if (_mud[key]) return _mud[key];
  const R = mulberry(seed), S = 384, cv = document.createElement('canvas'); cv.width = cv.height = S;
  const ctx = cv.getContext('2d'), img = ctx.createImageData(S, S), px = img.data, bump = ctx.createImageData(S, S), bp = bump.data;
  const cells = [10, 9, 11, 13][lv], seeds = [];
  for (let i = 0; i < cells; i++) for (let j = 0; j < cells; j++) seeds.push([(i + 0.15 + 0.7 * R()) / cells, (j + 0.15 + 0.7 * R()) / cells, R()]);
  const crackW = [0, 0.0035, 0.0065, 0.011][lv], lip = 0.022;
  const dryC = new THREE.Color(0xc0a277).lerp(new THREE.Color(0xd6bf97), dry), damp = new THREE.Color(0x86704f), gap = new THREE.Color(0x3a2614), rimC = new THREE.Color(0xe6d3ae);
  const c = new THREE.Color(), wob = [R() * TAU, R() * TAU, R() * TAU];
  const grid = cells, buckets = {};      // seeds by cell, so each pixel looks at its 3x3 neighbourhood only
  seeds.forEach(sd => { const k = Math.floor(sd[0] * grid) + ',' + Math.floor(sd[1] * grid); (buckets[k] = buckets[k] || []).push(sd); });
  for (let py = 0; py < S; py++) for (let qx = 0; qx < S; qx++) {
    const u = qx / S, v = py / S, x = u * 2 - 1, z = v * 2 - 1, rr = Math.hypot(x, z), th = Math.atan2(z, x);
    const edgeR = 0.84 * (1 + 0.045 * Math.sin(3 * th + wob[0]) + 0.035 * Math.sin(7 * th + wob[1]) + 0.02 * Math.sin(13 * th + wob[2]));
    const t = rr / edgeR, o = (py * S + qx) * 4;
    let d1 = 9, d2 = 9, s1 = 0;
    const gx = Math.floor(u * grid), gz = Math.floor(v * grid);
    for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const sd of buckets[(gx + a) + ',' + (gz + b)] || []) {
      const d = (sd[0] - u) ** 2 + (sd[1] - v) ** 2; if (d < d1) { d2 = d1; d1 = d; s1 = sd[2]; } else if (d < d2) d2 = d;
    }
    const edge = Math.sqrt(d2) - Math.sqrt(d1);
    const reach = lv === 1 ? Math.max(0, 1 - t * 1.15) : Math.max(0, 1 - Math.max(0, t - 0.75) * 3);
    const w = crackW * (0.55 + 0.9 * s1) * Math.min(1, reach * 1.6);
    const grain = (R() - 0.5) * 0.07 + 0.03 * Math.sin(u * 90 + Math.sin(v * 40)) * Math.sin(v * 70);
    c.copy(dryC).lerp(damp, Math.min(1, Math.max(0, t - 0.6) * 2)).offsetHSL(0, 0, (s1 - 0.5) * 0.05 + grain);
    let hgt = 0.6 + grain;
    if (w > 0.0004 && edge < w) { const k = 1 - edge / w; c.lerp(gap, 0.6 + 0.4 * k); hgt = 0.1; }
    else if (w > 0.0004 && edge < w + lip) { const k = 1 - (edge - w) / lip; c.lerp(rimC, 0.4 * k * k * Math.min(1, reach * 1.5)); hgt += 0.35 * k * k; }      // a rim that curls up catches the light
    else hgt -= 0.15 * Math.min(1, edge / 0.06);      // plates sag a little in the middle
    const alpha = Math.min(1, Math.max(0, (1.08 - t) / 0.22)) ** 1.3;
    px[o] = c.r * 255; px[o + 1] = c.g * 255; px[o + 2] = c.b * 255; px[o + 3] = alpha * 255;
    const hb = Math.max(0, Math.min(1, hgt)) * 255; bp[o] = bp[o + 1] = bp[o + 2] = hb; bp[o + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  const map = new THREE.CanvasTexture(cv); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 4;
  const cb = document.createElement('canvas'); cb.width = cb.height = S; cb.getContext('2d').putImageData(bump, 0, 0);
  const bm = new THREE.CanvasTexture(cb);
  return (_mud[key] = { map, bump: bm });
}
function drySoil(grp, r, h, picks, base, R) {
  const y = base + 0.024, pot = base > 0.1, rad = pot ? 0.43 : 0.72 + 0.1 * h.level, lv = h.level;      // just above the pot's own soil
  const tx = mudTexture(lv, h.dry, hashStr(r.id));
  const mud = new THREE.Mesh(new THREE.CircleGeometry(rad / 0.84 * (pot ? 0.84 : 1), 64), new THREE.MeshStandardMaterial({ map: tx.map, bumpMap: tx.bump, bumpScale: 1.6, roughness: 1, transparent: true, depthWrite: false }));
  mud.rotation.x = -Math.PI / 2; mud.position.y = y; mud.receiveShadow = true; mud.renderOrder = 1; mud.userData = { type: 'dry', rid: r.id }; grp.add(mud); picks.push(mud);
  // crumbs of dry earth
  const crumbs = 10 + 6 * lv, cg = new THREE.SphereGeometry(1, 5, 4);
  const cim = new THREE.InstancedMesh(cg, new THREE.MeshStandardMaterial({ color: 0xc4a77c, roughness: 1, flatShading: true }), crumbs);
  for (let k = 0; k < crumbs; k++) {
    const a = R() * TAU, d = (0.1 + 0.85 * R()) * rad, s = 0.006 + 0.012 * R();
    cim.setMatrixAt(k, new THREE.Matrix4().compose(new THREE.Vector3(Math.cos(a) * d, y + s * 0.4, Math.sin(a) * d), new THREE.Quaternion().setFromEuler(new THREE.Euler(R() * 3, R() * 3, R() * 3)), new THREE.Vector3(s * (0.8 + 0.5 * R()), s * 0.6, s)));
    cim.setColorAt(k, new THREE.Color(0xc9ad84).offsetHSL(0, 0, (R() - 0.5) * 0.12));
  }
  cim.castShadow = true; cim.receiveShadow = true; grp.add(cim);
  // fallen leaves: from just-yellowed (thirsty) to brown and curled, some lying on the grass around
  const fallen = [0, 20, 24, 30][lv];
  for (const [part, curl] of [[0, 0.35], [1, 0.85]]) {
    const n = Math.round(fallen * (part ? 0.35 + 0.15 * lv : 0.65 - 0.15 * lv));
    if (!n) continue;
    const im = new THREE.InstancedMesh(leafGeometry('leaf', curl), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.9, vertexColors: true }), n);
    for (let k = 0; k < n; k++) {
      const a = R() * TAU, d = pot ? 0.55 + 0.5 * R() : 0.12 + (rad + 0.25) * Math.sqrt(R());
      const onSoil = pot || d < rad;
      const m = new THREE.Matrix4().compose(new THREE.Vector3(Math.cos(a) * d, (pot ? 0 : onSoil ? y : base) + 0.012 + k * 0.0004, Math.sin(a) * d),
        new THREE.Quaternion().setFromEuler(new THREE.Euler((R() - 0.5) * 0.35, R() * TAU, (R() - 0.5) * 0.35)), new THREE.Vector3(0.8 + 0.2 * R(), 0.6, 0.8 + 0.2 * R()));
      im.setMatrixAt(k, m); im.setColorAt(k, dryColor(0x7fb889, part ? 0.75 + 0.25 * R() : 0.3 + 0.35 * R() + 0.1 * lv));
    }
    im.castShadow = true; im.userData = { type: 'dry', rid: r.id }; grp.add(im); picks.push(im);
  }
}

// --- staking: a bamboo cane beside a weak claim, tied to it with twine, a paper tag on a string
const CANE = new THREE.MeshStandardMaterial({ color: 0xcdb27a, roughness: 0.55 });
const NODE = new THREE.MeshStandardMaterial({ color: 0xa88a4e, roughness: 0.6 });
const CUT = new THREE.MeshStandardMaterial({ color: 0xe8d9b0, roughness: 0.8 });
const TWINE = new THREE.MeshStandardMaterial({ color: 0xd9c7a0, roughness: 1 });
const PAPER = new THREE.MeshStandardMaterial({ color: 0xfaf5e8, side: THREE.DoubleSide, roughness: 0.85 });
function stake(grp, r, st, b, picks, base, R) {
  const mid = b.curve.getPoint(0.62).add(b.off), out = mid.clone().setY(0).normalize();
  const foot = out.clone().multiplyScalar(Math.max(0.24, Math.hypot(mid.x, mid.z) * 0.8)).setY(base - 0.12);
  const top = mid.clone().add(out.clone().multiplyScalar(0.05)).add(new THREE.Vector3(0, 0.3, 0));
  const axis = top.clone().sub(foot), len = axis.length(); axis.normalize();
  const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), axis);
  const g = new THREE.Group(); grp.add(g);
  const u = { type: 'stake', rid: r.id, stake: st, branch: b.branch };
  const add = (m, pick) => { m.userData = u; m.castShadow = true; g.add(m); if (pick) picks.push(m); return m; };
  const pole = add(new THREE.Mesh(new THREE.CylinderGeometry(0.019, 0.024, len, 12), CANE), true);
  pole.position.copy(foot).addScaledVector(axis, len / 2); pole.quaternion.copy(q);
  const cut = add(new THREE.Mesh(new THREE.CircleGeometry(0.019, 12), CUT));      // the cut top shows the hollow
  cut.position.copy(top).addScaledVector(axis, 0.0005); cut.quaternion.copy(q); cut.rotateX(-Math.PI / 2);
  const hollow = add(new THREE.Mesh(new THREE.CircleGeometry(0.011, 10), NODE));
  hollow.position.copy(top).addScaledVector(axis, 0.001); hollow.quaternion.copy(cut.quaternion);
  for (let k = 1; k < 5; k++) {      // swollen bamboo nodes, closer together near the base
    const n = add(new THREE.Mesh(new THREE.TorusGeometry(0.022, 0.0045, 6, 18), NODE));
    n.position.copy(foot).addScaledVector(axis, len * (0.12 + 0.22 * k) * (0.9 + 0.1 * R())); n.quaternion.copy(q); n.rotateX(Math.PI / 2);
  }
  // twine: a few turns round the cane and the branch, as a figure-eight tie
  const onCane = foot.clone().addScaledVector(axis, foot.distanceTo(mid) * 0.98 / 1);
  const pts = [];
  for (let i = 0; i <= 48; i++) {
    const t = i / 48, a = t * TAU * 2.5, c = Math.cos(a), s = Math.sin(a);
    const centre = onCane.clone().lerp(mid, 0.5 + 0.5 * Math.sin(t * TAU * 1.25));
    pts.push(centre.add(new THREE.Vector3(c * 0.03, (t - 0.5) * 0.04 + s * 0.008, s * 0.03)));
  }
  add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 96, 0.0035, 5, false), TWINE), true);
  // the tag on a short string below the top
  const hook = top.clone().addScaledVector(axis, -0.05);
  const side = new THREE.Vector3().crossVectors(axis, new THREE.Vector3(0, 1, 0)).normalize();
  if (!side.lengthSq()) side.set(1, 0, 0);
  const hang = hook.clone().add(out.clone().multiplyScalar(0.03)).add(new THREE.Vector3(0, -0.07, 0));
  add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([hook, hook.clone().lerp(hang, 0.5).add(new THREE.Vector3(0, -0.006, 0)), hang]), 8, 0.0018, 4, false), TWINE));
  const ts = new THREE.Shape();      // a luggage tag: notched corners and a punched hole
  ts.moveTo(-0.05, 0.02); ts.lineTo(-0.03, 0.04); ts.lineTo(0.03, 0.04); ts.lineTo(0.05, 0.02); ts.lineTo(0.05, -0.1); ts.lineTo(-0.05, -0.1); ts.lineTo(-0.05, 0.02);
  const hole = new THREE.Shape(); hole.absarc(0, 0.018, 0.008, 0, TAU, true); ts.holes.push(hole);
  const tag = add(new THREE.Mesh(new THREE.ShapeGeometry(ts, 4), PAPER), true);
  tag.position.copy(hang).add(new THREE.Vector3(0, -0.018, 0));
  tag.userData = Object.assign({ part: 'tag' }, u); tag.lookAt(tag.position.clone().add(out)); tag.rotateZ((R() - 0.5) * 0.3); tag.rotateY((R() - 0.5) * 0.5);
  const band = add(new THREE.Mesh(new THREE.PlaneGeometry(0.1, 0.018), new THREE.MeshStandardMaterial({ color: new THREE.Color(r.color || 'gray'), side: THREE.DoubleSide, roughness: 0.8 })));
  band.position.set(0, -0.08, 0.0008); tag.add(band);
  for (let k = 0; k < 3; k++) {      // "handwriting": three faint pencil lines
    const l = add(new THREE.Mesh(new THREE.PlaneGeometry(0.07 - 0.015 * k, 0.003), new THREE.MeshStandardMaterial({ color: 0x8b8478, side: THREE.DoubleSide })));
    l.position.set(-0.007 * k, -0.012 - 0.016 * k, 0.0008); tag.add(l);
  }
}

// --- pest: a beetle on the leaf it bit (an unanswered reviewer comment)
const SHELL = new THREE.MeshStandardMaterial({ color: 0xb3261a, roughness: 0.22, metalness: 0.05 });
const BLACK = new THREE.MeshStandardMaterial({ color: 0x15120f, roughness: 0.4 });
const WHITE = new THREE.MeshStandardMaterial({ color: 0xf2eee4, roughness: 0.5 });
function beetle(grp, b, u, picks) {      // walking up the branch, among the leaves it bit
  const t = 0.24, pos = b.curve.getPoint(t).add(b.off), fwd = b.curve.getTangent(t).normalize();
  const side = new THREE.Vector3().crossVectors(fwd, new THREE.Vector3(0, 1, 0)).normalize();
  const up = new THREE.Vector3().crossVectors(side, fwd).normalize();
  const bug = new THREE.Group();
  bug.position.copy(pos).addScaledVector(up, 0.024);
  bug.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(side.clone().negate(), up, fwd));
  // wing cases: two half-domes with a seam between them
  for (const s of [-1, 1]) {
    const w = new THREE.Mesh(new THREE.SphereGeometry(0.034, 20, 12, s < 0 ? Math.PI : 0, Math.PI, 0, Math.PI / 2), SHELL);
    w.scale.set(1, 0.85, 1.18); w.position.x = s * 0.0012; bug.add(w);
  }
  const seam = new THREE.Mesh(new THREE.BoxGeometry(0.0022, 0.002, 0.078), BLACK); seam.position.set(0, 0.0285, 0); seam.rotation.x = 0; bug.add(seam);
  const SP = [[0.016, -0.018], [-0.016, -0.018], [0.02, 0.01], [-0.02, 0.01], [0.009, 0.026], [-0.009, 0.026], [0, -0.034]];
  for (const [x, z] of SP) {      // spots sit on the dome surface
    const yy = 0.034 * 0.85 * Math.sqrt(Math.max(0, 1 - (x / 0.034) ** 2 - (z / (0.034 * 1.18)) ** 2));
    const d = new THREE.Mesh(new THREE.SphereGeometry(0.0062, 10, 6), BLACK); d.scale.set(1, 0.35, 1); d.position.set(x, yy, z); bug.add(d);
  }
  const pron = new THREE.Mesh(new THREE.SphereGeometry(0.019, 14, 8, 0, TAU, 0, Math.PI / 2), BLACK); pron.scale.set(1.25, 0.8, 0.8); pron.position.set(0, 0, 0.037); bug.add(pron);
  for (const s of [-1, 1]) { const w = new THREE.Mesh(new THREE.SphereGeometry(0.0055, 8, 6), WHITE); w.scale.set(1, 0.5, 1.2); w.position.set(s * 0.012, 0.009, 0.04); bug.add(w); }
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.011, 12, 8), BLACK); head.position.set(0, 0.002, 0.052); head.scale.set(1.1, 0.75, 0.8); bug.add(head);
  for (const s of [-1, 1]) {
    const ant = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([new THREE.Vector3(s * 0.005, 0.006, 0.058), new THREE.Vector3(s * 0.012, 0.014, 0.07), new THREE.Vector3(s * 0.02, 0.012, 0.08)]), 6, 0.0011, 4), BLACK); bug.add(ant);
    for (let k = 0; k < 3; k++) {      // six legs, bent at the knee
      const z0 = 0.024 - k * 0.022, kz = z0 + (k - 1) * 0.008;
      const leg = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([new THREE.Vector3(s * 0.022, 0.004, z0), new THREE.Vector3(s * 0.04, 0.012, kz), new THREE.Vector3(s * 0.05, -0.006, kz + (k - 1) * 0.008)]), 6, 0.0016, 4), BLACK);
      bug.add(leg);
    }
  }
  bug.scale.setScalar(2.8);
  bug.traverse(o => { if (o.isMesh) { o.userData = u; picks.push(o); o.castShadow = true; } });
  grp.add(bug);
}

// --- blight: brown spots ringed with yellow on the leaves of a claim a check failed on
const HALO = new THREE.MeshStandardMaterial({ color: 0xe6d36a, roughness: 0.9, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -1 });
const SPOT = new THREE.MeshStandardMaterial({ color: 0x5e3b17, roughness: 1, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2 });
const RING = new THREE.MeshStandardMaterial({ color: 0x8a5a26, roughness: 1, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -3 });
function blight(grp, ls, u, picks, R) {
  const pos = new THREE.Vector3(), q = new THREE.Quaternion(), sc = new THREE.Vector3();
  for (const lm of ls.slice(0, 4)) {
    lm.decompose(pos, q, sc);
    const up = new THREE.Vector3(0, 1, 0).applyQuaternion(q), al = new THREE.Vector3(0, 0, 1).applyQuaternion(q), side = new THREE.Vector3(1, 0, 0).applyQuaternion(q);
    const n = 3 + Math.floor(R() * 3);
    for (let k = 0; k < n; k++) {
      const t = 0.18 + 0.6 * R(), s = 0.011 + 0.012 * R();
      const at = pos.clone().addScaledVector(al, sc.z * 0.32 * t).addScaledVector(side, sc.x * (R() - 0.5) * 0.08).addScaledVector(up, sc.y * (0.02 + 0.012 * Math.abs(R() - 0.5)));
      for (const [mat, rr, dy] of [[HALO, s * 1.9, 0.001], [SPOT, s, 0.002], [RING, s * 0.55, 0.003]]) {      // halo, spot, a darker ring inside
        const d = new THREE.Mesh(new THREE.CircleGeometry(rr, 14), mat);
        d.position.copy(at).addScaledVector(up, dy); d.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), up);
        d.userData = u; grp.add(d); picks.push(d);
        if (mat === RING) { d.scale.setScalar(0.9); const hole = new THREE.Mesh(new THREE.CircleGeometry(rr * 0.55, 10), SPOT); hole.position.copy(d.position).addScaledVector(up, 0.0005); hole.quaternion.copy(d.quaternion); grp.add(hole); }
      }
    }
  }
}

function hashStr(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function mulberry(seed) { let a = seed >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
