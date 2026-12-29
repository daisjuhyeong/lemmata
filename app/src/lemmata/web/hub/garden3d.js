/* The research garden in 3D (S44). Each research is a potted plant grown from its data; roots under the soil join the
   research that share a theme. Contract: GET /api/hub/garden (hub/garden.py). three.js is vendored (web/vendor, MIT).

   What the plant shows (founder, 2026-12-11; plan doc "Lemmata 연구 정원 홈 화면 계획"):
     species  from the paper kind: method = a tree with fruit, survey = a fern whose fronds are taxonomy categories,
              benchmark = a columnar cactus whose arms are claims
     size     experiments score -> stem height and thickness; writing score -> leaf density and flowers; design -> roots
     branch   one per claim (or category); a finding bears a flower or fruit, a hypothesis is a bud
     leaf     one per experiment (or surveyed model); a result older than what it depends on is a withered leaf
   Everything is seeded by the research id, so a plant keeps its shape between visits. */
import * as THREE from '../vendor/three-garden.min.js';
import { setOn, on as look, ground as groundLook, plantBase, ownRoots, sharedRoots, wateringCan, realLeaf, barkify, style, lightAt, nightSky } from './garden-roots.js';
import { fence, drop } from './garden-fence.js';
import { healthOf, dryColor, leafGeometry, decorate, stepFalling, BLIGHT } from './garden-health3d.js';

const TAU = Math.PI * 2;
const GOLD = 2.399963229728653;      // golden angle

