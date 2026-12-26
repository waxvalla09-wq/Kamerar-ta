import * as THREE from "three";
import { G, LINKS, PIVOT_Z, WHEEL_R } from "@/lib/spec";
import type { MatName } from "./materials";
import { at, type Axis, box, coarse, cyl, extrusion, lathe, limb, Mesher, type PartMesh, plate, poly, ring, sphere, tube, withDetail } from "./mesher";
import { type BoltGroup, BOLTS, copies, P, type PieceId, shape, TITLE, TURN, type V3 } from "./printed";

/**
 * Rover'ın bütün parçaları. Her işlev, parçanın bağlı olduğu eklem ekseninde (metre) ağ üretir.
 * Basılan parçaların ve kesilen plakaların şekli baskı dosyalarından gelir (printed.ts). Satın alınan ürünler burada çizilir,
 * yerleri montaj denetiminin kullandığı ölçülerden okunur.
 */

const PI = Math.PI;
const TOP = G.body.bottom + G.body.height; // güverte üst yüzü
const ROCKER_Y = 0.2065;
const BOGIE_Y = 0.2415;
export const WHEEL_Y = G.track / 2;
/** Güverte üstündeki donanımın eksenleri */
const ARM = G.arm_base;
const MAST = G.mast;
const SHOULDER = ARM.z + LINKS.shoulder_height;

// ------------------------------------------------------------------ basılan parçalar

/** Eklemlerin, bütün açılar sıfırken rover eksenindeki yeri */
const JOINT: Record<string, V3> = {
  govde: [0, 0, 0],
  rocker: [0, 0, PIVOT_Z],
  bogie: [G.bogie_pivot.x, 0, G.bogie_pivot.z],
  diferansiyel: [G.suspension.differential_x, 0, TOP],
  direk: [MAST.x, MAST.y, MAST.pan_z],
  direk_disli: [MAST.x, MAST.y - P.mast.center, MAST.pan_z],
  bas: [MAST.x, MAST.y, MAST.head_z],
  karusel: [G.carousel.x, G.carousel.y, TOP],
  karusel_disli: [G.carousel.x + P.carousel.servo, G.carousel.y, TOP],
  taban: [ARM.x, ARM.y, ARM.z],
  ust_kol: [ARM.x, ARM.y, SHOULDER],
  on_kol: [ARM.x + LINKS.upper, ARM.y, SHOULDER],
  bilek: [ARM.x + LINKS.upper + LINKS.fore, ARM.y, SHOULDER],
  takim: [ARM.x + LINKS.upper + LINKS.fore, ARM.y, SHOULDER],
};
export type Hub = "front" | "middle" | "rear";
type Side = 1 | -1;
export const hubAt = (hub: Hub, s: Side): V3 => [G.wheel_x[hub], s * WHEEL_Y, WHEEL_R];
export const jointAt = (name: keyof typeof JOINT) => JOINT[name];

/** Basılan parçayı ekleminin eksenine koyar. only: birden çok kopyadan hangileri, from: başka bir başlangıç noktası */
function add(m: Mesher, mat: MatName, id: PieceId, frame = "govde", only?: readonly number[], from = JOINT[frame.replace(/[+-]$/, "")]) {
  for (const g of copies(id, frame, coarse() ? 1 : 0, only)) m.add(mat, g, at(-from[0], -from[1], -from[2]));
}

const HEAD: Record<number, number> = { 3: 0.0027, 4: 0.0035, 5: 0.0043, 6: 0.005 };
function screws(m: Mesher, group: BoltGroup, from: V3 = JOINT.govde) {
  for (const [x, y, z, dir, size] of BOLTS[group]) {
    const axis = "xyz"[Math.abs(dir) - 1] as Axis;
    m.bolt(x / 1000 - from[0], y / 1000 - from[1], z / 1000 - from[2], dir < 0 ? `-${axis}` : axis, HEAD[size]);
  }
}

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
  add(m, "aluDark", "plaka/taban");
  // Rocker ana mili dönmez: alt ve üst profile bağlı iki plakanın mil tutucularına sıkılır, rulmanlar kolun üstündedir
  m.add("steel", cyl(0.006, G.chassis.shaft), at(0, 0, PIVOT_Z));
  add(m, "aluDark", "plaka/mil_sol");
  add(m, "aluDark", "plaka/mil_sag");
  m.both((s) => shaftClamp(m, 0, s * (CY - PROFILE / 2 - PLATE), PIVOT_Z, s > 0 ? -1 : 1));
  screws(m, "sasi");
}

function sidePanel(m: Mesher, s: Side) {
  const [k, i] = s > 0 ? (["sol", 0] as const) : (["sag", 1] as const);
  for (const p of ["arka", "orta", "on"] as const) add(m, "white", `panel_yan/${k}_${p}`);
  add(m, "panel", "panel_yan/kapak", "govde", [i]);
  add(m, "petg", "panel_yan/cerceve", "govde", [i]);
  add(m, "petg", "panel_yan/ek_uzun", "govde", [i]);
  add(m, "petg", "panel_yan/ek_kisa", "govde", [2 * i, 2 * i + 1]);
  screws(m, s > 0 ? "panel+" : "panel-");
  // Oyuk harflerin boyası. Yazı dışarıdan okunur, bu yüzden sağda ve solda x yönü terstir
  const [x0, z0, x1, z1] = TITLE.box.map((v) => v / 1000);
  const [cx, cz] = TITLE.at.map((v) => v / 1000);
  const face = new THREE.Matrix4().makeBasis(new THREE.Vector3(-s, 0, 0), new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, s, 0));
  m.add("decal", new THREE.PlaneGeometry(x1 - x0, z1 - z0), at(cx - (s * (x0 + x1)) / 2, s * (G.body.width / 2 + 0.0002), cz + (z0 + z1) / 2).multiply(face));
}

function endPanel(m: Mesher, k: "on" | "arka") {
  add(m, "white", `panel_uc/${k}_sol`);
  add(m, "white", `panel_uc/${k}_sag`);
  add(m, "petg", `panel_uc/${k}_lama`);
  screws(m, `${k}_panel`);
}

function deck(m: Mesher) {
  add(m, "deck", "plaka/guverte");
  screws(m, "guverte");
}

// ------------------------------------------------------------------ süspansiyon

