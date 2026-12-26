import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries, toCreasedNormals } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { MatName } from "./materials";

/** Rover parçaları ROS ekseninde (x ileri, y sol, z yukarı) kurulur. Silindirlerin doğal ekseni y'dir: teker milleri için uygundur. */

type V3 = [number, number, number];
export type Axis = "x" | "y" | "z";

export const at = (x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) =>
  new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, ry, rz)), new THREE.Vector3(1, 1, 1));

const AXIS: Record<Axis, THREE.Matrix4> = { y: at(), z: at(0, 0, 0, Math.PI / 2), x: at(0, 0, 0, 0, 0, -Math.PI / 2) };

function clean(g: THREE.BufferGeometry): THREE.BufferGeometry {
  const n = g.index ? g.toNonIndexed() : g;
  if (!n.attributes.normal) n.computeVertexNormals();
  if (!n.attributes.uv) n.setAttribute("uv", new THREE.BufferAttribute(new Float32Array(n.attributes.position.count * 2), 2));
  for (const k of Object.keys(n.attributes)) if (!["position", "normal", "uv"].includes(k)) n.deleteAttribute(k);
  n.morphAttributes = {};
  n.clearGroups();
  return n;
}

// ------------------------------------------------------------------ ayrıntı düzeyi

let detail = 1;
/** İçeride üretilen eğri yüzeylerin bölüm sayısını azaltır. Yarının altında pahlar ve cıvatalar da çizilmez: uzaktan görünen dijital ikiz için. */
export function withDetail<T>(k: number, fn: () => T): T {
  const old = detail;
  detail = k;
  try {
    return fn();
  } finally {
    detail = old;
  }
}
const q = (n: number, min: number) => (detail === 1 ? n : Math.max(Math.min(n, min), Math.round(n * detail)));
export const coarse = () => detail < 0.5;

/** Aynalanan ağın üçgenlerini yeniden dışa çevirir (dizinsiz geometri) */
export function flip(g: THREE.BufferGeometry) {
  for (const a of Object.values(g.attributes) as THREE.BufferAttribute[])
    for (let i = 0; i < a.count; i += 3)
      for (let c = 0; c < a.itemSize; c++) {
        const t = a.getComponent(i + 1, c);
        a.setComponent(i + 1, c, a.getComponent(i + 2, c));
        a.setComponent(i + 2, c, t);
      }
}

// ------------------------------------------------------------------ temel biçimler

export const box = (x: number, y: number, z: number, r = 0.0015, seg = 1) =>
  coarse() ? new THREE.BoxGeometry(x, y, z) : new RoundedBoxGeometry(x, y, z, seg, Math.min(r, x / 2 - 1e-5, y / 2 - 1e-5, z / 2 - 1e-5));

/** Pahlı silindir. r2 verilirse konikleşir. */
export function cyl(r: number, len: number, { r2 = r, seg = 36, c = Math.min(0.0012, r * 0.2, len * 0.2), axis = "y" as Axis } = {}) {
  const h = len / 2;
  const g = lathe(coarse() ? [[0, -h], [r, -h], [r2, h], [0, h]] : [[0, -h], [r - c, -h], [r, -h + c], [r2, h - c], [r2 - c, h], [0, h]], seg);
  return g.applyMatrix4(AXIS[axis]);
}

/** Boru: iç yüzeyi de görünür */
export function ring(ro: number, ri: number, len: number, { seg = 40, c = 0.0008, axis = "y" as Axis } = {}) {
  const h = len / 2;
  const g = lathe(coarse() ? [[ri, h], [ri, -h], [ro, -h], [ro, h], [ri, h]] : [[ri, h - c], [ri, -h + c], [ri + c, -h], [ro - c, -h], [ro, -h + c], [ro, h - c], [ro - c, h], [ri + c, h], [ri, h - c]], seg);
  return g.applyMatrix4(AXIS[axis]);
}

/** y ekseni etrafında döndürülen kesit. Keskin köşeler korunur. */
export function lathe(profile: [number, number][], seg = 36, crease = 0.55) {
  return toCreasedNormals(new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(Math.max(r, 0), y)), q(seg, 8)), crease);
}

export const sphere = (r: number, seg = 24, from = 0, len = Math.PI) => new THREE.SphereGeometry(r, q(seg, 8), Math.ceil(q(seg, 8) / 2), 0, Math.PI * 2, from, len);

export function tube(points: V3[], r: number, { seg = 40, radial = 8, tension = 0.5, closed = false } = {}) {
  const curve = new THREE.CatmullRomCurve3(points.map((p) => new THREE.Vector3(...p)), closed, "catmullrom", tension);
  return new THREE.TubeGeometry(curve, q(seg, 6), r, q(radial, 4), closed);
}