function hash(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function rng(seed) { let a = seed >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const ease = t => 1 - Math.pow(1 - t, 3);

const PAL = {
  bark: 0x6c5a44, barkDark: 0x51432f, leaf: 0x5f9a6a, leafHi: 0x7fb889, leafPale: 0xa9c7a0, withered: 0xb99559,
  cactus: 0x5d8f6b, fern: 0x4f8a5e, root: 0xb08a62, rootShared: 0x8a6a48, soil: 0x6b4f36, grass: 0x9bbf8e, fruitCore: 0xf3e4b0,
};

function leafShape() {
  const s = new THREE.Shape();
  s.moveTo(0, 0);
  s.bezierCurveTo(0.09, 0.05, 0.11, 0.2, 0, 0.32);
  s.bezierCurveTo(-0.11, 0.2, -0.09, 0.05, 0, 0);
  const g = new THREE.ShapeGeometry(s, 6);
  g.rotateX(-Math.PI / 2);      // lies along +z, faces up
  g.rotateY(Math.PI);
  return g;
}
const LEAF = leafShape();
const FROND_LEAF = (() => { const g = LEAF.clone(); g.scale(0.55, 1, 0.6); return g; })();
// S69: leaves with a midrib, fold and droop for the garden (the project page's pot keeps the flat ones)
let REAL_LEAF = null, REAL_PINNA = null;
const realLeaves = () => { if (!REAL_LEAF) { REAL_LEAF = realLeaf(0.34, 0.1, 0.35); REAL_PINNA = realLeaf(0.2, 0.045, 0.25); } return [REAL_LEAF, REAL_PINNA]; };
const PETAL = (() => { const s = new THREE.Shape(); s.moveTo(0, 0); s.bezierCurveTo(0.06, 0.03, 0.07, 0.11, 0, 0.15); s.bezierCurveTo(-0.07, 0.11, -0.06, 0.03, 0, 0); const g = new THREE.ShapeGeometry(s, 5); g.rotateX(-Math.PI / 2); g.rotateY(Math.PI); return g; })();

function tube(curve, r0, r1, mat, seg = 24, radial = 7) {
  const g = new THREE.TubeGeometry(curve, seg, 1, radial, false);
  // taper: scale each ring from r0 to r1
  const pos = g.attributes.position, n = g.attributes.normal;
  const pts = curve.getSpacedPoints(seg);
  for (let i = 0; i <= seg; i++) {
    const r = lerp(r0, r1, i / seg), c = pts[i];
    for (let j = 0; j <= radial; j++) {
      const k = i * (radial + 1) + j;
      pos.setXYZ(k, c.x + n.getX(k) * r, c.y + n.getY(k) * r, c.z + n.getZ(k) * r);
    }
  }
  pos.needsUpdate = true;
  g.computeVertexNormals();
  return new THREE.Mesh(g, mat);
}

// S68: bark that is dark and rough at the base and lighter, greener toward young growth (garden looks only)
function colorAlong(mesh, seg, radial, c0, c1) {
  const g = mesh.geometry, col = new Float32Array(g.attributes.position.count * 3), a = new THREE.Color(c0), b = new THREE.Color(c1), c = new THREE.Color();
  for (let i = 0; i <= seg; i++) { c.copy(a).lerp(b, Math.pow(i / seg, 1.3)); for (let j = 0; j <= radial; j++) { const k = (i * (radial + 1) + j) * 3; col[k] = c.r; col[k + 1] = c.g; col[k + 2] = c.b; } }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  return mesh;
}

function potGeometry() {
  const pts = [[0, 0], [0.34, 0], [0.38, 0.04], [0.46, 0.5], [0.52, 0.52], [0.53, 0.6], [0.47, 0.62], [0.45, 0.58], [0, 0.58]].map(p => new THREE.Vector2(p[0], p[1]));
  return new THREE.LatheGeometry(pts, 40);
}
const POT = potGeometry();

/* ------------------------------------------------------------------ one plant */
export function growPlant(r, opts) {
  const R = rng(hash(r.id));
  const grp = new THREE.Group();
  grp.userData = { type: 'plant', rid: r.id };
  const ax = r.axes || {};
  const exp = (ax.experiments ? ax.experiments.score : 0) / 100, wri = (ax.writing ? ax.writing.score : 0) / 100, des = (ax.design ? ax.design.score : 0) / 100;
  const tint = new THREE.Color(r.color || getComputedStyle(document.documentElement).getPropertyValue('--garden-fallback').trim() || 'gray');
  const picks = [], tips = [];

  const plant = new THREE.Group();
  if (look()) {      // S68: a pot sunk to its rim, see-through so the roots show
    plantBase(grp, r, tint, picks); plant.position.y = 0; grp.add(plant);
  } else {
  // pot, tinted by the research colour; its rim carries the colour band
  const potMat = new THREE.MeshStandardMaterial({ color: new THREE.Color(0xc98e6b).lerp(tint, 0.45), roughness: 0.82, metalness: 0.02 });
  const pot = new THREE.Mesh(POT, potMat);
  pot.position.y = -0.18; pot.castShadow = true; pot.receiveShadow = true;
  pot.userData = { type: 'plant', rid: r.id };
  grp.add(pot); picks.push(pot);
  const band = new THREE.Mesh(new THREE.TorusGeometry(0.5, 0.022, 8, 48), new THREE.MeshStandardMaterial({ color: tint, roughness: 0.4, emissive: tint, emissiveIntensity: 0.15 }));
  band.rotation.x = Math.PI / 2; band.position.y = 0.36; grp.add(band);
  const soilTop = new THREE.Mesh(new THREE.CircleGeometry(0.45, 32), new THREE.MeshStandardMaterial({ color: 0x4a3626, roughness: 1 }));
  soilTop.rotation.x = -Math.PI / 2; soilTop.position.y = 0.38; grp.add(soilTop);

  plant.position.y = 0.38; grp.add(plant);
  }
  if (r.stage === 'seed') return plantSeed(r, grp, plant, picks, tint);
  const kind = r.kind === 'survey' ? 'fern' : r.kind === 'benchmark' ? 'cactus' : 'tree';
  const branches = (r.plant && r.plant.branches && r.plant.branches.length) ? r.plant.branches : [{ id: '_bud', label: '', text: 'No claims yet', stage: 'hypothesis', leaves: [] }];
  const vigor = 0.45 + 0.55 * exp;
  const leafMat = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: look() ? 0.55 : 0.6, metalness: 0, color: 0xffffff, vertexColors: look() });
  const leafSpecs = [];      // {matrix, color, info}
  const flowers = [];
  const sway = [];
  // S69 plant health: drying (whole plant, days without a change), stakes (weak claims), pests and blight (raised problems)
  const hp = healthOf(r), at = {}, leafAt = {}, pestOn = {}, seen = {};
  for (const p of hp.pests) (pestOn[p.branch] = pestOn[p.branch] || []).push(p.kind);
  if (hp.level >= 2) { plant.rotation.z = hp.level === 3 ? 0.13 : 0.05; plant.rotation.x = hp.level === 3 ? -0.05 : 0; }

  const addLeaf = (pos, dir, size, color, info) => {
    if (hp.dry) { dir = dir.clone(); dir.y -= hp.dry * 0.8; size *= 1 - 0.18 * hp.dry; }      // drooping, curling leaves
    let bite = false;
    const bid = info && info.branch && info.type !== 'plant' ? info.branch.id : null;
    if (bid && pestOn[bid]) {
      const k = seen[bid] = (seen[bid] || 0) + 1;
      if (pestOn[bid].includes('check') && k <= 4) color = BLIGHT;
      if (pestOn[bid].includes('review') && k % 3 === 2) bite = true;
    }
    const m = new THREE.Matrix4();
    const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), dir.clone().normalize());
    const roll = new THREE.Quaternion().setFromAxisAngle(dir.clone().normalize(), (R() - 0.5) * 1.2);
    q.premultiply(roll);
    m.compose(pos, q, new THREE.Vector3(size, size, size));
    leafSpecs.push({ m, color, info, bite });
    if (bid) (leafAt[bid] = leafAt[bid] || []).push(m);
  };
  const leafColor = lf => {
    let c = lf && lf.stale ? PAL.withered : lf && lf.state === 'loose' ? PAL.leafPale : (R() < 0.5 ? PAL.leaf : PAL.leafHi);
    if (look()) c = new THREE.Color(c).offsetHSL((R() - 0.5) * 0.03, (R() - 0.5) * 0.12, (R() - 0.5) * 0.08).getHex();      // no two leaves quite the same
    if (hp.level && R() < 0.1 + 0.12 * hp.level) return dryColor(c, Math.min(1, 0.55 + 0.25 * hp.level * R())).getHex();      // S69: some leaves turn first
    return dryColor(c, hp.dry).getHex();
  };

  // the crown: a bud while drafting, a flower once submitted (and through review and rebuttal), fruit once accepted
  const crownAt = at => {
    if (r.stage === 'fruiting') { flowers.push({ at, kind: 'flower', branch: null }); flowers.push({ at: at.clone().add(new THREE.Vector3(0.1, -0.07, 0.05)), kind: 'fruit', branch: null }); flowers.push({ at: at.clone().add(new THREE.Vector3(-0.09, -0.1, -0.04)), kind: 'fruit', branch: null }); }
    else if (r.stage === 'blooming') flowers.push({ at, kind: 'flower', branch: null });
    else if (r.stage === 'budding') flowers.push({ at, kind: 'bud', branch: null });
  };
  if (kind === 'tree') {
    const H = 1.1 + 1.6 * vigor;
    const bark = look() ? new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }) : new THREE.MeshStandardMaterial({ color: PAL.bark, roughness: 0.9 });
    const top = new THREE.Vector3((R() - 0.5) * 0.3, H, (R() - 0.5) * 0.3);
    const trunkC = new THREE.CatmullRomCurve3([new THREE.Vector3(0, 0, 0), new THREE.Vector3((R() - 0.5) * 0.15, H * 0.35, (R() - 0.5) * 0.15), new THREE.Vector3((R() - 0.5) * 0.25, H * 0.7, (R() - 0.5) * 0.25), top]);
    const tR = look() ? 14 : 8, tr0 = 0.07 + 0.06 * exp;
    const trunk = tube(trunkC, tr0, 0.025, bark, 28, tR);
    if (look()) { barkify(trunk, 28, tR, tr0, 0.025, hash(r.id)); colorAlong(trunk, 28, tR, 0x3f3022, 0x8a7656); }
    trunk.castShadow = true; trunk.userData = { type: 'plant', rid: r.id };
    plant.add(trunk); picks.push(trunk);
    branches.forEach((b, i) => {
      const t = lerp(0.42, 0.92, branches.length === 1 ? 0.6 : i / (branches.length - 1));
      const base = trunkC.getPoint(t);
      const ang = i * GOLD + R() * 0.4;
      const len = (0.55 + 0.45 * R()) * (0.7 + 0.5 * vigor) * (b.stage === 'hypothesis' ? 0.75 : 1);
      const out = new THREE.Vector3(Math.cos(ang), 0, Math.sin(ang));
      const sag = hp.dry;      // S69: a dry plant's branches sag, a wilting one's hang
      const mid = base.clone().addScaledVector(out, len * (0.55 + 0.05 * sag)).add(new THREE.Vector3(0, len * (0.25 - 0.12 * sag), 0));
      const tip = base.clone().addScaledVector(out, len * (1 - 0.1 * sag)).add(new THREE.Vector3(0, len * (0.55 - 0.85 * sag), 0));
      const c = new THREE.CatmullRomCurve3([base, mid, tip]);
      const g = new THREE.Group(); plant.add(g); sway.push({ g, phase: R() * TAU, amp: 0.012 + 0.01 * R() });
      at[b.id] = { curve: c, off: plant.position, branch: b };
      const bm = tube(c, 0.028, 0.008, b.stage === 'refuted' ? new THREE.MeshStandardMaterial({ color: 0x8f8a84, roughness: 1 }) : bark, 14, 6);
      if (look() && b.stage !== 'refuted') colorAlong(bm, 14, 6, 0x6a5840, 0x8d9a62);
      bm.castShadow = true; bm.userData = { type: 'branch', rid: r.id, branch: b };
      g.add(bm); picks.push(bm);
      tips.push({ obj: g, local: tip.clone().add(plant.position), branch: b });
      if (look() && b.stage !== 'refuted') {      // S69: side twigs, each with a small spray of leaves
        for (const [tt, turn] of [[0.45, 0.8], [0.72, -0.7]]) {
          const tb = c.getPoint(tt), tan = c.getTangent(tt);
          const dir = tan.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), turn).add(new THREE.Vector3(0, 0.55, 0)).normalize();
          const tl = len * (0.3 + 0.12 * R());
          const te = tb.clone().addScaledVector(dir, tl);
          const tc = new THREE.CatmullRomCurve3([tb, tb.clone().lerp(te, 0.5).add(new THREE.Vector3(0, 0.03, 0)), te]);
          const tw = tube(tc, 0.011, 0.004, bark, 8, 5); colorAlong(tw, 8, 5, 0x6a5840, 0x8d9a62); tw.castShadow = true;
          tw.userData = { type: 'branch', rid: r.id, branch: b }; g.add(tw);
          for (let k = 0; k < 4; k++) {
            const lp = tc.getPoint(0.45 + 0.18 * k);
            const ld = dir.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), (k % 2 ? 1 : -1) * (0.9 + 0.3 * R())).add(new THREE.Vector3(0, 0.35, 0));
            addLeaf(lp.add(plant.position), ld, 0.62 + 0.3 * R(), leafColor(null), { type: 'branch', rid: r.id, branch: b });
          }
          addLeaf(te.clone().add(plant.position), dir, 0.7, leafColor(null), { type: 'branch', rid: r.id, branch: b });
        }
      }
      const lvs = b.leaves || [];
      const extra = Math.round((2 + 7 * wri) * (look() ? style().foliage : 1));
      const total = lvs.length + extra;
      for (let k = 0; k < total; k++) {
        const tt = 0.3 + 0.7 * ((k + 0.5) / total);
        const p = c.getPoint(tt), tan = c.getTangent(tt);
        const side = new THREE.Vector3().crossVectors(tan, new THREE.Vector3(0, 1, 0)).normalize().multiplyScalar(k % 2 ? 1 : -1);
        const dir = side.clone().multiplyScalar(0.8).add(new THREE.Vector3(0, 0.45, 0)).add(tan.clone().multiplyScalar(0.3));
        const lf = k < lvs.length ? lvs[k] : null;
        addLeaf(p.clone().add(plant.position), dir, lf ? 1.15 : 0.8 + 0.4 * R(), leafColor(lf), lf ? { type: 'leaf', rid: r.id, leaf: lf, branch: b } : { type: 'branch', rid: r.id, branch: b });
      }
      if (b.stage === 'finding') flowers.push({ at: tip.clone().add(plant.position), kind: 'fruit', branch: b });
      else if (b.stage === 'testing') flowers.push({ at: tip.clone().add(plant.position), kind: 'bud', branch: b });
    });
    // crown foliage that grows with writing
    const crown = Math.round((6 + 18 * wri) * (look() ? 1.7 * style().foliage : 1));
    for (let k = 0; k < crown; k++) {
      const a = k * GOLD, rr = 0.1 + 0.35 * R();
      const p = top.clone().add(new THREE.Vector3(Math.cos(a) * rr, (R() - 0.3) * 0.35, Math.sin(a) * rr)).add(plant.position);
      addLeaf(p, new THREE.Vector3(Math.cos(a), 0.7, Math.sin(a)), 0.7 + 0.5 * R(), leafColor(null), { type: 'plant', rid: r.id });
    }
    crownAt(top.clone().add(plant.position).add(new THREE.Vector3(0, 0.08, 0)));
  } else if (kind === 'fern') {
    // S69: a few young fronds that carry no category fill the fern out (they open nothing of their own)
    const fronds = look() ? branches.concat([0, 1, 2].map(i => ({ id: '_young' + i, label: '', stage: 'hypothesis', leaves: [], young: true }))) : branches;
    fronds.forEach((b, i) => {
      const ang = i * GOLD + R() * 0.3;
      const len = (0.9 + 0.9 * vigor) * (0.75 + 0.35 * R()) * (b.young ? 0.6 : 1);
      const out = new THREE.Vector3(Math.cos(ang), 0, Math.sin(ang));
      const p0 = new THREE.Vector3(0, 0.02, 0);
      const p1 = out.clone().multiplyScalar(len * 0.25).add(new THREE.Vector3(0, len * 0.6, 0));
      const p2 = out.clone().multiplyScalar(len * 0.75).add(new THREE.Vector3(0, len * (0.55 - 0.3 * hp.dry), 0));
      const p3 = out.clone().multiplyScalar(len * (0.95 - 0.1 * hp.dry)).add(new THREE.Vector3(0, len * (0.3 - 0.45 * hp.dry), 0));
      const c = new THREE.CatmullRomCurve3([p0, p1, p2, p3]);
      const g = new THREE.Group(); plant.add(g); sway.push({ g, phase: R() * TAU, amp: 0.02 + 0.015 * R() });
      at[b.id] = { curve: c, off: plant.position, branch: b };
      const stemMat = new THREE.MeshStandardMaterial({ color: dryColor(0x4a6b3f, hp.dry), roughness: 0.8 });
      const fm = tube(c, 0.018, 0.004, stemMat, 18, 5);
      fm.userData = b.young ? { type: 'plant', rid: r.id } : { type: 'branch', rid: r.id, branch: b }; g.add(fm); picks.push(fm);
      if (!b.young) tips.push({ obj: g, local: p3.clone().add(plant.position), branch: b });
      const lvs = b.leaves || [];
      const total = Math.max(lvs.length, Math.round((6 + 10 * wri) * (look() ? 2.2 * style().foliage : 1)));
      for (let k = 0; k < total; k++) {
        const tt = 0.15 + 0.82 * (k / total);
        const p = c.getPoint(tt), tan = c.getTangent(tt);
        for (const s of [-1, 1]) {
          const side = new THREE.Vector3().crossVectors(tan, new THREE.Vector3(0, 1, 0)).normalize().multiplyScalar(s);
          const lf = s < 0 && k < lvs.length ? lvs[k] : null;
          const size = (1 - tt * 0.6) * (lf ? 1.15 : 0.9) * (look() ? 1.25 : 1);
          const m = new THREE.Matrix4();
          const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), side.clone().add(new THREE.Vector3(0, 0.25 - 0.9 * hp.dry, 0)).normalize());
          m.compose(p.clone().add(plant.position), q, new THREE.Vector3(size, size, size));
          const kk = seen[b.id] = (seen[b.id] || 0) + 1, pk = pestOn[b.id] || [];
          const base = look() ? new THREE.Color(PAL.fern).offsetHSL(0, 0, (R() - 0.5) * 0.08).getHex() : PAL.fern;
          leafSpecs.push({ m, color: pk.includes('check') && kk <= 6 ? BLIGHT : lf ? leafColor(lf) : dryColor(base, hp.dry).getHex(), info: lf ? { type: 'leaf', rid: r.id, leaf: lf, branch: b } : b.young ? { type: 'plant', rid: r.id } : { type: 'branch', rid: r.id, branch: b }, frond: true, bite: pk.includes('review') && kk % 3 === 2 });
          (leafAt[b.id] = leafAt[b.id] || []).push(m);
        }
      }
      if (b.stage === 'finding' && wri > 0.5) flowers.push({ at: p3.clone().add(plant.position), kind: 'bud', branch: b });
    });
    crownAt(new THREE.Vector3(0, 0.55 + 0.4 * vigor, 0).add(plant.position));
  } else {      // cactus
    const H = 0.9 + 1.5 * vigor, rad = 0.2 + 0.08 * exp;
    const mat = new THREE.MeshStandardMaterial({ color: dryColor(PAL.cactus, hp.dry * 0.8), roughness: 0.7 });
    const col = new THREE.CylinderGeometry(rad * 0.82, rad, H, 28, 18, false);
    const pos = col.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i), z = pos.getZ(i), y = pos.getY(i);
      const a = Math.atan2(z, x), k = 1 + 0.09 * Math.cos(a * 10);
      const dome = y > H / 2 - 0.25 ? Math.sqrt(Math.max(0, 1 - Math.pow((y - (H / 2 - 0.25)) / 0.3, 2))) : 1;
      pos.setXYZ(i, x * k * dome, y, z * k * dome);
    }
    col.computeVertexNormals();
    const body = new THREE.Mesh(col, mat); body.position.y = H / 2; body.castShadow = true;
    body.userData = { type: 'plant', rid: r.id }; plant.add(body); picks.push(body);
    branches.forEach((b, i) => {
      const ang = i * GOLD;
      const y0 = H * lerp(0.3, 0.7, branches.length === 1 ? 0.5 : i / (branches.length - 1));
      const out = new THREE.Vector3(Math.cos(ang), 0, Math.sin(ang));
      const reach = (0.28 + 0.22 * R()) * (b.stage === 'hypothesis' ? 0.7 : 1);
      const up = (0.35 + 0.45 * R()) * vigor * (b.stage === 'hypothesis' ? 0.5 : 1);
      const p0 = out.clone().multiplyScalar(rad * 0.7).add(new THREE.Vector3(0, y0, 0));
      const p1 = out.clone().multiplyScalar(rad + reach).add(new THREE.Vector3(0, y0 + 0.04, 0));
      const p2 = out.clone().multiplyScalar(rad + reach + 0.02).add(new THREE.Vector3(0, y0 + up, 0));
      const c = new THREE.CatmullRomCurve3([p0, p1, p2], false, 'catmullrom', 0.2);
      const g = new THREE.Group(); plant.add(g);
      at[b.id] = { curve: c, off: plant.position, branch: b };
      const arm = tube(c, rad * 0.5, rad * 0.42, mat, 16, 12);
      arm.castShadow = true; arm.userData = { type: 'branch', rid: r.id, branch: b }; g.add(arm); picks.push(arm);
      const cap = new THREE.Mesh(new THREE.SphereGeometry(rad * 0.42, 16, 10, 0, TAU, 0, Math.PI / 2), mat);
      cap.position.copy(p2); g.add(cap);
      tips.push({ obj: g, local: p2.clone().add(plant.position).add(new THREE.Vector3(0, rad * 0.4, 0)), branch: b });
      (b.leaves || []).forEach((lf, k) => {      // areoles: one per experiment, along the arm
        const tt = 0.25 + 0.7 * ((k + 0.5) / Math.max(1, b.leaves.length));
        const p = c.getPoint(tt), tan = c.getTangent(tt);
        const n = new THREE.Vector3().crossVectors(tan, out).normalize();
        const s = new THREE.Mesh(new THREE.SphereGeometry(0.035, 10, 8), new THREE.MeshStandardMaterial({ color: lf.stale ? PAL.withered : 0xf1c9d6, roughness: 0.5, emissive: lf.stale ? 0 : 0x502030, emissiveIntensity: 0.15 }));
        s.position.copy(p).addScaledVector(n.lengthSq() ? n : out, rad * 0.48);
        s.userData = { type: 'leaf', rid: r.id, leaf: lf, branch: b }; g.add(s); picks.push(s);
      });
      if (b.stage === 'finding') flowers.push({ at: p2.clone().add(plant.position).add(new THREE.Vector3(0, rad * 0.45, 0)), kind: 'flower', branch: b });
      else if (b.stage === 'testing') flowers.push({ at: p2.clone().add(plant.position).add(new THREE.Vector3(0, rad * 0.45, 0)), kind: 'bud', branch: b });
    });
    // spines on the body, denser with writing
    const sp = Math.round(30 + 80 * wri);
    const spineGeo = new THREE.ConeGeometry(0.006, 0.07, 4); spineGeo.rotateX(Math.PI / 2);
    const spines = new THREE.InstancedMesh(spineGeo, new THREE.MeshStandardMaterial({ color: 0xf2ead8 }), sp);
    for (let k = 0; k < sp; k++) {
      const a = (Math.floor(R() * 10) / 10) * TAU, y = R() * H * 0.95;
      const k2 = rad * (y > H - 0.25 ? 0.6 : 1.06);
      const m = new THREE.Matrix4();
      const p = new THREE.Vector3(Math.cos(a) * k2, y, Math.sin(a) * k2);
      m.lookAt(new THREE.Vector3(), p.clone().multiplyScalar(-1), new THREE.Vector3(0, 1, 0)); m.setPosition(p);
      spines.setMatrixAt(k, m);
    }
    plant.add(spines);
    crownAt(new THREE.Vector3(0, H + 0.02, 0).add(plant.position));
  }

  // leaves: one instanced mesh per plant, with a colour per leaf
  if (leafSpecs.length) {
    const fr = leafSpecs.filter(s => s.frond && !s.bite), lv = leafSpecs.filter(s => !s.frond && !s.bite), bt = leafSpecs.filter(s => s.bite);
    const [L1, L2] = look() ? realLeaves() : [LEAF, FROND_LEAF];
    // S69: a drying plant's leaves curl and brown from the edge (vertex colours); a bitten leaf has the bite and holes
    const bentMat = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.6 + 0.3 * hp.dry, metalness: 0, color: 0xffffff, vertexColors: true });
    for (const [specs, geo, mat] of [[lv, hp.dry ? leafGeometry('leaf', hp.dry) : L1, hp.dry ? bentMat : leafMat], [fr, hp.dry ? leafGeometry('frond', hp.dry) : L2, hp.dry ? bentMat : leafMat], [bt, leafGeometry('bite', hp.dry), bentMat]]) {
      if (!specs.length) continue;
      const im = new THREE.InstancedMesh(geo, mat, specs.length);
      specs.forEach((s, k) => { im.setMatrixAt(k, s.m); im.setColorAt(k, new THREE.Color(s.color)); });
      im.instanceMatrix.needsUpdate = true; if (im.instanceColor) im.instanceColor.needsUpdate = true;
      im.castShadow = true;
      im.userData = { type: 'leaves', rid: r.id, infos: specs.map(s => s.info) };
      grp.add(im); picks.push(im);
    }
  }
  // flowers and fruit: the research colour, a finding made visible
  for (const f of flowers) {
    const fg = new THREE.Group(); fg.position.copy(f.at); if (!f.branch) fg.scale.setScalar(2.1);   // the crown (submitted, accepted) reads from the overview
    if (f.kind === 'fruit') {
      const fruit = new THREE.Mesh(new THREE.SphereGeometry(0.075, 16, 12), new THREE.MeshStandardMaterial({ color: tint, roughness: 0.35, emissive: tint, emissiveIntensity: 0.12 }));
      fruit.position.y = -0.06; fg.add(fruit);
    } else if (f.kind === 'flower') {
      const pm = new THREE.MeshStandardMaterial({ color: tint.clone().lerp(new THREE.Color(0xffffff), 0.25), side: THREE.DoubleSide, roughness: 0.5, emissive: tint, emissiveIntensity: 0.1 });
      for (let k = 0; k < 6; k++) { const p = new THREE.Mesh(PETAL, pm); p.rotation.y = k * TAU / 6; p.rotation.z = 0; p.rotateX(-0.45); fg.add(p); }
      fg.add(new THREE.Mesh(new THREE.SphereGeometry(0.028, 10, 8), new THREE.MeshStandardMaterial({ color: PAL.fruitCore, roughness: 0.6 })));
    } else {
      const bud = new THREE.Mesh(new THREE.SphereGeometry(0.045, 12, 10), new THREE.MeshStandardMaterial({ color: tint.clone().lerp(new THREE.Color(PAL.leaf), 0.55), roughness: 0.6 }));
      bud.scale.y = 1.4; fg.add(bud);
    }
    fg.traverse(o => { if (o.isMesh) { o.userData = { type: f.branch ? 'branch' : 'plant', rid: r.id, branch: f.branch }; picks.push(o); } });
    grp.add(fg);
  }

  const falling = decorate(grp, r, hp, at, leafAt, picks, look() ? 0 : 0.38, kind === 'fern' ? 1.1 : kind === 'cactus' ? 1.8 : 2.0);

  // the plant's own roots: depth and spread grow with the design score
  if (look()) ownRoots(grp, r, des);
  else {
  const rootMat = new THREE.MeshStandardMaterial({ color: PAL.root, roughness: 0.95, transparent: true, opacity: 0.92 });
  const nRoots = 3 + Math.round(5 * des), depth = 0.5 + 1.3 * des;
  for (let k = 0; k < nRoots; k++) {
    const a = k * GOLD + R(), spread = 0.25 + 0.6 * R() * (0.5 + des);
    const pts = [new THREE.Vector3(0, -0.18, 0), new THREE.Vector3(Math.cos(a) * spread * 0.4, -0.18 - depth * 0.35, Math.sin(a) * spread * 0.4),
      new THREE.Vector3(Math.cos(a + 0.3) * spread, -0.18 - depth * (0.7 + 0.3 * R()), Math.sin(a + 0.3) * spread)];
    const rm = tube(new THREE.CatmullRomCurve3(pts), 0.03, 0.004, rootMat, 14, 5);
    rm.userData = { type: 'plant', rid: r.id }; grp.add(rm);
  }
  }

  const scale = 0.85 + 0.25 * clamp((r.score || 0) / 100, 0, 1);
  grp.scale.setScalar(scale);
  return { group: grp, picks, tips, sway, health: hp, falling, height: (kind === 'fern' ? 1.6 : kind === 'cactus' ? 2.2 : 2.6) * scale };
}

