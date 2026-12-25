import * as THREE from "three";
import { G, LINKS, PIVOT_Z, WHEEL_R, WHEEL_W } from "@/lib/spec";
import { at, box, cyl, extrusion, hole, lathe, limb, Mesher, type PartMesh, plate, poly, ring, rrect, sphere, tube, withDetail } from "./mesher";

/** Rover'ın bütün parçaları. Her işlev, parçanın bağlı olduğu eklem ekseninde (metre) ağ üretir. */

const PI = Math.PI;
const TOP = G.body.bottom + G.body.height; // güverte üst yüzü
export const ROCKER_Y = 0.2065;
export const BOGIE_Y = 0.2415;
export const WHEEL_Y = G.track / 2;

// ------------------------------------------------------------------ gövde

const { x: CX, y: CY, low: LOW, high: HIGH, plate: PLATE, profile: PROFILE } = G.chassis;
/** SHF12 mil tutucu. y: oturduğu yüz, s: gövdesinin baktığı yön */
function shaftClamp(m: Mesher, x: number, y: number, z: number, s: 1 | -1, turn = 0) {
  m.within(at(x, y, z, 0, turn), () => {
    m.add("alu", plate(limb([{ p: [-0.018, 0], w: 0.0062 }, { p: [0, 0], w: 0.014 }, { p: [0.018, 0], w: 0.0062 }], [], 24), 0.007), at(0, s * 0.0035, 0)).add("alu", ring(0.0138, 0.006, 0.013), at(0, s * 0.0065, 0));
    m.add("black", box(0.0016, 0.0132, 0.009, 0.0002, 1), at(0, s * 0.0066, 0.0102));
    m.both((k) => m.bolt(k * 0.018, s * 0.007, 0, s > 0 ? "y" : "-y", 0.0028));
  });
}

function chassis(m: Mesher) {
  for (const z of [LOW, HIGH]) {
    m.both((s) => m.add("alu", extrusion(G.chassis.rail, "x"), at(0, s * CY, z)).add("alu", extrusion(G.chassis.cross, "y"), at(s * CX, 0, z)));
  }
  m.both((sx) =>
    m.both((sy) => {
      m.add("alu", extrusion(G.chassis.post, "z"), at(sx * CX, sy * CY, (LOW + HIGH) / 2));
      for (const z of [LOW + 0.016, HIGH - 0.016]) {
        m.add("graphite", box(0.018, 0.017, 0.003), at(sx * (CX - 0.019), sy * (CY - 0.002), z)).add("graphite", box(0.003, 0.017, 0.018), at(sx * (CX - 0.0115), sy * (CY - 0.002), z + (z < 0.35 ? 0.009 : -0.009)));
        m.bolt(sx * (CX - 0.021), sy * (CY - 0.002), z + 0.0015, "z", 0.0026);
      }
    }),
  );
  const base = rrect(G.chassis.rail, 2 * CY + PROFILE, 0.004);
  for (let x = -0.2; x <= 0.21; x += 0.1) for (const y of [-0.115, 0.115]) base.holes.push(rrect(0.055, 0.03, 0.01, x, y, new THREE.Path()));
  m.add("aluDark", plate(base, PLATE, { plane: "xy", bevel: 0.0008 }), at(0, 0, LOW - PROFILE / 2 - PLATE / 2));
  // Rocker ana mili dönmez: alt ve üst profile bağlı iki plakanın mil tutucularına sıkılır, rulmanlar kolun üstündedir
  m.add("steel", cyl(0.006, G.chassis.shaft), at(0, 0, PIVOT_Z));
  m.both((s) => {
    const face = CY - PROFILE / 2; // profilin iç yüzü
    const shape = rrect(0.062, HIGH - LOW + PROFILE, 0.004, 0, (LOW + HIGH) / 2);
    shape.holes.push(hole(0.0066, 0, PIVOT_Z));
    m.add("aluDark", plate(shape, PLATE, { bevel: 0.0006 }), at(0, s * (face - PLATE / 2), 0));
    shaftClamp(m, 0, s * (face - PLATE), PIVOT_Z, s > 0 ? -1 : 1);
    for (const x of [-0.02, 0.02]) for (const z of [LOW, HIGH]) m.bolt(x, s * (face - PLATE), z, s > 0 ? "-y" : "y", 0.0028);
  });
}

const SIDE: [number, number][] = [[-0.262, 0.271], [0.262, 0.271], [0.2795, 0.292], [0.2795, 0.392], [0.249, 0.4335], [-0.249, 0.4335], [-0.2795, 0.404], [-0.2795, 0.292]];

function sidePanel(m: Mesher, s: 1 | -1) {
  {
    const shape = poly(SIDE, 0.004);
    shape.holes.push(rrect(0.176, 0.084, 0.01, -0.147, 0.338, new THREE.Path()), rrect(0.112, 0.07, 0.008, 0.142, 0.338, new THREE.Path()), hole(0.0135, 0, PIVOT_Z));
    m.add("white", plate(shape, 0.0036), at(0, s * 0.1782, 0));
    const out = s > 0 ? "y" : "-y";
    // Servis kapağı: menteşe, mandal, cıvatalar
    m.add("panel", plate(rrect(0.171, 0.079, 0.008), 0.003), at(-0.147, s * 0.1772, 0.338));
    m.add("graphite", box(0.13, 0.0014, 0.0022), at(-0.147, s * 0.179, 0.361)).add("graphite", box(0.13, 0.0014, 0.0022), at(-0.147, s * 0.179, 0.315));
    m.add("graphite", box(0.026, 0.005, 0.012, 0.002), at(-0.082, s * 0.1805, 0.338)).add("accent", cyl(0.0036, 0.002), at(-0.082, s * 0.1838, 0.338));
    for (const x of [-0.226, -0.068]) for (const z of [0.304, 0.372]) m.bolt(x, s * 0.1787, z, out, 0.0024);
    // Panjurlu havalandırma
    m.add("black", box(0.112, 0.002, 0.07), at(0.142, s * 0.1745, 0.338));
    for (let i = 0; i < 7; i++) m.add("graphite", box(0.108, 0.0018, 0.0092, 0.0006), at(0.142, s * 0.1782, 0.31 + i * 0.0093, s * -0.62));
    for (const x of [0.142 - 0.03, 0.142 + 0.03]) m.add("graphite", box(0.003, 0.0042, 0.068, 0.0006), at(x, s * 0.1775, 0.338));
    // Kenar cıvataları, alt ve üst fitiller
    for (const x of [-0.235, -0.12, 0.09, 0.22]) m.bolt(x, s * 0.18, 0.282, out, 0.0027);
    m.add("graphite", box(0.494, 0.005, 0.0045, 0.0012), at(0, s * 0.1795, 0.4312)).add("graphite", box(0.5, 0.004, 0.004, 0.001), at(0, s * 0.1795, 0.2745));
    const face = new THREE.Matrix4().makeBasis(new THREE.Vector3(-s, 0, 0), new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, s, 0));
    m.add("decal", new THREE.PlaneGeometry(0.2, 0.0333), at(-0.13, s * 0.1804, 0.4055).multiply(face));
  }
}

const slope = (m: Mesher, x: number, z: number, len: number, ry: number) => m.add("white", box(0.0036, 0.3535, len, 0.001), at(x, 0, z, 0, ry));

function frontPanel(m: Mesher) {
  m.add("white", plate(rrect(0.3535, 0.102, 0.004), 0.0036, { plane: "yz" }), at(0.278, 0, 0.342));
  slope(m, 0.2635, 0.4122, 0.052, -0.634);
  slope(m, 0.27, 0.2812, 0.028, 0.695);
  // Ön yüz çerçevesi
  m.add("graphite", plate(rrect(0.27, 0.062, 0.012), 0.003, { plane: "yz" }), at(0.2803, 0, 0.326));
  m.both((s) => {
    m.bolt(0.2818, s * 0.127, 0.349, "x", 0.0024).bolt(0.2818, s * 0.127, 0.303, "x", 0.0024);
    m.add("orange", box(0.008, 0.004, 0.02, 0.001), at(0.2795, s * 0.166, 0.349));
  });
}

/** Şarj girişi, ethernet, ana şalter ve fan ızgarası */
function rearPanel(m: Mesher) {
  m.add("white", plate(rrect(0.3535, 0.114, 0.004), 0.0036, { plane: "yz" }), at(-0.278, 0, 0.348));
  slope(m, -0.2635, 0.4182, 0.043, 0.8);
  slope(m, -0.27, 0.2812, 0.028, -0.695);
  m.both((s) => m.add("red", box(0.008, 0.004, 0.02, 0.001), at(-0.2795, s * 0.166, 0.372)));
  m.within(at(-0.2805, 0, 0.35), () => {
    m.add("graphite", plate(rrect(0.13, 0.062, 0.008), 0.003, { plane: "yz" }), at(0, -0.09, 0));
    m.add("yellow", box(0.01, 0.017, 0.009, 0.002), at(-0.004, -0.128, 0.013)).add("steel", box(0.006, 0.017, 0.014, 0.001), at(-0.0035, -0.128, -0.012)).add("black", box(0.007, 0.012, 0.009, 0.001), at(-0.0045, -0.128, -0.012));
    m.add("steel", cyl(0.0095, 0.004, { axis: "x" }), at(-0.003, -0.094, 0)).add("red", box(0.012, 0.006, 0.0165, 0.002), at(-0.009, -0.094, 0));
    m.add("status", cyl(0.0032, 0.003, { axis: "x", seg: 16 }), at(-0.003, -0.07, 0.012)).add("status", cyl(0.0032, 0.003, { axis: "x", seg: 16 }), at(-0.003, -0.058, 0.012));
    m.add("aluDark", ring(0.0085, 0.006, 0.01, { axis: "x", seg: 20 }), at(-0.004, -0.064, -0.012));
    m.add("graphite", ring(0.0325, 0.0285, 0.006, { axis: "x" }), at(-0.002, 0.09, 0)).add("black", cyl(0.029, 0.002, { axis: "x" }), at(0.001, 0.09, 0));
    for (const r of [0.008, 0.015, 0.022]) m.add("steel", new THREE.TorusGeometry(r, 0.0007, 6, 36).applyMatrix4(at(0, 0, 0, 0, PI / 2)), at(-0.004, 0.09, 0));
    for (let i = 0; i < 4; i++) m.add("steel", cyl(0.0007, 0.06, { seg: 6 }), at(-0.004, 0.09, 0, (i * PI) / 4));
    for (let i = 0; i < 7; i++) m.add("black", box(0.0015, 0.0085, 0.024, 0.0005), at(0.0015, 0.09 + 0.0155 * Math.cos((i * 2 * PI) / 7), 0.0155 * Math.sin((i * 2 * PI) / 7), (i * 2 * PI) / 7 - PI / 2, 0, 0.5));
    m.boltCircle(-0.0015, 0.09, 0, 0.036, 4, "-x", 0.0024, PI / 4);
  });
}

