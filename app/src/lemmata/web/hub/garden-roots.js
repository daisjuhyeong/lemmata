/* The garden in sunken pots (S68). Founder, 2026-12-17: "make the roots look a bit more realistic"; of five looks he
   picked "sunken pots", asked for a larger garden surface and for a watering can beside it.
     ground  the bed as a cut-away: a lawn on top, soil layers (strata) on the back and side walls, a glass pane at the
             front like a root-observation box, so the roots read against real-looking earth
     plant   each research grows in a pot sunk to its rim; the clay is see-through, so the root ball shows
     roots   the plant's own roots coil inside the pot, leave through the drainage hole and branch, wander and taper
             (dark at the crown, pale at the tips); depth and spread grow with the design score. A shared root (theme)
             is a thick wandering root from each pot to a gnarled knot, with rootlets along the way
     can     a watering can on the lawn: click it for the to-dos, drag it onto a plant to open that research
   Everything is seeded, so a garden keeps its shape between visits. The project page's pot (pot3d.js) keeps its own
   look: on() is false there. */
import * as THREE from '../vendor/three-garden.min.js';
import { cover, horizon, land } from './garden-cover.js';

const TAU = Math.PI * 2;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
export function hash(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
export function rng(seed) { let a = seed >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

const PAL = { soil: [0x6b5238, 0x86684a, 0xa3845e, 0xbb9d73, 0xcbb088], root: [0x5a3f28, 0xf2e6cf], clay: 0xc98e6b, can: 0x7f9fb0, canDark: 0x5d7b8c };
let ON = false;
export function setOn(b) { ON = !!b; }
export const on = () => ON;

/* S69 light and growth. Founder, 2026-12-17: of four styles "golden hour and lush seem to be the best"; the light should
   follow the viewer's own clock: golden hour or lush by day, and at night "dark with moonlight brighten up the plants".
   So the garden always grows lush (more foliage, wildflowers in the lawn) and its light blends between three keys by
   the local time: day, golden hour (around sunrise and sunset) and a moonlit night. A Light menu can pin one key to
   preview it (mode 'day' | 'golden' | 'night'; 'auto' follows the clock).
     key  hemi [sky, ground, intensity], sun [colour, intensity, position] (the moon at night), fill, exposure,
          fog [colour, near, far], night (0..1: sky dome, moon, stars and fireflies) */
const GROW = { grass: [0.27, 0.5, 0.36, 1.35], foliage: 1.7, flowers: 1 };
export const style = () => GROW;
const KEY = {
  day: { hemi: [0xeef7ff, 0x5d5a3c, 1.2], sun: [0xfff6e6, 1.8, [5, 9, 6]], fill: 0.5, exposure: 1.05, fog: [0xf2f5f3, 60, 220], night: 0 },
  golden: { hemi: [0xffe6c7, 0x5a4030, 0.85], sun: [0xffd6a0, 2.0, [9, 3.8, 5]], fill: 0.35, exposure: 1.0, fog: [0xf3e2cc, 24, 70], night: 0 },
  night: { hemi: [0x3a5288, 0x17140f, 0.7], sun: [0xc9dbff, 1.45, [-6, 8, 6]], fill: 0.9, exposure: 1.0, fog: [0x0f1628, 22, 70], night: 1 },
};
// the day as keys by hour: night until 4:30, golden around sunrise and from 17:00, night from 20:00
const DAY = [[0, 'night'], [4.5, 'night'], [6, 'golden'], [7.5, 'day'], [16.5, 'day'], [17.5, 'golden'], [18.6, 'golden'], [20, 'night'], [24, 'night']];
const mixC = (a, b, t) => new THREE.Color(a).lerp(new THREE.Color(b), t).getHex();
function mixKey(A, B, t) {
  return {
    hemi: [mixC(A.hemi[0], B.hemi[0], t), mixC(A.hemi[1], B.hemi[1], t), lerp(A.hemi[2], B.hemi[2], t)],
    sun: [mixC(A.sun[0], B.sun[0], t), lerp(A.sun[1], B.sun[1], t), A.sun[2].map((v, i) => lerp(v, B.sun[2][i], t))],
    fill: lerp(A.fill, B.fill, t), exposure: lerp(A.exposure, B.exposure, t),
    fog: [mixC(A.fog[0], B.fog[0], t), lerp(A.fog[1], B.fog[1], t), lerp(A.fog[2], B.fog[2], t)], night: lerp(A.night, B.night, t),
  };
}
export const LIGHT_MODES = ['auto', 'day', 'golden', 'night'];
// the light for a mode at a time (a Date; its local hour is the viewer's)
export function lightAt(mode, when) {
  if (KEY[mode]) return mixKey(KEY[mode], KEY[mode], 0);
  const d = when || new Date(), h = d.getHours() + d.getMinutes() / 60;
  for (let i = 1; i < DAY.length; i++) {
    if (h <= DAY[i][0]) { const [h0, k0] = DAY[i - 1], [h1, k1] = DAY[i]; return mixKey(KEY[k0], KEY[k1], h1 > h0 ? (h - h0) / (h1 - h0) : 0); }
  }
  return mixKey(KEY.night, KEY.night, 0);
}

/* The night sky: a dome that darkens from the horizon up, a moon where the moonlight comes from, stars, and fireflies
   over the lawn. All fade with night (0..1). Returns {group, set(night, moonDir, spanX, spanZ)}. */
export function nightSky() {
  const g = new THREE.Group(), R = rng(77);
  const dome = new THREE.SphereGeometry(90, 32, 16), dp = dome.attributes.position, dc = new Float32Array(dp.count * 3);
  const top = new THREE.Color(0x060a17), hor = new THREE.Color(0x2b3f68), c = new THREE.Color();
  for (let i = 0; i < dp.count; i++) { const y = Math.abs(dp.getY(i) / 90 + 0.12); c.copy(hor).lerp(top, clamp(Math.pow(y * 2.2, 0.7), 0, 1)); dc.set([c.r, c.g, c.b], i * 3); }
  dome.setAttribute('color', new THREE.BufferAttribute(dc, 3));
  const domeM = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, transparent: true, opacity: 0, depthWrite: false, fog: false });
  const sky = new THREE.Mesh(dome, domeM); sky.renderOrder = -2; g.add(sky);
  const sv = [];
  for (let i = 0; i < 700; i++) { const a = R() * TAU, y = 0.12 + 0.88 * R(), r = Math.sqrt(1 - y * y); sv.push(Math.cos(a) * r * 85, y * 85, Math.sin(a) * r * 85); }
  const sg = new THREE.BufferGeometry(); sg.setAttribute('position', new THREE.Float32BufferAttribute(sv, 3));
  const starM = new THREE.PointsMaterial({ color: 0xe8eeff, size: 0.28, transparent: true, opacity: 0, depthWrite: false, fog: false });
  const stars = new THREE.Points(sg, starM); stars.renderOrder = -1; g.add(stars);
  const moonM = new THREE.MeshBasicMaterial({ color: 0xf4f1e4, transparent: true, opacity: 0, fog: false });
  const moon = new THREE.Mesh(new THREE.SphereGeometry(1.8, 24, 16), moonM); moon.renderOrder = -1; g.add(moon);
  const haloM = new THREE.MeshBasicMaterial({ color: 0xbfcdf0, transparent: true, opacity: 0, depthWrite: false, fog: false });
  const halo = new THREE.Mesh(new THREE.SphereGeometry(4.4, 24, 16), haloM); halo.renderOrder = -1; g.add(halo);
  const fv = [];
  for (let i = 0; i < 60; i++) fv.push((R() - 0.5), 0.25 + R() * 1.6, (R() - 0.5));
  const fg = new THREE.BufferGeometry(); fg.setAttribute('position', new THREE.Float32BufferAttribute(fv, 3));
  const flyM = new THREE.PointsMaterial({ color: 0xfaf3a8, size: 0.13, transparent: true, opacity: 0, depthWrite: false });
  const flies = new THREE.Points(fg, flyM); g.add(flies);
  g.traverse(o => { o.userData.keep = true; });
  return {
    group: g, flies,
    // the moon stays in the upper left of the view, far behind the garden
    placeMoon(camera) {
      if (!g.visible) return;
      const f = new THREE.Vector3(); camera.getWorldDirection(f);
      const up = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion), right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
      const tv = Math.tan(camera.fov * Math.PI / 360), th = tv * camera.aspect;      // whatever the shape of the view
      const at = camera.position.clone().addScaledVector(f, 80).addScaledVector(up, 80 * tv * 0.72).addScaledVector(right, -80 * th * 0.74);
      moon.position.copy(at); halo.position.copy(at);
    },
    set(night, moonDir, cx, cz, w, d) {
      domeM.opacity = night; starM.opacity = night * 0.9; moonM.opacity = night; haloM.opacity = night * 0.06; flyM.opacity = night * 0.9;
      g.visible = night > 0.01;
      sky.position.set(cx, 0, cz); stars.position.set(cx, 0, cz);
      // the moon hangs behind the garden, up and to the left, where the camera sees it; its light (moonDir) lights the
      // plants from the front and the fill light rims them from behind
      void moonDir;
      flies.position.set(cx, 0, cz); flies.scale.set(w, 1, d);
    },
  };
}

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
const cols = () => PAL.root.map(h => new THREE.Color(h));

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

