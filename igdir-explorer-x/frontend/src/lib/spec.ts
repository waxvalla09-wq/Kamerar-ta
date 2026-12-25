import raw from "@data/rover_spec.json";

/** Rover ölçüleri: simülasyon, 3D model, URDF ve belgeler aynı dosyayı kullanır. */
export const SPEC = raw;
export const G = raw.geometry;
export const WHEEL_R = raw.wheel.radius;
export const WHEEL_W = raw.wheel.width;
export const PIVOT_Z = G.rocker_pivot.z;
export const LINKS = raw.arm.links;
export const LIDAR_RANGE = raw.sensors.lidar.range;

/** Telemetri dizilerindeki tekerlek sırası */
export const WHEELS = [
  { id: "sol_on", name: "Sol ön", x: G.wheel_x.front, side: 1 },
  { id: "sol_orta", name: "Sol orta", x: G.wheel_x.middle, side: 1 },
  { id: "sol_arka", name: "Sol arka", x: G.wheel_x.rear, side: 1 },
  { id: "sag_on", name: "Sağ ön", x: G.wheel_x.front, side: -1 },
  { id: "sag_orta", name: "Sağ orta", x: G.wheel_x.middle, side: -1 },
  { id: "sag_arka", name: "Sağ arka", x: G.wheel_x.rear, side: -1 },
] as const;

export const TOTAL_MASS = raw.mass_budget.reduce((s, m) => s + m.kg, 0);

const rad = Math.PI / 180;

/** Kol ileri kinematiği (backend core/arm.py ile aynı). Gövde ekseninde metre. */
export function armTip(q: number[]): [number, number, number] {
  const [q1, q2, q3, q4] = q.map((v) => v * rad);
  const a2 = q2;
  const a3 = q2 + q3;
  const a4 = q2 + q3 + q4;
  const r = LINKS.upper * Math.cos(a2) + LINKS.fore * Math.cos(a3) + LINKS.wrist * Math.cos(a4);
  const z = LINKS.shoulder_height + LINKS.upper * Math.sin(a2) + LINKS.fore * Math.sin(a3) + LINKS.wrist * Math.sin(a4);
  return [G.arm_base.x + r * Math.cos(q1), G.arm_base.y + r * Math.sin(q1), G.arm_base.z + z];
}
