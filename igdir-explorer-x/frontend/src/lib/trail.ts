import { frames, useTelemetry } from "@/stores/telemetry";

/**
 * Rover'ın geçtiği yolun izi. Kayıt, 3D sahne açık olmasa da sürer; sayfa değişince iz kaybolmaz.
 * Her örnek: x, y, yaw, kat edilen yol.
 */
export const CAP = 2600;
const STEP = 0.06;
export const path = new Float32Array(CAP * 4);
let head = 0;
let total = 0;
let epoch = 0;
let last: { x: number; y: number; yaw: number } | null = null;

export const trackLog = {
  get total() {
    return total;
  },
  get epoch() {
    return epoch;
  },
  /** Eskiden yeniye x, y noktaları */
  points(): [number, number][] {
    const n = Math.min(total, CAP);
    return Array.from({ length: n }, (_, i) => {
      const k = ((head - n + i + CAP) % CAP) * 4;
      return [path[k], path[k + 1]];
    });
  },
  clear() {
    head = total = 0;
    last = null;
    epoch++;
  },
  push(x: number, y: number, yaw: number) {
    if (last) {
      const d = Math.hypot(x - last.x, y - last.y);
      if (d > 1.5) this.clear();
      else if (d < STEP && Math.abs(Math.atan2(Math.sin(yaw - last.yaw), Math.cos(yaw - last.yaw))) < 0.09) return;
    }
    const s = last ? path[((head + CAP - 1) % CAP) * 4 + 3] + Math.max(Math.hypot(x - last.x, y - last.y), 0.02) : 0;
    path.set([x, y, yaw, s], head * 4);
    head = (head + 1) % CAP;
    total++;
    last = { x, y, yaw };
  },
};

useTelemetry.subscribe((s, p) => {
  // Odometri ve harita ekseni ayrı yerlerden başlar: birinden ötekine geçince eski iz silinir
  if (s.worldRev !== p.worldRev || s.mode !== p.mode || s.rover?.pose?.frame !== p.rover?.pose?.frame) trackLog.clear();
  const pose = frames.next?.pose;
  if (pose) trackLog.push(pose.x, pose.y, pose.yaw);
});

const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));

/** Rover'ın o andaki yeri: son iki telemetri karesinin arası doldurulur. */
export function poseAt(now: number): { x: number; y: number; yaw: number } | null {
  const b = frames.next?.pose;
  if (!b) return null;
  const a = frames.prev?.pose ?? b;
  if (Math.hypot(a.x - b.x, a.y - b.y) > 2) return b;
  const t = Math.min((now - frames.nextAt) / Math.max(frames.nextAt - frames.prevAt, 16), 1.25);
  return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, yaw: a.yaw + wrap(b.yaw - a.yaw) * t };
}