function deck(m: Mesher) {
  m.add("deck", plate(rrect(G.chassis.rail, 0.356, 0.012), PLATE, { plane: "xy", bevel: 0.0008 }), at(0, 0, TOP - PLATE / 2));
  m.both((s) => {
    m.add("graphite", tube([[-0.217, s * 0.169, TOP - 0.002], [-0.217, s * 0.17, TOP + 0.02], [-0.202, s * 0.17, TOP + 0.026], [-0.127, s * 0.17, TOP + 0.026], [-0.112, s * 0.17, TOP + 0.02], [-0.112, s * 0.169, TOP - 0.002]], 0.0042, { seg: 48, tension: 0.3 }));
    for (const x of [-0.217, -0.112]) m.add("alu", cyl(0.0075, 0.003, { axis: "z", seg: 20 }), at(x, s * 0.169, TOP + 0.0015));
    for (const x of [-0.238, -0.09, 0.05, 0.14, 0.238]) m.bolt(x, s * CY, TOP, "z", 0.0028);
  });
  m.both((s) => m.bolt(s * CX, 0.09, TOP, "z", 0.0028).bolt(s * CX, -0.09, TOP, "z", 0.0028));
}

// ------------------------------------------------------------------ süspansiyon

type P2 = [number, number];
const { tube: TUBE, trim: TRIM, horn: HORN, differential_arm: ARM } = G.suspension;
const KNEE: P2 = [G.suspension.knee.x, G.suspension.knee.z - PIVOT_Z];
const unit = (a: P2, b: P2): [P2, number] => {
  const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
  return [[(b[0] - a[0]) / d, (b[1] - a[1]) / d], d];
};
const along = (a: P2, u: P2, t: number): P2 => [a[0] + u[0] * t, a[1] + u[1] * t];

/** İki düğüm arasındaki 20 x 20 mm kutu profil. ta, tb: düğüm merkezinden profil ucuna uzaklık */
function strut(m: Mesher, a: P2, b: P2, ta: number, tb: number, y: number, s: 1 | -1) {
  const [u, d] = unit(a, b);
  const c = along(a, u, (ta + d - tb) / 2);
  m.add("alu", box(d - ta - tb, TUBE, TUBE, 0.0014), at(c[0], y, c[1], 0, -Math.atan2(u[1], u[0])));
  for (const t of [ta + 0.009, ta + 0.023, d - tb - 0.009, d - tb - 0.023]) m.bolt(a[0] + u[0] * t, y + s * TUBE * 0.5, a[1] + u[1] * t, s > 0 ? "y" : "-y", 0.0026);
}
/** 3B baskı düğüm: profilin içine giren geçmenin dışarıda kalan gövdesi */
const node = (m: Mesher, pts: { p: P2; w: number }[], y: number, bore = 0, at0: P2 = [0, 0]) => {
  const shape = limb(pts, [], 40);
  if (bore) shape.holes.push(hole(bore, ...at0));
  m.add("graphite", plate(shape, TUBE, { bevel: 0.0016 }), at(0, y, 0));
};

/** KFL001 sınıfı flanşlı rulman. y: oturduğu yüz, s: dışa bakan yön */
function bearing(m: Mesher, x: number, y: number, z: number, s: 1 | -1, turn = 0) {
  m.within(at(x, y, z, 0, turn), () => {
    m.add("aluDark", plate(limb([{ p: [-0.024, 0], w: 0.0075 }, { p: [0, 0], w: 0.0185 }, { p: [0.024, 0], w: 0.0075 }], [], 24), 0.0055), at(0, s * 0.00275, 0)).add("aluDark", cyl(0.0165, 0.0065), at(0, s * 0.008, 0)).add("steel", ring(0.0112, 0.006, 0.0045), at(0, s * 0.0122, 0));
    m.both((k) => m.bolt(k * 0.024, s * 0.0055, 0, s > 0 ? "y" : "-y", 0.0034));
  });
}

/** Kol ucundaki 3B baskı motor yuvası: motoru sarar, redüktör yüzüne altı M3 vidayla bağlanır */
function pod(m: Mesher, hub: P2, from: P2, y: number, s: 1 | -1) {
  const [u] = unit(hub, from);
  node(m, [{ p: along(hub, u, 0.036), w: 0.0102 }, { p: along(hub, u, 0.018), w: 0.0195 }, { p: hub, w: 0.0262 }], y, 0.0192, hub);
  const face = s * (WHEEL_Y - 0.0262);
  const y0 = y + s * TUBE * 0.5;
  const len = Math.abs(face - y0);
  m.add("graphite", ring(0.0228, 0.0189, len), at(hub[0], (y0 + face) / 2, hub[1])).add("graphite", ring(0.0228, 0.0066, 0.0032), at(hub[0], face - s * 0.0016, hub[1]));
  for (let i = 0; i < 6; i++) m.add("graphite", box(0.004, len * 0.94, 0.0036, 0.0008), at(hub[0] + 0.0238 * Math.cos((i * PI) / 3), (y0 + face) / 2, hub[1] + 0.0238 * Math.sin((i * PI) / 3), 0, (-i * PI) / 3));
  m.boltCircle(hub[0], face, hub[1], 0.0155, 6, s > 0 ? "y" : "-y", 0.0016).add("accent", ring(0.0205, 0.0192, 0.0012), at(hub[0], y - s * TUBE * 0.5, hub[1]));
}

/** Kol boyunca, iç yüze bağlı motor kablosu */
function motorCable(m: Mesher, path: P2[], y: number, end: number) {
  const last = path[path.length - 1];
  m.add("cable", tube([...path.map(([x, z]) => [x, y, z] as [number, number, number]), [last[0], end, last[1] - 0.004]], 0.0027, { seg: 60, tension: 0.25 }));
}

/** Pivot eksenine göre. s: +1 sol, -1 sağ */
function rocker(m: Mesher, s: 1 | -1) {
  const y = s * ROCKER_Y;
  const hub: P2 = [G.wheel_x.front, WHEEL_R - PIVOT_Z];
  const back: P2 = [G.bogie_pivot.x, G.bogie_pivot.z - PIVOT_Z];
  const O: P2 = [0, 0];
  const [u1, d1] = unit(O, KNEE);
  const [u2] = unit(KNEE, hub);
  const [u3] = unit(O, back);
  node(m, [{ p: along(O, u1, 0.045), w: 0.0102 }, { p: along(O, u1, 0.026), w: 0.021 }, { p: O, w: 0.0345 }, { p: along(O, u3, 0.026), w: 0.021 }, { p: along(O, u3, 0.045), w: 0.0102 }], y);
  node(m, [{ p: along(KNEE, u1, -0.026), w: 0.0102 }, { p: KNEE, w: 0.0135 }, { p: along(KNEE, u2, 0.026), w: 0.0102 }], y);
  node(m, [{ p: along(back, u3, -0.034), w: 0.0102 }, { p: along(back, u3, -0.02), w: 0.0225 }, { p: back, w: 0.0345 }], y);
  strut(m, O, KNEE, TRIM.pivot, TRIM.knee, y, s);
  strut(m, KNEE, hub, TRIM.knee, TRIM.hub, y, s);
  strut(m, O, back, TRIM.pivot, TRIM.rear, y, s);
  pod(m, hub, KNEE, y, s);
  // Diferansiyel bağlantı çubuğunun tutunduğu dikme. M6 cıvata içten girer, somun dıştadır.
  m.add("graphite", plate(limb([{ p: [0, 0.012], w: 0.018 }, { p: [0, 0.06], w: 0.012 }, { p: [0, HORN], w: 0.0098 }], [[0.42, 0.84, 0.42]]), 0.012), at(0, y, 0));
  m.add("steel", cyl(0.003, 0.04), at(0, s * 0.2115, HORN)).add("steel", cyl(0.0052, 0.006), at(0, s * 0.1885, HORN)).add("steel", cyl(0.0056, 0.0052, { seg: 6 }), at(0, y + s * 0.0088, HORN));
  // Ana pivot: iki yüzde birer rulman ve mil ucu
  bearing(m, 0, y - s * 0.01, 0, s > 0 ? -1 : 1, -Math.atan2(u1[1], u1[0]));
  bearing(m, 0, y + s * 0.01, 0, s, -Math.atan2(u1[1], u1[0]));
  m.add("accent", ring(0.0142, 0.0118, 0.0012), at(0, y + s * 0.0222, 0)).add("steel", cyl(0.0062, 0.004), at(0, s * 0.2385, 0));
  // Bogie milinin yatakları
  const turn = -Math.atan2(u3[1], u3[0]);
  bearing(m, back[0], y - s * 0.01, back[1], s > 0 ? -1 : 1, turn);
  bearing(m, back[0], y + s * 0.01, back[1], s, turn);
  const yi = y - s * 0.0128;
  motorCable(m, [[0.03, 0.012], along(O, u1, d1 * 0.5), [KNEE[0] - 0.01, KNEE[1] - 0.004], along(KNEE, u2, 0.11), along(hub, u2, -0.034)], yi, s * (WHEEL_Y - 0.121));
  for (const p of [along(O, u1, d1 * 0.35), along(O, u1, d1 * 0.75), along(KNEE, u2, 0.09)]) m.add("graphite", box(0.007, 0.0065, 0.009, 0.0015), at(p[0], yi, p[1]));
}

