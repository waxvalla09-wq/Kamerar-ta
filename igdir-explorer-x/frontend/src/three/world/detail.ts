import * as THREE from "three";

/** Arazi ve kaya yüzeyi için döşenebilir ayrıntı dokuları. Hepsi tarayıcıda üretilir. */

const N = 512;

const lcg = (seed: number) => () => {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
};

function perlin(out: Float32Array, cells: number, amp: number, seed: number) {
  const r = lcg(seed);
  const gx = new Float32Array(cells * cells);
  const gy = new Float32Array(cells * cells);
  for (let i = 0; i < cells * cells; i++) {
    const a = r() * Math.PI * 2;
    gx[i] = Math.cos(a);
    gy[i] = Math.sin(a);
  }
  const k = cells / N;
  for (let y = 0; y < N; y++) {
    const fy = y * k;
    const j0 = Math.floor(fy);
    const v = fy - j0;
    const j1 = (j0 + 1) % cells;
    const sv = v * v * v * (v * (v * 6 - 15) + 10);
    for (let x = 0; x < N; x++) {
      const fx = x * k;
      const i0 = Math.floor(fx);
      const u = fx - i0;
      const i1 = (i0 + 1) % cells;
      const su = u * u * u * (u * (u * 6 - 15) + 10);
      const a = j0 * cells + i0;
      const b = j0 * cells + i1;
      const c = j1 * cells + i0;
      const d = j1 * cells + i1;
      const n0 = gx[a] * u + gy[a] * v;
      const n1 = gx[b] * (u - 1) + gy[b] * v;
      const n2 = gx[c] * u + gy[c] * (v - 1);
      const n3 = gx[d] * (u - 1) + gy[d] * (v - 1);
      const top = n0 + (n1 - n0) * su;
      out[y * N + x] += amp * (top + (n2 + (n3 - n2) * su - top) * sv);
    }
  }
}

function fbm(base: number, octaves: number, seed: number, gain = 0.5) {
  const out = new Float32Array(N * N);
  let amp = 1;
  for (let o = 0; o < octaves; o++) {
    perlin(out, base << o, amp, seed + o * 17);
    amp *= gain;
  }
  return out;
}

function voronoi(cells: number, seed: number, visit: (i: number, f1: number, f2: number, id: number) => void, warp?: Float32Array, amount = 0) {
  const r = lcg(seed);
  const px = Float32Array.from({ length: cells * cells }, r);
  const py = Float32Array.from({ length: cells * cells }, r);
  const id = Float32Array.from({ length: cells * cells }, r);
  for (let y = 0; y < N; y++)
    for (let x = 0; x < N; x++) {
      const i = y * N + x;
      const w = warp ? warp[i] * amount : 0;
      const w2 = warp ? warp[(i + N * 131 + 77) % (N * N)] * amount : 0;
      const fx = (x / N) * cells + w;
      const fy = (y / N) * cells + w2;
      const cx = Math.floor(fx);
      const cy = Math.floor(fy);
      let a = 9;
      let b = 9;
      let best = 0;
      for (let dy = -1; dy <= 1; dy++)
        for (let dx = -1; dx <= 1; dx++) {
          const q = ((cy + dy + cells * 4) % cells) * cells + ((cx + dx + cells * 4) % cells);
          const ddx = cx + dx + px[q] - fx;
          const ddy = cy + dy + py[q] - fy;
          const d = ddx * ddx + ddy * ddy;
          if (d < a) {
            b = a;
            a = d;
            best = q;
          } else if (d < b) b = d;
        }
      visit(i, Math.sqrt(a), Math.sqrt(b), id[best]);
    }
}

function texture(data: Uint8Array<ArrayBuffer>) {
  const t = new THREE.DataTexture(data, N, N, THREE.RGBAFormat);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = 8;
  t.needsUpdate = true;
  return t;
}

let cache: { detail: THREE.DataTexture; normal: THREE.DataTexture } | null = null;

/**
 * detail: R büyük ölçekli gürültü, G çakıl yüksekliği, B plaka/çatlak uzaklığı, A ince tane.
 * normal: RG ince yüzey normali, BA çakıl normali.
 */
export function detailTextures() {
  if (cache) return cache;
  const large = fbm(4, 6, 11, 0.52);
  const grain = fbm(48, 3, 71, 0.62);
  const warp = fbm(6, 3, 131);
  const pebble = new Float32Array(N * N);
  for (const [cells, seed, size] of [[15, 5, 0.5], [31, 9, 0.46], [58, 13, 0.4]] as const)
    voronoi(cells, seed, (i, f1, _f2, id) => {
      const rad = size * Math.max(id * 1.25 - 0.35, 0);
      if (f1 < rad) pebble[i] = Math.max(pebble[i], Math.sqrt(1 - (f1 / rad) ** 2) * rad * (15 / cells) * 2.4);
    });
  const crack = new Float32Array(N * N);
  voronoi(7, 23, (i, f1, f2) => (crack[i] = f2 - f1), warp, 0.55);

  const detail = new Uint8Array(N * N * 4);
  const c8 = (v: number) => Math.max(0, Math.min(255, Math.round(v * 255)));
  for (let i = 0; i < N * N; i++) {
    detail[i * 4] = c8(large[i] * 0.62 + 0.5);
    detail[i * 4 + 1] = c8(pebble[i]);
    detail[i * 4 + 2] = c8(crack[i]);
    detail[i * 4 + 3] = c8(grain[i] * 0.7 + 0.5);
  }
  const normal = new Uint8Array(N * N * 4);
  const fine = (i: number) => large[i] * 1.1 + grain[i] * 0.42;
  for (let y = 0; y < N; y++)
    for (let x = 0; x < N; x++) {
      const l = y * N + ((x + N - 1) % N);
      const r = y * N + ((x + 1) % N);
      const d = ((y + N - 1) % N) * N + x;
      const u = ((y + 1) % N) * N + x;
      const k = (y * N + x) * 4;
      const put = (at: number, dx: number, dy: number) => {
        const m = 1 / Math.hypot(dx, dy, 1);
        normal[at] = c8(dx * m * 0.5 + 0.5);
        normal[at + 1] = c8(dy * m * 0.5 + 0.5);
      };
      put(k, (fine(l) - fine(r)) * 5.5, (fine(d) - fine(u)) * 5.5);
      put(k + 2, (pebble[l] - pebble[r]) * 7, (pebble[d] - pebble[u]) * 7);
    }
  return (cache = { detail: texture(detail), normal: texture(normal) });
}