export function strataTexture(colors, R, wide) {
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
    x.globalAlpha = 0.85; x.fillStyle = gr; x.beginPath(); x.ellipse(px, py, rr * 1.3, rr, R() * 3, 0, TAU); x.fill();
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
/* ------------------------------------------------------------------ ground */
// the bed: lawn slab on top, soil walls with layers, a glass pane at the front. The cut-away is only as deep as the roots
// (back wall at wallZ, in the bed's space), so the soil reads as solid earth behind them, not as an empty box.
export function ground(grp, w, d, wallZ) {
  if (wallZ == null) wallZ = -d / 2;
  const cut = d / 2 - wallZ;
  const R = rng(14), depth = 4.2;
  const tb = strataTexture(PAL.soil, R, w / 8), ts = strataTexture(PAL.soil, R, d / 8);
  const wall = tex => new THREE.MeshStandardMaterial({ map: tex, roughness: 1, side: THREE.DoubleSide, polygonOffset: !!grp.userData.land, polygonOffsetFactor: 2, polygonOffsetUnits: 4 });      // S78: a wall seen edge-on must not bleed through the land above it
  const back = new THREE.Mesh(new THREE.PlaneGeometry(w, depth), wall(tb)); back.position.set(0, -depth / 2, wallZ); grp.add(back);
  for (const sx of [-1, 1]) { const s = new THREE.Mesh(new THREE.PlaneGeometry(d, depth), wall(ts)); s.rotation.y = Math.PI / 2; s.position.set(sx * w / 2, -depth / 2, 0); grp.add(s); }
  // the back of the bed, closed (seen only when the garden is turned round)
  const rear = new THREE.Mesh(new THREE.PlaneGeometry(w, depth), wall(tb)); rear.position.set(0, -depth / 2, -d / 2); grp.add(rear);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(w, cut), new THREE.MeshStandardMaterial({ color: PAL.soil[3], roughness: 1 })); floor.rotation.x = -Math.PI / 2; floor.position.set(0, -depth, wallZ + cut / 2); grp.add(floor);
  // lawn slab: grass on top, a band of topsoil at the cut
  const gt = grassTexture(R, false); gt.repeat.set(w / 2, d / 2);
  const slabH = 0.12;
  const edge = new THREE.MeshStandardMaterial({ color: PAL.soil[0], roughness: 1 });
  const top = new THREE.MeshStandardMaterial({ map: gt, roughness: 0.95 });
  const off = new THREE.MeshBasicMaterial({ visible: false });
  const slab = new THREE.Mesh(new THREE.BoxGeometry(w, slabH, d), grp.userData.land ? [off, off, top, edge, edge, off] : [edge, edge, top, edge, edge, edge]);
  slab.position.y = -slabH / 2 - (grp.userData.land ? 0.02 : 0); slab.receiveShadow = true; slab.userData = { type: 'lawn' }; grp.add(slab);
  // grass blades along the front edge, so the cut reads as a lawn seen from the side
  const blade = new THREE.ConeGeometry(0.012, 0.11, 3); blade.translate(0, 0.055, 0);
  const nb = Math.round(w * 70);
  const im = new THREE.InstancedMesh(blade, new THREE.MeshStandardMaterial({ color: 0x7fa86e, roughness: 0.9 }), nb);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler();
  for (let i = 0; i < nb; i++) {
    e.set((R() - 0.5) * 0.5, R() * 3, (R() - 0.5) * 0.5); q.setFromEuler(e);
    m.compose(new THREE.Vector3((R() - 0.5) * w, 0, d / 2 - R() * 0.25), q, new THREE.Vector3(1, 0.6 + 0.9 * R(), 1)); im.setMatrixAt(i, m);
  }
  grp.add(im);
  // S69: grass over the whole lawn, in clumps of slightly different greens, thinning where pots stand (keep())
  const SG = GROW.grass, gh = 0.12 * SG[3];
  const gb = new THREE.PlaneGeometry(0.035, gh, 1, 3); gb.translate(0, gh / 2, 0);
  { const q2 = gb.attributes.position; for (let i = 0; i < q2.count; i++) { const y = q2.getY(i), t = y / gh; q2.setX(i, q2.getX(i) * (1 - t * 0.9)); q2.setZ(i, t * t * 0.05); } gb.computeVertexNormals(); }
  const nG = grp.userData.land ? 1 : Math.min(26000, Math.round(w * d * 150));
  const grass = new THREE.InstancedMesh(gb, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.85, side: THREE.DoubleSide }), nG);
  const gc = new THREE.Color(), tufts = Array.from({ length: Math.round(w * d * 1.2) }, () => [(R() - 0.5) * w, (R() - 0.5) * d, 0.4 + R() * 0.9]);
  let ng = 0;
  for (let i = 0; i < nG; i++) {
    const tf = tufts[Math.floor(R() * tufts.length)], rr = Math.sqrt(R()) * tf[2];
    const a = R() * TAU, x = tf[0] + Math.cos(a) * rr, z = tf[1] + Math.sin(a) * rr;
    if (Math.abs(x) > w / 2 - 0.02 || Math.abs(z) > d / 2 - 0.02) continue;
    if (grp.userData.keepOut && grp.userData.keepOut.some(k => Math.hypot(k[0] - x, k[1] - z) < (k[2] || 0.56))) continue;
    e.set((R() - 0.5) * 0.6, R() * TAU, (R() - 0.5) * 0.6); q.setFromEuler(e);
    const sc = 0.55 + R() * 0.9 * (1 - rr / tf[2] * 0.5);
    m.compose(new THREE.Vector3(x, 0, z), q, new THREE.Vector3(1, sc, 1)); grass.setMatrixAt(ng, m);
    gc.setHSL(SG[0] + (R() - 0.5) * 0.04, SG[1] + (R() - 0.5) * 0.12, SG[2] + (R() - 0.5) * 0.1); grass.setColorAt(ng, gc); ng++;
  }
  grass.count = ng; grass.instanceMatrix.needsUpdate = true; if (grass.instanceColor) grass.instanceColor.needsUpdate = true;
  grp.add(grass);
  if (GROW.flowers && !grp.userData.land) {      // clover and small wildflowers in the lawn
    const fl = new THREE.SphereGeometry(0.034, 7, 5); fl.scale(1, 0.55, 1);
    const nf = Math.round(w * d * 9);
    const fm = new THREE.InstancedMesh(fl, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.6 }), nf);
    const fc = [0xfbfaf2, 0xf6e27a, 0xe9b7d0, 0xc9d8f5];
    let nn = 0;
    for (let i = 0; i < nf; i++) {
      const x = (R() - 0.5) * (w - 0.1), z = (R() - 0.5) * (d - 0.1);
      if (grp.userData.keepOut && grp.userData.keepOut.some(k => Math.hypot(k[0] - x, k[1] - z) < (k[2] ? k[2] + 0.05 : 0.6))) continue;
      m.compose(new THREE.Vector3(x, gh * (0.7 + 0.5 * R()), z), q.identity(), new THREE.Vector3(1, 1, 1)); fm.setMatrixAt(nn, m);
      fm.setColorAt(nn, gc.set(fc[Math.floor(R() * fc.length)])); nn++;
    }
    fm.count = nn; grp.add(fm);
  }
  if (grp.userData.land) { grp.children.forEach(o => { if (o.geometry && o.geometry.type === 'PlaneGeometry') o.position.y -= 0.08; }); Object.assign(grp.userData, land(grp, w, d, grp.userData.land)); im.visible = grp.userData.land !== 'world'; grass.visible = false; }
  if (grp.userData.cover) cover(grp, w, d, grp.userData.cover);
  if (grp.userData.horizon) horizon(grp, w, d, grassTexture(R, false));
  const shadowCatch = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.ShadowMaterial({ opacity: 0.22 }));
  shadowCatch.rotation.x = -Math.PI / 2; shadowCatch.position.y = 0.003; shadowCatch.receiveShadow = true; if (!grp.userData.land) grp.add(shadowCatch);
  const glass = new THREE.Mesh(new THREE.PlaneGeometry(w, depth + slabH), new THREE.MeshStandardMaterial({ color: 0xdfefff, transparent: true, opacity: 0.08, roughness: 0.05, metalness: 0.1, depthWrite: false }));
  glass.position.set(0, -(depth + slabH) / 2 + slabH, d / 2); grp.add(glass);
  const fr = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(w, depth + slabH, d)), new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.5 }));
  fr.position.y = -(depth + slabH) / 2 + slabH; if (!grp.userData.horizon && !grp.userData.land) grp.add(fr);
}