/** Bogie pivotuna göre */
function bogie(m: Mesher, s: 1 | -1) {
  const y = s * BOGIE_Y;
  const O: P2 = [0, 0];
  const dz = WHEEL_R - G.bogie_pivot.z;
  const [f, r]: [P2, P2] = [[0.18, dz], [-0.18, dz]];
  const [uf] = unit(O, f);
  const [ur] = unit(O, r);
  node(m, [{ p: along(O, uf, 0.032), w: 0.0102 }, { p: along(O, uf, 0.012), w: 0.02 }, { p: O, w: 0.0275 }, { p: along(O, ur, 0.012), w: 0.02 }, { p: along(O, ur, 0.032), w: 0.0102 }], y);
  // Mil bogie düğümündeki tutucuya sıkılır, rocker üstündeki rulmanlarda döner
  m.add("steel", cyl(0.006, 0.09), at(0, s * 0.222, 0)).add("accent", ring(0.0132, 0.0112, 0.0012), at(0, y + s * 0.0231, 0));
  shaftClamp(m, 0, y + s * 0.01, 0, s);
  for (const [hub, u] of [[f, uf], [r, ur]] as const) {
    strut(m, O, hub, TRIM.bogie, TRIM.hub, y, s);
    pod(m, hub, O, y, s);
    const yi = y - s * 0.0128;
    motorCable(m, [along(O, u, 0.03), along(O, u, 0.1), along(hub, u, -0.034)], yi, s * (WHEEL_Y - 0.121));
    m.add("graphite", box(0.007, 0.0065, 0.009, 0.0015), at(...([along(O, u, 0.085)[0], yi, along(O, u, 0.085)[1]] as const)));
  }
}

/** Teker göbeğine göre, sol taraf (dış yön +y). Motor süspansiyon koluna sabittir. */
function motor(m: Mesher) {
  m.add("aluDark", cyl(0.0185, 0.03), at(0, -0.044, 0)).add("steel", cyl(0.0182, 0.044), at(0, -0.0815, 0)).add("black", cyl(0.0175, 0.013), at(0, -0.1105, 0));
  m.add("graphite", ring(0.0189, 0.018, 0.003), at(0, -0.0595, 0)).add("steel", cyl(0.006, 0.006), at(0, -0.027, 0)).add("steel", cyl(0.003, 0.02), at(0, -0.018, 0));
  m.add("nylon", box(0.012, 0.006, 0.006, 0.001), at(0, -0.114, 0.0165)).add("status", box(0.004, 0.0006, 0.002, 0.0002), at(0.006, -0.1172, 0.004));
}