type P2 = [number, number];
const { tube: TUBE, trim: TRIM, horn: HORN, differential_arm: DIFF_ARM } = G.suspension;
const KNEE: P2 = [G.suspension.knee.x, G.suspension.knee.z - PIVOT_Z];
const O: P2 = [0, 0];
const unit = (a: P2, b: P2): [P2, number] => {
  const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
  return [[(b[0] - a[0]) / d, (b[1] - a[1]) / d], d];
};
const along = (a: P2, u: P2, t: number): P2 => [a[0] + u[0] * t, a[1] + u[1] * t];

/** İki düğüm arasındaki 20 x 20 mm kutu profil. ta, tb: düğüm merkezinden profil ucuna uzaklık */
function strut(m: Mesher, a: P2, b: P2, ta: number, tb: number, y: number) {
  const [u, d] = unit(a, b);
  const c = along(a, u, (ta + d - tb) / 2);
  m.add("alu", box(d - ta - tb, TUBE, TUBE, 0.0014), at(c[0], y, c[1], 0, -Math.atan2(u[1], u[0])));
}

/** KFL001 sınıfı flanşlı rulman. y: oturduğu yüz, s: dışa bakan yön */
function bearing(m: Mesher, x: number, y: number, z: number, s: 1 | -1, turn = 0) {
  m.within(at(x, y, z, 0, turn), () => {
    m.add("aluDark", plate(limb([{ p: [-0.024, 0], w: 0.0075 }, { p: [0, 0], w: 0.0185 }, { p: [0.024, 0], w: 0.0075 }], [], 24), 0.0055), at(0, s * 0.00275, 0)).add("aluDark", cyl(0.0165, 0.0065), at(0, s * 0.008, 0)).add("steel", ring(0.0112, 0.006, 0.0045), at(0, s * 0.0122, 0));
    m.both((k) => m.bolt(k * 0.024, s * 0.0055, 0, s > 0 ? "y" : "-y", 0.0034));
  });
}

/** Motor kablosu: kelepçelerin gövdeye bakan halkasından geçer */
const cable = (m: Mesher, path: V3[]) => m.add("cable", tube(path, 0.0036, { seg: 70, tension: 0.3 }));

/** Pivot eksenine göre. s: +1 sol, -1 sağ */
function rocker(m: Mesher, s: Side) {
  const f = s > 0 ? "rocker+" : "rocker-";
  const y = s * ROCKER_Y;
  const half = P.node;
  const hub: P2 = [G.wheel_x.front, WHEEL_R - PIVOT_Z];
  const back: P2 = [G.bogie_pivot.x, G.bogie_pivot.z - PIVOT_Z];
  const [u1] = unit(O, KNEE);
  const [u2, d2] = unit(KNEE, hub);
  const [u3, d3] = unit(O, back);
  for (const id of ["rocker_kok/kok", "rocker_dirsek/dirsek", "rocker_arka/arka", "motor_yuvasi_on/govde", "kelepce/kelepce"] as const) add(m, "petg", id, f);
  strut(m, O, KNEE, TRIM.pivot, TRIM.knee, y);
  strut(m, KNEE, hub, TRIM.knee, P.pod.trim, y);
  strut(m, O, back, TRIM.pivot, TRIM.rear, y);
  screws(m, f, JOINT.rocker);
  // Dikmenin ucundaki M6 cıvata: küresel mafsalın gözü içte, somun dıştadır
  const eye = P.differential.eye_y;
  m.add("steel", cyl(0.003, 0.04), at(0, s * (eye + 0.0155), HORN)).add("steel", cyl(0.0056, 0.004, { seg: 6 }), at(0, s * (eye - 0.0065), HORN)).add("steel", cyl(0.0056, 0.005, { seg: 6 }), at(0, y + s * (half + 0.0025), HORN));
  // Ana pivotun ve bogie milinin yatakları: düğümün iki yüzünde birer rulman
  const [t1, t3] = [-Math.atan2(u1[1], u1[0]), PI / 2 - Math.atan2(u3[1], u3[0])];
  for (const [p, turn] of [[O, t1], [back, t3]] as const) m.both((k) => bearing(m, p[0], y + k * s * half, p[1], (k * s) as Side, turn));
  // Kablolar paneldeki yarıktan çıkar
  const yi = s * (ROCKER_Y - P.cable.in);
  const on = ([x, z]: P2, v = yi): V3 => [x, v, z];
  cable(m, [[0.038, s * 0.179, 0.043], on([0.052, 0.024]), on(along(O, u1, 0.105)), on(along(O, u1, 0.185)), on(along(KNEE, u1, -0.03)), on(along(KNEE, u2, 0.03)), on(along(KNEE, u2, 0.09)), on(along(KNEE, u2, d2 - 0.045)), on(along(hub, u2, -0.022), s * 0.2), on(along(hub, u2, -P.pod.off), s * 0.212)]);
  cable(m, [[0.03, s * 0.179, 0.043], on([0.006, 0.046]), on([-0.036, 0.018]), on(along(O, u3, 0.07)), on(along(O, u3, 0.1)), on(along(O, u3, d3 - 0.048))]);
}

/** Bogie pivotuna göre */
function bogie(m: Mesher, s: Side) {
  const f = s > 0 ? "bogie+" : "bogie-";
  const y = s * BOGIE_Y;
  const [a, b] = P.bogie_shaft;
  const [u3] = unit(O, [G.bogie_pivot.x, G.bogie_pivot.z - PIVOT_Z]);
  for (const id of ["bogie_dugum/dugum", "motor_yuvasi_bogie/govde", "kelepce/kelepce"] as const) add(m, "petg", id, f);
  screws(m, f, JOINT.bogie);
  // Mil bogie düğümündeki tutucuya sıkılır, rocker üstündeki rulmanlarda döner
  m.add("steel", cyl(0.006, b - a), at(0, (s * (a + b)) / 2, 0));
  shaftClamp(m, 0, y + s * P.node, 0, s);
  const yo = s * (BOGIE_Y - P.cable.in);
  const from: V3 = [-u3[0] * 0.048, s * (ROCKER_Y - P.cable.in), -u3[1] * 0.048];
  for (const hub of ["middle", "rear"] as const) {
    const h: P2 = [G.wheel_x[hub] - G.bogie_pivot.x, WHEEL_R - G.bogie_pivot.z];
    const [u] = unit(O, h);
    strut(m, O, h, TRIM.bogie, P.pod.trim, y);
    const on = (t: number, v = yo): V3 => [u[0] * t, v, u[1] * t];
    // Arka motorun kablosu pivotun üstünden dolaşır
    const over: V3[] = hub === "rear" ? [[0.006, s * 0.2, 0.046], [-0.038, s * 0.214, 0.018]] : [];
    cable(m, [from, ...over, on(0.066), on(0.095), on(0.15), on(0.18, s * 0.216), on(0.206, s * 0.208), on(0.218, s * 0.2105)]);
  }
}

