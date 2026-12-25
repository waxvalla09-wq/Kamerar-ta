import * as THREE from "three";
import { materials } from "@/three/rover/materials";
import { at, box, cyl, lathe, Mesher, plate, rrect, tube } from "@/three/rover/mesher";
import type { WorldModel } from "@/lib/world";

let cache: ReturnType<Mesher["build"]> | null = null;

/** Üs istasyonu: haberleşme direği, güç kutusu ve iki güneş paneli. Rover ekseninde z yukarıdır. */
function station() {
  if (cache) return cache;
  const m = new Mesher();
  // Güç kutusu
  m.add("white", box(0.62, 0.42, 0.34, 0.02), at(0, 0, 0.29));
  m.add("graphite", box(0.66, 0.46, 0.03, 0.006), at(0, 0, 0.115));
  m.add("graphite", box(0.5, 0.012, 0.2, 0.004), at(0, 0.212, 0.29));
  m.add("accent", box(0.5, 0.004, 0.012, 0.001), at(0, 0.219, 0.17));
  for (let i = 0; i < 7; i++) m.add("black", box(0.012, 0.01, 0.2, 0.002), at(-0.22 + i * 0.036, -0.212, 0.29));
  m.add("status", box(0.05, 0.004, 0.012, 0.001), at(0.2, 0.22, 0.34));
  for (const [x, y] of [[0.27, 0.17], [0.27, -0.17], [-0.27, 0.17], [-0.27, -0.17]]) {
    m.add("aluDark", cyl(0.014, 0.13, { axis: "z" }), at(x, y, 0.065));
    m.add("graphite", cyl(0.045, 0.012, { axis: "z" }), at(x, y, 0.006));
  }
  // Direk: üç ayak, teleskopik gövde
  const mx = -0.05;
  for (let i = 0; i < 3; i++) {
    const a = (i * Math.PI * 2) / 3 + 0.4;
    m.add("aluDark", tube([[mx + 0.02 * Math.cos(a), 0.02 * Math.sin(a), 0.98], [mx + 0.55 * Math.cos(a), 0.55 * Math.sin(a), 0.02]], 0.012, { seg: 2 }));
    m.add("graphite", cyl(0.04, 0.014, { axis: "z" }), at(mx + 0.55 * Math.cos(a), 0.55 * Math.sin(a), 0.012));
  }
  m.add("alu", cyl(0.028, 1.2, { axis: "z" }), at(mx, 0, 1.0));
  m.add("aluDark", cyl(0.034, 0.05, { axis: "z" }), at(mx, 0, 1.6));
  m.add("alu", cyl(0.02, 0.95, { axis: "z" }), at(mx, 0, 2.05));
  m.add("accent", cyl(0.03, 0.02, { axis: "z" }), at(mx, 0, 2.5));
  // Sektör antenleri
  for (const s of [-0.5, 0.5]) {
    const g = at(mx + 0.09 * Math.cos(s), 0.09 * Math.sin(s), 2.28, 0, 0.12, s);
    m.add("white", box(0.03, 0.13, 0.4, 0.012), g);
    m.add("graphite", box(0.03, 0.05, 0.08, 0.004), g.clone().multiply(at(-0.028)));
  }
  m.add("black", cyl(0.007, 0.42, { axis: "z" }), at(mx, 0, 2.72));
  m.add("red", lathe([[0, 0], [0.018, 0.002], [0.02, 0.03], [0.012, 0.045], [0, 0.048]], 20), at(mx, 0.05, 2.5, Math.PI / 2));
  // Güneş panelleri
  for (const s of [1, -1]) {
    const base = at(0.02, s * 0.78, 0.42, s * 0.42);
    m.add("gloss", plate(rrect(0.98, 0.72, 0.008), 0.018, { plane: "xy" }), base.clone().multiply(at(0, 0, 0.004)));
    m.add("alu", plate(rrect(1.0, 0.74, 0.01), 0.014, { plane: "xy" }), base.clone().multiply(at(0, 0, -0.01)));
    for (let i = 1; i < 6; i++) m.add("steel", box(0.0025, 0.7, 0.001, 0.0003), base.clone().multiply(at(-0.49 + i * 0.163, 0, 0.0235)));
    for (let i = 1; i < 4; i++) m.add("steel", box(0.96, 0.0025, 0.001, 0.0003), base.clone().multiply(at(0, -0.36 + i * 0.18, 0.0235)));
    m.add("aluDark", tube([[0.02, s * 0.2, 0.3], [0.02, s * 0.5, 0.34], [0.02, s * 0.78, 0.4]], 0.014, { seg: 10 }));
    m.add("aluDark", tube([[0.3, s * 0.98, 0.31], [0.3, s * 1.02, 0.0]], 0.01, { seg: 2 }));
    m.add("aluDark", tube([[-0.26, s * 0.98, 0.31], [-0.26, s * 1.02, 0.0]], 0.01, { seg: 2 }));
  }
  // Kablo ve kalibrasyon hedefi
  m.add("cable", tube([[0.3, 0.05, 0.2], [0.42, 0.1, 0.03], [0.7, 0.05, 0.014], [1.05, -0.06, 0.012]], 0.009));
  m.add("graphite", box(0.03, 0.24, 0.17, 0.004), at(0.34, 0.3, 0.09, 0, -0.35));
  m.add("nylon", box(0.004, 0.22, 0.15, 0.002), at(0.356, 0.3, 0.095, 0, -0.35));
  (["red", "accent", "yellow", "black"] as const).forEach((c, i) => m.add(c, box(0.003, 0.04, 0.05, 0.001), at(0.36, 0.225 + i * 0.05, 0.095, 0, -0.35)));
  return (cache = m.build());
}

export function buildStation(world: WorldModel) {
  const { x, y, yaw } = world.data.base;
  const g = new THREE.Group();
  g.rotation.x = -Math.PI / 2;
  const inner = new THREE.Group();
  // Kalkış alanını açık bırakmak için rover'ın arkasına kurulur
  const bx = x - 2.7 * Math.cos(yaw);
  const by = y - 2.7 * Math.sin(yaw);
  inner.position.set(bx, by, world.height(bx, by));
  inner.rotation.z = yaw;
  g.add(inner);
  for (const { mat, geo } of station()) {
    const mesh = new THREE.Mesh(geo, materials()[mat]);
    mesh.castShadow = mesh.receiveShadow = true;
    mesh.raycast = () => undefined;
    inner.add(mesh);
  }
  return g;
}