function wheel(m: Mesher) {
  const w = WHEEL_W / 2;
  const R = WHEEL_R - 0.0075;
  // Bombeli alüminyum kabuk ve kenar dudakları
  const outer: [number, number][] = [];
  const inner: [number, number][] = [];
  for (let i = 0; i <= 12; i++) {
    const u = -1 + (2 * i) / 12;
    const r = R - 0.0018 * u * u;
    outer.push([r, u * w]);
    inner.unshift([r - 0.0026, u * (w - 0.0015)]);
  }
  m.add("aluDark", lathe([...outer, [R - 0.0095, w], [R - 0.0098, w - 0.0022], ...inner, [R - 0.0098, -w + 0.0022], [R - 0.0095, -w], outer[0]], 72, 0.7));
  // Tırnaklar: hafif dalgalı, yanal tutunma için
  const n = 26;
  const seg = 9;
  const pos: number[] = [];
  for (let k = 0; k < n; k++) {
    const a0 = (k / n) * 2 * PI;
    const sec = Array.from({ length: seg + 1 }, (_, i) => {
      const u = -1 + (2 * i) / seg;
      const r0 = R - 0.0018 * u * u - 0.0006;
      const r1 = WHEEL_R - (Math.abs(u) > 0.98 ? 0.0032 : 0) - 0.0008 * u * u;
      const a = a0 + 0.055 * Math.sin(u * PI * 0.92);
      const p = (r: number, d: number) => [r * Math.cos(a + d), u * (w - 0.0008), r * Math.sin(a + d)];
      return [p(r0, -0.031), p(r1, -0.0165), p(r1, 0.0165), p(r0, 0.031)];
    });
    const quad = (a: number[], b: number[], c: number[], d: number[]) => pos.push(...a, ...b, ...c, ...a, ...c, ...d);
    for (let i = 0; i < seg; i++) for (let j = 0; j < 3; j++) quad(sec[i][j], sec[i + 1][j], sec[i + 1][j + 1], sec[i][j + 1]);
    quad(sec[0][0], sec[0][1], sec[0][2], sec[0][3]);
    quad(sec[seg][3], sec[seg][2], sec[seg][1], sec[seg][0]);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.computeVertexNormals();
  m.add("alu", g);
  // Esnek titanyum jant kolları
  for (let k = 0; k < 6; k++) {
    const nodes = Array.from({ length: 7 }, (_, i) => {
      const t = i / 6;
      const r = 0.027 + t * (R - 0.0085 - 0.027);
      const a = 0.62 * Math.sin(t * PI * 0.5) - 0.2 * Math.sin(t * PI);
      return { p: [r * Math.cos(a), r * Math.sin(a)] as [number, number], w: 0.0024 + 0.0018 * (1 - t) + 0.0016 * t ** 6 };
    });
    m.add("titan", plate(limb(nodes, [], 26), 0.021, { bevel: 0.0007, curve: 4 }), at(0, 0.013, 0, 0, (k * PI) / 3));
  }
  m.add("alu", ring(R - 0.0024, R - 0.0085, 0.024, { seg: 60 }), at(0, 0.013, 0));
  // Göbek, bağlantı cıvataları ve kapak
  m.add("graphite", cyl(0.03, 0.026), at(0, 0.013, 0)).add("alu", cyl(0.0265, 0.005), at(0, 0.028, 0)).add("accent", ring(0.0165, 0.0125, 0.004), at(0, 0.0315, 0)).add("aluDark", cyl(0.012, 0.007), at(0, 0.032, 0)).add("steel", cyl(0.009, 0.02), at(0, -0.006, 0));
  m.boltCircle(0, 0.0305, 0, 0.0215, 6, "y", 0.0026);
}

/** Çubuk ekseninin güverteden yüksekliği ve mafsal gözlerinin merkezi */
const BAR_Z = 0.0185;
export const EYE_Z = TOP + BAR_Z - 0.011;
function differential(m: Mesher) {
  // Merkez: güverte üstündeki düşey M8 pivot. Çubuk süspansiyonla aynı kutu profildendir.
  m.add("alu", box(TUBE, G.suspension.differential, TUBE, 0.0014), at(0, 0, BAR_Z));
  m.add("graphite", cyl(0.0185, 0.0215, { axis: "z" }), at(0, 0, BAR_Z)).add("steel", ring(0.0085, 0.004, 0.0016, { axis: "z" }), at(0, 0, BAR_Z + 0.0115)).add("steel", cyl(0.0068, 0.0072, { axis: "z", seg: 6 }), at(0, 0, BAR_Z + 0.0158)).add("steel", cyl(0.004, 0.008, { axis: "z" }), at(0, 0, BAR_Z + 0.0215));
  m.both((s) => {
    m.add("graphite", plate(limb([{ p: [0, s * 0.182], w: 0.0102 }, { p: [0, s * ARM], w: 0.0098 }]), 0.012, { plane: "xy" }), at(0, 0, BAR_Z));
    m.bolt(0, s * 0.17, BAR_Z + TUBE / 2, "z", 0.0026);
    m.add("steel", cyl(0.0052, 0.006, { axis: "z" }), at(0, s * ARM, BAR_Z + 0.009)).add("steel", cyl(0.003, 0.034, { axis: "z", seg: 14 }), at(0, s * ARM, BAR_Z - 0.011)).add("steel", cyl(0.0056, 0.0052, { axis: "z", seg: 6 }), at(0, s * ARM, BAR_Z - 0.0186));
  });
}

/** Birbirine vidalanan erkek ve dişi M6 küresel mafsal. +x yönünde uzanır: baştaki göz çubuğun, sondaki göz dikmenin cıvatasındadır. */
function diffLink(m: Mesher) {
  const L = G.suspension.link;
  m.add("steel", ring(0.009, 0.0064, 0.0068, { axis: "z" })).add("aluDark", ring(0.0068, 0.003, 0.009, { axis: "z", c: 0.002 }));
  m.add("steel", cyl(0.0046, 0.009, { axis: "x", r2: 0.003 }), at(0.0125, 0, 0)).add("steel", cyl(0.003, 0.02, { axis: "x", seg: 14 }), at(0.022, 0, 0)).add("steel", cyl(0.0056, 0.0048, { axis: "x", seg: 6 }), at(0.0212, 0, 0));
  m.add("steel", cyl(0.0062, 0.0075, { axis: "x", seg: 6 }), at(0.0278, 0, 0)).add("steel", cyl(0.0052, 0.021, { axis: "x" }), at(0.0375, 0, 0));
  m.add("steel", ring(0.009, 0.0064, 0.0068), at(L, 0, 0)).add("aluDark", ring(0.0068, 0.003, 0.009, { c: 0.002 }), at(L, 0, 0));
}

const DIFF_X = G.suspension.differential_x;
const differentialBase = (m: Mesher) => m.add("aluDark", cyl(0.025, 0.007, { axis: "z" }), at(DIFF_X, 0, TOP + 0.0035)).boltCircle(DIFF_X, 0, TOP + 0.007, 0.021, 4, "z", 0.0022, PI / 4);

// ------------------------------------------------------------------ elektronik (gövde içi)

function battery(m: Mesher) {
  m.within(at(-0.15, 0, 0.305), () => {
    m.add("graphite", box(0.182, 0.084, 0.003), at(0, 0, -0.0295));
    m.both((s) => m.add("graphite", box(0.182, 0.0025, 0.018), at(0, s * 0.041, -0.021)));
    m.add("gold", box(0.168, 0.068, 0.054, 0.006, 3));
    const top = new THREE.PlaneGeometry(0.112, 0.0438);
    m.add("battery", top, at(0.004, 0, 0.0274)).add("battery", top, at(0.004, -0.0343, 0, PI / 2));
    for (const x of [-0.062, 0.068]) m.add("black", box(0.014, 0.0705, 0.0565, 0.004), at(x, 0, 0)).add("graphite", box(0.017, 0.02, 0.003, 0.001), at(x, 0, 0.029));
    m.add("red", tube([[0.084, 0.012, 0.012], [0.1, 0.016, 0.014], [0.108, 0.034, 0.018], [0.096, 0.058, 0.016]], 0.0032)).add("cable", tube([[0.084, 0.002, 0.012], [0.103, 0.006, 0.014], [0.113, 0.032, 0.018], [0.103, 0.06, 0.016]], 0.0032));
    m.add("yellow", box(0.016, 0.0165, 0.008, 0.002), at(0.098, 0.067, 0.016, 0, 0, 0.3));
    m.add("nylon", box(0.007, 0.012, 0.006, 0.001), at(0.084, -0.02, 0.016));
  });
}

function chip(m: Mesher, x: number, y: number, z: number, a: number, b: number, h = 0.0016, mat: "black" | "steel" = "black") {
  m.add(mat, box(a, b, h, 0.0003, 1), at(x, y, z + h / 2));
}
function pins(m: Mesher, x: number, y: number, z: number, n: number, rows: number, alongX: boolean) {
  const p = 0.00254;
  m.add("black", box(alongX ? n * p : rows * p, alongX ? rows * p : n * p, 0.0026, 0.0003, 1), at(x, y, z + 0.0013));
  m.add("gold", box(alongX ? n * p - 0.001 : rows * p - 0.002, alongX ? rows * p - 0.002 : n * p - 0.001, 0.005, 0.0002, 1), at(x, y, z + 0.0045));
}
function board(m: Mesher, mat: "pcbPi" | "pcbEsp" | "pcbDriver" | "pcbPower" | "pcbSensor", a: number, b: number, z = 0) {
  m.add("nylon", box(a, b, 0.0014, 0.0003, 1), at(0, 0, z)).add(mat, new THREE.PlaneGeometry(a, b), at(0, 0, z + 0.00075));
  m.both((sx) => m.both((sy) => m.add("copper", cyl(0.0022, 0.008, { axis: "z", seg: 6 }), at(sx * (a / 2 - 0.0035), sy * (b / 2 - 0.0035), z - 0.0045)).bolt(sx * (a / 2 - 0.0035), sy * (b / 2 - 0.0035), z + 0.0007, "z", 0.002)));
}

function computer(m: Mesher) {
  m.within(at(0.16, 0.085, 0.309), () => {
    board(m, "pcbPi", 0.085, 0.056);
    // Aktif soğutucu
    m.add("alu", box(0.052, 0.036, 0.0025, 0.0006), at(-0.008, 0, 0.0045));
    for (let i = 0; i < 9; i++) m.add("alu", box(0.02, 0.0012, 0.009, 0.0002, 1), at(-0.023, -0.016 + i * 0.004, 0.009));
    m.add("black", cyl(0.0125, 0.009, { axis: "z" }), at(0.0055, 0.002, 0.0095)).add("graphite", ring(0.0145, 0.0122, 0.0095, { axis: "z" }), at(0.0055, 0.002, 0.0095));
    for (let i = 0; i < 8; i++) m.add("graphite", box(0.0085, 0.0008, 0.0012, 0.0002, 1), at(0.0055 + 0.0065 * Math.cos((i * PI) / 4), 0.002 + 0.0065 * Math.sin((i * PI) / 4), 0.0142, 0, 0, (i * PI) / 4 + 0.5));
    // USB, ethernet, GPIO, güç
    for (const y of [-0.019, -0.001]) m.add("steel", box(0.0175, 0.0132, 0.0158, 0.0006, 1), at(0.0355, y, 0.0088)).add("black", box(0.001, 0.0105, 0.0052, 0.0002, 1), at(0.0445, y, 0.0052)).add("black", box(0.001, 0.0105, 0.0052, 0.0002, 1), at(0.0445, y, 0.0125));
    m.add("steel", box(0.021, 0.0158, 0.0135, 0.0006, 1), at(0.034, 0.0185, 0.0076)).add("black", box(0.001, 0.0115, 0.0085, 0.0002, 1), at(0.0447, 0.0185, 0.0076));
    pins(m, -0.0095, 0.0245, 0.0007, 20, 2, true);
    m.add("steel", box(0.009, 0.0072, 0.0032, 0.001), at(-0.031, -0.0255, 0.0024)).add("steel", box(0.0066, 0.0066, 0.003, 0.0008), at(-0.0165, -0.0255, 0.0023)).add("steel", box(0.0066, 0.0066, 0.003, 0.0008), at(-0.003, -0.0255, 0.0023));
    m.add("nylon", box(0.0025, 0.017, 0.005, 0.0004, 1), at(0.018, -0.0195, 0.003)).add("nylon", box(0.0025, 0.017, 0.005, 0.0004, 1), at(0.0225, -0.0195, 0.003));
  });
}

function controllers(m: Mesher) {
  for (const [x, y] of [[0.035, 0.115], [0.035, 0.072]] as const)
    m.within(at(x, y, 0.304), () => {
      board(m, "pcbEsp", 0.058, 0.0285);
      chip(m, -0.0155, 0, 0.0008, 0.0175, 0.018, 0.0028, "steel");
      m.add("black", box(0.0062, 0.018, 0.0008, 0.0002, 1), at(-0.0265, 0, 0.0012));
      m.add("steel", box(0.0075, 0.009, 0.003, 0.0008), at(0.0265, 0, 0.0022));
      chip(m, 0.0065, 0.002, 0.0008, 0.005, 0.005);
      m.both((s) => pins(m, 0, s * 0.0127, 0.0007, 19, 1, true));
      m.add("status", box(0.002, 0.001, 0.0008, 0.0002, 1), at(0.0145, 0.006, 0.0012));
    });
}

function drivers(m: Mesher) {
  for (const x of [0.0, 0.068, 0.136])
    m.within(at(x, -0.093, 0.306, 0, 0, PI / 2), () => {
      board(m, "pcbDriver", 0.0845, 0.062);
      m.add("sleeve", box(0.011, 0.05, 0.0135, 0.0008), at(-0.0345, 0, 0.0076));
      for (let i = 0; i < 6; i++) m.add("steel", cyl(0.0021, 0.001, { axis: "z", seg: 12 }), at(-0.0345, -0.0205 + i * 0.0082, 0.0148)).add("black", box(0.0012, 0.0054, 0.0058, 0.0002, 1), at(-0.0402, -0.0205 + i * 0.0082, 0.0052));
      for (let i = 0; i < 8; i++) m.add("black", box(0.0095, 0.0062, 0.0042, 0.0004, 1), at(-0.014 + Math.floor(i / 4) * 0.0145, -0.021 + (i % 4) * 0.014, 0.0028)).add("steel", box(0.0032, 0.0062, 0.0014, 0.0002, 1), at(-0.0205 + Math.floor(i / 4) * 0.0145, -0.021 + (i % 4) * 0.014, 0.0015));
      m.both((s) => m.add("black", cyl(0.005, 0.0125, { axis: "z", seg: 24 }), at(0.0195, s * 0.0085, 0.007)).add("alu", cyl(0.0042, 0.0006, { axis: "z", seg: 24 }), at(0.0195, s * 0.0085, 0.0135)));
      pins(m, 0.0365, 0, 0.0007, 8, 1, false);
      m.both((s) => m.add("nylon", box(0.004, 0.004, 0.0032, 0.0005, 1), at(0.031, s * 0.0215, 0.0022)));
    });
}

function power(m: Mesher) {
  // 12 V dağıtım kartı ve bıçak sigortalar
  m.within(at(-0.155, 0.104, 0.303), () => {
    board(m, "pcbPower", 0.115, 0.064);
    for (let i = 0; i < 6; i++) {
      m.add("black", box(0.0085, 0.02, 0.009, 0.001), at(-0.042 + i * 0.0165, 0.013, 0.005));
      m.add((["red", "yellow", "accent", "orange", "yellow", "red"] as const)[i], box(0.0052, 0.0185, 0.009, 0.001), at(-0.042 + i * 0.0165, 0.013, 0.013));
      m.add("sleeve", box(0.0135, 0.0085, 0.0105, 0.0008), at(-0.042 + i * 0.0165, -0.022, 0.006)).add("steel", cyl(0.0021, 0.001, { axis: "z", seg: 10 }), at(-0.042 + i * 0.0165, -0.022, 0.0118));
    }
  });
  // DC-DC dönüştürücüler (5 V bilgisayar, 6 V servo)
  for (const x of [-0.195, -0.128])
    m.within(at(x, -0.108, 0.301), () => {
      m.add("aluDark", box(0.058, 0.052, 0.004, 0.0012), at(0, 0, 0)).add("graphite", box(0.054, 0.034, 0.018, 0.0015), at(0, 0, 0.011));
      for (let i = 0; i < 9; i++) m.add("graphite", box(0.0018, 0.034, 0.005, 0.0003, 1), at(-0.024 + i * 0.006, 0, 0.0222));
      m.both((s) => m.add("copper", cyl(0.002, 0.003, { axis: "z", seg: 10 }), at(s * 0.022, 0.021, 0.0035)).add("copper", cyl(0.002, 0.003, { axis: "z", seg: 10 }), at(s * 0.022, -0.021, 0.0035)));
    });
  // Ana sigorta yuvası ve acil durdurma rölesi
  m.within(at(-0.235, 0.0, 0.31), () => m.add("black", box(0.014, 0.05, 0.02, 0.003)).add("orange", box(0.006, 0.026, 0.02, 0.0015), at(0, 0, 0.008)));
  m.within(at(-0.052, -0.052, 0.3), () => {
    m.add("black", box(0.03, 0.03, 0.03, 0.002), at(0, 0, 0.007)).add("graphite", box(0.032, 0.01, 0.004, 0.001), at(0, 0, -0.008));
    m.add("copper", box(0.0065, 0.0008, 0.01, 0.0002, 1), at(0.006, 0.008, 0.026)).add("copper", box(0.0065, 0.0008, 0.01, 0.0002, 1), at(-0.006, -0.008, 0.026));
  });
  // Güç kabloları
  m.add("red", tube([[-0.052, 0.067, 0.322], [-0.07, 0.074, 0.326], [-0.1, 0.082, 0.318]], 0.0032));
  m.add("cable", tube([[-0.047, 0.06, 0.318], [-0.062, 0.078, 0.33], [-0.098, 0.09, 0.316]], 0.0032));
  m.add("red", tube([[-0.11, 0.082, 0.311], [-0.075, 0.05, 0.33], [-0.055, -0.01, 0.336], [-0.046, -0.044, 0.334]], 0.0028)).add("red", tube([[-0.058, -0.06, 0.33], [-0.045, -0.078, 0.342], [0, -0.075, 0.335], [0.0, -0.06, 0.319]], 0.0028)).add("red", tube([[0, -0.075, 0.335], [0.045, -0.07, 0.338], [0.068, -0.06, 0.319]], 0.0026)).add("red", tube([[0.045, -0.07, 0.338], [0.11, -0.068, 0.338], [0.136, -0.06, 0.319]], 0.0026));
  m.add("cable", tube([[-0.11, 0.072, 0.311], [-0.06, 0.02, 0.326], [-0.02, -0.03, 0.33], [0.008, -0.058, 0.319]], 0.0028)).add("cable", tube([[-0.02, -0.03, 0.33], [0.05, -0.04, 0.33], [0.076, -0.058, 0.319]], 0.0026)).add("cable", tube([[0.05, -0.04, 0.33], [0.12, -0.044, 0.33], [0.144, -0.058, 0.319]], 0.0026));
  m.add("orange", tube([[-0.128, -0.087, 0.306], [-0.09, -0.04, 0.345], [0.03, 0.02, 0.352], [0.11, 0.045, 0.34], [0.129, 0.0585, 0.314]], 0.0022, { seg: 60 }));
}

const imu = (m: Mesher) =>
  m.within(at(0.0, 0.018, 0.2985), () => {
    m.add("aluDark", box(0.034, 0.034, 0.004, 0.001), at(0, 0, -0.0055));
    board(m, "pcbSensor", 0.0255, 0.0255, 0.003);
    chip(m, 0, 0, 0.0038, 0.0052, 0.0038);
    pins(m, 0, 0.0105, 0.0037, 8, 1, true);
  });

// ------------------------------------------------------------------ güverte donanımı

function mast(m: Mesher) {
  const { x, y } = G.mast;
  m.within(at(x, y, TOP), () => {
    m.add("alu", cyl(0.037, 0.006, { axis: "z" }), at(0, 0, 0.003)).boltCircle(0, 0, 0.006, 0.0305, 6, "z", 0.003);
    m.add("alu", ring(0.0212, 0.0151, 0.034, { axis: "z" }), at(0, 0, 0.022));
    for (let i = 0; i < 4; i++) m.add("alu", plate(poly([[0.0195, 0.005], [0.0345, 0.005], [0.0345, 0.008], [0.0215, 0.036], [0.0195, 0.036]]), 0.0032), at(0, 0, 0, 0, 0, (i * PI) / 2 + PI / 4));
    m.add("carbon", cyl(0.015, 0.385, { axis: "z", c: 0.0005 }), at(0, 0, 0.2)).add("alu", ring(0.0202, 0.015, 0.022, { axis: "z" }), at(0, 0, 0.384));
    // Dönüş eksen motoru
    m.add("graphite", cyl(0.0275, 0.034, { axis: "z", c: 0.003 }), at(0, 0, 0.412)).add("accent", ring(0.0282, 0.026, 0.004, { axis: "z" }), at(0, 0, 0.4245)).add("aluDark", cyl(0.0225, 0.006, { axis: "z" }), at(0, 0, 0.432));
    for (let i = 0; i < 16; i++) m.add("graphite", box(0.0022, 0.003, 0.018, 0.0005, 1), at(0.0278 * Math.cos((i * PI) / 8), 0.0278 * Math.sin((i * PI) / 8), 0.407, 0, 0, (i * PI) / 8));
    // Kablo demeti
    m.add("cable", tube([[-0.03, 0.004, 0.002], [-0.026, 0.002, 0.03], [-0.019, 0, 0.06], [-0.0185, 0, 0.2], [-0.0185, 0, 0.35], [-0.025, 0, 0.385], [-0.034, 0, 0.42], [-0.03, 0, 0.45]], 0.0036, { seg: 60 }));
    for (const z of [0.09, 0.18, 0.27, 0.35]) m.add("graphite", box(0.012, 0.012, 0.006, 0.0015), at(-0.0175, 0, z)).add("graphite", ring(0.0156, 0.0143, 0.006, { axis: "z" }), at(0, 0, z));
  });
}
export const PAN_Z = G.mast.pan_z;
const TILT = G.mast.head_z - PAN_Z;

/** Dönüş ekseni üstünde: çatal. Eğim servosu sol kulağın dışındadır. */
function mastYoke(m: Mesher) {
  const Y = 0.0665;
  m.add("aluDark", cyl(0.0215, 0.006, { axis: "z" }), at(0, 0, 0.0035));
  m.add("graphite", box(0.03, 2 * Y + 0.006, 0.007, 0.002), at(0, 0, 0.0105));
  m.both((s) => m.add("graphite", plate(limb([{ p: [0, 0.01], w: 0.015 }, { p: [0, TILT * 0.55], w: 0.013 }, { p: [0, TILT], w: 0.0155 }]), 0.006), at(0, s * Y, 0)));
  m.add("alu", cyl(0.0105, 0.005), at(0, -Y - 0.0045, TILT)).add("accent", ring(0.0088, 0.006, 0.0016), at(0, -Y - 0.0077, TILT)).boltCircle(0, -Y - 0.003, TILT, 0.0128, 4, "-y", 0.0013, PI / 4);
  servo(m, MG90S, at(0, Y + 0.003, TILT, PI, -PI / 2), false);
}

function lensUnit(m: Mesher, y: number, z: number, r: number, x = 0) {
  m.add("graphite", ring(r * 1.28, r * 0.96, 0.014, { axis: "x" }), at(x + 0.004, y, z)).add("black", ring(r * 1.0, r * 0.72, 0.004, { axis: "x" }), at(x + 0.0075, y, z));
  m.add("lens", sphere(r * 1.35, 28, 0, 0.6), at(x + 0.0075 - r * 1.35 * Math.cos(0.6), y, z, 0, 0, -PI / 2)).add("gloss", cyl(r * 0.98, 0.003, { axis: "x" }), at(x + 0.001, y, z));
}

/** Eğim ekseninde: stereo kamera başlığı. Mercek aralığı seçilen kameranın 60 mm taban aralığıdır. */
function head(m: Mesher) {
  m.add("white", box(0.046, 0.112, 0.044, 0.007, 4), at(-0.004, 0, 0)).add("graphite", box(0.004, 0.104, 0.036, 0.0016), at(0.0195, 0, 0));
  m.both((s) => lensUnit(m, s * 0.03, 0.001, 0.0112, 0.021));
  m.add("graphite", box(0.0025, 0.017, 0.024, 0.0008), at(0.0214, 0, 0.001)).add("status", box(0.001, 0.007, 0.0018, 0.0003, 1), at(0.0228, 0, -0.0055)).add("gloss", box(0.001, 0.006, 0.006, 0.0003, 1), at(0.0228, 0, 0.005));
  // Güneşlik
  m.add("graphite", box(0.072, 0.118, 0.0022, 0.0008), at(0.011, 0, 0.024));
  m.both((s) => m.add("graphite", plate(poly([[0.017, 0.024], [0.047, 0.024], [0.028, 0.0], [0.017, -0.006]]), 0.002), at(0, s * 0.058, 0)));
  for (let i = 0; i < 9; i++) m.add("aluDark", box(0.009, 0.0022, 0.032, 0.0005, 1), at(-0.0305, -0.036 + i * 0.009, 0));
  m.add("cable", tube([[-0.03, 0.044, -0.008], [-0.046, 0.036, -0.016], [-0.05, 0.016, -0.036], [-0.036, 0.004, -0.052]], 0.0034));
  m.both((s) => m.add("alu", cyl(0.0075, 0.01), at(0, s * 0.0595, 0)));
}

function lidarBase(m: Mesher) {
  const { x, y } = G.lidar;
  m.within(at(x, y, TOP), () => {
    m.both((a) => m.both((b) => m.add("alu", cyl(0.0042, 0.116, { axis: "z", seg: 6 }), at(a * 0.027, b * 0.027, 0.058)).add("alu", cyl(0.0085, 0.003, { axis: "z", seg: 20 }), at(a * 0.027, b * 0.027, 0.0015)).bolt(a * 0.0275, b * 0.0275, 0.12, "z", 0.0026)));
    m.add("graphite", plate(rrect(0.074, 0.074, 0.01), 0.004, { plane: "xy" }), at(0, 0, 0.118)).add("graphite", plate(rrect(0.066, 0.066, 0.009), 0.002, { plane: "xy" }), at(0, 0, 0.056));
    m.add("black", box(0.0556, 0.0556, 0.0205, 0.005, 3), at(0, 0, 0.1305)).add("graphite", box(0.057, 0.034, 0.002, 0.0006), at(0, 0, 0.127)).add("accent", ring(0.0272, 0.0252, 0.0016, { axis: "z" }), at(0, 0, 0.1414));
    m.add("nylon", box(0.004, 0.013, 0.0065, 0.0008), at(-0.0285, 0.006, 0.1285)).add("cable", tube([[-0.03, 0.006, 0.1285], [-0.046, 0.009, 0.118], [-0.049, 0.014, 0.05], [-0.048, 0.016, 0.002]], 0.0026));
  });
}
function lidarHead(m: Mesher) {
  m.add("gloss", cyl(0.0258, 0.0185, { axis: "z", c: 0.001 }), at(0, 0, -0.001)).add("black", cyl(0.0264, 0.0045, { axis: "z", c: 0.0015 }), at(0, 0, 0.0104)).add("black", cyl(0.0264, 0.0028, { axis: "z" }), at(0, 0, -0.0112));
  m.add("graphite", box(0.022, 0.005, 0.001, 0.0003, 1), at(0, 0, 0.0131)).both((s) => m.add("lens", cyl(0.0052, 0.002, { axis: "x" }), at(0.0254, s * 0.0095, 0)));
}

function gnss(m: Mesher) {
  const { x, y } = G.gnss;
  m.within(at(x, y, TOP), () => {
    m.add("aluDark", cyl(0.036, 0.0022, { axis: "z", seg: 48 }), at(0, 0, 0.0135)).boltCircle(0, 0, 0.0146, 0.031, 4, "z", 0.002);
    m.add("graphite", cyl(0.01, 0.0125, { axis: "z" }), at(0, 0, 0.006));
    m.add("white", lathe([[0, -0.007], [0.0265, -0.007], [0.0275, -0.004], [0.0265, 0.003], [0.02, 0.0085], [0.008, 0.0105], [0, 0.0108]], 40, 0.9).applyMatrix4(at(0, 0, 0, PI / 2)), at(0, 0, 0.0225));
    m.add("accent", ring(0.0282, 0.026, 0.0022, { axis: "z" }), at(0, 0, 0.0172));
    m.add("cable", tube([[0.026, 0, 0.018], [0.04, 0.006, 0.014], [0.046, 0.016, 0.004], [0.046, 0.03, 0.0035]], 0.0018));
  });
}

const hgaBase = (m: Mesher) =>
  m.within(at(G.hga.x, G.hga.y, TOP), () => {
    m.add("alu", cyl(0.03, 0.005, { axis: "z" }), at(0, 0, 0.0025)).boltCircle(0, 0, 0.005, 0.0245, 4, "z", 0.0024, PI / 4);
    m.add("graphite", cyl(0.02, 0.028, { axis: "z", c: 0.002 }), at(0, 0, 0.018)).add("accent", ring(0.0208, 0.019, 0.003, { axis: "z" }), at(0, 0, 0.0285));
  });
export const HGA_Z = TOP + 0.033;
export const HGA_ELEV = 0.045;
const hgaYoke = (m: Mesher) => {
  m.add("aluDark", cyl(0.0185, 0.005, { axis: "z" }), at(0, 0, 0.0025));
  m.both((s) => m.add("graphite", plate(limb([{ p: [0, 0.003], w: 0.011 }, { p: [0, HGA_ELEV], w: 0.009 }]), 0.004), at(0, s * 0.015, 0)));
  m.add("steel", cyl(0.0035, 0.04), at(0, 0, HGA_ELEV)).both((s) => m.add("alu", cyl(0.0068, 0.004), at(0, s * 0.0185, HGA_ELEV)));
};
/** Yükseliş ekseninde; ışıma yönü +x */
function hgaDish(m: Mesher) {
  const hex = (r: number) => poly(Array.from({ length: 6 }, (_, i) => [r * Math.cos((i * PI) / 3), r * Math.sin((i * PI) / 3)] as [number, number]), 0.008);
  m.add("graphite", box(0.012, 0.022, 0.022, 0.003), at(0.002, 0, 0));
  m.add("white", plate(hex(0.072), 0.009, { plane: "yz", bevel: 0.0018 }), at(0.0125, 0, 0));
  const face = new THREE.ShapeGeometry(hex(0.066));
  const uv = face.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) / 0.132 + 0.5, uv.getY(i) / 0.132 + 0.5);
  face.applyMatrix4(new THREE.Matrix4().makeBasis(new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1), new THREE.Vector3(1, 0, 0)));
  m.add("antenna", face, at(0.0172, 0, 0));
  for (let i = 0; i < 3; i++) m.add("aluDark", box(0.005, 0.12, 0.004, 0.0008), at(0.0065, 0, 0, (i * PI) / 3));
  m.add("cable", tube([[0.004, 0.006, -0.01], [-0.014, 0.008, -0.02], [-0.016, 0.004, -0.038], [-0.006, 0, -0.045]], 0.002));
}

