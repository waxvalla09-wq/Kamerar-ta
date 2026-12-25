import type { GridMap } from "./types";

const FREE = [17, 31, 45];
const FULL = [201, 228, 244];
const cache = new WeakMap<GridMap, HTMLCanvasElement>();

/** Rover'ın haritası, hücre başına bir piksel. Kuzey yukarıda, bilinmeyen yer saydam. */
export function gridCanvas(g: GridMap): HTMLCanvasElement {
  const old = cache.get(g);
  if (old) return old;
  const c = document.createElement("canvas");
  c.width = g.w;
  c.height = g.h;
  const x = c.getContext("2d")!;
  const img = x.createImageData(g.w, g.h);
  for (let j = 0; j < g.h; j++)
    for (let i = 0; i < g.w; i++) {
      const v = g.cells[j * g.w + i];
      if (v < 0) continue;
      const o = ((g.h - 1 - j) * g.w + i) * 4;
      for (let q = 0; q < 3; q++) img.data[o + q] = FREE[q] + ((FULL[q] - FREE[q]) * v) / 100;
      img.data[o + 3] = 255;
    }
  x.putImageData(img, 0, 0);
  cache.set(g, c);
  return c;
}

/** Haritada bilinen bölgenin sınırları: x0, y0, x1, y1 (m) */
export function gridBounds(g: GridMap): [number, number, number, number] | null {
  let [i0, i1, j0, j1] = [g.w, -1, g.h, -1];
  for (let j = 0; j < g.h; j++)
    for (let i = 0; i < g.w; i++)
      if (g.cells[j * g.w + i] >= 0) {
        if (i < i0) i0 = i;
        if (i > i1) i1 = i;
        if (j < j0) j0 = j;
        if (j > j1) j1 = j;
      }
  return i1 < 0 ? null : [g.x + i0 * g.res, g.y + j0 * g.res, g.x + (i1 + 1) * g.res, g.y + (j1 + 1) * g.res];
}

/** Bu değerin üstündeki hücre engeldir (Nav2 ile aynı eşik) */
const OCCUPIED = 65;

/** Dolu hücrelerin dış kenarları. Aynı doğrultudaki komşu kenarlar tek parçada birleşir: x0, y0, x1, y1 (m) */
export function gridWalls(g: GridMap): Float32Array {
  const out: number[] = [];
  const full = (i: number, j: number) => i >= 0 && j >= 0 && i < g.w && j < g.h && g.cells[j * g.w + i] >= OCCUPIED;
  const at = (i: number, j: number) => [g.x + i * g.res, g.y + j * g.res] as const;
  for (let j = 0; j <= g.h; j++) {
    let from = -1;
    for (let i = 0; i <= g.w; i++) {
      const edge = i < g.w && full(i, j - 1) !== full(i, j);
      if (edge && from < 0) from = i;
      if (!edge && from >= 0) {
        out.push(...at(from, j), ...at(i, j));
        from = -1;
      }
    }
  }
  for (let i = 0; i <= g.w; i++) {
    let from = -1;
    for (let j = 0; j <= g.h; j++) {
      const edge = j < g.h && full(i - 1, j) !== full(i, j);
      if (edge && from < 0) from = j;
      if (!edge && from >= 0) {
        out.push(...at(i, from), ...at(i, j));
        from = -1;
      }
    }
  }
  return new Float32Array(out);
}