/** 2B şekli kalınlaştırır. plane: şeklin yattığı düzlem; kalınlık düzlemin dikine ortalanır. */
export function plate(shape: THREE.Shape, t: number, { bevel = 0.0012, plane = "xz" as "xz" | "xy" | "yz", curve = 10 } = {}) {
  const b = coarse() ? 0 : Math.min(bevel, t / 2 - 1e-5);
  const g = new THREE.ExtrudeGeometry(shape, { depth: t - 2 * b, bevelEnabled: b > 0, bevelThickness: b, bevelSize: b, bevelOffset: -b, bevelSegments: detail < 1 ? 1 : 2, curveSegments: q(curve, 3) });
  g.translate(0, 0, -(t - 2 * b) / 2);
  if (plane === "xz") g.rotateX(Math.PI / 2);
  if (plane === "yz") g.applyMatrix4(new THREE.Matrix4().makeBasis(new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1), new THREE.Vector3(1, 0, 0)));
  return g;
}

export function rrect(w: number, h: number, r: number, cx = 0, cy = 0, target: THREE.Path = new THREE.Shape()) {
  const x = cx - w / 2;
  const y = cy - h / 2;
  target.moveTo(x + r, y).lineTo(x + w - r, y);
  target.absarc(x + w - r, y + r, r, -Math.PI / 2, 0, false).lineTo(x + w, y + h - r);
  target.absarc(x + w - r, y + h - r, r, 0, Math.PI / 2, false).lineTo(x + r, y + h);
  target.absarc(x + r, y + h - r, r, Math.PI / 2, Math.PI, false).lineTo(x, y + r);
  target.absarc(x + r, y + r, r, Math.PI, Math.PI * 1.5, false);
  return target as THREE.Shape;
}

export const hole = (r: number, x: number, y: number) => new THREE.Path().absarc(x, y, r, 0, Math.PI * 2, true) as THREE.Path;

export function poly(points: [number, number][], r = 0) {
  const s = new THREE.Shape();
  const n = points.length;
  points.forEach((p, i) => {
    const a = points[(i + n - 1) % n];
    const b = points[(i + 1) % n];
    const cut = (q: [number, number]) => {
      const d = Math.hypot(q[0] - p[0], q[1] - p[1]);
      const k = Math.min(r, d / 2) / d;
      return [p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k] as const;
    };
    const s0 = cut(a);
    const s1 = cut(b);
    if (i === 0) s.moveTo(...s0);
    else s.lineTo(...s0);
    if (r > 0) s.quadraticCurveTo(p[0], p[1], ...s1);
  });
  s.closePath();
  return s;
}

/** Düğümlerden geçen, genişliği değişen kol konturu. slots: boyunca açılan hafifletme yarıkları [başlangıç, bitiş, genişlik oranı]. */
export function limb(nodes: { p: [number, number]; w: number }[], slots: [number, number, number][] = [], samples = 48) {
  const curve = new THREE.CatmullRomCurve3(nodes.map((n) => new THREE.Vector3(n.p[0], n.p[1], 0)), false, "centripetal");
  const width = (t: number) => {
    const k = t * (nodes.length - 1);
    const i = Math.min(Math.floor(k), nodes.length - 2);
    const f = k - i;
    const s = f * f * (3 - 2 * f);
    return nodes[i].w + (nodes[i + 1].w - nodes[i].w) * s;
  };
  const outline = (t0: number, t1: number, k: number, n: number, path: THREE.Path) => {
    const L: THREE.Vector2[] = [];
    const R: THREE.Vector2[] = [];
    let end: [THREE.Vector3, number, number] | null = null;
    let start: [THREE.Vector3, number, number] | null = null;
    for (let i = 0; i <= n; i++) {
      const t = t0 + ((t1 - t0) * i) / n;
      const p = curve.getPoint(t);
      const d = curve.getTangent(t);
      const w = width(t) * k;
      L.push(new THREE.Vector2(p.x - d.y * w, p.y + d.x * w));
      R.push(new THREE.Vector2(p.x + d.y * w, p.y - d.x * w));
      const a = Math.atan2(d.y, d.x);
      if (i === 0) start = [p, a, w];
      if (i === n) end = [p, a, w];
    }
    path.moveTo(R[0].x, R[0].y);
    R.slice(1).forEach((v) => path.lineTo(v.x, v.y));
    path.absarc(end![0].x, end![0].y, end![2], end![1] - Math.PI / 2, end![1] + Math.PI / 2, false);
    L.reverse().forEach((v) => path.lineTo(v.x, v.y));
    path.absarc(start![0].x, start![0].y, start![2], start![1] + Math.PI / 2, start![1] + Math.PI * 1.5, false);
    return path;
  };
  const shape = outline(0, 1, 1, q(samples, 10), new THREE.Shape()) as THREE.Shape;
  for (const [a, b, k] of slots) shape.holes.push(outline(a, b, k, q(14, 5), new THREE.Path()));
  return shape;
}