function whip(m: Mesher) {
  m.within(at(-0.235, -0.148, TOP), () => {
    m.add("steel", cyl(0.0085, 0.008, { axis: "z", seg: 6 }), at(0, 0, 0.004)).add("black", cyl(0.0068, 0.026, { axis: "z", r2: 0.0045 }), at(0, 0, 0.021));
    m.add("black", cyl(0.0026, 0.24, { axis: "z", r2: 0.0014, seg: 12 }), at(0, 0, 0.152)).add("accent", sphere(0.0032, 12), at(0, 0, 0.273));
  });
}

function estop(m: Mesher) {
  m.within(at(-0.235, 0.0, TOP), () => {
    m.add("yellow", box(0.052, 0.052, 0.03, 0.005, 3), at(0, 0, 0.015)).add("graphite", ring(0.0215, 0.012, 0.003, { axis: "z" }), at(0, 0, 0.0312)).add("black", cyl(0.0125, 0.01, { axis: "z" }), at(0, 0, 0.036));
    m.add("red", lathe([[0, 0.0115], [0.011, 0.0112], [0.0175, 0.009], [0.0205, 0.0045], [0.0205, 0.0005], [0.018, -0.002], [0.0115, -0.0035], [0, -0.0035]], 40, 0.7).applyMatrix4(at(0, 0, 0, PI / 2)), at(0, 0, 0.0445));
    m.both((a) => m.both((b) => m.bolt(a * 0.021, b * 0.021, 0.0298, "z", 0.0022)));
  });
}

