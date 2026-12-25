import { armTip } from "@/lib/spec";
import { frames } from "@/stores/telemetry";
import { type Joints, REST } from "./rig";

const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));
const turn = (a: number, b: number, t: number) => a + wrap(b - a) * t;

export const cloneJoints = (j: Joints): Joints => ({ ...j, pose: { ...j.pose }, rocker: [...j.rocker], bogie: [...j.bogie], wheels: [...j.wheels], arm: [...j.arm], hga: [...j.hga] });

/** Son iki telemetri karesinin arasını doldurur. Gelmeyen alanlar (canlı kip) son değerinde kalır. */
export function readTwin(out: Joints, now = performance.now(), home?: { x: number; y: number }): Joints {
  const { prev, next, prevAt, nextAt } = frames;
  if (!next) return out;
  const p = prev ?? next;
  const span = Math.max(nextAt - prevAt, 16);
  const t = Math.min((now - nextAt) / span, 1.25);
  const a = p.pose;
  const b = next.pose;
  if (a && b) {
    const jump = Math.hypot(a.x - b.x, a.y - b.y) > 2;
    const k = jump ? 1 : t;
    out.pose.x = mix(a.x, b.x, k);
    out.pose.y = mix(a.y, b.y, k);
    out.pose.z = mix(a.z, b.z, k);
    out.pose.yaw = turn(a.yaw, b.yaw, k);
    if (b.pitch !== null) out.pose.pitch = mix(a.pitch ?? b.pitch, b.pitch, k);
    if (b.roll !== null) out.pose.roll = mix(a.roll ?? b.roll, b.roll, k);
  }
  if (p.suspension && next.suspension)
    for (const i of [0, 1] as const) {
      out.rocker[i] = mix(p.suspension.rocker[i], next.suspension.rocker[i], t);
      out.bogie[i] = mix(p.suspension.bogie[i], next.suspension.bogie[i], t);
    }
  if (p.wheels && next.wheels)
    for (let i = 0; i < 6; i++) {
      const w0 = p.wheels.angle[i];
      const w1 = next.wheels.angle[i];
      if (w0 !== null && w1 !== null) out.wheels[i] = Math.abs(w1 - w0) > 6 ? w1 : mix(w0, w1, t);
    }
  if (p.mast && next.mast) {
    out.pan = mix(p.mast.pan ?? out.pan, next.mast.pan ?? out.pan, t);
    out.tilt = mix(p.mast.tilt ?? out.tilt, next.mast.tilt ?? out.tilt, t);
  }
  if (p.arm && next.arm) {
    for (let i = 0; i < 5; i++) out.arm[i] = mix(p.arm.q[i] ?? out.arm[i], next.arm.q[i] ?? out.arm[i], t);
    out.gripper = mix(p.arm.gripper ?? out.gripper, next.arm.gripper ?? out.gripper, t);
    out.drilling = next.arm.drilling ?? false;
  }
  const n = next.mission?.samples.length ?? 0;
  out.samples = n;
  // Sıradaki boş tüp kolun bırakma noktasına gelir
  out.carousel += ((-(n % 6) * Math.PI) / 3 - out.carousel) * 0.04;
  if (home) out.hga[0] = turn(out.hga[0], Math.atan2(home.y - out.pose.y, home.x - out.pose.x) - out.pose.yaw, 0.05);
  return out;
}

export { armTip, REST };