/** 20x20 T-yuvalı alüminyum profil kesiti */
export function tslot(size = 0.02) {
  const u = size / 20;
  const side: [number, number][] = [[-10, -10], [-3, -10], [-3, -8.2], [-5.6, -8.2], [-3.2, -5.4], [3.2, -5.4], [5.6, -8.2], [3, -8.2], [3, -10]];
  const pts: [number, number][] = [];
  for (let k = 0; k < 4; k++) {
    const c = Math.cos((k * Math.PI) / 2);
    const s = Math.sin((k * Math.PI) / 2);
    for (const [x, y] of side) pts.push([(x * c - y * s) * u, (x * s + y * c) * u]);
  }
  const s = poly(pts);
  s.holes.push(hole(2.1 * u, 0, 0));
  return s;
}

export function extrusion(len: number, axis: Axis, size = 0.02) {
  const g = coarse() ? new THREE.BoxGeometry(size, size, len) : new THREE.ExtrudeGeometry(tslot(size), { depth: len, bevelEnabled: false, curveSegments: 4 }).translate(0, 0, -len / 2);
  if (axis === "x") g.rotateY(Math.PI / 2);
  if (axis === "y") g.rotateX(Math.PI / 2);
  return g;
}

// ------------------------------------------------------------------ parça toplayıcı

export type PartMesh = { mat: MatName; geo: THREE.BufferGeometry }[];

/** Aynı malzemeli geometrileri tek ağda birleştirir: parça başına birkaç çizim çağrısı kalır. */
export class Mesher {
  private bins = new Map<MatName, THREE.BufferGeometry[]>();
  private stack: THREE.Matrix4[] = [new THREE.Matrix4()];

  add(mat: MatName, geo: THREE.BufferGeometry, m?: THREE.Matrix4) {
    const g = clean(geo.clone());
    if (m) g.applyMatrix4(m);
    g.applyMatrix4(this.stack[this.stack.length - 1]);
    (this.bins.get(mat) ?? this.bins.set(mat, []).get(mat)!).push(g);
    return this;
  }

  within(m: THREE.Matrix4, fn: () => void) {
    this.stack.push(this.stack[this.stack.length - 1].clone().multiply(m));
    fn();
    this.stack.pop();
    return this;
  }

  /** Sol tarafta kurulan ayrıntıyı sağa aynalar */
  both(fn: (s: 1 | -1) => void) {
    fn(1);
    fn(-1);
    return this;
  }

  /** Silindir başlı cıvata; başı verilen eksenin artı yönüne bakar */
  bolt(x: number, y: number, z: number, axis: Axis | "-x" | "-y" | "-z" = "z", r = 0.0028, mat: MatName = "steel") {
    if (coarse()) return this;
    const neg = axis.startsWith("-");
    const a = axis.replace("-", "") as Axis;
    const len = r * 0.9;
    const off = ((neg ? -1 : 1) * len) / 2;
    const m = at(x + (a === "x" ? off : 0), y + (a === "y" ? off : 0), z + (a === "z" ? off : 0));
    this.add(mat, new THREE.CylinderGeometry(r, r, len, q(10, 6)).applyMatrix4(AXIS[a]), m);
    this.add("rubber", new THREE.CylinderGeometry(r * 0.5, r * 0.5, len * 0.2, 6).applyMatrix4(AXIS[a]), at(x + (a === "x" ? off * 2 : 0), y + (a === "y" ? off * 2 : 0), z + (a === "z" ? off * 2 : 0)));
    return this;
  }

  boltCircle(cx: number, cy: number, cz: number, R: number, n: number, axis: Axis | "-x" | "-y" | "-z" = "z", r = 0.0028, phase = 0) {
    const a = axis.replace("-", "");
    for (let i = 0; i < n; i++) {
      const t = phase + (i / n) * Math.PI * 2;
      const u = R * Math.cos(t);
      const v = R * Math.sin(t);
      if (a === "z") this.bolt(cx + u, cy + v, cz, axis, r);
      if (a === "y") this.bolt(cx + u, cy, cz + v, axis, r);
      if (a === "x") this.bolt(cx, cy + u, cz + v, axis, r);
    }
    return this;
  }

  build(): PartMesh {
    return [...this.bins].map(([mat, list]) => {
      const geo = mergeGeometries(list, false)!;
      geo.computeBoundingSphere();
      return { mat, geo };
    });
  }
}