function frontCamera(m: Mesher) {
  const c = G.front_camera;
  m.add("graphite", box(0.006, 0.05, 0.03, 0.002), at(0.2815, 0, c.z - 0.02)).add("alu", box(0.012, 0.03, 0.004, 0.001), at(0.2845, 0, c.z - 0.018));
  m.within(at(c.x, c.y, c.z, 0, (-c.tilt_deg * PI) / 180), () => {
    m.add("graphite", box(0.026, 0.044, 0.032, 0.004, 3), at(-0.002, 0, 0)).add("aluDark", box(0.003, 0.04, 0.028, 0.001), at(0.0115, 0, 0));
    lensUnit(m, 0, 0.001, 0.0098, 0.0125);
    m.add("graphite", box(0.03, 0.047, 0.002, 0.0006), at(0.006, 0, 0.0175)).add("status", box(0.001, 0.003, 0.003, 0.0003, 1), at(0.0133, 0.016, -0.01));
    m.both((s) => m.add("graphite", plate(poly([[-0.01, 0.0175], [0.02, 0.0175], [0.012, 0.002], [-0.01, 0.002]]), 0.0014), at(0, s * 0.0228, 0)));
  });
}

function lights(m: Mesher) {
  m.both((s) =>
    m.within(at(0.2845, s * 0.105, 0.3765), () => {
      m.add("graphite", box(0.014, 0.076, 0.018, 0.003, 3)).add("led", box(0.002, 0.066, 0.0092, 0.0008), at(0.0068, 0, 0));
      for (let i = 0; i < 9; i++) m.add("aluDark", box(0.006, 0.0014, 0.016, 0.0003, 1), at(-0.007, -0.032 + i * 0.008, 0));
      for (let i = 1; i < 5; i++) m.add("graphite", box(0.0026, 0.0014, 0.0096, 0.0002, 1), at(0.0072, -0.033 + i * 0.0132, 0));
    }),
  );
}

function ultrasonic(m: Mesher) {
  const pair = (x: number, y: number, z: number, rz: number) =>
    m.within(at(x, y, z, 0, 0, rz), () => {
      m.add("graphite", box(0.009, 0.05, 0.026, 0.0035, 3), at(-0.001, 0, 0));
      m.both((s) => m.add("alu", ring(0.0083, 0.0072, 0.011, { axis: "x" }), at(0.006, s * 0.0128, 0)).add("black", cyl(0.0074, 0.002, { axis: "x" }), at(0.0095, s * 0.0128, 0)).add("aluDark", cyl(0.003, 0.001, { axis: "x", seg: 16 }), at(0.011, s * 0.0128, 0)));
    });
  m.both((s) => {
    pair(0.284, s * 0.08, 0.326, s * 0.0);
    pair(-0.284, s * 0.028 - 0.0, 0.312, PI);
  });
}

// ------------------------------------------------------------------ robotik kol

interface ServoSize { l: number; w: number; h: number; shaft: number; ear: number; horn: number }
/** Listedeki servoların gövde ölçüleri (metre). shaft: mil ekseninin yakın uca uzaklığı */
const DS5160: ServoSize = { l: 0.065, w: 0.03, h: 0.048, shaft: 0.0175, ear: 0.011, horn: 0.0125 };
const DS3225: ServoSize = { l: 0.04, w: 0.02, h: 0.0385, shaft: 0.01, ear: 0.007, horn: 0.01 };
const MG90S: ServoSize = { l: 0.0228, w: 0.0122, h: 0.0225, shaft: 0.006, ear: 0.0045, horn: 0.0068 };