/* A research at the very beginning (ideation) is a seed lying on the dirt: no stem, branches or leaves yet (founder,
   2026-12-15: "I don't think a plant should be there, rather just a seed on the dirt"). Claims stay listed beside the
   pot; they grow as branches once the idea is fixed. */
function plantSeed(r, grp, plant, picks, tint) {
  const R = rng(hash(r.id + ':seed'));
  const soil = new THREE.MeshStandardMaterial({ color: 0x5a412d, roughness: 1 });
  const mound = new THREE.Mesh(new THREE.SphereGeometry(0.3, 28, 12, 0, TAU, 0, Math.PI / 2), soil);
  mound.scale.set(1, 0.16, 1); mound.receiveShadow = true; mound.userData = { type: 'plant', rid: r.id };
  plant.add(mound); picks.push(mound);
  for (let k = 0; k < 7; k++) {      // a few crumbs of earth around it
    const c = new THREE.Mesh(new THREE.SphereGeometry(0.018 + 0.016 * R(), 5, 4), soil);
    const a = R() * TAU, d = 0.14 + 0.18 * R();
    c.position.set(Math.cos(a) * d, 0.012, Math.sin(a) * d); c.rotation.set(R() * 3, R() * 3, R() * 3); plant.add(c);
  }
  const seedMat = new THREE.MeshStandardMaterial({ color: new THREE.Color(0x9a6b3f).lerp(tint, 0.18), roughness: 0.55, metalness: 0.02 });
  const seed = new THREE.Group(); seed.position.set(0.02, 0.075, 0); seed.rotation.set(0.25, R() * TAU, 0.5 + 0.2 * R()); plant.add(seed);
  const body = new THREE.Mesh(new THREE.SphereGeometry(0.15, 28, 20), seedMat);
  body.scale.set(1, 0.62, 0.72); body.castShadow = true; body.userData = { type: 'plant', rid: r.id };
  seed.add(body); picks.push(body);
  const seam = new THREE.Mesh(new THREE.TorusGeometry(0.148, 0.006, 6, 40, Math.PI), new THREE.MeshStandardMaterial({ color: new THREE.Color(0xe8d3ad).lerp(tint, 0.25), roughness: 0.6 }));
  seam.scale.set(1, 0.62, 1); seam.rotation.x = Math.PI / 2; seam.position.y = 0.002; seed.add(seam);
  const tip = new THREE.Vector3(0.02, 0.19, 0);      // where "you are here" points on the pot beside a project page
  const scale = 0.85 + 0.25 * clamp((r.score || 0) / 100, 0, 1);
  grp.scale.setScalar(scale);
  return { group: grp, picks, tips: [], sway: [], height: 0.75 * scale, seed: tip.clone().add(plant.position) };
}