/* ------------------------------------------------------------------ the plant's pot and own roots */
// a pot sunk to its rim; the clay is see-through so the root ball shows. Returns the height of the soil in the pot.
export function plantBase(grp, r, tint, picks) {
  const pts = [[0, 0], [0.3, 0], [0.33, 0.04], [0.42, 0.5], [0.47, 0.52], [0.48, 0.6], [0.43, 0.62], [0.41, 0.58], [0, 0.58]].map(p => new THREE.Vector2(p[0], p[1]));
  const potMat = new THREE.MeshStandardMaterial({ color: new THREE.Color(PAL.clay).lerp(tint, 0.4), roughness: 0.8, transparent: true, opacity: 0.5, depthWrite: false, side: THREE.DoubleSide });
  const pot = new THREE.Mesh(new THREE.LatheGeometry(pts, 40), potMat); pot.position.y = -0.6; pot.userData = { type: 'plant', rid: r.id }; grp.add(pot); picks.push(pot);
  // S69: the clay rim that shows above the lawn: a rolled lip with real thickness, a thin glaze band in the research colour
  const lipPts = [[0.405, -0.07], [0.41, 0.0], [0.425, 0.035], [0.455, 0.05], [0.49, 0.045], [0.505, 0.02], [0.5, -0.04], [0.49, -0.07]].map(q => new THREE.Vector2(q[0], q[1]));
  const clay = new THREE.MeshStandardMaterial({ color: new THREE.Color(PAL.clay).lerp(tint, 0.18), roughness: 0.88 });
  const rim = new THREE.Mesh(new THREE.LatheGeometry(lipPts, 56), clay); rim.castShadow = true; rim.receiveShadow = true;
  rim.userData = { type: 'plant', rid: r.id }; grp.add(rim); picks.push(rim);
  const band = new THREE.Mesh(new THREE.TorusGeometry(0.503, 0.011, 8, 64), new THREE.MeshStandardMaterial({ color: tint, roughness: 0.35, metalness: 0.05 }));
  band.rotation.x = Math.PI / 2; band.position.y = 0.005; grp.add(band);
  // potting soil: a slightly domed top with crumbs and a few bits of bark
  const soilG = new THREE.CircleGeometry(0.41, 40, 0, TAU); const sp = soilG.attributes.position;
  const Rs = rng(hash(r.id + ':soil'));
  for (let i = 0; i < sp.count; i++) { const x = sp.getX(i), y = sp.getY(i), d = Math.hypot(x, y); sp.setZ(i, 0.025 * (1 - d / 0.41) + (Rs() - 0.5) * 0.008); }
  soilG.computeVertexNormals();
  const soil = new THREE.Mesh(soilG, new THREE.MeshStandardMaterial({ color: 0x3a2819, roughness: 1 })); soil.rotation.x = -Math.PI / 2; soil.position.y = 0.012; soil.receiveShadow = true;
  soil.userData = { type: 'plant', rid: r.id }; grp.add(soil); picks.push(soil);
  const crumb = new THREE.IcosahedronGeometry(0.014, 0);
  const cm = new THREE.InstancedMesh(crumb, new THREE.MeshStandardMaterial({ color: 0x2c1e13, roughness: 1 }), 46);
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion();
  for (let i = 0; i < 46; i++) {
    const a = Rs() * TAU, d = Math.sqrt(Rs()) * 0.38, k = 0.6 + Rs() * 1.2;
    Q.setFromEuler(new THREE.Euler(Rs() * 3, Rs() * 3, Rs() * 3));
    M.compose(new THREE.Vector3(Math.cos(a) * d, 0.016 + 0.025 * (1 - d / 0.41), Math.sin(a) * d), Q, new THREE.Vector3(k, k * 0.7, k)); cm.setMatrixAt(i, M);
  }
  grp.add(cm);
  return 0.0;
}

