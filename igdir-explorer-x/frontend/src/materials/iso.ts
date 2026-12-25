/** Kısa ölçülerle (mm) eş ölçülü teknik çizim üretir. Parçalar arkadan öne doğru sırayla çizilir. */
export type P3 = [number, number, number];
export type P2 = [number, number];
export interface Shape {
  pts: P2[];
  fill: string;
  stroke: string;
  width: number;
  open?: boolean;
}

/** Yüzey tonları: üst, sol (+y), sağ (+x) */
const TONES = {
  steel: ["#6a8197", "#3b5064", "#27384a"],
  dark: ["#2f4052", "#1d2a38", "#131d28"],
  black: ["#222e3a", "#151e28", "#0d141c"],
  pcb: ["#1c7a69", "#10554a", "#0b3d36"],
  blue: ["#3a63ab", "#264478", "#1a3054"],
  gold: ["#e0b056", "#98722b", "#6d511d"],
  red: ["#e0645a", "#99403a", "#6d2b27"],
  yellow: ["#f0c65a", "#b28a2c", "#80611c"],
  white: ["#d5e2ec", "#97abbc", "#6b7f91"],
  cyan: ["#4ce3d3", "#22a598", "#157268"],
  orange: ["#e0935a", "#9a5e30", "#6d4020"],
  copper: ["#cf8d5f", "#8c5c3b", "#623f27"],
} as const;
export type Tone = keyof typeof TONES;

const COS = Math.cos(Math.PI / 6);
export const project = ([x, y, z]: P3): P2 => [(x - y) * COS, (x + y) * 0.5 - z];

function hull(pts: P2[]): P2[] {
  const s = [...pts].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o: P2, a: P2, b: P2) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = (list: P2[]) => {
    const h: P2[] = [];
    for (const p of list) {
      while (h.length >= 2 && cross(h[h.length - 2], h[h.length - 1], p) <= 0) h.pop();
      h.push(p);
    }
    return h.slice(0, -1);
  };
  return [...half(s), ...half(s.reverse())];
}

const EDGE = "rgb(190 220 242 / 0.5)";

export class Draft {
  shapes: Shape[] = [];

  poly(pts: P3[], fill: string, stroke = EDGE, width = 0.9, open = false) {
    this.shapes.push({ pts: pts.map(project), fill: open ? "none" : fill, stroke, width, open });
    return this;
  }

  /** En küçük köşesi (x, y, z) olan kutu */
  box(x: number, y: number, z: number, w: number, d: number, h: number, tone: Tone = "steel") {
    const [top, left, right] = TONES[tone];
    const [X, Y, Z] = [x + w, y + d, z + h];
    this.poly([[x, Y, z], [X, Y, z], [X, Y, Z], [x, Y, Z]], left);
    this.poly([[X, y, z], [X, Y, z], [X, Y, Z], [X, y, Z]], right);
    return this.poly([[x, y, Z], [X, y, Z], [X, Y, Z], [x, Y, Z]], top);
  }

  private circle(axis: "x" | "y" | "z", c: P3, r: number, n = 40, turn = 0): P3[] {
    return Array.from({ length: n }, (_, i) => {
      const a = (i / n) * Math.PI * 2 + turn;
      const [u, v] = [Math.cos(a) * r, Math.sin(a) * r];
      return axis === "x" ? [c[0], c[1] + u, c[2] + v] : axis === "y" ? [c[0] + u, c[1], c[2] + v] : [c[0] + u, c[1] + v, c[2]];
    });
  }

  /** (x, y, z) merkezli yüzden eksen boyunca uzanan silindir. hole: ortadaki deliğin yarıçapı, sides: köşe sayısı */
  tube(axis: "x" | "y" | "z", x: number, y: number, z: number, r: number, len: number, tone: Tone = "steel", hole = 0, sides = 40, turn = 0) {
    const [top, left, right] = TONES[tone];
    const end: P3 = axis === "x" ? [x + len, y, z] : axis === "y" ? [x, y + len, z] : [x, y, z + len];
    const [a, b] = [this.circle(axis, [x, y, z], r, sides, turn), this.circle(axis, end, r, sides, turn)];
    this.shapes.push({ pts: hull([...a, ...b].map(project)), fill: axis === "x" ? left : axis === "y" ? right : left, stroke: EDGE, width: 0.9 });
    this.poly(b, axis === "z" ? top : axis === "x" ? right : left);
    // Işık alan yüz biraz açılır
    if (axis !== "z") this.poly(b, "rgb(255 255 255 / 0.06)", "none");
    if (hole) this.poly(this.circle(axis, end, hole, sides > 12 ? 40 : sides, turn), "#060b11");
    return this;
  }

  /** Üç boyutlu noktalardan geçen kablo */
  wire(pts: P3[], color = "#1a2531", width = 3) {
    const out: P3[] = [];
    for (let i = 0; i < pts.length - 1; i++) {
      const [p0, p1, p2, p3] = [pts[Math.max(i - 1, 0)], pts[i], pts[i + 1], pts[Math.min(i + 2, pts.length - 1)]];
      for (let s = 0; s < 10; s++) {
        const t = s / 10;
        out.push([0, 1, 2].map((k) => 0.5 * (2 * p1[k] + (p2[k] - p0[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t + (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * t ** 3)) as P3);
      }
    }
    out.push(pts[pts.length - 1]);
    this.poly(out, "none", "rgb(190 220 242 / 0.45)", width + 1.3, true);
    return this.poly(out, "none", color, width, true);
  }

  /** Aynı aralıkla yinelenen parça */
  each(n: number, fn: (i: number) => void) {
    for (let i = 0; i < n; i++) fn(i);
    return this;
  }

  /** Devre kartı: köşe delikleriyle */
  board(w: number, d: number, tone: Tone = "pcb", holes = 3) {
    this.box(0, 0, 0, w, d, 1.6, tone);
    if (holes) for (const [x, y] of [[holes, holes], [w - holes, holes], [holes, d - holes], [w - holes, d - holes]]) this.poly(this.circle("z", [x, y, 1.6], holes * 0.5, 16), "#060b11", "rgb(224 176 86 / 0.8)");
    return this;
  }

  /** Pin sırası */
  pins(x: number, y: number, n: number, axis: "x" | "y" = "x", pitch = 2.54, z = 1.6) {
    const len = n * pitch;
    this.box(x, y, z, axis === "x" ? len : 2.4, axis === "x" ? 2.4 : len, 2.4, "black");
    return this.each(n, (i) => this.box(axis === "x" ? x + i * pitch + 0.9 : x + 0.9, axis === "x" ? y + 0.9 : y + i * pitch + 0.9, z + 2.4, 0.7, 0.7, 5, "gold"));
  }
}

export interface Drawing {
  view: string;
  shapes: Shape[];
}

export function render(fn: (d: Draft) => unknown): Drawing {
  const d = new Draft();
  fn(d);
  const all = d.shapes.flatMap((s) => s.pts);
  const [xs, ys] = [all.map((p) => p[0]), all.map((p) => p[1])];
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  // Çizim 4:3 çerçeveye payla sığdırılır
  const w = Math.max(x1 - x0, ((y1 - y0) * 4) / 3) * 1.16;
  const h = (w * 3) / 4;
  return { view: [(x0 + x1 - w) / 2, (y0 + y1 - h) / 2, w, h].map((v) => v.toFixed(2)).join(" "), shapes: d.shapes };
}