/* ------------------------------------------------------------------ the garden */
export function createGarden(canvas, labels, hooks, opts) {
  setOn(true);      // S68: the garden grows in sunken pots (the project page's pot keeps its own look)
  const lightMode = (opts && opts.light) || 'auto';      // S69: light by the viewer's clock, or one key pinned
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
  } catch (e) { return null; }
  if (!renderer.getContext()) return null;
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.05, 200);
  const hemi = new THREE.HemisphereLight(0xf4f8ff, 0x6b5a45, 1.15); scene.add(hemi);
  const sun = new THREE.DirectionalLight(0xfff4e0, 1.9);
  sun.position.set(5, 9, 6); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.camera.left = -16; sun.shadow.camera.right = 16; sun.shadow.camera.top = 10; sun.shadow.camera.bottom = -6; sun.shadow.bias = -0.0008; sun.shadow.radius = 4;
  { camera.near = 0.4; Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40, near: -30, far: 70 }); sun.shadow.mapSize.set(4096, 4096); }      // S78: the edge of the shadow map stays out in the woods
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0xd8e6ff, 0.45); fill.position.set(-6, 3, -4); scene.add(fill);
  // S69: day, golden hour and a moonlit night blend by the local time; the light is set again every five minutes
  const sky = nightSky(); scene.add(sky.group);
  scene.fog = new THREE.Fog(0xffffff, 60, 220);
  const bed = { cx: 0, cz: 0, w: 10, d: 6 };
  let nightNow = 0;
  function applyLight() {
    const L = lightAt(lightMode, new Date());
    hemi.color.set(L.hemi[0]); hemi.groundColor.set(L.hemi[1]); hemi.intensity = L.hemi[2];
    sun.color.set(L.sun[0]); sun.intensity = L.sun[1]; sun.position.set(...L.sun[2]); fill.intensity = L.fill;
    fill.color.set(L.night > 0.5 ? 0xb8ccff : 0xd8e6ff); fill.position.set(...(L.night > 0.5 ? [-4, 5, -9] : [-6, 3, -4]));      // at night: moonlight rims the plants from behind
    renderer.toneMappingExposure = L.exposure;
    scene.fog.color.set(L.fog[0]); scene.fog.near = L.fog[1]; scene.fog.far = L.fog[2];
    scene.fog.near = 34; scene.fog.far = 120; if (L.night < 0.5) scene.fog.color.lerp(new THREE.Color(0xdcebe4), 0.6);      // S78: the land is deeper than the bed was
    nightNow = L.night;
    sky.set(L.night, sun.position, bed.cx, bed.cz, bed.w, bed.d);
    hooks.onLight && hooks.onLight(L.night);
  }
  applyLight();
  const lightTimer = lightMode === 'auto' ? setInterval(() => { applyLight(); wake(false); }, 5 * 60 * 1000) : 0;

  const world = new THREE.Group(); scene.add(world);
  const groundGrp = new THREE.Group(); world.add(groundGrp);
  let plants = [], rootNodes = [], picks = [], labelEls = [], data = null, focus = null, hover = null, stars = [];
  let hl = { rids: new Set(), roots: new Set() };     // what the table below points at (S51)
  // S68: the watering can. Click it for the to-dos (hooks.onCanClick); drag it onto a plant to work on that research
  // (hooks.onWater(rid)). While it is carried it follows the pointer over the lawn and tips toward the plant under it.
  const can = wateringCan(), canHome = new THREE.Vector3();
  can.scale.setScalar(1.7);
  let carry = null;      // {x, y, moved, over}
  const lawnPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  const starShape = new THREE.Shape();
  for (let i = 0; i < 10; i++) { const a = Math.PI / 2 + i * Math.PI / 5, rr = i % 2 ? 0.075 : 0.18; i ? starShape.lineTo(Math.cos(a) * rr, Math.sin(a) * rr) : starShape.moveTo(Math.cos(a) * rr, Math.sin(a) * rr); }
  const starGeo = new THREE.ShapeGeometry(starShape);
  const starSoon = new THREE.MeshStandardMaterial({ color: 0xf0c75e, emissive: 0xf0c75e, emissiveIntensity: 0.45, side: THREE.DoubleSide });
  const starUrgent = new THREE.MeshStandardMaterial({ color: 0xf0a23c, emissive: 0xf0a23c, emissiveIntensity: 0.7, side: THREE.DoubleSide });
  // The garden moves (sway, a slow turn) for MOTION ms after something happens, then settles and stops drawing.
  // S79 (founder: the turn was "way too fast", then "the panning should stop in 0.3 seconds"): it stops after 0.3 s, and TURN is per second, not per frame,
  // so a 120 Hz screen no longer turns twice as fast.
  const MOTION = 300, TURN = 0.01, GLIDE = 60, FLY = 400;      // ms. GLIDE: after a drag or zoom the camera rests in 0.3 s (S80). FLY: to a plant and back it takes about 2 s (S81: "much slower")
  let pace = GLIDE;
  let frameAt = 0;
  let motionAt = performance.now(), renderUntil = 0, effects = [], raf = 0, visible = true;
  function wake(motion) { const n = performance.now(); if (motion) motionAt = n; else renderUntil = Math.max(renderUntil, n + 400); if (!raf && visible) raf = requestAnimationFrame(frame); }
  const view = { az: -0.35, el: 0.32, dist: 14, target: new THREE.Vector3(0, 0.6, 0) };
  const goal = { az: view.az, el: view.el, dist: view.dist, target: view.target.clone() };
  // S53: the grow-in takes GROW_MS whatever the frame rate (it was a step per frame: about 0.9 s at 60 fps, twice that on a busy machine)
  const GROW_MS = 900;
  let far = 36;      // how far out the wheel goes (S78: over the land, not into the woods; farther when many plants need it)
  let width = 1, height = 1, t0 = performance.now(), grow = reduce ? 1 : 0, growAt = performance.now();

  function ground(w, d, wallZ) {
    const key = [w, d, wallZ].join(); if (look() && groundGrp.userData.key === key) return;      // S78: new data for the same plants keeps the land
    groundGrp.userData.key = key;
    while (groundGrp.children.length) groundGrp.remove(groundGrp.children[0]);
    if (look()) return groundLook(groundGrp, w, d, wallZ);
    const depth = 4.2;
    // the soil as a cut-away block: the top face is the lawn, the front face shows the roots
    const soil = new THREE.Mesh(new THREE.BoxGeometry(w, depth, d), new THREE.MeshStandardMaterial({ color: PAL.soil, transparent: true, opacity: 0.22, roughness: 1, depthWrite: false }));
    soil.position.y = -depth / 2 - 0.02; groundGrp.add(soil);
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(soil.geometry), new THREE.LineBasicMaterial({ color: PAL.soil, transparent: true, opacity: 0.25 }));
    edges.position.copy(soil.position); groundGrp.add(edges);
    const lawn = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.MeshStandardMaterial({ color: PAL.grass, roughness: 0.95, transparent: true, opacity: 0.55 }));
    lawn.rotation.x = -Math.PI / 2; lawn.receiveShadow = true; groundGrp.add(lawn);
    const shadowCatch = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.ShadowMaterial({ opacity: 0.18 }));
    shadowCatch.rotation.x = -Math.PI / 2; shadowCatch.position.y = 0.002; shadowCatch.receiveShadow = true; groundGrp.add(shadowCatch);
    // soil grains
    const R = rng(7), n = Math.round(w * d * 18);
    const pos = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { pos[i * 3] = (R() - 0.5) * w; pos[i * 3 + 1] = -R() * depth; pos[i * 3 + 2] = (R() - 0.5) * d; }
    const pg = new THREE.BufferGeometry(); pg.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    groundGrp.add(new THREE.Points(pg, new THREE.PointsMaterial({ color: 0x5a412c, size: 0.03, transparent: true, opacity: 0.45, depthWrite: false })));
  }

  // S85: a fence round the bed and a sign with the researcher's name (d.sign, from the hub); drawn again only when it changes
  let yard = null;
  function fenceIn(sign, w, d, x, z) {
    const key = sign ? [w, d, sign.name].join() : '';
    if ((yard ? yard.key : '') !== key) {
      if (yard) { world.remove(yard.group); drop(yard); yard = null; }
      if (sign) { yard = Object.assign(fence(w, d, sign.name), { key, halfW: w / 2 + 1 }); world.add(yard.group); }
    }
    if (yard) { yard.group.position.set(x, 0, z); picks.push(...yard.sign); }
  }

  function layout(n) {
    const out = [];
    // S68: more lawn between plants; in a narrow garden view four or more research grow in two rows, so the plants stay large
    const two = look() && n >= 4 && width / height < 1.45;
    const perRow = two ? Math.ceil(n / 2) : n <= 5 ? n : Math.ceil(n / 2), gap = look() ? 5.7 : 3.1, rowGap = look() ? 5.1 : 2.8;      // S84: 1.5 times the S68 spacing (3.8, 3.4)
    for (let i = 0; i < n; i++) {
      const row = Math.floor(i / perRow), col = i % perRow, inRow = Math.min(perRow, n - row * perRow);
      out.push(new THREE.Vector3((col - (inRow - 1) / 2) * gap + (row % 2) * 0.6, 0, -row * rowGap + (col % 2 ? -0.35 : 0.35)));
    }
    return out;
  }

  function rootTube(a, b, r0, r1, mat) {
    const mid = a.clone().lerp(b, 0.5); mid.y = Math.min(a.y, b.y) - 0.25;
    const m = tube(new THREE.CatmullRomCurve3([a, a.clone().lerp(mid, 0.6).add(new THREE.Vector3(0, -0.15, 0)), mid, b]), r0, r1, mat, 26, 6);
    return m;
  }

  // opts.quiet (S53): new data for what is already on screen (the page's refresh after showing the last copy): no grow-in
  // again and the camera stays where it is.
  function build(d, opts) {
    const quiet = !!(opts && opts.quiet) && plants.length > 0;
    data = d; wake(!quiet);
    for (const p of plants) world.remove(p.group);
    for (const n of rootNodes) world.remove(n.mesh);
    world.children.filter(o => o.userData && o.userData.shared).forEach(o => world.remove(o));
    for (const s of stars) world.remove(s);
    plants = []; rootNodes = []; picks = []; stars = [];
    if (look()) can.traverse(o => { if (o.isMesh) picks.push(o); });
    const rows = d.research || [];
    const at = layout(rows.length);
    const xs = at.map(p => p.x), zs = at.map(p => p.z);
    const w = Math.max(8, (Math.max(0, ...xs) - Math.min(0, ...xs)) + 5), dd = Math.max(5, (Math.max(0, ...zs) - Math.min(0, ...zs)) + 4.5);
    if (look()) {      // S68: a wider lawn (room for the watering can on the right); the cut sits just in front of the front row,
      // so each plant's own roots show in the cross-section
      const zf = Math.max(...zs, 0) + 1.0, zb = Math.min(...zs, 0) - 5.0, x0 = Math.min(...xs, 0) - 3.2, x1 = Math.max(...xs, 0) + 4.2;
      ground(Math.max(10, x1 - x0), zf - zb, Math.min(...zs, 0) - 1.3 - (zf + zb) / 2);
      groundGrp.position.set((x0 + x1) / 2, 0, (zf + zb) / 2);
      fenceIn(d.sign, Math.max(10, x1 - x0), zf - zb, (x0 + x1) / 2, (zf + zb) / 2);
      Object.assign(bed, { cx: (x0 + x1) / 2, cz: (zf + zb) / 2, w: Math.max(10, x1 - x0) - 0.6, d: zf - zb - 0.6 }); applyLight();
      canHome.set(Math.max(...xs, 0) + 2.3, 0, zf - 0.75);
      if (!can.parent) world.add(can);
      can.position.copy(canHome); can.rotation.set(0, -0.5, 0);
    } else {
    ground(w, dd);
    groundGrp.position.set((Math.max(...xs, 0) + Math.min(...xs, 0)) / 2, 0, (Math.max(...zs, 0) + Math.min(...zs, 0)) / 2);
    }
    rows.forEach((r, i) => {
      const p = growPlant(r);
      p.group.position.copy(at[i]);
      p.group.rotation.y = (hash(r.id) % 628) / 100;
      p.base = at[i].clone(); p.r = r;
      // S69: a stake's paper tag turns to face the usual viewing side, so it is read face-on rather than edge-on
      const face = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), view.az + 0.25), inv = p.group.quaternion.clone().invert();
      p.group.traverse(o => { if (o.userData && o.userData.part === 'tag') { o.quaternion.copy(inv).multiply(face); o.rotateZ(0.08); } });
      world.add(p.group); plants.push(p); picks.push(...p.picks);
      if (r.alert) {      // something is due soon: a star beside the crown
        const s = new THREE.Mesh(starGeo, r.alert.urgent ? starUrgent : starSoon);
        s.userData = { type: 'plant', rid: r.id, keep: true, y: p.height * 0.9 + 0.35 };
        s.position.copy(p.base).add(new THREE.Vector3(0.42, s.userData.y, 0));
        world.add(s); stars.push(s); picks.push(s);
      }
    });
    // shared roots: confirmed (solid) and suggested (faint). A root sits under the research that grow from it.
    const all = [...(d.roots || []).map(x => Object.assign({ state: 'confirmed' }, x)), ...(d.suggested || [])];
    const byId = Object.fromEntries(all.map(x => [x.id, x]));
    const level = x => { let k = 0, c = x; const seen = new Set(); while (c && c.parent && byId[c.parent] && !seen.has(c.id)) { seen.add(c.id); c = byId[c.parent]; k++; } return k; };
    const maxL = Math.max(0, ...all.map(level));
    const pos = {};
    const projectsOf = x => { const s = new Set(x.projects || []); all.filter(y => y.parent === x.id).forEach(y => (projectsOf(y)).forEach(p => s.add(p))); return [...s]; };
    for (const x of all) {
      const ps = plants.filter(p => projectsOf(x).includes(p.r.id));
      if (!ps.length) continue;
      const c = ps.reduce((a, p) => a.add(p.base), new THREE.Vector3()).multiplyScalar(1 / ps.length);
      c.y = -1.3 - 1.05 * (maxL - level(x));
      c.z += 0.6;
      pos[x.id] = c;
    }
    // keep root nodes on the same level apart, so their names do not overlap
    const levels = {};
    for (const id in pos) (levels[pos[id].y.toFixed(2)] = levels[pos[id].y.toFixed(2)] || []).push(id);
    for (const k in levels) {
      const ids = levels[k].sort((a, b) => pos[a].x - pos[b].x);
      const mean = () => ids.reduce((a, id) => a + pos[id].x, 0) / ids.length;
      const before = mean();
      for (let i = 1; i < ids.length; i++) if (pos[ids[i]].x - pos[ids[i - 1]].x < 2.4) pos[ids[i]].x = pos[ids[i - 1]].x + 2.4;
      const shift = mean() - before;
      ids.forEach(id => { pos[id].x -= shift; });
    }
    if (look()) rootNodes = sharedRoots(world, all, pos, plants, picks);
    else {
    const sharedMat = new THREE.MeshStandardMaterial({ color: PAL.rootShared, roughness: 0.9, transparent: true, opacity: 0.95 });
    const ghostMat = new THREE.MeshStandardMaterial({ color: PAL.root, roughness: 1, transparent: true, opacity: 0.32, depthWrite: false });
    for (const x of all) {
      if (!pos[x.id]) continue;
      const sug = x.state === 'suggested', mat = sug ? ghostMat : sharedMat;
      const node = new THREE.Mesh(new THREE.SphereGeometry(sug ? 0.09 : 0.13, 16, 12), new THREE.MeshStandardMaterial({ color: sug ? PAL.root : 0x7a5a3c, roughness: 0.8, transparent: sug, opacity: sug ? 0.5 : 1 }));
      node.position.copy(pos[x.id]); node.userData = { type: 'root', root: x, shared: true };
      world.add(node); picks.push(node); rootNodes.push({ mesh: node, root: x });
      for (const pid of x.projects || []) {
        const p = plants.find(q => q.r.id === pid);
        if (!p) continue;
        const from = p.base.clone().add(new THREE.Vector3(0, -0.2, 0));
        const m = rootTube(from, pos[x.id], sug ? 0.02 : 0.045, sug ? 0.012 : 0.03, mat);
        m.userData = { type: 'root', root: x, shared: true }; world.add(m); picks.push(m);
      }
      if (x.parent && pos[x.parent]) {
        const m = rootTube(pos[x.id], pos[x.parent], sug ? 0.025 : 0.05, sug ? 0.02 : 0.045, mat);
        m.userData = { type: 'root', root: x, shared: true }; world.add(m);
      }
    }
    }
    buildLabels();
    if (quiet) { if (focus && !plants.some(p => p.r.id === focus)) overview(true); return; }
    overview(true);
    grow = reduce ? 1 : 0; growAt = performance.now();
  }

  function buildLabels() {
    labels.textContent = '';
    labelEls = [];
    const mk = (cls, html, c, onclick) => {
      const el = document.createElement('div'); el.className = 'g-lbl ' + cls; el.innerHTML = html; if (c) el.style.setProperty('--c', c);
      if (onclick) el.addEventListener('click', ev => { ev.stopPropagation(); onclick(); });
      labels.append(el); return el;
    };
    const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
    for (const p of plants) {
      const sub = p.r.submission || {}, phase = sub.state && sub.state !== 'drafting' ? sub.word : (p.r.ready ? 'Ready to submit' : '');
      const al = p.r.alert;
      const star = al ? '<b class="star' + (al.urgent ? ' urgent' : '') + '" title="' + esc(al.first.title + ' ' + (al.first.overdue ? 'is overdue' : 'is due ' + (al.first.days === 0 ? 'today' : al.first.days === 1 ? 'tomorrow' : 'in ' + al.first.days + ' days'))) + '">★' + (al.items.length > 1 ? al.items.length : '') + '</b>' : '';
      const hp = p.health || {};      // S69: dry for a week or more (an alarm), or resting while the reviews are out
      const dry = hp.level ? '<b class="dry l' + hp.level + '" title="No change for ' + hp.days + ' days">' + esc(hp.word) + ' · ' + hp.days + 'd</b>' : hp.resting && p.r.stage !== 'seed' ? '<b class="rest" title="Waiting on the reviews, so it rests instead of drying">Resting</b>' : '';
      const el = mk('plant', '<i></i>' + esc(p.r.short || p.r.name) + ' <small>' + (phase ? esc(phase) + ' · ' : '') + esc(p.r.score) + '%</small>' + star + dry, p.r.color, () => select(p.r.id));
      labelEls.push({ el, kind: 'plant', prio: 0, p, at: () => p.group.localToWorld(new THREE.Vector3(0, p.height / p.group.scale.x + 0.25, 0)) });
      for (const t of p.tips) {
        if (!t.branch || t.branch.id === '_bud') continue;
        const el2 = mk('branch ' + (t.branch.stage || ''), esc(t.branch.label || ''), p.r.color, () => hooks.onBranch && hooks.onBranch(p.r.id, t.branch));
        el2.title = t.branch.text || '';
        labelEls.push({ el: el2, kind: 'branch', prio: 1, p, at: () => p.group.localToWorld(t.local.clone()) });
      }
    }
    if (look() && plants.length) {
      const el = mk('can', 'Watering can <small>to-dos</small>', null, () => hooks.onCanClick && hooks.onCanClick());
      el.title = 'Click for your to-dos. Drag the can onto a plant to work on that research.';
      labelEls.push({ el, kind: 'can', prio: 1, at: () => can.position.clone().add(new THREE.Vector3(0, 1.25, 0)) });
    }
    for (const n of rootNodes) {
      const el = mk('root' + (n.root.state === 'suggested' ? ' suggested' : ''), esc(n.root.name) + (n.root.state === 'suggested' ? ' <small>suggested</small>' : ''), null, () => hooks.onRoot && hooks.onRoot(n.root));
      labelEls.push({ el, kind: 'root', prio: n.root.state === 'suggested' ? 3 : 2, suggested: n.root.state === 'suggested', n, at: () => n.mesh.position.clone().add(new THREE.Vector3(0, -0.22, 0)) });
    }
    applyHighlight();
  }

  // Point at research and roots from outside (the table): their labels light up, the rest fade, root knots swell.
  function highlight(o) {
    hl = { rids: new Set((o && o.rids) || []), roots: new Set((o && o.roots) || []) };
    applyHighlight(); wake(false);
  }
  function applyHighlight() {
    const any = hl.rids.size || hl.roots.size;
    for (const l of labelEls) {
      if (l.kind === 'can') continue;
      const on = l.kind === 'root' ? hl.roots.has(l.n.root.id) : hl.rids.has(l.p.r.id);
      l.el.classList.toggle('hl', !!(any && on && l.kind !== 'branch'));
      l.el.classList.toggle('dim', !!(any && !on && l.kind !== 'branch'));
    }
    for (const n of rootNodes) n.mesh.scale.setScalar(hl.roots.has(n.root.id) ? 1.8 : 1);
  }

  function overview(now) {
    focus = null; pace = FLY; wake(true);
    const n = plants.length || 1;
    const xs = plants.map(p => p.base.x);
    if (look() && plants.length) xs.push(canHome.x);      // S68: keep the watering can in view
    const span = plants.length ? Math.max(...xs) - Math.min(...xs) : 0;
    goal.target.set(plants.length ? (Math.max(...xs) + Math.min(...xs)) / 2 : 0, look() ? -0.15 : 0.2, plants.length ? plants.reduce((a, p) => a + p.base.z, 0) / n : 0);
    const half = Math.tan((camera.fov * Math.PI / 180) / 2) * Math.max(0.35, width / height);      // tan of half the horizontal field of view
    goal.dist = clamp((span / 2 + (look() ? 2.9 : 2.4)) / half, 7, 40);
    goal.el = look() ? 0.36 : 0.26; goal.az = -0.32;
    if (look()) { goal.dist = Math.min(44, Math.max(goal.dist * 1.2, Math.min(36, goal.dist * 1.6))); if (yard) goal.dist = Math.max(goal.dist, Math.min(36, 0.75 * (yard.halfW / half + 4)));      // S85: far enough out to see most of the fence
      far = Math.max(36, goal.dist); goal.el = 0.52; goal.az = -0.3; goal.target.z -= 2.2; }      // S78: from higher up, over the open land      // S68: higher, so more of the lawn shows
    if (now) { Object.assign(view, { az: goal.az, el: goal.el, dist: goal.dist }); view.target.copy(goal.target); }
    hooks.onFocus && hooks.onFocus(null);
  }

  function select(rid) {
    const p = plants.find(q => q.r.id === rid);
    if (!p) return;
    focus = rid; pace = FLY; wake(true);
    goal.dist = clamp(p.height * 2.6 + 3.2, 5.5, 11);
    goal.el = 0.2;
    // the details open beside the garden (over the table), so the plant goes in the middle of the view (S52)
    const off = 0;
    goal.target.copy(p.base).add(new THREE.Vector3(Math.cos(goal.az) * off, look() ? p.height * 0.15 : p.height * 0.5, -Math.sin(goal.az) * off));
    if (look()) { goal.dist += 3; goal.el = 0.14; }      // S68: keep the plant's own roots in view; S84: and the shared root beside it, now farther off
    hooks.onFocus && hooks.onFocus(rid);
  }

  // --- input: drag to turn, wheel or pinch to zoom, click to pick
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let drag = null, moved = 0;
  const pointers = new Map();
  function pick(ev) {
    const b = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - b.left) / b.width) * 2 - 1, -((ev.clientY - b.top) / b.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObjects(picks, false).find(h => isShut() ? h.point.y > -0.05 : h.object.userData.type !== 'sign');      // S78: nothing underground while the land is closed; S85: no sign while it is open
    if (!hit) return null;
    const u = hit.object.userData;
    if (u.type === 'leaves') return Object.assign({}, u.infos[hit.instanceId] || { type: 'plant', rid: u.rid });
    return u;
  }
  // where the pointer meets the lawn, and the plant whose pot is nearest to that point (within reach)
  function lawnAt(ev) {
    const b = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - b.left) / b.width) * 2 - 1, -((ev.clientY - b.top) / b.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const at = ray.ray.intersectPlane(lawnPlane, new THREE.Vector3());
    // the plant under the pointer: nearest on screen to the line from its pot to its crown, within reach
    const px = ev.clientX - b.left, py = ev.clientY - b.top, scr = v3 => { const q = v3.clone().project(camera); return [(q.x + 1) / 2 * width, (1 - q.y) / 2 * height]; };
    let over = null, best = 80;
    for (const p of plants) {
      const [ax, ay] = scr(p.base), [bx, by] = scr(p.base.clone().add(new THREE.Vector3(0, p.height * 0.85, 0)));
      const dx = bx - ax, dy = by - ay, t = clamp(((px - ax) * dx + (py - ay) * dy) / Math.max(1, dx * dx + dy * dy), 0, 1);
      const dist = Math.hypot(px - ax - t * dx, py - ay - t * dy);
      if (dist < best) { best = dist; over = p.r.id; }
    }
    return { at, over };
  }
  function canHome_() {      // the can walks back to its place
    const from = can.position.clone(), q0 = can.quaternion.clone(), q1 = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, -0.5, 0)), born = performance.now();
    effects.push({ step(now) { const t = Math.min(1, (now - born) / 450), e = ease(t); can.position.lerpVectors(from, canHome, e); can.quaternion.slerpQuaternions(q0, q1, e); return t < 1; } });
    wake(false);
  }
  canvas.addEventListener('pointerdown', ev => {
    canvas.setPointerCapture(ev.pointerId);
    if (look() && ev.isPrimary !== false) {
      const u = pick(ev);
      if (u && u.type === 'can') {
        carry = { x: ev.clientX, y: ev.clientY, moved: 0, over: null };
        canvas.classList.add('carrying'); hooks.onInteract && hooks.onInteract(); wake(true);
        return;
      }
    }
    pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    drag = { x: ev.clientX, y: ev.clientY, az: view.az, el: view.el }; goal.az = view.az; goal.el = view.el; pace = GLIDE; moved = 0; wake(true);
    canvas.classList.add('dragging');
    hooks.onInteract && hooks.onInteract();
  });
  canvas.addEventListener('pointermove', ev => {
    if (carry) {
      carry.moved += Math.abs(ev.clientX - carry.x) + Math.abs(ev.clientY - carry.y); carry.x = ev.clientX; carry.y = ev.clientY;
      if (carry.moved < 6) return;
      const { at, over } = lawnAt(ev);
      const p = over && plants.find(q => q.r.id === over);
      if (p) {      // held up beside the plant, spout over it, tipped: ready to water
        can.position.copy(p.base).add(new THREE.Vector3(1.05, Math.max(0.6, p.height * 0.45), 0.5));
        can.rotation.set(0, Math.PI + 0.45, -0.6);
      } else if (at) { can.position.set(at.x, 0.45, at.z); can.rotation.set(0, -0.5, -0.12); }
      if (over !== carry.over) { carry.over = over; highlight(over ? { rids: [over] } : null); }
      hooks.onCarry && hooks.onCarry(over, ev);
      wake(true);
      return;
    }
    wake(drag ? true : false);
    if (pointers.has(ev.pointerId)) {
      const prev = pointers.get(ev.pointerId);
      if (pointers.size === 2) {
        const [a, b] = [...pointers.values()];
        const d0 = Math.hypot(a.x - b.x, a.y - b.y);
        pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
        const [c, e] = [...pointers.values()];
        const d1 = Math.hypot(c.x - e.x, c.y - e.y);
        if (d0 > 0) zoom(d0 / d1);
        moved += 10;
        return;
      }
      pointers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
      moved += Math.abs(ev.clientX - prev.x) + Math.abs(ev.clientY - prev.y);
    }
    if (drag && pointers.size === 1) {
      goal.az = drag.az - (ev.clientX - drag.x) * 0.002;      // S81: a third of the old speed
      goal.el = clamp(drag.el + (ev.clientY - drag.y) * 0.0015, isShut() ? 0.16 : -0.12, 1.25);
      return;
    }
    const u = pick(ev);
    hover = u;
    for (const l of labelEls) if (l.kind === 'root') l.el.classList.toggle('near', !!(u && u.type === 'root' && u.root.id === l.n.root.id));      // S70
    canvas.classList.toggle('pointing', !!u);
    hooks.onHover && hooks.onHover(u, ev);
  });
  const end = ev => {
    if (carry) {
      const c = carry; carry = null;
      canvas.classList.remove('carrying'); pointers.delete(ev.pointerId);
      hooks.onCarry && hooks.onCarry(null);
      if (c.over) highlight(null);
      if (ev.type !== 'pointerup') { canHome_(); return; }
      if (c.moved < 6) { hooks.onCanClick && hooks.onCanClick(); return; }
      if (c.over) { care(c.over, 'water'); hooks.onWater && hooks.onWater(c.over); }
      canHome_();
      return;
    }
    canvas.classList.remove('dragging');
    pointers.delete(ev.pointerId);
    if (drag && moved < 6 && ev.type === 'pointerup') {
      const u = pick(ev);
      if (!u) { if (focus) overview(); }
      else if (u.type === 'sign') hooks.onSign && hooks.onSign(ev);
      else if (u.type === 'root') hooks.onRoot && hooks.onRoot(u.root);
      else if (u.type === 'leaf') { select(u.rid); hooks.onLeaf && hooks.onLeaf(u.rid, u.leaf, u.branch); }
      else if (u.type === 'branch' && u.branch && u.branch.id !== '_bud') { select(u.rid); hooks.onBranch && hooks.onBranch(u.rid, u.branch); }
      else if ((u.type === 'stake' || u.type === 'pest') && u.branch) { inspect(u.rid, u.type, u.branch.id); hooks.onBranch && hooks.onBranch(u.rid, u.branch); }
      else select(u.rid);
    }
    drag = null;
  };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  canvas.addEventListener('pointerleave', () => { for (const l of labelEls) l.el.classList.remove('near'); hooks.onHover && hooks.onHover(null); });
  // S78: the land lies closed in front of the garden, and opens to the roots while a plant or a root is looked at
  function isShut() { return !focus && !hl.roots.size; }
  function zoom(f) {
    wake(true); pace = GLIDE;
    goal.dist = clamp(goal.dist * f, 1.3, far);
    if (focus && goal.dist > 12) overview();
  }
  canvas.addEventListener('wheel', ev => { ev.preventDefault(); zoom(Math.exp(ev.deltaY * 0.0012)); hooks.onInteract && hooks.onInteract(); }, { passive: false });

  function resize() {
    const b = canvas.parentElement.getBoundingClientRect();
    width = Math.max(1, b.width); height = Math.max(1, b.height);
    renderer.setSize(width, height, false);
    camera.aspect = width / height; camera.updateProjectionMatrix();
    wake(false);
  }
  const ro = new ResizeObserver(resize); ro.observe(canvas.parentElement); resize();

  const v = new THREE.Vector3();
  const io = new IntersectionObserver(es => { visible = es[0].isIntersecting; if (visible && !raf) raf = requestAnimationFrame(frame); });
  io.observe(canvas);
  function frame(now) {
    raf = 0;
    if (!visible) return;
    const t = (now - t0) / 1000;
    if (nightNow > 0.01) sky.flies.material.opacity = nightNow * (0.55 + 0.45 * Math.sin(t * 2.7));      // S69: fireflies glow and fade
    const idle = now - motionAt;
    const amp = reduce ? 0 : clamp((MOTION - idle) / 150, 0, 1);      // sway and turn ease out over the last 0.15 s
    const k = reduce ? 1 : 1 - Math.exp(-Math.min(50, now - frameAt) / pace);
    view.az += (goal.az - view.az) * k; view.el += (goal.el - view.el) * k; view.dist += (goal.dist - view.dist) * k;
    view.target.lerp(goal.target, k);
    if (!drag && !focus && !reduce) goal.az += TURN * Math.min(50, now - frameAt) / 1000 * amp;      // a slow turn, only for a moment
    camera.position.set(view.target.x + view.dist * Math.cos(view.el) * Math.sin(view.az), view.target.y + view.dist * Math.sin(view.el), view.target.z + view.dist * Math.cos(view.el) * Math.cos(view.az));
    frameAt = now;
    camera.lookAt(view.target);
    if (nightNow > 0.01) sky.placeMoon(camera);
    if (grow < 1) grow = Math.min(1, (now - growAt) / GROW_MS);
    for (const p of plants) {
      const s = ease(grow) * (0.85 + 0.25 * clamp((p.r.score || 0) / 100, 0, 1));
      p.group.scale.setScalar(Math.max(0.001, s));
      if (!reduce && p.falling && p.falling.length) stepFalling(p.falling, t);
      if (!reduce) for (const w of p.sway) { w.g.rotation.z = Math.sin(t * 1.1 + w.phase) * w.amp * amp; w.g.rotation.x = Math.cos(t * 0.9 + w.phase) * w.amp * 0.6 * amp; }
      const dim = focus && focus !== p.r.id;
      p.group.traverse(o => { if (o.isMesh && o.material && o.material.opacity !== undefined && !o.userData.keep) { o.material.transparent = true; o.material.opacity = dim ? 0.28 : (o.material.userData.base ?? (o.material.userData.base = o.material.opacity)); } });
    }
    // labels follow their objects; a label that would cover one placed before it moves (plants up, roots down), and a
    // suggested root or branch label that still has no room is hidden until the view changes
    const shut = isShut(), G = groundGrp.userData;
    if (shut) goal.el = Math.max(goal.el, 0.16 + clamp(goal.dist - 18, 0, 24) * 0.015);      // far out, the view stays above the woods in front
    if (G.front) { G.front.visible = shut; G.cutaway.visible = !shut; }
    if (yard) yard.front.visible = shut;
    const vis = [], placed = [];
    for (const L of labelEls) {
      if (shut && L.kind === 'root') { L.el.style.display = 'none'; continue; }
      if (L.kind === 'branch' && (!focus || L.p.r.id !== focus)) { L.el.style.display = 'none'; continue; }
      v.copy(L.at()).project(camera);
      if (v.z > 1) { L.el.style.display = 'none'; continue; }
      vis.push({ L, x: (v.x + 1) / 2 * width, y: (1 - v.y) / 2 * height - 6 });
    }
    vis.sort((a, b) => a.L.prio - b.L.prio);
    for (const o of vis) {
      const L = o.L;
      if (!L.w) { L.el.style.display = ''; L.w = L.el.offsetWidth; L.h = L.el.offsetHeight; }
      const down = L.kind === 'root';
      let y = o.y, ok = false;
      for (let k = 0; k < 6 && !ok; k++) {
        const top = down ? y : y - L.h;
        const r = { l: o.x - L.w / 2 - 3, r: o.x + L.w / 2 + 3, t: top - 2, b: top + L.h + 2 };
        if (!placed.some(q => q.l < r.r && r.l < q.r && q.t < r.b && r.t < q.b)) { placed.push(r); ok = true; }
        else y += down ? L.h + 4 : -(L.h + 4);
      }
      if (!ok && (L.suggested || L.kind === 'branch')) { L.el.style.display = 'none'; continue; }
      L.el.style.display = '';
      L.el.style.left = o.x + 'px';
      L.el.style.top = y + 'px';
      L.el.classList.toggle('dim', L.kind === 'plant' && !!focus && L.p.r.id !== focus);
    }
    for (const s of stars) {      // stars face the camera and bob while the garden moves
      s.quaternion.copy(camera.quaternion);
      const base = plants.find(q => q.r.id === s.userData.rid);
      if (base) s.position.y = base.base.y + s.userData.y * ease(grow) + Math.sin(t * 2.2) * 0.05 * amp;
      s.scale.setScalar(Math.max(0.001, ease(grow)));
    }
    effects = effects.filter(e => e.step(now));
    renderer.render(scene, camera);
    const settled = Math.abs(goal.az - view.az) < 1e-4 && Math.abs(goal.el - view.el) < 1e-4 && Math.abs(goal.dist - view.dist) < 1e-3 && view.target.distanceTo(goal.target) < 1e-3;
    if (drag || grow < 1 || effects.length || idle < MOTION || now < renderUntil || !settled) raf = requestAnimationFrame(frame);
  }
  if (!raf) raf = requestAnimationFrame(frame);

  // --- care: watering for work that added something, pruning for work that changed what was there
  const dropMat = new THREE.MeshStandardMaterial({ color: 0x7fb6d6, roughness: 0.2, transparent: true, opacity: 0.9 });
  const dropGeo = new THREE.SphereGeometry(0.06, 10, 8);
  const clipGeo = new THREE.PlaneGeometry(0.09, 0.05);
  function care(rid, act) {
    const p = plants.find(q => q.r.id === rid);
    if (!p || reduce) return;
    const top = p.base.y + p.height * 0.95, born = performance.now(), parts = [];
    if (act === 'water') {
      for (let i = 0; i < 32; i++) {
        const m = new THREE.Mesh(dropGeo, dropMat); m.userData.keep = true;
        const a = Math.random() * TAU, r = 0.15 + 0.35 * Math.random();
        m.position.set(p.base.x + Math.cos(a) * r, top + 0.5 + Math.random() * 0.8, p.base.z + Math.sin(a) * r);
        m.userData.v = 0; m.userData.delay = i * 45; m.visible = false; m.scale.y = 1.5;
        world.add(m); parts.push(m);
      }
    } else {
      for (let i = 0; i < 7; i++) {
        const m = new THREE.Mesh(clipGeo, new THREE.MeshStandardMaterial({ color: 0x7a9a5c, side: THREE.DoubleSide, transparent: true, opacity: 1 })); m.userData.keep = true;
        const a = Math.random() * TAU, r = 0.25 + 0.4 * Math.random();
        m.position.set(p.base.x + Math.cos(a) * r, p.base.y + p.height * (0.45 + 0.45 * Math.random()), p.base.z + Math.sin(a) * r);
        m.rotation.set(Math.random() * 3, Math.random() * 3, 0); m.userData.v = 0; m.userData.delay = i * 120; m.visible = false;
        world.add(m); parts.push(m);
      }
    }
    effects.push({ step(now) {
      const age = now - born;
      let alive = false;
      for (const m of parts) {
        if (!m.parent) continue;
        if (age < m.userData.delay) { alive = true; continue; }
        m.visible = true;
        m.userData.v += act === 'water' ? 0.0009 : 0.0005;
        m.position.y -= m.userData.v * 16;
        if (act !== 'water') { m.rotation.x += 0.05; m.rotation.z += 0.03; m.material.opacity = Math.max(0, m.material.opacity - 0.008); }
        if (m.position.y < p.base.y + 0.25 || (act !== 'water' && m.material.opacity <= 0)) { world.remove(m); if (act !== 'water') m.material.dispose(); continue; }
        alive = true;
      }
      return alive;
    } });
    wake(true);
  }

  // S69: fly close to a stake, pest or the dry soil of one research (from a click on it, or on its line in the panel)
  function inspect(rid, type, branchId) {
    const p = plants.find(q => q.r.id === rid);
    if (!p) return;
    select(rid);
    const hits = p.picks.filter(o => o.userData && o.userData.type === type && (!branchId || (o.userData.branch && o.userData.branch.id === branchId) || type === 'dry'));
    if (!hits.length) return;
    if (type === 'stake' && hits.some(o => o.userData.part === 'tag')) hits.splice(0, hits.length, ...hits.filter(o => o.userData.part === 'tag'));
    p.group.updateMatrixWorld(true);
    const c = new THREE.Vector3(), w = new THREE.Vector3();
    for (const o of hits) c.add(o.getWorldPosition(w));
    c.multiplyScalar(1 / hits.length);
    goal.target.copy(c); if (type === 'dry') goal.target.y += 0.55; goal.dist = type === 'dry' ? 3.4 : type === 'stake' ? 1.9 : 1.45; goal.el = type === 'dry' ? 0.38 : 0.25;
    wake(true);
  }

  return {
    build, select, overview, care, highlight, inspect,
    focused: () => focus,
    // where the watering can stands on screen, in canvas pixels (null when the garden has no can); for pointing at it
    canPoint() { if (!can.parent) return null; const v2 = can.position.clone().add(new THREE.Vector3(0, 0.4, 0)).project(camera); return { x: (v2.x + 1) / 2 * width, y: (1 - v2.y) / 2 * height }; },
    plantPoint(rid) { const p = plants.find(q => q.r.id === rid); if (!p) return null; const v2 = p.base.clone().add(new THREE.Vector3(0, 0.4, 0)).project(camera); return { x: (v2.x + 1) / 2 * width, y: (1 - v2.y) / 2 * height }; },
    destroy() { cancelAnimationFrame(raf); clearInterval(lightTimer); ro.disconnect(); io.disconnect(); renderer.dispose(); },
    night: () => nightNow,
  };
}