// the plant's own roots: coiled in the pot, then out through the drainage hole; depth and spread grow with design
export function ownRoots(grp, r, des) {
  const R = rng(hash(r.id + ':roots')), C = cols(), out = [];
  const o = { wig: 0.55, grav: 0.07, ceil: -0.62, kids: [2, 3] };
  const n = 4 + Math.round(4 * des);
  for (let k = 0; k < n; k++) {
    const pts = [], a0 = R() * TAU, turns = 0.8 + R() * 0.8;
    for (let i = 0; i <= 18; i++) { const t = i / 18, a = a0 + t * turns * TAU, rr = lerp(0.06, 0.36, Math.min(1, t * 1.6)); pts.push(new THREE.Vector3(Math.cos(a) * rr, lerp(-0.08, -0.5, t) + (R() - 0.5) * 0.03, Math.sin(a) * rr)); }
    out.push({ pts, r0: 0.02, r1: 0.006 });
  }
  grow(R, new THREE.Vector3(0, -0.6, 0), new THREE.Vector3(0, -1, 0), 0.5 + 0.9 * des, 0.022, 2, o, out);
  const rRef = Math.max(...out.map(s => s.r0));
  const mesh = new THREE.Mesh(merge(out.map(s => rootGeo(s.pts, s.r0, s.r1, C, rRef, 0, s.r0 > 0.015 ? 7 : 4))), rootMat());
  mesh.userData = { type: 'plant', rid: r.id };
  grp.add(mesh);
  grp.add(hairs(R, out, 4, PAL.root[1]));
  return mesh;
}

