import type { WorldModel } from "@/lib/world";
import { SITE_COLORS } from "@/three/world/terrain";

const cache = new WeakMap<WorldModel, HTMLCanvasElement>();
// Zemin türleri: regolit, kum, ana kaya, krater tabanı
const TYPE = [
  [104, 74, 57],
  [139, 108, 80],
  [88, 71, 60],
  [79, 60, 50],
];

/** Arazinin üstten görünen gölgeli kabartma haritası. Kuzey yukarıdadır, kare bütün araziyi kaplar. */
export function relief(world: WorldModel): HTMLCanvasElement {
  const old = cache.get(world);
  if (old) return old;
  const { n, heights: h, types, half } = world;
  const c = document.createElement("canvas");
  const S = 2;
  c.width = c.height = n * S;
  const small = document.createElement("canvas");
  small.width = small.height = n;
  const x = small.getContext("2d")!;
  const img = x.createImageData(n, n);
  const res = (half * 2) / (n - 1);
  for (let j = 0; j < n; j++)
    for (let i = 0; i < n; i++) {
      const [i0, i1, j0, j1] = [Math.max(i - 1, 0), Math.min(i + 1, n - 1), Math.max(j - 1, 0), Math.min(j + 1, n - 1)];
      const gx = (h[j * n + i1] - h[j * n + i0]) / ((i1 - i0) * res);
      const gy = (h[j1 * n + i] - h[j0 * n + i]) / ((j1 - j0) * res);
      const l = 1 / Math.hypot(gx, gy, 1);
      // Işık kuzeybatıdan, 42 derece yükseklikten gelir
      const shade = Math.max(0, (gx * 0.525 - gy * 0.525 + 0.669) * l);
      const k = 0.16 + 1.02 * shade ** 1.35;
      const t = TYPE[types[j * n + i]] ?? TYPE[0];
      const o = ((n - 1 - j) * n + i) * 4;
      for (let q = 0; q < 3; q++) img.data[o + q] = t[q] * k;
      img.data[o + 3] = 255;
    }
  x.putImageData(img, 0, 0);
  const g = c.getContext("2d")!;
  g.imageSmoothingQuality = "high";
  g.drawImage(small, 0, 0, c.width, c.height);
  const px = (v: number) => ((v + half) / (half * 2)) * c.width;
  const scale = c.width / (half * 2);
  for (const s of world.data.samples) {
    const [a, b] = SITE_COLORS[s.kind] ?? SITE_COLORS.bazalt;
    const r = g.createRadialGradient(px(s.x), px(-s.y), 0, px(s.x), px(-s.y), 1.1 * scale);
    r.addColorStop(0, b);
    r.addColorStop(0.6, a);
    r.addColorStop(1, `${a}00`);
    g.fillStyle = r;
    g.fillRect(px(s.x - 1.1), px(-s.y - 1.1), 2.2 * scale, 2.2 * scale);
  }
  for (const [rx, ry, r] of world.data.rocks) {
    if (r < 0.14) continue;
    g.fillStyle = "rgba(20,13,10,.75)";
    g.beginPath();
    g.arc(px(rx) + r * scale * 0.3, px(-ry) + r * scale * 0.3, r * scale * 1.05, 0, 7);
    g.fill();
    g.fillStyle = "rgb(128,102,86)";
    g.beginPath();
    g.arc(px(rx), px(-ry), r * scale * 0.9, 0, 7);
    g.fill();
  }
  cache.set(world, c);
  return c;
}