/** Servo: mil +y yönünde ve başlangıç noktasında, gövdenin çıkış yüzü y = 0, uzun kenarı −x yönünde */
function servo(m: Mesher, { l, w, h, shaft, ear, horn }: ServoSize, mt: THREE.Matrix4, disc = true) {
  m.within(mt, () => {
    const cx = shaft - l / 2;
    m.add("black", box(l, h * 0.27, w, w * 0.05), at(cx, -h * 0.135, 0)).add("aluDark", box(l * 0.998, h * 0.42, w * 0.998, w * 0.04), at(cx, -h * 0.48, 0)).add("black", box(l, h * 0.31, w, w * 0.05), at(cx, -h * 0.845, 0));
    m.both((s) => {
      const ex = cx + s * (l / 2 + ear / 2 - 0.0005);
      m.add("black", box(ear + 0.001, h * 0.055, w * 0.96, w * 0.03), at(ex, -h * 0.24, 0));
      m.both((k) => m.bolt(ex + s * ear * 0.08, -h * 0.212, k * w * 0.26, "y", w * 0.075).bolt(cx + s * (l / 2 - w * 0.12), -h * 0.001, k * w * 0.38, "y", w * 0.055, "aluDark"));
    });
    m.add("black", cyl(w * 0.44, h * 0.05), at(0, h * 0.02, 0)).add("gold", cyl(w * 0.2, h * 0.1), at(0, h * 0.08, 0));
    if (disc) m.add("alu", cyl(horn, h * 0.09), at(0, h * 0.165, 0)).boltCircle(0, h * 0.21, 0, horn * 0.68, 4, "y", horn * 0.13, PI / 4).bolt(0, h * 0.21, 0, "y", horn * 0.24);
    m.add("cable", tube([[cx - l / 2 + 0.001, -h * 0.9, 0], [cx - l / 2 - w * 0.22, -h * 0.92, 0], [cx - l / 2 - w * 0.4, -h * 0.98, w * 0.1]], w * 0.07, { seg: 14 }));
  });
}

function armBase(m: Mesher) {
  const b = G.arm_base;
  m.within(at(b.x, b.y, b.z), () => {
    m.add("alu", plate(rrect(0.086, 0.086, 0.014), 0.006, { plane: "xy" }), at(0, 0, 0.003));
    m.both((a) => m.both((c) => m.bolt(a * 0.034, c * 0.034, 0.006, "z", 0.0034)));
    m.add("graphite", cyl(0.035, 0.03, { axis: "z", c: 0.003 }), at(0, 0, 0.021)).add("accent", ring(0.0358, 0.033, 0.0034, { axis: "z" }), at(0, 0, 0.0338));
    for (let i = 0; i < 20; i++) m.add("graphite", box(0.0024, 0.0032, 0.018, 0.0005, 1), at(0.0353 * Math.cos((i * PI) / 10), 0.0353 * Math.sin((i * PI) / 10), 0.0185, 0, 0, (i * PI) / 10));
    m.add("cable", tube([[-0.036, 0.004, 0.018], [-0.05, 0.004, 0.014], [-0.054, -0.002, 0.002]], 0.0032));
  });
}
const SH = LINKS.shoulder_height;
/** Döner taban: karşılıklı iki DS5160 omuz milini iki uçtan sürer */
function armShoulder(m: Mesher) {
  m.add("aluDark", cyl(0.034, 0.006, { axis: "z" }), at(0, 0, 0.0392)).add("alu", plate(rrect(0.082, 0.178, 0.012, -0.012), 0.004, { plane: "xy" }), at(0, 0, 0.0442)).boltCircle(0, 0, 0.0462, 0.026, 6, "z", 0.0022);
  m.both((s) => {
    servo(m, DS5160, at(0, s * 0.0405, SH, s > 0 ? PI : 0));
    // Servo kulaklarını taşıyan dikmeler ve altındaki beşik
    for (const x of [0.0238, -0.0538]) m.add("panel", plate(limb([{ p: [x, 0.05], w: 0.0095 }, { p: [x, SH + 0.006], w: 0.0072 }]), 0.005), at(0, s * 0.0563, 0)).add("panel", box(0.014, 0.03, 0.004, 0.0012), at(x, s * 0.066, 0.0482)).bolt(x, s * 0.074, 0.05, "z", 0.0022);
    m.add("graphite", box(0.052, 0.034, 0.0215, 0.003), at(-0.0152, s * 0.0655, 0.0578));
    for (const x of [-0.0335, -0.0152, 0.0031]) m.add("black", box(0.0105, 0.0345, 0.013, 0.002), at(x, s * 0.0655, 0.0566));
  });
}
function armUpper(m: Mesher) {
  const L = LINKS.upper;
  m.both((s) => {
    m.add("white", plate(limb([{ p: [0, 0], w: 0.0225 }, { p: [L * 0.3, 0.002], w: 0.0195 }, { p: [L * 0.7, 0.002], w: 0.0185 }, { p: [L, 0], w: 0.021 }], [[0.13, 0.33, 0.5], [0.39, 0.57, 0.5], [0.62, 0.74, 0.46]]), 0.0045), at(0, s * 0.0285, 0));
    m.boltCircle(0, s * 0.0262, 0, 0.0088, 4, s > 0 ? "-y" : "y", 0.0014);
  });
  m.add("graphite", cyl(0.0125, 0.052), at(0, 0, 0));
  for (const x of [0.05, 0.105, 0.17, 0.222]) m.add("alu", cyl(0.0042, 0.053, { seg: 14 }), at(x, 0, x > 0.2 ? 0.0125 : 0.002));
  // Dirsek servosu iki plakanın arasında durur, mili sol plakadan çıkar
  servo(m, DS5160, at(L, 0.0222, 0));
  m.both((s) => m.add("graphite", box(0.006, 0.0525, 0.007, 0.001), at(L - 0.052, 0, s * 0.0115)));
  m.add("steel", cyl(0.004, 0.014, { seg: 18 }), at(L, -0.0345, 0)).add("alu", cyl(0.0095, 0.0025), at(L, -0.0318, 0));
  m.add("sleeve", tube([[0.02, 0.014, 0.018], [0.07, 0.012, 0.0215], [0.15, 0.01, 0.02], [0.215, 0.01, 0.021], [0.27, 0.004, 0.026], [0.3, 0, 0.03]], 0.0034, { seg: 50 }));
}
function armFore(m: Mesher) {
  const L = LINKS.fore;
  // Dirsek çatalı: sol kulak servo diskine, sağ kulak yataklı pime bağlanır
  m.both((s) => {
    m.add("panel", plate(limb([{ p: [0, 0], w: 0.0155 }, { p: [0.045, 0], w: 0.0118 }, { p: [0.09, 0], w: 0.0118 }], [[0.3, 0.72, 0.42]]), 0.004), at(0, s * 0.0356, 0));
    m.bolt(0.084, s * 0.0376, 0.0055, s > 0 ? "y" : "-y", 0.0022).bolt(0.084, s * 0.0376, -0.0055, s > 0 ? "y" : "-y", 0.0022);
  });
  m.boltCircle(0, 0.0376, 0, 0.0085, 4, "y", 0.0017, PI / 4).bolt(0, 0.0376, 0, "y", 0.003).add("steel", cyl(0.0062, 0.005, { seg: 6 }), at(0, -0.0398, 0));
  m.add("graphite", box(0.021, 0.067, 0.0235, 0.003), at(0.0865, 0, 0)).add("graphite", ring(0.0195, 0.015, 0.032, { axis: "x" }), at(0.1, 0, 0));
  m.add("carbon", cyl(0.015, L - 0.128, { axis: "x", c: 0.0004 }), at((L + 0.03) / 2, 0, 0)).add("graphite", ring(0.0195, 0.015, 0.026, { axis: "x" }), at(L - 0.052, 0, 0));
  m.bolt(0.108, 0, 0.0195, "z", 0.0022).bolt(L - 0.052, 0, 0.0195, "z", 0.0022);
  m.both((s) => m.add("panel", plate(limb([{ p: [L - 0.06, 0], w: 0.0105 }, { p: [L - 0.028, 0], w: 0.0118 }, { p: [L, 0], w: 0.0128 }]), 0.004), at(0, s * 0.0236, 0)).add("graphite", box(0.01, 0.007, 0.017, 0.001), at(L - 0.054, s * 0.0205, 0)));
  // Bilek servosu
  servo(m, DS3225, at(L, 0.0185, 0));
  m.add("steel", cyl(0.003, 0.012, { seg: 16 }), at(L, -0.0275, 0));
  m.add("sleeve", tube([[0, 0.002, 0.03], [0.05, 0.002, 0.0185], [0.085, 0, 0.0165], [0.14, 0, 0.0185], [0.2, 0, 0.0205], [0.226, 0.003, 0.0205], [0.243, 0.004, 0.0165], [0.25, 0.004, 0.006]], 0.003, { seg: 46 }));
}
/** Bilek eğim ekseninde: U braket ve dönüş servosu */
function armWrist(m: Mesher) {
  m.both((s) => m.add("alu", plate(limb([{ p: [0, 0], w: 0.0115 }, { p: [0.024, 0], w: 0.0108 }, { p: [0.0305, 0], w: 0.0108 }]), 0.0025), at(0, s * 0.0288, 0)));
  m.add("alu", box(0.0025, 0.0601, 0.0216, 0.0008), at(0.0402, 0, 0)).boltCircle(0, 0.03, 0, 0.0068, 4, "y", 0.0013, PI / 4).bolt(0, 0.03, 0, "y", 0.0024).add("steel", cyl(0.005, 0.004, { seg: 6 }), at(0, -0.0318, 0));
  servo(m, MG90S, at(0.0385, 0, 0, 0, 0, -PI / 2));
}

