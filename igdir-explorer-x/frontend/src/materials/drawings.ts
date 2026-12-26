import type { Draft, Tone } from "./iso";

const fins = (d: Draft, x: number, y: number, z: number, n: number, w: number, depth: number, h: number, gap: number, tone: Tone = "steel") => d.each(n, (i) => d.box(x + i * gap, y, z, w, depth, h, tone));

function servo(d: Draft, w: number, t: number, h: number, tone: Tone = "black") {
  d.box(-w * 0.17, 0, h * 0.62, w * 1.34, t, h * 0.07, tone);
  d.box(0, 0, 0, w, t, h, tone);
  d.box(0, 0, h * 0.62, w, t, h * 0.07, "dark");
  d.tube("z", w * 0.76, t / 2, h, t * 0.4, h * 0.05, "dark");
  d.tube("z", w * 0.76, t / 2, h * 1.05, t * 0.2, h * 0.08, "gold");
  d.box(w * 0.76 - t * 0.17, t / 2 - t * 0.17, h * 1.13, w * 0.02 + t * 0.34, t * 0.34, h * 0.05, "white");
  return d.wire([[0, t / 2, h * 0.14], [-w * 0.35, t * 0.6, h * 0.1], [-w * 0.6, t * 0.5, -h * 0.1]], "#a5552c", 3);
}

const coil = (d: Draft, x: number, y: number, r: number, color: string, turns: number, gap: number, width: number) =>
  d.each(turns, (i) => d.poly(Array.from({ length: 49 }, (_, k) => [x + Math.cos((k / 48) * Math.PI * 2) * r, y + Math.sin((k / 48) * Math.PI * 2) * r, i * gap]), "none", i % 1 ? "" : "rgb(190 220 242 / 0.4)", width + 1.2, true).poly(Array.from({ length: 49 }, (_, k) => [x + Math.cos((k / 48) * Math.PI * 2) * r, y + Math.sin((k / 48) * Math.PI * 2) * r, i * gap]), "none", color, width, true));

const spool = (tone: Tone) => (d: Draft) => d.tube("y", 0, 0, 0, 100, 6, "dark").tube("y", 0, 6, 0, 86, 52, tone).tube("y", 0, 58, 0, 100, 6, "dark", 27).tube("y", 0, 64, 0, 40, 1, "steel", 27);

const screw = (d: Draft, x: number, y: number, r: number, len: number) => d.tube("z", x, y, 0, r, len, "steel").each(Math.floor(len / 3), (i) => d.tube("z", x, y, i * 3, r * 1.08, 1.2, "white")).tube("z", x, y, len, r * 1.8, r * 1.8, "steel", r * 0.75, 40).tube("z", x, y, len + r * 1.8, r * 0.8, 0.1, "black", 0, 6);

