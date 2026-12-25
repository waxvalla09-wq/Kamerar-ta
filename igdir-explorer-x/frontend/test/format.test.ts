import { describe, expect, test } from "vitest";
import { clock, compass, duration, fmt, pct } from "@/lib/format";
import { device } from "@/system/Sessions";

describe("sayı biçimi", () => {
  test("Türkçe ondalık virgülü ve binlik nokta", () => {
    expect(fmt(1234.567, 2)).toBe("1.234,57");
    expect(pct(0.125, 1)).toBe("%12,5");
  });
  test("olmayan değer sıfır gibi görünmez", () => {
    for (const v of [null, undefined, NaN, Infinity]) expect(fmt(v)).toBe("—");
    expect(pct(null)).toBe("—");
    expect(clock(null)).toBe("--:--:--");
  });
  test("eksi sıfır yazılmaz", () => {
    expect(fmt(-0.004, 2)).toBe("0,00");
    expect(fmt(-0.006, 2)).toBe("-0,01");
  });
  test("süre", () => {
    expect(clock(3725.9)).toBe("01:02:05");
    expect([duration(45), duration(150), duration(1800), duration(9000)]).toEqual(["45 sn", "2,5 dk", "30 dk", "2,5 sa"]);
  });
  test("pusula: doğu 90, kuzey 0, batı 270", () => {
    expect([0, Math.PI / 2, Math.PI].map(compass)).toEqual([90, 0, 270]);
  });
});

test("oturum listesinde tarayıcı adı", () => {
  const ua = (tail: string) => `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36${tail}`;
  expect(device(ua(""))).toBe("Chrome, Windows");
  expect(device(ua(" Edg/149.0"))).toBe("Edge, Windows");
  expect(device("Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605.1.15 Version/19.0 Mobile Safari/604.1")).toBe("Safari, iPhone");
  expect(device("curl/8.5.0")).toBe("curl/8.5.0");
  expect(device("")).toBe("Bilinmeyen istemci");
});
