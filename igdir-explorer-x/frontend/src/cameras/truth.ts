import * as THREE from "three";
import { clamp } from "@/lib/format";
import type { MapState } from "@/lib/types";
import type { WorldModel } from "@/lib/world";
import type { Joints } from "@/three/rover/rig";
import type { Detection, Guide } from "./feeds";
import { bend, MARGIN } from "./sensor";

const V = new THREE.Vector3();
type P3 = [number, number, number];

/** Dünya noktasını (ROS ekseni) mercek bozulması dahil görüntü konumuna çevirir. Kameranın arkasındaysa null. */
export function projector(cam: THREE.PerspectiveCamera, k: number) {
  const inv = cam.matrixWorldInverse;
  return ([x, y, z]: P3): [number, number, number] | null => {
    V.set(x, z, -y).applyMatrix4(inv);
    const depth = -V.z;
    if (depth < 0.05) return null;
    V.applyMatrix4(cam.projectionMatrix);
    const [px, py] = bend(V.x * MARGIN, (V.y * MARGIN) / cam.aspect, k);
    return [px * 0.5 + 0.5, 0.5 - py * cam.aspect * 0.5, depth];
  };
}
type Project = ReturnType<typeof projector>;

function boxOf(project: Project, pts: P3[]): [number, number, number, number] | null {
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const p of pts) {
    const q = project(p);
    if (!q) return null;
    x0 = Math.min(x0, q[0]);
    x1 = Math.max(x1, q[0]);
    y0 = Math.min(y0, q[1]);
    y1 = Math.max(y1, q[1]);
  }
  const full = (x1 - x0) * (y1 - y0);
  const [a, b, c, d] = [clamp(x0, 0, 1), clamp(y0, 0, 1), clamp(x1, 0, 1), clamp(y1, 0, 1)];
  // Büyük bölümü kadraj dışında kalan nesne sayılmaz
  if ((c - a) * (d - b) < full * 0.3 || c - a < 0.002) return null;
  return [a, b, c - a, d - b];
}

const RING = Array.from({ length: 14 }, (_, i) => (i / 14) * Math.PI * 2);