/** Pençe: servo sol dişliyi çevirir, sağ dişli karşı yönde döner. Paralel kollar parmakları birbirine koşut tutar. */
export const CLAW = { a: [0.066, 0.0188], b: [0.0735, 0.03], len: 0.036, y0: 0.0108 } as const;
function gripper(m: Mesher) {
  m.add("alu", cyl(0.0125, 0.003, { axis: "x" }), at(0.0445, 0, 0)).add("graphite", box(0.006, 0.05, 0.026, 0.002), at(0.049, 0, 0)).boltCircle(0.052, 0, 0, 0.0085, 4, "x", 0.0014, PI / 4);
  const base = poly([[0.05, -0.024], [0.06, -0.037], [0.079, -0.037], [0.0815, -0.022], [0.076, 0], [0.0815, 0.022], [0.079, 0.037], [0.06, 0.037], [0.05, 0.024]], 0.004);
  m.both((s) => m.add("aluDark", plate(base, 0.002, { plane: "xy", bevel: 0.0004 }), at(0, 0, s * 0.0068)));
  m.both((s) => {
    for (const [x, y] of [CLAW.a, CLAW.b]) m.add("steel", cyl(0.0024, 0.0175, { axis: "z", seg: 14 }), at(x, s * y, 0)).bolt(x, s * y, 0.0078, "z", 0.0032);
  });
  servo(m, DS3225, at(CLAW.a[0], CLAW.a[1] - 0.009, -0.0142, PI / 2, 0, PI), false);
}
/** Dişli dilimi ve ana kol: uzunluk +x yönünde */
function clawGear(m: Mesher) {
  m.add("alu", plate(limb([{ p: [0, 0], w: 0.0085 }, { p: [CLAW.len, 0], w: 0.0052 }], [[0.36, 0.78, 0.4]]), 0.005, { plane: "xy", bevel: 0.0005 }));
  m.add("alu", cyl(0.0168, 0.005, { axis: "z", c: 0.0004 }));
  for (let i = 0; i < 22; i++) m.add("alu", box(0.0036, 0.0021, 0.0048, 0.0003, 1), at(0.0178 * Math.cos((i * PI) / 11), 0.0178 * Math.sin((i * PI) / 11), 0, 0, 0, (i * PI) / 11));
}
const clawLink = (m: Mesher) => m.add("aluDark", plate(limb([{ p: [0, 0], w: 0.0045 }, { p: [CLAW.len, 0], w: 0.0045 }]), 0.003, { plane: "xy", bevel: 0.0004 }));
/** Kapalı konumda çizilir: iç yüz y = 0, uç x = 0,13 */
function finger(m: Mesher) {
  m.add("alu", plate(poly([[0.0955, 0.0024], [0.13, 0.0024], [0.1298, 0.0058], [0.119, 0.0128], [0.1135, 0.0245], [0.1035, 0.0245], [0.094, 0.0128], [0.0925, 0.006]], 0.0025), 0.0125, { plane: "xy" }));
  m.add("rubber", box(0.032, 0.0024, 0.0155, 0.0006), at(0.1125, 0.0013, 0));
  for (let i = 0; i < 6; i++) m.add("rubber", box(0.0022, 0.0014, 0.0155, 0.0003, 1), at(0.0995 + i * 0.0053, 0.0004, 0));
}
/** Matkap ekseni: pençenin yanında, ucu tutucuyla aynı hizada */
export const DRILL = [0, G.drill.y, G.drill.z] as const;
function drillBody(m: Mesher) {
  m.within(at(...DRILL), () => {
    m.add("graphite", box(0.026, 0.017, 0.017, 0.0025), at(0.064, 0, 0)).add("graphite", box(0.012, 0.008, 0.02, 0.0015), at(0.056, -0.002, 0.012));
    m.add("steel", cyl(0.006, 0.0155, { axis: "x" }), at(0.0445, 0, 0)).add("gold", box(0.009, 0.0098, 0.0118, 0.0006), at(0.081, 0, 0)).add("steel", cyl(0.0015, 0.008, { axis: "x", seg: 12 }), at(0.089, 0, 0));
    m.add("cable", tube([[0.037, 0, 0.001], [0.029, -0.004, 0.008], [0.022, -0.012, 0.016]], 0.0018));
  });
}
function drillBit(m: Mesher) {
  m.add("aluDark", cyl(0.0042, 0.011, { axis: "x" }), at(0.0935, 0, 0)).add("steel", cyl(0.0024, 0.032, { axis: "x", seg: 12 }), at(0.109, 0, 0)).add("titan", new THREE.ConeGeometry(0.0036, 0.007, 12).applyMatrix4(at(0, 0, 0, 0, 0, -PI / 2)), at(0.1265, 0, 0));
  const helix = Array.from({ length: 25 }, (_, i) => [0.0985 + i * 0.00105, 0.0031 * Math.cos(i * 0.95), 0.0031 * Math.sin(i * 0.95)] as [number, number, number]);
  m.add("steel", tube(helix, 0.0009, { seg: 100, radial: 5 }));
}
function armCamera(m: Mesher) {
  m.within(at(0.052, 0, 0.034), () => {
    m.add("graphite", box(0.022, 0.034, 0.024, 0.0035, 3)).add("alu", box(0.012, 0.02, 0.012, 0.001), at(-0.002, 0, -0.0165));
    lensUnit(m, 0, 0, 0.0072, 0.0095);
    m.add("cable", tube([[-0.01, 0, 0.004], [-0.022, 0, 0.006], [-0.03, 0.002, -0.006]], 0.0018));
  });
}

const carouselBase = (m: Mesher) =>
  m.within(at(G.carousel.x, G.carousel.y, TOP), () => {
    m.add("graphite", cyl(0.034, 0.016, { axis: "z", c: 0.002 }), at(0, 0, 0.008)).add("alu", cyl(0.041, 0.004, { axis: "z" }), at(0, 0, 0.002)).boltCircle(0, 0, 0.004, 0.0375, 6, "z", 0.0022);
  });
export const TUBE_R = G.carousel.tube_radius;
const { outer: VIAL, inner: VIAL_BORE, height: VIAL_H } = G.carousel.tube;
function carousel(m: Mesher) {
  const disc = new THREE.Shape().absarc(0, 0, 0.0665, 0, PI * 2, false) as THREE.Shape;
  const low = new THREE.Shape().absarc(0, 0, 0.0665, 0, PI * 2, false) as THREE.Shape;
  for (let i = 0; i < 6; i++) {
    const a = (i * PI) / 3;
    disc.holes.push(hole(VIAL / 2 + 0.0004, TUBE_R * Math.cos(a), TUBE_R * Math.sin(a)));
    disc.holes.push(hole(0.0042, 0.0545 * Math.cos(a + PI / 6), 0.0545 * Math.sin(a + PI / 6)));
    low.holes.push(hole(0.009, 0.042 * Math.cos(a + PI / 6), 0.042 * Math.sin(a + PI / 6)));
  }
  m.add("alu", plate(disc, 0.004, { plane: "xy" }), at(0, 0, 0.049)).add("aluDark", plate(low, 0.004, { plane: "xy" }), at(0, 0, 0.0195));
  m.add("graphite", cyl(0.0125, 0.034, { axis: "z" }), at(0, 0, 0.034)).add("accent", ring(0.0135, 0.0095, 0.003, { axis: "z" }), at(0, 0, 0.0525)).add("steel", cyl(0.006, 0.005, { axis: "z", seg: 6 }), at(0, 0, 0.0545));
}
const tubeEmpty = (m: Mesher) =>
  m.add("nylon", ring(VIAL / 2, VIAL_BORE / 2, VIAL_H, { axis: "z", seg: 34 }), at(0, 0, 0.043)).add("nylon", cyl(VIAL / 2 - 0.0005, 0.002, { axis: "z", seg: 34 }), at(0, 0, 0.0225)).add("accent", ring(VIAL / 2 + 0.0018, VIAL / 2 - 0.0004, 0.0036, { axis: "z", seg: 34 }), at(0, 0, 0.0632));
const tubeFill = (m: Mesher) => m.add("sample", cyl(VIAL_BORE / 2 - 0.0002, 0.03, { axis: "z", seg: 28 }), at(0, 0, 0.0395)).add("accent", cyl(VIAL / 2 + 0.0014, 0.005, { axis: "z", seg: 34 }), at(0, 0, 0.0675));

function harness(m: Mesher) {
  const z = TOP + 0.0035;
  m.add("sleeve", tube([[-0.17, 0.016, z], [-0.15, 0.06, z], [-0.05, 0.088, z], [0.06, 0.1, z], [0.13, 0.116, z], [0.161, 0.108, z]], 0.0034, { seg: 60 }));
  m.add("cable", tube([[-0.17, 0.016, z], [-0.14, -0.07, z], [-0.02, -0.075, z], [0.09, -0.09, z], [0.16, -0.101, z]], 0.0036, { seg: 60 }));
  m.add("cable", tube([[-0.154, -0.09, z], [-0.14, -0.075, z], [-0.1, -0.072, z], [-0.04, -0.082, z]], 0.0018));
  m.add("cable", tube([[-0.21, 0.085, z], [-0.19, 0.06, z], [-0.172, 0.022, z]], 0.0022));
  for (const [x, y, r] of [[-0.05, 0.088, 0.15], [0.06, 0.1, 0.12], [-0.02, -0.075, 0], [0.09, -0.09, -0.15]] as const) m.add("graphite", box(0.007, 0.014, 0.0085, 0.0015), at(x, y, TOP + 0.0035, 0, 0, r));
  m.add("graphite", cyl(0.013, 0.009, { axis: "z", seg: 6 }), at(-0.172, 0.014, TOP + 0.0045)).add("rubber", cyl(0.0085, 0.009, { axis: "z" }), at(-0.172, 0.014, TOP + 0.0105));
}

const make = (fn: (m: Mesher) => unknown): PartMesh => {
  const m = new Mesher();
  fn(m);
  return m.build();
};

const BUILD = {
  chassis, frontPanel, rearPanel, deck, differential, differentialBase, diffLink, motor, wheel, battery, computer, controllers, drivers, power, imu, mast, mastYoke, head, lidarBase, lidarHead, gnss, hgaBase, hgaYoke, hgaDish,
  whip, estop, frontCamera, lights, ultrasonic, armBase, armShoulder, armUpper, armFore, armWrist, gripper, clawGear, clawLink, finger, drillBody, drillBit, armCamera, carouselBase, carousel, tubeEmpty, tubeFill, harness,
  panelL: (m: Mesher) => sidePanel(m, 1), panelR: (m: Mesher) => sidePanel(m, -1),
  rockerL: (m: Mesher) => rocker(m, 1), rockerR: (m: Mesher) => rocker(m, -1), bogieL: (m: Mesher) => bogie(m, 1), bogieR: (m: Mesher) => bogie(m, -1),
};
export type GeoName = keyof typeof BUILD;

const cache = new Map<string, PartMesh>();
/** Geometri ilk kullanımda bir kez üretilir, aynı ayrıntı düzeyindeki bütün sahneler aynı veriyi paylaşır */
export function geometry(name: GeoName, detail = 1): PartMesh {
  const key = `${name}@${detail}`;
  let g = cache.get(key);
  if (!g) cache.set(key, (g = withDetail(detail, () => make(BUILD[name]))));
  return g;
}
