import { CameraControls } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef } from "react";
import * as THREE from "three";
import type { Terrain } from "@/lib/world";
import type { CameraMode } from "@/stores/view";
import type { Stage } from "./WorldScene";

const TAU = Math.PI * 2;
const diff = (a: number, b: number) => ((((a - b + Math.PI) % TAU) + TAU) % TAU) - Math.PI;

/** Rover'ı izleyen kamera. Takip, serbest, harita ve rover üzerindeki iki kameranın gözünden bakış. */
export function FollowCamera({ world, stage, mode, distance = 3.4, offset = 0, rise = 0 }: { world: Terrain; stage: Stage; mode: CameraMode; distance?: number; /** Panellerin arkasında kalmaması için odağın yatay kaydırması (-1..1) */ offset?: number; /** Dikey kaydırma: artı değer görüntüyü yukarı alır */ rise?: number }) {
  const ref = useRef<CameraControls>(null);
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const size = useThree((s) => s.size);
  const yaw = useRef<number | null>(null);
  const goal = useRef(new THREE.Vector3());
  const eye = mode === "front" || mode === "mast";

  useEffect(() => {
    camera.fov = eye ? 62 : 38;
    camera.setViewOffset(size.width, size.height, eye ? 0 : -offset * size.width * 0.5, eye ? 0 : rise * size.height * 0.5, size.width, size.height);
    camera.updateProjectionMatrix();
    return () => camera.clearViewOffset();
  }, [camera, eye, offset, rise, size]);

  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    c.enabled = !eye;
    if (eye) return;
    const f = stage.focus;
    goal.current.copy(f);
    yaw.current = null;
    if (mode === "map") {
      c.minPolarAngle = 0;
      c.maxPolarAngle = 1.1;
      c.minDistance = 8;
      c.maxDistance = world.data.size * 2.2;
      const [x, y] = world.center;
      void c.setLookAt(x, world.data.size * (rise ? 1.95 : 1.72), 0.001 - y, x, 0, -y, true);
    } else {
      c.minPolarAngle = 0.12;
      c.maxPolarAngle = 1.54;
      c.minDistance = 1.1;
      c.maxDistance = 60;
      const a = stage.joints.pose.yaw + (mode === "chase" ? Math.PI + 0.42 : 0.62);
      const k = mode === "chase" ? distance : distance * 0.94;
      void c.setLookAt(f.x + Math.cos(a) * k, f.y + k * 0.36, f.z - Math.sin(a) * k, f.x, f.y, f.z, false);
    }
    if (import.meta.env.DEV) Object.assign(window, { __controls: c, __stage: stage });
  }, [mode, world]); // eslint-disable-line react-hooks/exhaustive-deps

  // Süre kısılmaz: kareler seyrekken de kamera rover'ın gerisinde kalmaz, üstel izleme uzun adımda da kararlıdır
  useFrame((_, dt) => {
    const c = ref.current;
    if (eye) {
      const o = stage.rig?.eyes[mode === "front" ? "front" : "mast"];
      if (!o) return;
      o.updateWorldMatrix(true, false);
      const m = o.matrixWorld;
      camera.position.setFromMatrixPosition(m);
      // Rover kameraları +x yönüne bakar, three.js kamerası -z yönüne
      const x = new THREE.Vector3().setFromMatrixColumn(m, 0);
      const up = new THREE.Vector3().setFromMatrixColumn(m, 2);
      camera.position.addScaledVector(x, 0.03);
      camera.up.copy(up);
      camera.lookAt(camera.position.clone().add(x));
      camera.up.set(0, 1, 0);
      return;
    }
    if (!c || mode === "map") return;
    const k = 1 - Math.exp(-dt * 7);
    if (goal.current.distanceTo(stage.focus) > 4) goal.current.copy(stage.focus);
    goal.current.lerp(stage.focus, k);
    void c.moveTo(goal.current.x, goal.current.y, goal.current.z, false);
    if (mode === "chase") {
      const now = stage.joints.pose.yaw;
      yaw.current ??= now;
      const d = diff(now, yaw.current) * (1 - Math.exp(-dt * 1.8));
      yaw.current += d;
      if (Math.abs(d) > 1e-5) void c.rotate(d, 0, false);
    }
    c.update(0);
    // Kamera arazinin altına giremez
    const g = world.height(camera.position.x, -camera.position.z) + 0.22;
    if (camera.position.y < g) {
      camera.position.y = g;
      camera.lookAt(goal.current);
    }
  }, -1);

  return <CameraControls ref={ref} makeDefault smoothTime={0.32} draggingSmoothTime={0.08} dollySpeed={0.8} truckSpeed={mode === "map" ? 1 : 0} />;
}