/** Kalem kimliği → çizim. Ölçüler yaklaşık gerçek boyutlardır (mm). */
export const DRAWINGS: Record<string, (d: Draft) => unknown> = {
  ana_bilgisayar: (d) => d.board(85, 56).pins(8, 1.5, 20).box(28, 20, 1.6, 17, 17, 2.4, "white").box(50, 22, 1.6, 12, 14, 1.4, "black").box(12, 22, 1.6, 9, 9, 1.2, "black").box(48, 40, 1.6, 3, 14, 3, "white").box(55, 40, 1.6, 3, 14, 3, "white").box(8, 49, 1.6, 9, 8, 3.2, "white").box(22, 50, 1.6, 7, 7, 3, "white").box(34, 50, 1.6, 7, 7, 3, "white").box(66, 1, 1.6, 21, 16, 14, "white").box(66, 19, 1.6, 21, 16, 15.5, "white").box(66, 37, 1.6, 21, 16, 15.5, "white").box(87, 21, 4, 0.4, 12, 4, "blue").box(87, 21, 11, 0.4, 12, 4, "blue").box(87, 39, 4, 0.4, 12, 4, "black").box(87, 39, 11, 0.4, 12, 4, "black").box(87, 3, 4, 0.4, 12, 9, "black"),
  sogutucu: (d) => fins(d.box(0, 0, 0, 62, 46, 4), 2, 2, 4, 12, 1.6, 42, 11, 5.1).box(20, 4, 15, 38, 38, 2, "black").tube("z", 39, 23, 17, 17, 1, "dark").tube("z", 39, 23, 18, 6, 1.5, "black").wire([[20, 40, 16], [4, 50, 14], [-10, 54, 4]], "#c9d6e0", 2.4),
  depolama: (d) => d.box(0, 0, 0, 24, 32, 2.1, "black").box(3, 3, 2.1, 18, 20, 0.2, "steel").box(34, 12, 0, 11, 15, 1, "black").each(7, (i) => d.box(35 + i * 1.4, 12.6, 1, 0.9, 3, 0.1, "gold")).box(35.5, 18, 1, 8, 7, 0.1, "red"),
  mikrodenetleyici: (d) => d.board(63, 26, "black", 0).pins(2, 0.4, 22).box(3, 5, 1.6, 6, 16, 0.4, "dark").box(9, 4, 1.6, 20, 18, 3.2, "white").box(38, 10, 1.6, 6, 6, 1.2, "black").box(34, 5, 1.6, 4, 4, 2, "gold").box(56, 3, 1.6, 8, 8, 3.2, "white").box(56, 15, 1.6, 8, 8, 3.2, "white").pins(2, 23.4, 22),
  seviye_cevirici: (d) => d.board(16, 14, "red", 0).pins(1, 0.4, 6).each(4, (i) => d.box(2.6 + i * 3, 5.2, 1.6, 1.8, 2.6, 1, "black")).pins(1, 11.4, 6),
  guc_adaptoru: (d) => d.box(-14, 13, 21, 14, 3, 3, "steel").box(-14, 27, 21, 14, 3, 3, "steel").box(0, 0, 0, 48, 43, 34, "white").box(48, 10, 8, 0.4, 22, 16, "steel").wire([[48, 22, 6], [66, 24, 0], [82, 6, -10], [98, 22, -16]], "#dce7ef", 3.6).box(96, 18, -20, 14, 8, 5, "black"),
  kamera_on: (d) => d.box(0, 0, 0, 38, 2, 38, "pcb").box(6, 2, 6, 26, 6, 26, "black").tube("y", 19, 8, 19, 11, 8, "dark").tube("y", 19, 16, 19, 9, 3, "black", 6.5).tube("y", 19, 16.5, 19, 5.6, 1.6, "blue", 2.4),
  kamera_stereo: (d) => d.box(0, 0, 0, 85, 2, 25, "pcb").box(36, 2, 6, 13, 3, 11, "black").each(2, (i) => d.box(5 + i * 60, 2, 5, 15, 5, 15, "black").tube("y", 12.5 + i * 60, 7, 12.5, 6.5, 6, "dark", 4.6).tube("y", 12.5 + i * 60, 10, 12.5, 4.2, 2, "blue", 1.8)),
  kamera_kol: (d) => d.box(0, 0, 0, 26, 2, 24, "pcb").box(5, 2, 4, 15, 5, 15, "black").tube("y", 12.5, 7, 11.5, 6, 5, "dark", 4.2).tube("y", 12.5, 9, 11.5, 3.8, 2, "blue", 1.6).wire([[26, 2, 6], [36, 6, 2], [44, 0, -8], [58, 8, -12]], "#131c26", 3.4).box(56, 5, -15, 13, 7, 5, "white"),
  kamera_kablosu: (d) => {
    const at = (t: number): [number, number] => [t * 120, Math.sin(t * Math.PI * 1.5) * 26];
    d.each(24, (i) => {
      const [[x0, z0], [x1, z1]] = [at(i / 24), at((i + 1) / 24)];
      d.poly([[x0, 0, z0], [x1, 0, z1], [x1, 15, z1], [x0, 15, z0]], i % 2 ? "#a9bccb" : "#b6c8d6", "none");
    });
    d.poly([[0, 0, 0], [6, 0, 5], [6, 15, 5], [0, 15, 0]], "#e0b056").poly([[114, 0, -23], [120, 0, -26], [120, 15, -26], [114, 15, -23]], "#e0b056");
    for (const y of [0, 15]) d.poly(Array.from({ length: 25 }, (_, i) => [at(i / 24)[0], y, at(i / 24)[1]]), "none", "rgb(232 241 247 / 0.8)", 1, true);
  },
  led_far: (d) => d.box(0, 0, 0, 47, 30, 6, "white").box(8, 5, 6, 31, 20, 0.6, "yellow").wire([[0, 22, 2], [-14, 26, 0], [-26, 20, -8]], "#c0463d", 2.2).wire([[0, 26, 2], [-14, 32, 0], [-28, 27, -9]], "#10171f", 2.2),
  lidar: (d) => d.box(0, 0, 0, 56, 56, 20, "black").tube("z", 28, 28, 20, 26, 3, "dark").tube("z", 28, 28, 23, 27, 10, "black").tube("z", 28, 28, 33, 27, 8, "dark").tube("z", 28, 28, 41, 20, 0.6, "steel").box(12, 56, 6, 10, 0.5, 7, "white"),
  imu: (d) => d.board(20, 27, "blue", 2.2).pins(3, 0.4, 6).box(7, 11, 1.6, 6, 7, 1.4, "black").box(4, 20, 1.6, 4, 2, 1, "copper").box(12, 20, 1.6, 4, 2, 1, "copper"),
  gnss: (d) => d.board(36, 26, "blue", 2.4).box(11, 6, 1.6, 16, 13, 2.6, "white").wire([[34, 12, 2], [46, 12, 6], [56, 30, 0], [62, 42, 0]], "#10171f", 2.6).box(54, 34, 0, 25, 25, 2, "dark").box(54, 34, 2, 25, 25, 5, "copper").box(56, 36, 7, 21, 21, 0.3, "white").tube("z", 66.5, 46.5, 7.3, 1.6, 0.4, "gold"),
  ultrasonik: (d) => d.board(41, 29, "blue", 2.6).box(8, 9, 1.6, 9, 6, 1.6, "black").box(22, 10, 1.6, 12, 9, 8, "steel").pins(12, 1, 4).wire([[40, 20, 4], [54, 20, 2], [62, 40, 0], [66, 50, 8]], "#10171f", 3).tube("y", 66, 48, 14, 9, 14, "black").tube("y", 66, 62, 14, 11.5, 5, "dark", 9).tube("y", 66, 63, 14, 8.4, 2, "steel"),
  akim_sensoru: (d) => d.board(25, 22, "blue", 2.2).pins(3, 0.4, 7).box(9, 8, 1.6, 4, 5, 1.2, "black").box(14, 14, 1.6, 8, 5, 1.4, "copper").box(3, 14, 1.6, 9, 8, 8, "cyan"),
  motor: (d) => d.tube("x", -10, 0, 0, 15, 10, "black").tube("x", 0, 0, 0, 17, 46, "steel").tube("x", 46, 0, 0, 18.5, 26, "white").tube("x", 72, 7, 0, 6, 5, "white").tube("x", 77, 7, 0, 3, 15, "steel").wire([[-8, 4, -12], [-22, 6, -16], [-34, -4, -26]], "#c0463d", 2).wire([[-8, 8, -10], [-24, 12, -14], [-36, 4, -24]], "#dfe9f0", 2),
  motor_braketi: (d) => d.box(0, 0, 0, 38, 32, 3).box(0, 0, 3, 3, 32, 36).tube("x", 3, 16, 22, 11, 0.2, "dark", 7).each(4, (i) => d.tube("z", 12 + (i % 2) * 17, 8 + Math.floor(i / 2) * 16, 3, 2, 0.1, "black")),
  motor_surucu: (d) => d.board(66, 51, "pcb", 3).pins(8, 1, 10).pins(38, 1, 8).each(2, (i) => d.box(14 + i * 26, 14, 1.6, 13, 14, 3, "black").tube("z", 21 + i * 26, 34, 1.6, 5, 11, "dark")).each(3, (i) => d.box(8 + i * 17, 41, 1.6, 15, 10, 11, "blue").tube("z", 12 + i * 17, 46, 12.6, 1.8, 0.2, "steel").tube("z", 19 + i * 17, 46, 12.6, 1.8, 0.2, "steel")),
  teker: (d) => {
    d.tube("y", 0, 0, 0, 100, 105, "black", 74, 52);
    d.each(26, (i) => {
      const a = (i / 26) * Math.PI * 2;
      const [c, s] = [Math.cos(a), Math.sin(a)];
      if (c + s * -0.6 < -0.25) return;
      d.poly([[c * 100, 6, s * 100], [c * 106, 6, s * 106], [c * 106, 99, s * 106], [c * 100, 99, s * 100]], "#33475b");
    });
    d.tube("y", 0, 92, 0, 74, 4, "dark", 66).each(6, (i) => {
      const a = (i / 6) * Math.PI * 2 + 0.3;
      const [c, s] = [Math.cos(a), Math.sin(a)];
      d.poly([[c * 14 - s * 8, 96, s * 14 + c * 8], [c * 68 - s * 5, 100, s * 68 + c * 5], [c * 68 + s * 5, 100, s * 68 - c * 5], [c * 14 + s * 8, 96, s * 14 - c * 8]], "#7f96ab");
    }).tube("y", 0, 92, 0, 18, 12, "white", 6);
  },
  gobek: (d) => d.tube("y", 0, 0, 0, 15, 5, "white").each(4, (i) => d.tube("y", Math.cos(i * 1.571 + 0.78) * 10.5, 5, Math.sin(i * 1.571 + 0.78) * 10.5, 2, 0.1, "black")).tube("y", 0, 5, 0, 7, 22, "gold", 3, 6),
  rulman: (d) => {
    const shape: [number, number][] = [[0, 32], [14, 24], [17, 0], [14, -24], [0, -32], [-14, -24], [-17, 0], [-14, 24]];
    d.poly(shape.map(([a, b]) => [b, 0, a]), "#27384a").poly(shape.map(([a, b]) => [b, 6, a]), "#4b6277");
    for (const s of [-1, 1]) d.tube("y", s * 24, 6, 0, 3, 0.1, "black");
    d.tube("y", 0, 6, 0, 15, 8, "steel").tube("y", 0, 14, 0, 11, 3, "white", 6);
  },
  rulman_608: (d) => d.tube("y", 0, 0, 0, 11, 7, "white").tube("y", 0, 7, 0, 9.2, 0.1, "steel").tube("y", 0, 7, 0, 6, 0.2, "white", 4),
  mil: (d) => d.tube("x", 0, 0, 0, 6, 150, "white").tube("x", 0, 26, -14, 6, 88, "white"),
  profil_kol: (d) => d.box(0, 0, 0, 170, 20, 20, "steel").poly([[170, 2, 2], [170, 18, 2], [170, 18, 18], [170, 2, 18]], "#060b11").poly([[170, 2, 2], [170, 18, 2], [170, 18, 18], [170, 2, 18]], "rgb(63 224 207 / 0.06)").each(3, (i) => d.tube("z", 20 + i * 55, 10, 20, 3, 0.1, "black")),
  servo_buyuk: (d) => servo(d, 65, 30, 48),
  servo_orta: (d) => servo(d, 40, 20, 38, "dark"),
  servo_kucuk: (d) => servo(d, 23, 12, 24, "blue"),
  servo_surucu: (d) => d.board(62, 26, "blue", 2.4).box(26, 7, 1.6, 9, 6, 1.2, "black").box(26, 0, 1.6, 10, 7, 8, "cyan").tube("z", 47, 8, 1.6, 4, 10, "dark").each(16, (i) => d.box(4 + i * 3.4, 16, 1.6, 2.4, 7.6, 2.4, i % 4 ? "black" : "dark").each(3, (k) => d.box(4.9 + i * 3.4, 17 + k * 2.54, 4, 0.7, 0.7, 5, "gold"))),
  servo_braketi: (d) => d.box(0, 0, 0, 58, 25, 2).box(0, 0, 2, 2, 25, 46).tube("x", 2, 12.5, 34, 6, 0.1, "black").box(56, 0, 2, 2, 25, 46).tube("x", 58, 12.5, 34, 6, 0.1, "black").each(4, (i) => d.tube("x", 58, 12.5 + Math.cos(i * 1.57) * 9, 34 + Math.sin(i * 1.57) * 9, 1.4, 0.1, "black")).each(2, (i) => d.tube("z", 18 + i * 20, 12.5, 2, 3, 0.1, "black")),
  tutucu: (d) => {
    d.box(-14, 0, -46, 28, 14, 30, "black").tube("z", 0, 7, -16, 7, 4, "gold");
    for (const s of [-1, 1]) {
      const f = (pts: [number, number][], y: number) => pts.map(([x, z]) => [s * x, y, z] as [number, number, number]);
      const out: [number, number][] = [[6, -8], [34, 14], [32, 58], [20, 74], [16, 70], [24, 54], [24, 20], [4, 2]];
      d.poly(f(out, 0), "#27384a").poly(f(out, 12), "#56708a");
      d.tube("y", s * 10, 12, -2, 3, 1, "gold").tube("y", s * 28, 12, 18, 3, 1, "gold");
    }
  },
  matkap_motoru: (d) => d.tube("x", 0, 0, 0, 6, 15, "steel").box(15, -6, -5, 9, 12, 10, "gold").tube("x", 24, 0, 0, 1.6, 8, "white").tube("x", 32, 0, 0, 3.6, 8, "dark").each(9, (i) => d.tube("x", 40 + i * 4, 0, 0, 2.6 - (i > 7 ? 1.2 : 0), 2.6, "white").tube("x", 42.6 + i * 4, 0, 0, 1.6, 1.4, "steel")),
  numune_tupu: (d) => d.each(3, (i) => d.tube("z", i * 42, -i * 42, 0, 17, 40, i === 1 ? "copper" : "steel").tube("z", i * 42, -i * 42, 40, 18.5, 7, i === 1 ? "cyan" : "white")),
  batarya: (d) => d.wire([[0, 20, 24], [-16, 14, 30], [-34, 26, 24], [-46, 22, 10]], "#c0463d", 4).wire([[0, 32, 24], [-18, 30, 28], [-38, 38, 20], [-50, 32, 6]], "#10171f", 4).box(0, 0, 0, 140, 50, 40, "dark").box(14, 0.5, 40, 110, 49, 0.3, "cyan").box(24, 8, 40.4, 60, 10, 0.2, "black").box(24, 24, 40.4, 40, 6, 0.2, "black").box(30, 50, 9, 90, 0.3, 22, "cyan").box(-58, 20, 0, 14, 16, 8, "yellow"),
  bms: (d) => d.board(60, 42, "pcb", 2.4).each(6, (i) => d.box(6 + i * 8.4, 6, 1.6, 6, 7, 1.8, "black")).each(6, (i) => d.box(6 + i * 8.4, 17, 1.6, 6, 7, 1.8, "black")).each(5, (i) => d.box(5 + i * 11, 33, 1.6, 8, 7, 0.3, "gold")).box(22, 27, 1.6, 8, 4, 1, "copper"),
  sarj_aleti: (d) => d.box(0, 0, 0, 130, 88, 34, "blue").box(14, 14, 34, 62, 26, 0.6, "black").box(17, 17, 34.6, 56, 20, 0.2, "cyan").each(4, (i) => d.box(14 + i * 17, 56, 34, 13, 12, 2, i ? "dark" : "red")).box(130, 14, 10, 0.4, 40, 12, "black").tube("x", 130, 64, 16, 3, 2, "red", 1.6).tube("x", 130, 74, 16, 3, 2, "black", 1.6),
  pil_alarmi: (d) => d.each(9, (i) => d.box(8 + i * 2.6, 4, -7, 0.8, 0.8, 7, "gold")).box(0, 0, 0, 40, 11, 25, "black").box(4, 11, 13, 32, 0.4, 9, "dark").each(3, (i) => d.box(7 + i * 9, 11.4, 15, 1.4, 0.3, 5.4, "red").box(7 + i * 9, 11.4, 15, 5, 0.3, 1.2, "red").box(11 + i * 9, 11.4, 15, 1.4, 0.3, 5.4, "red")).each(2, (i) => d.tube("y", 11 + i * 18, 11, 6.5, 5, 4, "dark", 1.2)),
  sigorta: (d) => d.wire([[0, 9, 14], [-18, 6, 16], [-34, 20, 6], [-52, 16, 0]], "#c0463d", 3.4).wire([[42, 9, 14], [60, 12, 14], [76, 0, 4], [94, 6, -2]], "#c0463d", 3.4).box(0, 0, 0, 42, 18, 26, "black").box(6, 3, 26, 30, 12, 5, "dark").box(11, 6, 31, 20, 6, 9, "copper"),
  sigorta_seti: (d) => {
    const tones: Tone[] = ["copper", "red", "blue", "yellow", "white", "pcb"];
    d.box(0, 0, 0, 110, 66, 3, "steel");
    d.each(12, (i) => {
      const [x, y] = [7 + (i % 6) * 17, 6 + Math.floor(i / 6) * 30];
      d.box(x, y, 3, 13, 22, 1, "dark").box(x + 1.5, y + 3, 4, 10, 4, 9, tones[i % 6]).box(x + 1.5, y + 12, 4, 10, 4, 9, tones[i % 6]);
    });
  },
  dagitim: (d) => {
    const tones: Tone[] = ["blue", "blue", "blue", "red", "orange", "copper"];
    d.box(0, 0, 0, 100, 62, 12, "black").box(4, 4, 12, 92, 8, 4, "gold");
    d.each(6, (i) => d.tube("z", 11 + i * 15.6, 8, 16, 3, 3, "steel"));
    d.each(6, (i) => d.box(5 + i * 15.6, 17, 12, 12, 26, 3, "dark").box(6.5 + i * 15.6, 25, 15, 9, 9, 11, tones[i]));
    d.each(6, (i) => d.tube("z", 11 + i * 15.6, 53, 12, 4.4, 3, "white").tube("z", 11 + i * 15.6, 53, 15, 2.4, 1.2, "steel"));
  },
  role: (d) => d.each(4, (i) => d.box(5 + (i % 2) * 14, 6 + Math.floor(i / 2) * 13, -9, 6, 1.2, 9, "gold")).box(0, 0, 0, 28, 28, 25, "black").box(4, 28, 5, 20, 0.3, 14, "steel").box(28, 11, 8, 6, 6, 10, "dark"),
  acil_stop: (d) => d.box(-13, -13, -42, 26, 26, 24, "black").tube("z", 0, 0, -18, 11, 18, "dark").tube("z", 0, 0, 0, 27, 4, "yellow").tube("z", 0, 0, 4, 12, 10, "steel").tube("z", 0, 0, 14, 20, 9, "red").tube("z", 0, 0, 23, 16, 3, "red").tube("z", 0, 0, 26, 9, 0.2, "white"),
  dcdc_5v: (d) => d.board(28, 26, "pcb", 2).box(8, 8, 1.6, 11, 11, 6, "steel").box(20, 9, 1.6, 4, 5, 1.2, "black").tube("z", 5, 14, 1.6, 3, 6, "white").each(2, (i) => d.box(3 + i * 13, 20, 1.6, 8, 5, 5, "blue")),
  dcdc_6v: (d) => fins(d.board(64, 47, "blue", 2.6), 9, 5, 1.6, 6, 1.6, 15, 17, 3.2).box(9, 5, 1.6, 18, 2, 17, "steel").each(6, (i) => d.box(37 + i * 3.2, 5, 1.6, 1.6, 15, 17)).tube("z", 32, 31, 1.6, 10, 9, "yellow", 5).tube("z", 13, 34, 1.6, 6, 16, "dark").tube("z", 51, 34, 1.6, 6, 16, "dark"),
  usb_hub: (d) => d.box(0, 0, 0, 120, 42, 20, "black").each(4, (i) => d.box(12 + i * 26, 42, 6, 15, 0.4, 7, "blue").box(14 + i * 26, 42.4, 10, 11, 0.3, 1.6, "white")).box(104, 14, 20, 6, 6, 1, "cyan").wire([[0, 20, 10], [-18, 22, 4], [-30, 38, -8]], "#10171f", 4),
  profil_2020: (d) => {
    d.box(0, 0, 0, 180, 20, 20, "steel").box(0, 20, 7, 180, 0.2, 6, "black").box(0, 7, 20, 180, 6, 0.2, "black");
    const e = (y: number, z: number, w: number, h: number) => d.poly([[180, y, z], [180, y + w, z], [180, y + w, z + h], [180, y, z + h]], "#060b11", "rgb(190 220 242 / 0.35)");
    e(7, 14.5, 6, 5.5), e(5, 13, 10, 1.8), e(7, 0, 6, 5.5), e(5, 5.2, 10, 1.8), e(0, 7, 5.5, 6), e(5.2, 5, 1.8, 10), e(14.5, 7, 5.5, 6), e(13, 5, 1.8, 10);
    d.tube("x", 180, 10, 10, 2.1, 0.1, "black");
  },
  kose_baglanti: (d) => d.box(0, 0, 0, 28, 20, 3).box(0, 0, 3, 3, 20, 25).poly([[3, 1, 3], [24, 1, 3], [3, 1, 24]], "#3b5064").poly([[3, 19, 3], [24, 19, 3], [3, 19, 24]], "#56708a").tube("z", 15, 10, 3, 3.2, 0.1, "black").tube("x", 3, 10, 15, 3.2, 0.1, "black"),
  t_somun: (d) => d.each(3, (i) => d.box(i * 22, -i * 6, 0, 10, 16, 3, "white").box(i * 22 + 2.5, -i * 6, 3, 5, 16, 3, "white").tube("z", i * 22 + 5, 8 - i * 6, 6, 2.2, 0.1, "black")),
  levha: (d) => d.box(0, 0, 0, 180, 128, 3, "white").each(35, (i) => d.tube("z", 16 + (i % 7) * 25, 14 + Math.floor(i / 7) * 25, 3, 2.6, 0.1, "black")),
  filament: spool("cyan"),
  filament_tpu: spool("orange"),
  karbon_boru: (d) => d.tube("x", 0, 0, 0, 15, 190, "black", 13).each(16, (i) => d.poly([[i * 12, 15, 0], [i * 12 + 8, 10.6, 10.6], [i * 12 + 12, 0, 15]], "none", "rgb(190 220 242 / 0.22)", 1, true)),
  vida_seti: (d) => {
    screw(d, 0, 0, 2, 24), screw(d, 15, -8, 2.5, 30), screw(d, 30, -14, 3, 20);
    d.tube("z", 6, 18, 0, 5, 4, "white", 2.4, 6).tube("z", 24, 10, 0, 6, 1.2, "white", 2.8);
  },
  kablo_ana: (d) => coil(coil(d, 0, 0, 34, "#c0463d", 5, 5, 5), 54, -54, 34, "#141c25", 5, 5, 5),
  kablo_silikon: (d) => coil(coil(d, 0, 0, 34, "#c0463d", 6, 3.4, 3.2), 54, -54, 34, "#141c25", 6, 3.4, 3.2),
  konnektor_guc: (d) => d.box(0, 0, 0, 16, 16, 8, "yellow").each(2, (i) => d.tube("x", 16, 4.5 + i * 7, 4, 1.8, 5, "gold")).box(34, 0, 0, 16, 16, 8, "yellow").each(2, (i) => d.tube("x", 50, 4.5 + i * 7, 4, 2, 0.1, "black")).wire([[0, 4.5, 4], [-14, 4, 4], [-26, 12, 0]], "#c0463d", 4).wire([[0, 11.5, 4], [-14, 12, 4], [-28, 20, 0]], "#10171f", 4),
  konnektor_sinyal: (d) => d.box(0, 0, 0, 13, 6, 10, "white").each(4, (i) => d.box(1.8 + i * 2.6, 2.4, 10, 0.8, 0.8, 5, "gold")).box(20, -4, 0, 15, 6, 10, "white").each(5, (i) => d.box(21.4 + i * 2.6, 2, 3, 1.4, 0.2, 5, "dark")).each(4, (i) => d.wire([[2.2 + i * 2.6, 3, 0], [2 + i * 2.6, 8, -8], [6 + i * 2.6, 16, -12]], ["#c0463d", "#10171f", "#e0b056", "#dfe9f0"][i], 2)),
  makaron: (d) => (["red", "blue", "yellow", "black", "pcb"] as Tone[]).forEach((t, i) => d.tube("x", i * 5, i * 15, 0, 6 - i * 0.6, 54, t, 4.6 - i * 0.5)),
  wifi_anten: (d) => d.box(0, 0, 0, 58, 26, 11, "black").box(58, 6.5, 2.5, 17, 13, 5, "white").tube("y", 10, 26, 6, 5, 7, "dark").box(6, 28, 8, 8, 4, 92, "black").tube("z", 40, 13, 11, 2, 0.4, "cyan"),
  telemetri: (d) => d.board(36, 21, "blue", 0).box(4, 3, 1.6, 22, 15, 3, "white").pins(2, 0.2, 7).tube("x", 36, 10.5, 4, 3, 8, "gold").tube("x", 44, 10.5, 4, 4, 6, "black").tube("z", 52, 10.5, 0, 4, 60, "black"),
  vida_m3: (d) => {
    screw(d, 0, 0, 1.5, 12), screw(d, 10, -6, 1.5, 16), screw(d, 20, -11, 1.5, 8);
    d.tube("z", 4, 11, 0, 3.1, 2.4, "white", 1.5, 6).tube("z", 14, 6, 0, 3.6, 0.6, "white", 1.7).tube("z", 24, 1, 0, 3.1, 2.4, "white", 1.5, 6);
  },
  vida_m2: (d) => {
    screw(d, 0, 0, 1, 10), screw(d, 9, -5, 1, 10), screw(d, 18, -10, 1, 10);
    d.tube("z", 3, 9, 0, 2.2, 1.6, "white", 1, 6).tube("z", 12, 4, 0, 2.2, 1.6, "white", 1, 6).tube("z", 21, 0, 0, 2.6, 0.4, "white", 1.1);
  },
  vida_m25: (d) => d.each(4, (i) => screw(d, i * 9, -i * 5, 1.25, 6)),
  oring: (d) => (["black", "red"] as Tone[]).forEach((t, i) => d.tube("z", i * 22, -i * 12, i * 0.5, 15, 2, t, 13)),
  vida_m5: (d) => {
    screw(d, 0, 0, 2.5, 8), screw(d, 15, -9, 2.5, 8), screw(d, 30, -18, 2.5, 8);
    d.box(4, 12, 0, 16, 10, 3, "steel").tube("z", 12, 17, 3, 2.6, 0.2, "black").tube("z", 34, 4, 0, 5, 1, "white", 2.7);
  },
  vida_m5_uzun: (d) => {
    screw(d, 0, 0, 2.5, 20), screw(d, 16, -9, 2.5, 20);
    d.tube("z", 6, 18, 0, 4.6, 4, "white", 2.5, 6).tube("z", 22, 9, 0, 4.6, 4, "white", 2.5, 6).tube("z", 36, 1, 0, 5, 1, "white", 2.7);
  },
  vida_m6: (d) => {
    screw(d, 0, 0, 3, 20), screw(d, 19, -11, 3, 20);
    d.tube("z", 6, 21, 0, 5.8, 5, "white", 3, 6).tube("z", 24, 11, 0, 5.8, 5, "white", 3, 6).tube("z", 40, 0, 0, 6.2, 1.2, "white", 3.2);
  },
  mil_tutucu: (d) => d.box(-23.5, 0, 4, 47, 7, 14, "white").tube("y", 0, 0, 11, 14, 13, "white", 6).box(-0.8, 0, 24.6, 1.6, 13.2, 3, "black").each(2, (i) => d.tube("y", -18 + i * 36, 7, 11, 2.8, 0.2, "black")),
  mafsal_erkek: (d) => d.tube("x", 0, 0, 0, 3, 26, "steel").each(8, (i) => d.tube("x", 3 + i * 2.6, 0, 0, 3.2, 1, "white")).tube("x", 26, 0, 0, 5, 4, "white").tube("y", 38, -3.4, 0, 9, 6.8, "white").tube("y", 38, -4.5, 0, 6.6, 9, "gold", 3),
  mafsal_disi: (d) => d.tube("x", 0, 0, 0, 6.4, 7, "white", 3, 6).tube("x", 7, 0, 0, 5.2, 15, "white").tube("y", 30, -3.4, 0, 9, 6.8, "white").tube("y", 30, -4.5, 0, 6.6, 9, "gold", 3).poly([[0, -2.6, 0], [0, 0, 2.6], [0, 2.6, 0], [0, 0, -2.6]], "#060b11"),
  vida_m8: (d) => {
    screw(d, 0, 0, 4, 60);
    d.tube("z", 26, -14, 0, 7.6, 7, "white", 4, 6).tube("z", 26, 14, 0, 8, 1.6, "white", 4.3);
  },
  batarya_kayisi: (d) => {
    for (const y of [0, 34]) {
      d.box(0, y, 0, 3, 20, 58, "black").box(3, y, 0, 70, 20, 3, "black").box(70, y, 3, 3, 20, 55, "black").box(0, y, 58, 73, 20, 3, "black").box(16, y, 61, 40, 20, 2, "dark").box(48, y - 2, 60, 5, 24, 5, "white");
    }
  },
  kablo_rakoru: (d) => d.tube("z", 0, 0, 0, 14, 11, "black").each(4, (i) => d.tube("z", 0, 0, 2 + i * 2.4, 14.4, 0.8, "dark")).tube("z", 0, 0, 11, 18.5, 7, "black", 0, 6).tube("z", 0, 0, 18, 15, 5, "dark").tube("z", 0, 0, 23, 16.8, 13, "black", 9, 6).tube("z", 44, -10, 0, 18.5, 6, "black", 14, 6),
  kablo_kilifi: (d) => coil(d, 0, 0, 34, "#1c2834", 5, 8.4, 7.4),
  aralayici_pi: (d) => d.each(2, (i) => d.tube("z", i * 13, -i * 6, 0, 1.25, 6, "dark").tube("z", i * 13, -i * 6, 6, 2.9, 11, "dark", 1.25, 6)).each(2, (i) => d.tube("z", 6 + i * 12, 9 - i * 5, 0, 2.9, 2, "dark", 1.3, 6)),
  aralayici: (d) => d.each(4, (i) => d.tube("z", i * 11, -i * 5, 0, 1.4, 6, "gold").tube("z", i * 11, -i * 5, 6, 3, 8 + i * 5, "gold", 1.4, 6)),
  sabitleyici: (d) => d.tube("z", 0, 0, 0, 11, 44, "red").tube("z", 0, 0, 44, 8, 4, "red").tube("z", 0, 0, 48, 6.5, 6, "dark").tube("z", 0, 0, 54, 3.4, 16, "white").tube("z", 0, 0, 70, 1.4, 6, "white").poly([[11.1, -4, 12], [11.1, 4, 12], [11.1, 4, 34], [11.1, -4, 34]], "#d5e2ec"),
  kablo_motor: (d) => coil(coil(d, 0, 0, 32, "#c0463d", 7, 2.7, 2.4), 50, -50, 32, "#141c25", 7, 2.7, 2.4),
  kablo_sinyal: (d) => (["#e0b056", "#3a63ab", "#dfe9f0"] as const).forEach((color, i) => coil(d, i * 34, -i * 34, 22, color, 9, 1.9, 1.7)),
  usb_kablo: (d) => d.box(0, 0, 0, 20, 12, 4.5, "white").box(-14, -1, -1.2, 14, 14, 7, "black").wire([[-14, 6, 2], [-34, 10, 0], [-40, 34, -4], [-14, 50, -4], [10, 44, 0]], "#1a2531", 3.6).box(10, 39, -1, 14, 11, 6, "black").box(24, 41, 0.6, 7, 8.3, 2.6, "steel"),
  plaket: (d) => d.board(90, 70, "pcb", 2.6).each(18 * 13, (i) => d.poly(Array.from({ length: 8 }, (_, k): [number, number, number] => [7 + (i % 18) * 4.5 + Math.cos((k / 8) * Math.PI * 2) * 0.9, 7 + Math.floor(i / 18) * 4.7 + Math.sin((k / 8) * Math.PI * 2) * 0.9, 1.6]), "#060b11", "rgb(224 176 86 / 0.75)", 0.6)),
  pabuc: (d) => d.each(3, (i) => d.box(4, i * 15 - 2.4, 0.6, 9, 4.8, 1, "white").tube("z", 0, i * 15, 0.6, 5, 1, "white", 2.7).tube("x", 12, i * 15, 1.2, 2.6, 11, i === 1 ? "red" : "blue", 1.6)),
  kablo_bagi: (d) => d.each(6, (i) => d.box(0, i * 7, 0, 100, 2.5, 1.1, "black").box(-5, i * 7 - 0.9, 0, 5, 4.3, 4, "black").box(-3.8, i * 7 + 0.2, 4, 2.6, 2, 0.1, "dark")),
  sont: (d) => d.box(0, 0, 0, 120, 22, 12, "black").box(6, 3, 12, 28, 16, 7, "gold").box(86, 3, 12, 28, 16, 7, "gold").each(5, (i) => d.box(34, 4 + i * 3.1, 14, 52, 1.4, 3, "copper")).each(2, (i) => d.tube("z", 14 + i * 92, 11, 19, 5, 4, "steel", 0, 6).tube("z", 28 + i * 64, 11, 19, 2.2, 3, "white")),
  diyot: (d) => d.each(3, (i) => d.wire([[-26, i * 13, 3], [0, i * 13, 3]], "#b9c8d4", 1.6).tube("x", 0, i * 13, 3, 2.7, 9, "black").tube("x", 7, i * 13, 3, 2.78, 1.2, "white").wire([[9, i * 13, 3], [35, i * 13, 3]], "#b9c8d4", 1.6)),
  yuk_anahtari: (d) => d.board(34, 17, "blue", 0).box(0, 1, 1.6, 9, 15, 10, "blue").box(25, 1, 1.6, 9, 15, 10, "blue").each(2, (i) => d.box(11.5, 1 + i * 8, 1.6, 6.5, 6.5, 2.3, "black").tube("z", 4.5, 4.7 + i * 7.6, 11.6, 1.8, 0.2, "steel").tube("z", 29.5, 4.7 + i * 7.6, 11.6, 1.8, 0.2, "steel")).box(19.5, 3, 1.6, 2.6, 4, 1, "white").pins(19, 11, 2),
  klemens: (d) => d.box(0, 0, 0, 132, 20, 7, "white").each(12, (i) => d.box(0.8 + i * 11, 1, 7, 9.4, 18, 8, "white").tube("z", 5.5 + i * 11, 5.5, 15, 2.6, 0.2, "steel").tube("z", 5.5 + i * 11, 14.5, 15, 2.6, 0.2, "steel").tube("y", 5.5 + i * 11, 19, 10.6, 2.7, 0.1, "black")),
  lipo_canta: (d) => d.box(0, 0, 0, 230, 34, 180, "white").box(0, 34, 128, 230, 5, 52, "steel").box(18, 39, 136, 194, 0.4, 6, "dark").box(78, 34.2, 48, 74, 0.6, 34, "red").wire([[70, 18, 180], [76, 18, 214], [154, 18, 214], [160, 18, 180]], "#1a2531", 7),
  anten_433: (d) => d.tube("x", 0, 0, 0, 3.4, 9, "gold", 1.6).tube("x", 9, 0, 0, 4.2, 5, "gold", 0, 6).box(14, -4.5, -4.5, 9, 9, 9, "black").tube("z", 18.5, 0, 4.5, 4.6, 40, "black"),
  direnc: (d) => d.each(4, (i) => d.wire([[-24, i * 12, 3], [0, i * 12, 3]], "#b9c8d4", 1.4).tube("x", 0, i * 12, 3, 2.6, 13, "white").tube("x", 2.2, i * 12, 3, 2.7, 1.4, "red").tube("x", 5, i * 12, 3, 2.7, 1.4, "black").tube("x", 7.8, i * 12, 3, 2.7, 1.4, (["red", "orange", "yellow", "blue"] as Tone[])[i]).tube("x", 10.6, i * 12, 3, 2.7, 1.2, "gold").wire([[13, i * 12, 3], [37, i * 12, 3]], "#b9c8d4", 1.4)),
  header_disi: (d) => d.each(2, (k) => d.each(16, (i) => d.wire([[1.3 + i * 2.54, 1.3 + k * 12, 0], [1.3 + i * 2.54, 1.3 + k * 12, -4]], "#e0b056", 1.2)).box(0, k * 12, 0, 41, 2.6, 8.5, "black").each(16, (i) => d.box(0.8 + i * 2.54, 0.8 + k * 12, 8.5, 1, 1, 0.1, "gold"))),
  header_pi: (d) => d.each(20, (i) => d.wire([[1.3 + i * 2.54, 4.4, 0], [1.3 + i * 2.54, 4.4, -4]], "#e0b056", 1.2)).box(0, 0, 0, 51, 5.2, 8.5, "black").each(40, (i) => d.box(0.8 + Math.floor(i / 2) * 2.54, 0.8 + (i % 2) * 2.54, 8.5, 1, 1, 0.1, "gold")),
  usb_uzatma: (d) => d.box(0, 0, 0, 24, 15, 7.5, "black").box(24, 1.6, 1.4, 12, 12, 4.6, "steel").wire([[0, 7.5, 3.6], [-26, 10, 0], [-40, 40, -4], [-16, 66, -4], [6, 62, 0]], "#1a2531", 4).box(4, 53, -2, 28, 18, 9.5, "black").box(32, 55.4, 0.2, 0.3, 13.2, 5.2, "steel"),
  usb3_kablo: (d) => d.box(0, 0, 0, 20, 12, 4.5, "black").box(20, 1.8, 0.9, 7, 8.4, 2.6, "steel").wire([[0, 6, 2.4], [-22, 8, 0], [-38, 34, -4], [-14, 58, -4], [6, 54, 0]], "#1a2531", 4.4).box(4, 46, -2, 24, 15, 7.5, "black").box(28, 47.6, -0.6, 12, 12, 4.6, "steel").box(30, 49.6, 1, 8, 8, 0.8, "blue"),
  usb_mikro: (d) => d.box(0, 0, 0, 22, 14, 8, "black").box(22, 1, 1.8, 13, 12, 4.5, "white").wire([[0, 7, 4], [-22, 9, 0], [-32, 28, -4], [-14, 46, -4], [6, 44, 0]], "#1a2531", 3.4).box(6, 39, -2, 15, 10, 6.5, "black").box(21, 41, -0.4, 5.5, 6.6, 1.9, "steel"),
  usb_ttl: (d) => d.box(0, 1.6, -1.6, 14, 12, 4.6, "steel").box(14, 0, 0, 32, 15.2, 1.6, "blue").box(24, 5, 1.6, 6, 6, 1, "black").box(17, 6, 1.6, 2.6, 2, 1, "white").each(2, (i) => d.box(35, 2.5 + i * 8, 1.6, 2.2, 1.4, 0.8, "gold")).box(43, 0, 1.6, 3, 15.2, 2.5, "black").each(6, (i) => d.box(46, 0.9 + i * 2.54, 2.5, 7, 0.7, 0.7, "gold")),
  dc_jak: (d) => d.wire([[-1, 3.5, 5], [-14, 3, 5], [-26, 10, 0]], "#c0463d", 3).wire([[-1, 10.5, 5], [-14, 11, 5], [-28, 18, 0]], "#10171f", 3).box(0, 0, 0, 14, 14, 11, "black").each(2, (i) => d.tube("z", 6, 3.6 + i * 6.8, 11, 2.2, 0.4, "steel")).tube("x", 14, 7, 5.5, 5, 7, "black").tube("x", 21, 7, 5.5, 2.75, 10, "steel", 1.25),
};