/* ------------------------------------------------------------------ shared roots (themes) */
/* all: confirmed + suggested roots; pos: id -> Vector3 for the theme; plants: [{r, base}]. Adds meshes to world and
   returns the nodes for labels and picking: [{mesh, root}]. */
export function sharedRoots(world, all, pos, plants, picks) {
  const C = cols(), nodes = [];
  const add = (o, x, pick) => { o.userData = { type: 'root', root: x, shared: true }; world.add(o); if (pick) picks.push(o); return o; };
  const ghost = { transparent: true, opacity: 0.38, depthWrite: false };
  for (const x of all) {
    if (!pos[x.id]) continue;
    const R = rng(hash(x.id + ':shared')), sug = x.state === 'suggested', P = pos[x.id];
    const node = new THREE.Mesh(knotGeo(R, sug ? 0.11 : 0.17, 1.15), new THREE.MeshStandardMaterial(Object.assign({ color: C[0].clone().lerp(C[1], 0.12), roughness: 0.95 }, sug ? ghost : {})));
    node.position.copy(P); add(node, x, true);
    nodes.push({ mesh: node, root: x });
    const links = [];
    for (const pid of x.projects || []) {
      const p = plants.find(q => q.r.id === pid);
      if (p) links.push({ a: p.base.clone().add(new THREE.Vector3(0, -0.62, 0)), b: P.clone(), parent: false });
    }
    if (x.parent && pos[x.parent]) links.push({ a: P.clone(), b: pos[x.parent].clone(), parent: true });
    for (const k of links) {      // one living root with rootlets
      const thick = k.parent ? 0.055 : 0.042, r0 = sug ? thick * 0.45 : thick, r1 = r0 * 0.7;
      const pts = wanderPath(R, k.a, k.b, 12, 0.28, 0.32);
      const s = [{ pts, r0, r1 }], cv = new THREE.CatmullRomCurve3(pts);
      for (let h = 0; h < 6; h++) {
        const t = 0.1 + 0.85 * R(), bp = cv.getPoint(t), tan = cv.getTangent(t);
        const side = new THREE.Vector3(R() - 0.5, 0, R() - 0.5).cross(tan).normalize();
        grow(R, bp, side.add(new THREE.Vector3(0, -0.6, 0)), 0.25 + 0.35 * R(), lerp(r0, r1, t) * 0.35, 1, { wig: 0.6, grav: 0.08, ceil: -0.06, kids: [1, 2] }, s);
      }
      add(new THREE.Mesh(merge(s.map(q => rootGeo(q.pts, q.r0, q.r1, C, Math.max(r0, r1), 0, q.r0 > 0.02 ? 8 : 4))), rootMat(sug ? ghost : {})), x, true);
    }
  }
  return nodes;
}