const POD = { front: ["motor_yuvasi_on/disk", "rocker", 0], middle: ["motor_yuvasi_bogie/disk", "bogie", 0], rear: ["motor_yuvasi_bogie/disk", "bogie", 2] } as const;
/** Teker göbeğine göre. Redüktör, basılan yüz diskine vidalanır. Çıkış mili redüktörün ortasında değildir, gövde kola doğru kaçıktır. */
function motor(m: Mesher, hub: Hub, s: Side) {
  const from = hubAt(hub, s);
  const [disc, link, i] = POD[hub];
  const k = s > 0 ? "+" : "-";
  add(m, "petg", disc, link + k, [i + (s > 0 ? 0 : 1)], from);
  screws(m, `motor_${hub}${k}`, from);
  const { face, cap, off } = P.pod;
  const turn = (TURN[hub] * PI) / 180;
  const [ex, ez] = [off * Math.cos(turn), -off * Math.sin(turn)];
  const y = (v: number) => s * (v - WHEEL_Y);
  const part = (mat: MatName, r: number, a: number, b: number) => m.add(mat, cyl(r, b - a), at(ex, y(face - (a + b) / 2), ez));
  part("aluDark", cap / 2, 0, 0.0265);
  part("steel", cap / 2 - 0.0009, 0.0265, 0.057);
  part("black", cap / 2 - 0.0012, 0.057, 0.07);
  m.add("steel", cyl(P.pod.boss / 2, 0.0027), at(0, y(face + 0.0013), 0)).add("steel", cyl(0.003, P.pod.shaft), at(0, y(face + P.pod.shaft / 2), 0));
  m.add("nylon", box(0.012, 0.005, 0.006, 0.001), at(ex, y(face - 0.0718), ez));
}

/** Teker ekseninde. Lastiğin tırnakları ve jantın kolları sağda ve solda ters yöne bakar. */
function wheel(m: Mesher, s: Side) {
  const f = s > 0 ? "teker+on" : "teker-on";
  const from = hubAt("front", s);
  add(m, "rubber", "lastik/lastik", f, undefined, from);
  add(m, "petg", "jant/cember", f, undefined, from);
  add(m, "panel", "jant/gobek", f, undefined, from);
  screws(m, s > 0 ? "teker+" : "teker-", from);
  const { af, long, from: near } = P.hub;
  m.add("aluDark", cyl(af / Math.sqrt(3), long, { seg: 6 }), at(0, s * (near + long / 2 - WHEEL_Y), 0, 0, PI / 6));
  m.bolt(0, s * (near + long + 0.005 - WHEEL_Y), 0, s > 0 ? "y" : "-y", 0.0035);
}

/** Çubuk ekseninin güverteden yüksekliği ve mafsal gözlerinin merkezi */
const BAR_Z = P.differential.axis;
export const EYE_Z = TOP + P.differential.eye_z;
export const EYE_Y = P.differential.eye_y;
/** Düşey M8 cıvatanın çevresinde dönen çubuk ve göbek */
function differential(m: Mesher) {
  const f = "diferansiyel";
  for (const id of ["gobek_alt", "gobek_ust", "cubuk_ucu"] as const) add(m, "petg", `diferansiyel_gobek/${id}`, f);
  m.add("alu", box(TUBE, P.differential.bar, TUBE, 0.0014), at(0, 0, BAR_Z));
  screws(m, f, JOINT[f]);
  m.both((s) => {
    m.add("steel", ring(0.011, 0.0055, 0.007, { axis: "z" }), at(0, 0, BAR_Z + s * (BAR_Z - P.differential.washer - 0.0035)));
    m.add("steel", cyl(0.003, 0.04, { axis: "z", seg: 14 }), at(0, s * DIFF_ARM, BAR_Z + P.node - 0.02)).add("steel", cyl(0.0056, 0.005, { axis: "z", seg: 6 }), at(0, s * DIFF_ARM, P.differential.eye_z - 0.0059));
  });
}
/** Güverteye sabit mil: üstte pul ve somun */
const differentialBase = (m: Mesher) =>
  m.within(at(...JOINT.diferansiyel), () => {
    const top = 2 * BAR_Z - P.differential.washer;
    add(m, "petg", "diferansiyel_gobek/ara_burc", "govde", undefined, JOINT.diferansiyel);
    m.add("steel", cyl(0.008, P.differential.washer, { axis: "z" }), at(0, 0, P.differential.washer / 2)).add("steel", cyl(0.008, 0.0016, { axis: "z" }), at(0, 0, top + 0.0008));
    m.add("steel", cyl(0.0075, 0.0066, { axis: "z", seg: 6 }), at(0, 0, top + 0.0049)).add("steel", cyl(0.004, 0.056, { axis: "z", seg: 16 }), at(0, 0, top + 0.0095 - 0.028));
  });
/** Güvertenin altındaki disk ve cıvata başı */
const differentialUnder = (m: Mesher) =>
  m.within(at(...JOINT.diferansiyel), () => {
    const z = -PLATE - P.differential.under;
    add(m, "petg", "diferansiyel_gobek/alt_disk", "govde", undefined, JOINT.diferansiyel);
    m.add("steel", cyl(0.008, 0.0016, { axis: "z" }), at(0, 0, z - 0.0008)).add("steel", cyl(0.0075, 0.0056, { axis: "z", seg: 6 }), at(0, 0, z - 0.0044));
  });

/** Birbirine vidalanan erkek ve dişi M6 küresel mafsal. +x yönünde uzanır: baştaki göz çubuğun, sondaki göz dikmenin cıvatasındadır. */
function diffLink(m: Mesher) {
  const L = G.suspension.link;
  m.add("steel", ring(0.009, 0.0064, 0.0068, { axis: "z" })).add("aluDark", ring(0.0068, 0.003, 0.009, { axis: "z", c: 0.002 }));
  m.add("steel", cyl(0.0046, 0.009, { axis: "x", r2: 0.003 }), at(0.0125, 0, 0)).add("steel", cyl(0.003, 0.02, { axis: "x", seg: 14 }), at(0.022, 0, 0)).add("steel", cyl(0.0056, 0.0048, { axis: "x", seg: 6 }), at(0.0212, 0, 0));
  m.add("steel", cyl(0.0062, 0.0075, { axis: "x", seg: 6 }), at(0.0278, 0, 0)).add("steel", cyl(0.0052, 0.021, { axis: "x" }), at(0.0375, 0, 0));
  m.add("steel", ring(0.009, 0.0064, 0.0068), at(L, 0, 0)).add("aluDark", ring(0.0068, 0.003, 0.009, { c: 0.002 }), at(L, 0, 0));
}

