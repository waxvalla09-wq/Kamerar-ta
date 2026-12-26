import * as THREE from "three";
import { flip } from "./mesher";
import url from "./printed.bin?url";
import data from "./printed.json";

/** Basılan parçaların ve kesilen plakaların geometrisi. Dosyaları `python -m igdir.prints.model` üretir: ekrandaki şekil, STL ve DXF dosyalarındaki şekildir. */

export type V3 = [number, number, number];
export type PieceId = keyof typeof data.pieces;
export type BoltGroup = keyof typeof data.bolts;

interface Piece {
  lo: V3;
  size: V3;
  /** Yakın ve uzak görünüm: noktaların yeri ve sayısı, üçgenlerin yeri ve sayısı */
  levels: [number, number, number, number][];
  /** Montajdaki kopyalar: bağlı olduğu eklem ve 3 x 4 dönüşüm (mm) */
  at: { frame: string; m?: number[] }[];
}

const metres = <T>(v: T): T => (typeof v === "number" ? v / 1000 : Array.isArray(v) ? v.map(metres) : Object.fromEntries(Object.entries(v as object).map(([k, x]) => [k, metres(x)]))) as T;

/** Satın alınan ürünlerin yerleri ve ölçüleri (metre) */
export const P = metres(data.places);
/** Motorun kola göre dönüşü (derece) */
export const TURN = data.turn;
/** Yan panele oyulan yazı (mm): ortası, kutusu ve çevre çizgileri */
export const TITLE = data.title;
/** Görünen cıvata başları: x, y, z (mm), yön (±1, ±2, ±3) ve M ölçüsü */
export const BOLTS: Record<BoltGroup, number[][]> = data.bolts;

const PIECES = data.pieces as unknown as Record<PieceId, Piece>;
let blob: ArrayBuffer | null = null;
let wait: Promise<void> | null = null;

/** Geometri dosyasını bir kez indirir. RoverRig kurulmadan önce beklenir. */
export function printed(): Promise<void> {
  return (wait ??= fetch(url)
    .then(async (r) => {
      if (!r.ok) throw new Error(`3B model dosyası alınamadı (${r.status}).`);
      blob = await r.arrayBuffer();
    })
    .catch((e: unknown) => {
      // Sahne yeniden açılınca bir daha denenir
      wait = null;
      throw e;
    }));
}

const cache = new Map<string, THREE.BufferGeometry>();

/** Parça tasarlandığı yerde, metre. level 1 uzaktan bakılan hafif biçimdir, içeride kalan parçalarda yoktur. */
export function shape(id: PieceId, level: 0 | 1): THREE.BufferGeometry | null {
  const { lo, size, levels } = PIECES[id];
  if (!levels[level]) return null;
  if (!blob) throw new Error("3B model dosyası henüz yüklenmedi.");
  const key = `${id}@${level}`;
  let g = cache.get(key);
  if (!g) {
    const [vAt, vCount, tAt, tCount] = levels[level];
    const q = new Uint16Array(blob, vAt, vCount * 3);
    const v = new Float32Array(q.length);
    for (let i = 0; i < q.length; i++) v[i] = (lo[i % 3] + (q[i] / 65535) * size[i % 3]) / 1000;
    g = creased(v, new Uint16Array(blob, tAt, tCount * 3));
    if (id.startsWith("plaka/")) planar(g, size);
    cache.set(key, g);
  }
  return g;
}

/** Parçanın bir ekleme bağlı kopyaları, rover ekseninde. only: kaçıncı kopyalar */
export function copies(id: PieceId, frame: string, level: 0 | 1, only?: readonly number[]): THREE.BufferGeometry[] {
  const g = shape(id, level);
  if (!g) return [];
  return PIECES[id].at.flatMap((p, i) => {
    if (p.frame !== frame || (only && !only.includes(i))) return [];
    if (!p.m) return [g];
    const [a, b, c, x, d, e, f, y, h, j, k, z] = p.m;
    const m = new THREE.Matrix4().set(a, b, c, x / 1000, d, e, f, y / 1000, h, j, k, z / 1000, 0, 0, 0, 1);
    const copy = g.clone().applyMatrix4(m);
    // Simetrik parçaların karşı yandaki kopyası aynalanarak verilir
    if (m.determinant() < 0) flip(copy);
    return [copy];
  });
}