/* ------------------------------------------------------------------ plants: leaves and bark (S69) */
/* Founder, 2026-12-17: "focus more on the 3D design and make them look more realistic while maintaining the style".
   A leaf with a midrib: folded along its middle, drooping toward the tip, slightly wavy, darker at the stalk and paler
   at the tip (the colour is multiplied by each leaf's own colour). Lies along +z, faces up, like the flat leaf. */
export function realLeaf(len, wid, droop) {
  const U = 10, V = 4, pos = [], col = [], idx = [];
  for (let i = 0; i <= U; i++) {
    const u = i / U, w = wid * Math.pow(Math.sin(Math.PI * Math.min(1, u * 1.08)), 0.9) * (1 - 0.15 * u);
    for (let j = 0; j <= V; j++) {
      const v = j / V * 2 - 1;
      const x = v * w, z = u * len;
      const y = Math.abs(v) * w * 0.42 - droop * u * u * len + 0.006 * Math.sin(u * 19 + v * 3) * (Math.abs(v) > 0.5 ? 1 : 0);
      pos.push(x, y, z);
      const k = 0.72 + 0.32 * u + (j === V / 2 ? 0.12 : 0) - 0.06 * Math.abs(v);
      col.push(k, k, k * 0.96);
    }
  }
  for (let i = 0; i < U; i++) for (let j = 0; j < V; j++) { const a = i * (V + 1) + j, b = a + V + 1; idx.push(a, b, a + 1, b, b + 1, a + 1); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}
// bark: shallow ridges running up the trunk and a flare where it meets the soil. seg/radial as the tube was made.
export function barkify(mesh, seg, radial, r0, r1, seed) {
  const g = mesh.geometry, p = g.attributes.position, n = g.attributes.normal, R = rng(seed || 1), ph = R() * 9;
  for (let i = 0; i <= seg; i++) {
    const t = i / seg, r = lerp(r0, r1, t), flare = 1 + 0.75 * Math.exp(-t * 22);
    for (let j = 0; j <= radial; j++) {
      const k = i * (radial + 1) + j, a = j / radial * TAU;
      const f = (flare * (1 + 0.07 * Math.sin(a * 6 + t * 5 + ph) + 0.035 * Math.sin(a * 13 - t * 9)) - 1) * r;
      p.setXYZ(k, p.getX(k) + n.getX(k) * f, p.getY(k) + n.getY(k) * f, p.getZ(k) + n.getZ(k) * f);
    }
  }
  p.needsUpdate = true; g.computeVertexNormals();
  return mesh;
}

/* ------------------------------------------------------------------ the watering can */
// a zinc watering can with a long spout and a rose; it stands on the lawn beside the garden. Returns the group; its
// meshes carry userData.type 'can' for picking. .spout is the tip, in the group's space, where water comes out.
export function wateringCan() {
  const g = new THREE.Group();
  const zinc = new THREE.MeshStandardMaterial({ color: PAL.can, roughness: 0.38, metalness: 0.55 });
  const dark = new THREE.MeshStandardMaterial({ color: PAL.canDark, roughness: 0.45, metalness: 0.5 });
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.23, 0.36, 28), zinc); body.position.y = 0.18; g.add(body);
  const lid = new THREE.Mesh(new THREE.CylinderGeometry(0.205, 0.205, 0.02, 28), dark); lid.position.y = 0.36; g.add(lid);
  for (const y of [0.06, 0.3]) { const band = new THREE.Mesh(new THREE.TorusGeometry(0.215 - y * 0.06, 0.008, 6, 32), dark); band.rotation.x = Math.PI / 2; band.position.y = y; g.add(band); }
  // handle over the top
  const hc = new THREE.CatmullRomCurve3([new THREE.Vector3(-0.17, 0.34, 0), new THREE.Vector3(-0.14, 0.56, 0), new THREE.Vector3(0.06, 0.6, 0), new THREE.Vector3(0.14, 0.38, 0)]);
  g.add(new THREE.Mesh(new THREE.TubeGeometry(hc, 20, 0.018, 8, false), dark));
  // spout and rose
  const sc = new THREE.CatmullRomCurve3([new THREE.Vector3(0.18, 0.1, 0), new THREE.Vector3(0.36, 0.26, 0), new THREE.Vector3(0.52, 0.46, 0)]);
  g.add(new THREE.Mesh(new THREE.TubeGeometry(sc, 16, 0.024, 8, false), zinc));
  const rose = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.03, 0.05, 16), dark); rose.position.set(0.535, 0.48, 0); rose.rotation.z = -0.9; g.add(rose);
  g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.userData = { type: 'can', keep: true }; } });
  g.userData = { type: 'can' };
  g.spout = new THREE.Vector3(0.56, 0.5, 0);
  return g;
}