/** Kameranın kadrajındaki gerçek nesneler. Simüle algılayıcının girdisi ve OpenCV sonuçlarının ölçütüdür. */
export function truthBoxes(world: WorldModel, cam: THREE.PerspectiveCamera, k: number, j: Joints, map: MapState | null, height: number, haze: number, night: boolean): Detection[] {
  const project = projector(cam, k);
  const eye: P3 = [cam.position.x, -cam.position.z, cam.position.y];
  const { x: rx, y: ry, yaw } = j.pose;
  const out: Detection[] = [];
  const width = height * cam.aspect;
  const seen = (top: P3) => !world.occluded(eye, top);
  const bearing = (x: number, y: number) => (Math.atan2(Math.sin(Math.atan2(y - ry, x - rx) - yaw), Math.cos(Math.atan2(y - ry, x - rx) - yaw)) * 180) / Math.PI;
  const push = (d: Omit<Detection, "conf" | "distance" | "bearing">, x: number, y: number, ease: number) => {
    const dist = Math.hypot(x - rx, y - ry);
    const px = Math.sqrt(d.box[2] * width * d.box[3] * height);
    const conf = clamp(ease - 0.62 * Math.exp(-px / 15) - haze * dist * 0.012 - (night ? dist * 0.045 : 0), 0, 0.99);
    if (conf >= 0.35) out.push({ ...d, conf, distance: dist, bearing: bearing(x, y) });
  };

  // Dar görüş açısında uzaktaki kayalar da seçilir
  const least = 0.011 * Math.tan((cam.fov * Math.PI) / 360) * cam.aspect;
  world.data.rocks.forEach(([x, y, r, h], i) => {
    const d = Math.hypot(x - eye[0], y - eye[1]);
    if (d > 60 || r / d < least) return;
    const z = world.height(x, y);
    // Kayanın en geniş yeri yerin biraz üstündedir, tepesi daralır
    const box = boxOf(project, [...RING.flatMap((a): P3[] => [[x + Math.cos(a) * r * 0.93, y + Math.sin(a) * r * 0.93, z + h * 0.16], [x + Math.cos(a) * r * 0.45, y + Math.sin(a) * r * 0.45, z + h * 0.93]]), [x, y, z + h * 0.02]]);
    if (!box || !seen([x, y, z + h * 0.8])) return;
    const b = Math.abs(bearing(x, y));
    const dr = Math.hypot(x - rx, y - ry);
    push({ id: `r${i}`, kind: "kaya", label: "Kaya", box, threat: h > 0.12 && dr < 3.5 && Math.sin((b * Math.PI) / 180) * dr < 0.45 + r && b < 80 }, x, y, 0.98);
  });
  for (const s of world.data.samples) {
    if (Math.hypot(s.x - eye[0], s.y - eye[1]) > 24) continue;
    const box = boxOf(project, RING.map((a): P3 => [s.x + Math.cos(a) * 0.95, s.y + Math.sin(a) * 0.95, world.height(s.x + Math.cos(a) * 0.95, s.y + Math.sin(a) * 0.95)]));
    if (!box || !seen([s.x, s.y, world.height(s.x, s.y) + 0.12])) continue;
    push({ id: s.id, kind: "numune", label: `${s.name} (${s.id})`, box }, s.x, s.y, 0.96);
  }
  for (const h of world.data.hazards) {
    const d = Math.hypot(h.x - eye[0], h.y - eye[1]);
    if (d > 26 || d < h.r * 1.05 || !(map?.hazards.has(h.id) ?? h.known_from_orbit)) continue;
    const box = boxOf(project, RING.map((a): P3 => [h.x + Math.cos(a) * h.r, h.y + Math.sin(a) * h.r, world.height(h.x + Math.cos(a) * h.r, h.y + Math.sin(a) * h.r)]));
    if (!box || !seen([h.x, h.y, world.height(h.x, h.y) + 0.3])) continue;
    push({ id: h.id, kind: "tehlike", label: h.name, box }, h.x, h.y, 0.9);
  }
  const b = world.data.base;
  const [bx, by] = [b.x - Math.cos(b.yaw) * 2.7, b.y - Math.sin(b.yaw) * 2.7];
  if (Math.hypot(bx - eye[0], by - eye[1]) < 45) {
    const z = world.height(bx, by);
    const box = boxOf(project, RING.flatMap((a): P3[] => [[bx + Math.cos(a) * 0.75, by + Math.sin(a) * 0.75, z], [bx + Math.cos(a) * 0.12, by + Math.sin(a) * 0.12, z + 3]]));
    if (box && seen([bx, by, z + 2.6])) push({ id: "us", kind: "istasyon", label: "Üs istasyonu", box }, bx, by, 0.97);
  }

  // Öndeki kayanın tamamen örttüğü nesneler görünmez
  out.sort((p, q) => (p.distance ?? 0) - (q.distance ?? 0));
  return out.filter((d, i) => {
    if (d.kind !== "kaya") return true;
    return !out.slice(0, i).some((o) => {
      if (o.kind !== "kaya") return false;
      const ix = Math.min(d.box[0] + d.box[2], o.box[0] + o.box[2]) - Math.max(d.box[0], o.box[0]);
      const iy = Math.min(d.box[1] + d.box[3], o.box[1] + o.box[3]) - Math.max(d.box[1], o.box[1]);
      return ix > 0 && iy > 0 && ix * iy > d.box[2] * d.box[3] * 0.72;
    });
  });
}

/** Zemin düzlemindeki uzaklık çizgileri ve teker koridoru. Düzlem, rover'ın bastığı zemin kabul edilir. */
export function groundGuide(cam: THREE.PerspectiveCamera, k: number, base: THREE.Object3D): Guide {
  const project = projector(cam, k);
  base.updateWorldMatrix(true, false);
  const at = (x: number, y: number) => {
    V.set(x, y, 0).applyMatrix4(base.matrixWorld);
    return project([V.x, -V.z, V.y]);
  };
  const line = (pts: [number, number][]) => pts.map(([x, y]) => at(x, y)).filter((p): p is [number, number, number] => !!p).map(([u, v]): [number, number] => [u, v]);
  const lines: Guide["lines"] = [];
  for (const d of [1, 2, 4]) lines.push({ d, pts: line([-0.42, -0.2, 0, 0.2, 0.42].map((y) => [d, y])) });
  for (const y of [-0.42, 0.42]) lines.push({ d: null, pts: line(Array.from({ length: 24 }, (_, i) => [0.55 + (i / 23) * 3.45, y])) });
  return { lines: lines.filter((l) => l.pts.length > 1) };
}