const CREASE = Math.cos(0.7);
const FLAT = Math.cos(0.012);

/**
 * Keskin kenarları koruyan yumuşak normaller. Aynı düzlemdeki komşu üçgenler tek yüz sayılır. Köşenin normali, orada birleşen ve yönü
 * yakın olan yüzlerin alanla ağırlıklı ortalamasıdır: geniş düz yüzler düz kalır, pahlar ve silindirler yumuşak görünür.
 */
function creased(v: Float32Array, t: Uint16Array): THREE.BufferGeometry {
  const n = t.length;
  const m = n / 3;
  const face = new Float32Array(n);
  const area = new Float32Array(m);
  const pos = new Float32Array(n * 3);
  const [a, b, c] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  for (let f = 0; f < m; f++) {
    const [i, j, k] = [t[f * 3] * 3, t[f * 3 + 1] * 3, t[f * 3 + 2] * 3];
    a.fromArray(v, i).toArray(pos, f * 9);
    b.fromArray(v, j).toArray(pos, f * 9 + 3);
    c.fromArray(v, k).toArray(pos, f * 9 + 6);
    b.sub(a).cross(c.sub(a));
    area[f] = b.length();
    b.normalize().toArray(face, f * 3);
  }
  const dot = (p: Float32Array, i: number, q: Float32Array, j: number) => p[i * 3] * q[j * 3] + p[i * 3 + 1] * q[j * 3 + 1] + p[i * 3 + 2] * q[j * 3 + 2];

  // Ortak kenarı olan ve aynı düzlemde duran üçgenler birleşir
  const root = Uint32Array.from({ length: m }, (_, i) => i);
  const find = (i: number) => {
    while (root[i] !== i) i = root[i] = root[root[i]];
    return i;
  };
  const edges = new Map<number, number>();
  for (let i = 0; i < n; i++) {
    const [p, q] = [t[i], t[i - (i % 3) + ((i + 1) % 3)]];
    const f = (i / 3) | 0;
    const g = edges.get(q * 65536 + p);
    if (g === undefined) edges.set(p * 65536 + q, f);
    else if (dot(face, f, face, g) > FLAT) root[find(f)] = find(g);
  }
  const sum = new Float32Array(n);
  for (let f = 0; f < m; f++) for (let k = 0; k < 3; k++) sum[find(f) * 3 + k] += face[f * 3 + k] * area[f];
  const size = new Float32Array(m);
  const flat = new Float32Array(n);
  for (let f = 0; f < m; f++) {
    const r = find(f);
    const l = Math.hypot(sum[r * 3], sum[r * 3 + 1], sum[r * 3 + 2]);
    size[f] = l;
    for (let k = 0; k < 3; k++) flat[f * 3 + k] = l > 1e-14 ? sum[r * 3 + k] / l : face[f * 3 + k];
  }

  // Noktadan köşelere dizin
  const start = new Uint32Array(v.length / 3 + 1);
  for (let i = 0; i < n; i++) start[t[i] + 1]++;
  for (let i = 1; i < start.length; i++) start[i] += start[i - 1];
  const next = start.slice();
  const corner = new Uint32Array(n);
  for (let i = 0; i < n; i++) corner[next[t[i]]++] = (i / 3) | 0;

  const normal = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const f = (i / 3) | 0;
    c.set(0, 0, 0);
    for (let j = start[t[i]]; j < start[t[i] + 1]; j++) {
      const g = corner[j];
      if (dot(flat, f, flat, g) > CREASE) c.addScaledVector(a.fromArray(flat, g * 3), size[g]);
    }
    if (c.lengthSq() < 1e-24) c.fromArray(flat, f * 3);
    c.normalize().toArray(normal, i * 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.BufferAttribute(normal, 3));
  return g;
}

/** Levhalarda doku düzlemdeki yerden okunur (metre) */
function planar(g: THREE.BufferGeometry, size: V3) {
  const p = g.attributes.position;
  const [a, b] = [0, 1, 2].filter((k) => size[k] > Math.min(...size));
  const uv = new Float32Array(p.count * 2);
  for (let i = 0; i < p.count; i++) uv.set([p.getComponent(i, a), p.getComponent(i, b)], i * 2);
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
}