// ------------------------------------------------------------------ elektronik (gövde içi)

function battery(m: Mesher) {
  const { x, z, boy, en, straps } = P.battery;
  const h = 0.054;
  add(m, "petg", "batarya_yatagi/yatak");
  screws(m, "batarya");
  m.within(at(x, 0, z + h / 2), () => {
    m.add("gold", box(boy, en, h, 0.006, 3));
    const label = new THREE.PlaneGeometry(0.112, 0.0438);
    m.add("battery", label, at(0.004, 0, h / 2 + 0.0004)).add("battery", label, at(0.004, -en / 2 - 0.0003, 0, PI / 2));
    // Kayış, yatağın ve taban plakasının yarıklarından geçip bataryayı sarar
    const [w, low] = [en + 0.0064, -h / 2 - 0.007];
    for (const sx of straps) {
      m.add("black", box(0.02, w, 0.0016, 0.0005), at(sx, 0, h / 2 + 0.0008)).add("black", box(0.02, w, 0.0016, 0.0005), at(sx, 0, low));
      m.both((s) => m.add("black", box(0.02, 0.0016, h / 2 - low + 0.0008, 0.0005), at(sx, s * (w / 2 - 0.0008), (h / 2 + low) / 2)));
      m.add("graphite", box(0.024, 0.02, 0.003, 0.001), at(sx, 0, h / 2 + 0.002));
    }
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
  m.add("red", tube([[-0.042, 0.067, 0.322], [-0.066, 0.074, 0.326], [-0.1, 0.082, 0.318]], 0.0032));
  m.add("cable", tube([[-0.037, 0.06, 0.318], [-0.058, 0.078, 0.33], [-0.098, 0.09, 0.316]], 0.0032));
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

/** Güverte üstündeki bir donanımın kendi ekseninde kurulması */
const onDeck = (m: Mesher, [x, y]: readonly number[], fn: () => void) => m.within(at(x, y, TOP), fn);

function mast(m: Mesher) {
  const { r, lo, hi, seat, center, window } = P.mast;
  add(m, "petg", "direk_flansi/flans");
  for (const id of ["govde", "mil", "pul"] as const) add(m, "petg", `kamera_basligi/${id}`);
  screws(m, "direk");
  onDeck(m, [MAST.x, MAST.y], () => {
    m.add("carbon", ring(r, r - 0.001, hi - lo, { axis: "z", c: 0.0002 }), at(0, 0, (lo + hi) / 2));
    // Kamera kablosu borunun içinden çıkar, üst bilezikteki pencereden kameraya döner
    const head = MAST.head_z - TOP;
    m.add("cable", tube([[-0.004, 0, window - 0.03], [-0.012, 0, window], [-0.032, 0.004, window + 0.014], [-0.046, 0.014, window + 0.05], [-0.046, 0.022, head - 0.03], [P.head.back - 0.008, 0.02, head - 0.006], [P.head.back + 0.004, 0.016, head]], 0.0024, { seg: 60 }));
  });
  servo(m, MICRO, at(MAST.x, MAST.y - center, MAST.pan_z + seat + MICRO.lip, PI / 2));
}
/** Servoyla dönen küçük dişli: çatalın yarı hızında ters yöne döner */
const mastGear = (m: Mesher) => add(m, "accent", "kamera_basligi/servo_disli", "direk_disli");

/** Dönüş ekseninde: çatal ve sol kulağın dışındaki eğim servosu */
function mastYoke(m: Mesher) {
  add(m, "petg", "kamera_basligi/gobek", "direk");
  add(m, "petg", "kamera_basligi/catal", "direk");
  screws(m, "catal", JOINT.direk);
  servo(m, MICRO, at(0, P.mast.ear + P.servo.mikro.kulak - MICRO.lip, MAST.head_z - MAST.pan_z, PI, PI / 2));
}

/** Mercek gövdesi: +x yönüne bakar, camı x düzlemindedir */
function lens(m: Mesher, x: number, y: number, z: number, r: number, long = 0.014) {
  m.within(at(x, y, z), () => {
    m.add("black", ring(r, r * 0.74, long, { axis: "x", c: 0.0005 }), at(-long / 2, 0, 0)).add("gloss", cyl(r * 0.75, 0.002, { axis: "x" }), at(-0.0045, 0, 0));
    m.add("lens", sphere(r * 1.05, 28, 0, 0.72), at(-0.0012 - r * 1.05, 0, 0, 0, 0, -PI / 2));
  });
}

/** Eğim ekseninde: stereo kamera başlığı. Mercekler kameranın 60 mm taban aralığındadır. */
function head(m: Mesher) {
  const f = "bas";
  add(m, "white", "kamera_basligi/kutu", f);
  add(m, "panel", "kamera_basligi/on_yuz", f);
  for (const id of ["guneslik", "kart_cubugu", "ara_burc"] as const) add(m, "petg", `kamera_basligi/${id}`, f);
  screws(m, "bas", JOINT.bas);
  const { face, lens: r, gap, card } = P.head;
  m.add("pcbSensor", box(0.0016, card[0], card[1], 0.0002), at(face - 0.0185, 0, 0));
  m.both((s) => lens(m, face + 0.001, s * gap, 0, r - 0.0004, 0.0185));
}

function lidarBase(m: Mesher) {
  add(m, "petg", "lidar_ayagi/ayak");
  screws(m, "lidar");
  onDeck(m, [G.lidar.x, G.lidar.y], () => {
    const z = P.lidar.top;
    m.add("black", box(0.0556, 0.0556, 0.0205, 0.005, 3), at(0, 0, z + 0.01025)).add("accent", ring(0.0272, 0.0256, 0.0014, { axis: "z" }), at(0, 0, z + 0.0207));
    m.add("nylon", box(0.004, 0.013, 0.0065, 0.0008), at(-0.0285, 0.006, z + 0.008)).add("cable", tube([[-0.03, 0.006, z + 0.008], [-0.044, 0.008, z - 0.004], [-0.0465, 0.01, z - 0.05], [G.gland.x - G.lidar.x + 0.004, G.gland.y, 0.055], [G.gland.x - G.lidar.x + 0.003, G.gland.y, 0.022]], 0.0024, { seg: 50 }));
  });
}
/** Tarama düzleminde dönen baş */
function lidarHead(m: Mesher) {
  m.add("gloss", cyl(0.0258, 0.0168, { axis: "z", c: 0.0008 }), at(0, 0, 0.0002)).add("black", cyl(0.0264, 0.0032, { axis: "z", c: 0.0012 }), at(0, 0, 0.0099)).add("black", cyl(0.0264, 0.0016, { axis: "z" }), at(0, 0, -0.0081));
  m.add("graphite", box(0.022, 0.005, 0.0008, 0.0002), at(0, 0, 0.0116)).both((s) => m.add("lens", cyl(0.0052, 0.0014, { axis: "x" }), at(0.0255, s * 0.0095, 0)));
}

function gnss(m: Mesher) {
  add(m, "petg", "gnss_kaidesi/kaide");
  add(m, "aluDark", "plaka/gnss");
  add(m, "white", "gnss_kaidesi/kapak");
  screws(m, "gnss");
}

// Yönlü anten temel kurulumda yoktur, sonraki aşama için çizilir. Baskı dosyası da yoktur.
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

/** 433 MHz SMA anten */
const whip = (m: Mesher) =>
  onDeck(m, [G.whip.x, G.whip.y], () => {
    m.add("gold", cyl(0.0046, 0.0016, { axis: "z", seg: 6 }), at(0, 0, 0.0008)).add("steel", cyl(0.0046, 0.009, { axis: "z", seg: 6 }), at(0, 0, 0.0061));
    m.add("black", cyl(0.005, 0.0455, { axis: "z", r2: 0.0044, c: 0.0012 }), at(0, 0, 0.0333));
    m.add("steel", cyl(0.0046, 0.0025, { axis: "z", seg: 6 }), at(0, 0, -PLATE - 0.0012)).add("cable", tube([[0, 0, -0.012], [0.002, 0.004, -0.024], [0.012, 0.016, -0.034]], 0.0012));
  });

/** Ø22 delikli mantar düğme: kontak bloğu güvertenin altındadır */
const estop = (m: Mesher) =>
  onDeck(m, [G.estop.x, G.estop.y], () => {
    m.add("yellow", cyl(0.0145, 0.0035, { axis: "z", c: 0.0008 }), at(0, 0, 0.0018)).add("graphite", cyl(0.0125, 0.0095, { axis: "z" }), at(0, 0, 0.0082));
    m.add("red", lathe([[0, 0.0128], [0.0125, 0.0128], [0.0162, 0.0155], [0.0192, 0.0195], [0.02, 0.0245], [0.0197, 0.0295], [0.0168, 0.0338], [0.0105, 0.0357], [0, 0.036]], 40, 0.7).applyMatrix4(at(0, 0, 0, PI / 2)));
    m.add("nylon", cyl(0.0145, 0.004, { axis: "z", seg: 8 }), at(0, 0, -PLATE - 0.002)).add("graphite", cyl(0.0108, 0.009, { axis: "z" }), at(0, 0, -0.0078));
    m.both((s) => m.add("black", box(0.03, 0.0195, 0.046, 0.0015), at(0, s * 0.01, -0.035)).add(s > 0 ? "red" : "accent", box(0.0304, 0.012, 0.009, 0.0005), at(0, s * 0.01, -0.03)));
  });

function frontCamera(m: Mesher) {
  add(m, "petg", "on_kamera_yuvasi/kutu");
  add(m, "petg", "on_kamera_yuvasi/ayak");
  const { x, z, deep, high, lens: r } = P.front;
  m.within(at(x, 0, z, 0, (-G.front_camera.tilt_deg * PI) / 180), () => lens(m, deep + 0.0012, 0, high / 2, r - 0.0004, 0.013));
}

/** Uç panelin dış yüzü */
const END_X = 0.2795;
function lights(m: Mesher) {
  const { y, z, en, boy } = P.lamp;
  m.both((s) =>
    m.within(at(END_X, s * y, z), () => {
      m.add("alu", box(0.0022, en, boy, 0.0006), at(0.0011, 0, 0)).add("nylon", box(0.0026, en - 0.004, boy * 0.56, 0.0008), at(0.0028, 0, 0)).add("led", box(0.0012, en - 0.008, boy * 0.42, 0.0005), at(0.0038, 0, 0));
      m.both((k) => m.bolt(0.0022, k * (en / 2 - 0.004), -boy / 2 + 0.004, "x", 0.0022).bolt(0.0022, k * (en / 2 - 0.004), boy / 2 - 0.004, "x", 0.0022));
    }),
  );
}

/** Su geçirmez tek gözlü ultrasonik başlar. Ön ikisi ön panelle, arka ikisi arka panelle birlikte ayrılır. */
const sonar = (front: boolean) => (m: Mesher) => {
  add(m, "petg", "panel_uc/sensor_halka", "govde", front ? [0, 1] : [2, 3]);
  screws(m, front ? "sonar_on" : "sonar_arka");
  const [y, z] = front ? P.sonar.front : P.sonar.rear;
  const k = front ? 1 : -1;
  m.both((s) => {
    const x = (v: number) => k * (END_X + v);
    m.add("black", ring(P.sonar.r, 0.0088, 0.0185, { axis: "x" }), at(x(-0.0045), s * y, z)).add("alu", cyl(0.0088, 0.0012, { axis: "x", c: 0.0003 }), at(x(0.0034), s * y, z));
    m.add("graphite", cyl(0.0034, 0.0006, { axis: "x", c: 0 }), at(x(0.0042), s * y, z)).add("cable", tube([[x(-0.013), s * y, z], [x(-0.026), s * y, z - 0.002], [x(-0.036), s * (y - 0.012), z - 0.02]], 0.0022, { seg: 16 }));
  });
};

// ------------------------------------------------------------------ robotik kol

interface Servo {
  l: number;
  w: number;
  h: number;
  /** Mil ekseninin yakın uca uzaklığı */
  shaft: number;
  /** Çıkış yüzünden kulağın öteki yüzüne ve kulağın kalınlığı */
  lip: number;
  lipT: number;
  /** Kulakla birlikte tam boy, delik aralıkları */
  long: number;
  holes: [number, number];
  /** Çıkış yüzünden kolun dış yüzüne, kolun yarıçapı. Mikro servonun kolu artı biçimindedir. */
  horn: number;
  disc: number;
}
const { ds, std, mikro } = P.servo;
const DS5160: Servo = { l: ds.boy, w: ds.en, h: ds.yuk, shaft: ds.mil, lip: ds.kulak, lipT: 0.003, long: ds.delik_boy + 0.011, holes: [ds.delik_boy, ds.delik_en], horn: ds.kol, disc: 0.015 };
const DS3225: Servo = { l: std.boy, w: std.en, h: std.yuk, shaft: std.mil, lip: std.kulak, lipT: 0.0026, long: std.delik_boy + 0.0055, holes: [std.delik_boy, std.delik_en], horn: std.kol, disc: 0.01 };
const MICRO: Servo = { l: mikro.boy, w: mikro.en, h: mikro.alt + 0.004, shaft: mikro.mil, lip: 0.004, lipT: mikro.kulak, long: mikro.delik + 0.0044, holes: [mikro.delik, 0], horn: mikro.kol - 0.004, disc: 0.014 };

/** Servo: mil +y yönünde ve başlangıç noktasında, gövdenin çıkış yüzü y = 0, uzun kenarı −x yönünde */
function servo(m: Mesher, { l, w, h, shaft, lip, lipT, long, holes, horn, disc }: Servo, mt: THREE.Matrix4, arm = true) {
  m.within(mt, () => {
    const cx = shaft - l / 2;
    const small = holes[1] === 0;
    m.add("black", box(l, h * 0.27, w, w * 0.05), at(cx, -h * 0.135, 0)).add(small ? "black" : "aluDark", box(l * 0.998, h * 0.42, w * 0.998, w * 0.04), at(cx, -h * 0.48, 0)).add("black", box(l, h * 0.31, w, w * 0.05), at(cx, -h * 0.845, 0));
    m.both((s) => {
      const [a, b] = [l / 2 - 0.0005, long / 2];
      m.add("black", box(b - a, lipT, w * 0.97, lipT * 0.2), at(cx + (s * (a + b)) / 2, lipT / 2 - lip, 0));
      for (const k of holes[1] ? [-1, 1] : [0]) m.bolt(cx + (s * holes[0]) / 2, lipT - lip, (k * holes[1]) / 2, "y", Math.min(w * 0.12, 0.0032));
    });
    m.add("black", cyl(small ? w * 0.47 : w * 0.34, horn * 0.3), at(0, horn * 0.15, 0)).add("gold", cyl(w * 0.12, horn * 0.62), at(0, horn * 0.31, 0));
    if (arm && small) m.add("nylon", cyl(0.0035, 0.005), at(0, horn - 0.0026, 0)).add("nylon", box(2 * disc, 0.0017, 0.0044, 0.0006), at(0, horn - 0.001, 0)).add("nylon", box(0.0044, 0.0017, 2 * disc, 0.0006), at(0, horn - 0.001, 0));
    else if (arm) m.add("alu", cyl(disc, 0.0028), at(0, horn - 0.0014, 0)).add("alu", cyl(disc * 0.5, horn - 0.0028), at(0, (horn - 0.0028) / 2, 0));
    m.add("cable", tube([[cx - l / 2 + 0.001, -h * 0.9, 0], [cx - l / 2 - w * 0.2, -h * 0.92, 0], [cx - l / 2 - w * 0.34, -h * 0.97, w * 0.1]], Math.min(w * 0.08, 0.0018), { seg: 14 }));
  });
}

/** Güverteye bağlı yatak. Taban servosu güvertenin altında asılı durur, mili yukarı bakar. */
function armBase(m: Mesher) {
  add(m, "petg", "kol_tabani/yatak");
  add(m, "petg", "kol_tabani/aski");
  screws(m, "kol_taban");
  m.within(at(...JOINT.taban), () => {
    servo(m, DS3225, at(0, 0, P.arm.servo, PI / 2));
    for (const z of P.arm.bearings) m.add("steel", ring(0.011, 0.004, 0.007, { axis: "z" }), at(0, 0, z + 0.0035));
  });
}
const SH = LINKS.shoulder_height;
/** Döner tabla: karşılıklı iki DS5160 omuz plakalarını iki yandan sürer */
function armShoulder(m: Mesher) {
  const f = "taban";
  for (const id of ["kaplin", "ara_burc"] as const) add(m, "petg", `kol_tabani/${id}`, f);
  for (const id of ["tabla", "servo_sol", "servo_sag"] as const) add(m, "panel", `kol_tabani/${id}`, f);
  m.both((s) => servo(m, DS5160, at(0, s * (P.arm.plate + ds.kol), SH, s > 0 ? PI : 0)));
  const { jam, table } = P.arm;
  m.add("steel", cyl(0.0075, 0.0055, { axis: "z", seg: 6 }), at(0, 0, table - 0.00305)).add("steel", cyl(0.004, table - 0.0058 - jam[0], { axis: "z", seg: 16 }), at(0, 0, (table - 0.0058 + jam[0]) / 2)).add("steel", cyl(0.0075, jam[1] - jam[0], { axis: "z", seg: 6 }), at(0, 0, (jam[0] + jam[1]) / 2));
}
function armUpper(m: Mesher) {
  const L = LINKS.upper;
  const f = "ust_kol";
  for (const id of ["arka", "on_sol", "on_sag"] as const) add(m, "white", `kol_plakalari/${id}`, f);
  for (const id of ["ara_uzun", "ara_kisa", "kafes"] as const) add(m, "petg", `kol_plakalari/${id}`, f);
  add(m, "nylon", "dirsek_catali/burc", f);
  screws(m, "kol_ust", JOINT.ust_kol);
  // Dirsek servosu iki plakanın arasında durur, mili sol plakadan çıkar
  servo(m, DS5160, at(L, P.arm.elbow, 0));
  // Kılıflı kablo hattı tabladaki delikten gelir, iki plakanın arasından geçer
  m.add("sleeve", tube([[0.004, 0.004, -0.02], [0.004, 0.004, 0.002], [0.016, 0.004, 0.0165], [0.06, 0.004, 0.0215], [0.14, 0.004, 0.0205], [0.2, 0.004, 0.0235], [0.25, 0.004, 0.0255], [0.3, 0.002, 0.03]], 0.0034, { seg: 50 }));
}
function armFore(m: Mesher) {
  const L = LINKS.fore;
  const f = "on_kol";
  add(m, "panel", "dirsek_catali/catal", f);
  add(m, "panel", "dirsek_catali/bilek", f);
  add(m, "nylon", "dirsek_catali/burc", f);
  screws(m, "kol_on", JOINT.on_kol);
  const [a, b] = P.arm.tube;
  m.add("carbon", ring(P.mast.r, P.mast.r - 0.001, b - a, { axis: "x", c: 0.0002 }), at((a + b) / 2, 0, 0));
  servo(m, DS3225, at(L, P.arm.wrist, 0));
  m.add("sleeve", tube([[0, 0.002, 0.03], [0.05, 0.002, 0.0265], [0.1, 0, 0.0245], [0.14, 0, 0.0185], [0.2, 0, 0.0185], [0.222, 0.002, 0.0245], [0.245, 0.003, 0.0255], [0.262, 0.004, 0.022]], 0.003, { seg: 46 }));
}
/** Bilek eğim ekseninde: U braket ve dönüş servosu. Servonun mili +x, gövdesi −y yönündedir. */
function armWrist(m: Mesher) {
  add(m, "panel", "dirsek_catali/u_braket", "bilek");
  add(m, "petg", "dirsek_catali/halka", "bilek");
  screws(m, "bilek", JOINT.bilek);
  servo(m, MICRO, at(P.arm.u - mikro.kulak + MICRO.lip, 0, 0, PI, 0, -PI / 2));
}

/** Pençe: servo sağ dişliyi çevirir, sol dişli karşı yönde döner. Paralel kollar parmakları birbirine koşut tutar. */
export const CLAW = { a: [0.075, 0.0188], b: [0.0825, 0.03], len: 0.03, y0: 0.0108 } as const;
function gripper(m: Mesher) {
  const X = P.arm.tool;
  add(m, "petg", "dirsek_catali/takim", "takim");
  m.add("alu", box(0.002, 0.036, 0.022, 0.0006), at(X + 0.001, 0, 0)).boltCircle(X + 0.002, 0, 0, 0.009, 4, "x", 0.0026, PI / 4);
  const base = poly([[X + 0.0015, -0.018], [X + 0.007, -0.037], [X + 0.0265, -0.037], [X + 0.029, -0.022], [X + 0.0235, 0], [X + 0.029, 0.022], [X + 0.0265, 0.037], [X + 0.007, 0.037], [X + 0.0015, 0.018]], 0.004);
  m.both((s) => m.add("aluDark", plate(base, 0.002, { plane: "xy", bevel: 0.0004 }), at(0, 0, s * 0.0068)));
  m.both((s) => {
    for (const [x, y] of [CLAW.a, CLAW.b]) m.add("steel", cyl(0.0024, 0.0175, { axis: "z", seg: 14 }), at(x, s * y, 0)).bolt(x, s * y, 0.0078, "z", 0.0028);
  });
  // Servonun mili sağ dişlinin eksenindedir. Gövdesi, matkabın öteki yanında plakanın altına sarkar.
  servo(m, DS3225, at(CLAW.a[0], -CLAW.a[1], -0.0118, PI / 2, -PI / 2), false);
}
/** Dişli dilimi ve ana kol: uzunluk +x yönünde */
function clawGear(m: Mesher) {
  m.add("alu", plate(limb([{ p: [0, 0], w: 0.0085 }, { p: [CLAW.len, 0], w: 0.0052 }], [[0.36, 0.78, 0.4]]), 0.005, { plane: "xy", bevel: 0.0005 }));
  m.add("alu", cyl(0.0168, 0.005, { axis: "z", c: 0.0004 }));
  for (let i = 0; i < 22; i++) m.add("alu", box(0.0036, 0.0021, 0.0048, 0.0003, 1), at(0.0178 * Math.cos((i * PI) / 11), 0.0178 * Math.sin((i * PI) / 11), 0, 0, 0, (i * PI) / 11));
}
const clawLink = (m: Mesher) => m.add("aluDark", plate(limb([{ p: [0, 0], w: 0.0045 }, { p: [CLAW.len, 0], w: 0.0045 }]), 0.003, { plane: "xy", bevel: 0.0004 }));
/** Parmağın uzunluğunun ortası ve pedin kalınlığı */
const PAD_X = 0.1135;
const PAD_T = 0.003;
/** Kapalı konumda çizilir: iç yüz y = 0, uç x = 0,13 */
function finger(m: Mesher) {
  m.add("alu", plate(poly([[0.0965, PAD_T], [0.13, PAD_T], [0.1298, 0.0062], [0.12, 0.0128], [0.116, 0.0245], [0.106, 0.0245], [0.0965, 0.0128], [0.095, 0.0066]], 0.0025), 0.0125, { plane: "xy" }));
  const pad = shape("parmak_pedi/ped", coarse() ? 1 : 0);
  if (pad) m.add("rubber", pad, at(PAD_X, PAD_T, 0, PI / 2));
}
/** Matkap ekseni: pençenin yanında, ucu tutucuyla aynı hizada */
export const DRILL = [0, G.drill.y, G.drill.z] as const;
/** Pençe ucunun bilekten uzaklığı */
const TIP = LINKS.wrist;
function drillBody(m: Mesher) {
  add(m, "petg", "dirsek_catali/matkap", "takim");
  screws(m, "matkap", JOINT.takim);
  const X = P.arm.tool;
  const { en, boy } = P.drill;
  m.within(at(...DRILL), () => {
    m.add("steel", box(0.0155, en, boy, 0.0006), at(X + 0.0088, 0, 0)).add("gold", box(0.0092, en, boy, 0.0004), at(X + 0.0212, 0, 0)).add("steel", cyl(0.0015, 0.0095, { axis: "x", seg: 12 }), at(X + 0.0305, 0, 0));
  });
}
/** Matkap ekseninde dönen kaplin ve uç */
function drillBit(m: Mesher) {
  add(m, "petg", "matkap_kaplini/kaplin", "takim", undefined, [JOINT.takim[0], JOINT.takim[1] + DRILL[1], JOINT.takim[2] + DRILL[2]]);
  const r = P.drill.bit;
  const from = P.arm.tool + 0.0445;
  m.add("steel", cyl(r * 0.72, TIP - from - 0.004, { axis: "x", seg: 14 }), at((from + TIP - 0.004) / 2, 0, 0)).add("titan", new THREE.ConeGeometry(r, 0.005, 14).applyMatrix4(at(0, 0, 0, 0, 0, -PI / 2)), at(TIP - 0.0025, 0, 0));
  const turns = 15;
  const helix = Array.from({ length: turns * 2 }, (_, i): V3 => [TIP - 0.013 + (i / (turns * 2 - 1)) * 0.008, r * 0.8 * Math.cos(i * 0.5), r * 0.8 * Math.sin(i * 0.5)]);
  m.add("steel", tube(helix, r * 0.26, { seg: 90, radial: 5 }));
}
function armCamera(m: Mesher) {
  add(m, "petg", "dirsek_catali/kamera", "takim");
  screws(m, "kol_kamera", JOINT.takim);
  const { camera, camera_front: x, camera_lens: r } = P.arm;
  lens(m, x - 0.0004, 0, camera, r - 0.0003, 0.012);
}

const carouselBase = (m: Mesher) => {
  add(m, "petg", "karusel/kaide");
  add(m, "petg", "karusel/pul");
  screws(m, "karusel");
  servo(m, MICRO, at(G.carousel.x + P.carousel.servo, G.carousel.y, TOP + P.carousel.floor + MICRO.lip, PI / 2));
};
/** Karusel servosunun dişlisi: hazne ters yöne, iki kat hızla döner */
const carouselGear = (m: Mesher) => add(m, "accent", "karusel/servo_disli", "karusel_disli");
export const TUBE_R = G.carousel.tube_radius;
function carousel(m: Mesher) {
  add(m, "petg", "karusel/pinyon", "karusel");
  add(m, "panel", "karusel/hazne", "karusel");
  add(m, "nylon", "numune_tupu/tup", "karusel");
}
/** Dolan tüpün kapağı ve içindeki numune. Tüpün ekseninde. */
function tubeFill(m: Mesher) {
  const cap = shape("numune_tupu/kapak", coarse() ? 1 : 0);
  if (cap) m.add("accent", cap, at(0, 0, P.carousel.seat));
  m.add("sample", cyl(G.carousel.tube.inner / 2 - 0.0002, 0.03, { axis: "z", seg: 28 }), at(0, 0, P.carousel.seat + 0.0175));
}

/** Güverte kabloları tek rakordan çıkar, kelepçelerle güverteye yatırılır */
function harness(m: Mesher) {
  const z = TOP + 0.0035;
  const [gx, gy] = [G.gland.x, G.gland.y];
  /** Rakordan yukarı çıkıp s yönünde güverteye inen kablo */
  const line = (mat: MatName, s: 1 | -1, dx: number, r: number, ...rest: V3[]) => m.add(mat, tube([[gx + dx, gy + s * 0.004, TOP + 0.02], [gx + dx, gy + s * 0.006, TOP + 0.034], [gx + dx, gy + s * 0.02, TOP + 0.034], [gx + dx * 1.5, gy + s * 0.03, TOP + 0.014], ...rest], r, { seg: 90 }));
  // Kol hattı
  line("sleeve", 1, 0.001, 0.0034, [-0.165, 0.058, z], [-0.13, 0.074, z], [-0.05, 0.094, z], [0.05, 0.1, z], [0.12, 0.106, z], [0.162, 0.108, z], [0.17, 0.109, TOP + 0.006]);
  // Direk: kamera ve dönüş servoları
  line("cable", -1, 0.002, 0.0034, [-0.166, -0.04, z], [-0.14, -0.064, z], [-0.09, -0.08, z], [-0.02, -0.084, z], [0.07, -0.098, z], [0.12, -0.105, z], [0.146, -0.105, z]);
  // GNSS
  line("cable", -1, -0.006, 0.0018, [-0.186, -0.052, TOP + 0.0025], [-0.186, -0.082, TOP + 0.0025]);
  for (const [x, y, r] of [[-0.05, 0.094, 0.05], [0.05, 0.1, 0.06], [-0.02, -0.084, 0], [0.07, -0.098, -0.15]] as const) m.add("graphite", box(0.007, 0.016, 0.0085, 0.0015), at(x, y, TOP + 0.0038, 0, 0, r));
  m.add("graphite", cyl(0.019, 0.008, { axis: "z", seg: 6 }), at(gx, gy, TOP + 0.004)).add("graphite", cyl(0.015, 0.016, { axis: "z", c: 0.002, r2: 0.0135 }), at(gx, gy, TOP + 0.016)).add("rubber", cyl(0.0095, 0.002, { axis: "z" }), at(gx, gy, TOP + 0.0243));
  m.add("graphite", cyl(0.019, 0.006, { axis: "z", seg: 6 }), at(gx, gy, TOP - PLATE - 0.003));
}

const make = (fn: (m: Mesher) => unknown): PartMesh => {
  const m = new Mesher();
  fn(m);
  return m.build();
};

const BUILD = {
  chassis, deck, differential, differentialBase, differentialUnder, diffLink, battery, computer, controllers, drivers, power, imu, mast, mastGear, mastYoke, head, lidarBase, lidarHead, gnss, hgaBase, hgaYoke, hgaDish, whip, estop,
  frontCamera, lights, armBase, armShoulder, armUpper, armFore, armWrist, gripper, clawGear, clawLink, finger, drillBody, drillBit, armCamera, carouselBase, carouselGear, carousel, tubeFill, harness,
  sonarFront: sonar(true), sonarRear: sonar(false),
  frontPanel: (m: Mesher) => endPanel(m, "on"), rearPanel: (m: Mesher) => endPanel(m, "arka"),
  panelL: (m: Mesher) => sidePanel(m, 1), panelR: (m: Mesher) => sidePanel(m, -1),
  rockerL: (m: Mesher) => rocker(m, 1), rockerR: (m: Mesher) => rocker(m, -1), bogieL: (m: Mesher) => bogie(m, 1), bogieR: (m: Mesher) => bogie(m, -1),
  wheelL: (m: Mesher) => wheel(m, 1), wheelR: (m: Mesher) => wheel(m, -1),
  motorFrontL: (m: Mesher) => motor(m, "front", 1), motorMiddleL: (m: Mesher) => motor(m, "middle", 1), motorRearL: (m: Mesher) => motor(m, "rear", 1),
  motorFrontR: (m: Mesher) => motor(m, "front", -1), motorMiddleR: (m: Mesher) => motor(m, "middle", -1), motorRearR: (m: Mesher) => motor(m, "rear", -1),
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
