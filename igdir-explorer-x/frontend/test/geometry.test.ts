import { describe, expect, test } from "vitest";
import { bend, lensK, vfov } from "@/cameras/sensor";
import { gridBounds, gridWalls } from "@/lib/gridmap";
import { armTip, G, LINKS } from "@/lib/spec";
import type { GridMap } from "@/lib/types";

const grid = (rows: string[]): GridMap => ({ rev: 1, w: rows[0].length, h: rows.length, res: 0.5, x: -1, y: 2, cells: Int8Array.from(rows.toReversed().join(""), (c) => ({ "#": 100, ".": 0, "?": -1 })[c]!) }) as GridMap;

describe("rover haritası", () => {
  test("sınırlar yalnız bilinen hücreleri kapsar", () => {
    expect(gridBounds(grid(["????", "?..?", "?.#?"]))).toEqual([-0.5, 2, 0.5, 3]);
    expect(gridBounds(grid(["??", "??"]))).toBeNull();
  });
  test("komşu engellerin ortak kenarı çizilmez, düz duvar tek parça olur", () => {
    const w = gridWalls(grid([".....", ".###.", "....."]));
    expect(w.length / 4).toBe(4);
    const length = Array.from({ length: 4 }, (_, i) => Math.hypot(w[i * 4 + 2] - w[i * 4], w[i * 4 + 3] - w[i * 4 + 1]));
    expect(length.toSorted()).toEqual([0.5, 0.5, 1.5, 1.5]);
  });
});

describe("kamera", () => {
  test("dikey görüş açısı", () => {
    expect(vfov(90, 1)).toBeCloseTo(90);
    expect(vfov(90, 16 / 9)).toBeCloseTo(58.72, 1);
  });
  test("algılama çerçevesi mercek bozulmasıyla aynı yere düşer", () => {
    // Gölgelendiricinin yaptığı dönüşüm: ekrandaki nokta → bozulmamış görüntü
    const lens = (x: number, y: number, k: number) => [x, y].map((v) => (v * (1 + k * (x * x + y * y))) / (1 + k));
    const k = lensK(100, true);
    expect(k).toBeGreaterThan(0.15);
    for (const [x, y] of [[0, 0], [0.4, -0.2], [0.95, 0.5], [-1, 0.56]]) {
      const [sx, sy] = lens(x, y, k);
      const [bx, by] = bend(sx, sy, k);
      expect(bx).toBeCloseTo(x, 5);
      expect(by).toBeCloseTo(y, 5);
    }
    expect(lensK(100, false)).toBe(0);
  });
});

test("kolun ucu: düz ileri, dik yukarı ve yana", () => {
  const reach = LINKS.upper + LINKS.fore + LINKS.wrist;
  const { x, y, z } = G.arm_base;
  const near = (a: number[], b: number[]) => a.forEach((v, i) => expect(v).toBeCloseTo(b[i], 9));
  near(armTip([0, 0, 0, 0]), [x + reach, y, z + LINKS.shoulder_height]);
  near(armTip([0, 90, 0, 0]), [x, y, z + LINKS.shoulder_height + reach]);
  near(armTip([90, 0, 0, 0]), [x, y + reach, z + LINKS.shoulder_height]);
});
