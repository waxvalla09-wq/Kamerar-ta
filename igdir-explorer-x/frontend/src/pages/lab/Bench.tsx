import { download } from "@/lib/download";
import type { CameraControls } from "@react-three/drei";
import { Line } from "@react-three/drei";
import { type ThreeEvent, useFrame } from "@react-three/fiber";
import { type RefObject, use, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { PARTS, SHELL } from "@/lib/parts";
import { SPEC } from "@/lib/spec";
import { useLab, type ViewId } from "@/stores/lab";
import { Label } from "@/three/labels";
import { cloneJoints, readTwin, REST } from "@/three/rover/joints";
import { dust, ledLevel, materials } from "@/three/rover/materials";
import { printed } from "@/three/rover/printed";
import { RoverRig } from "@/three/rover/rig";
import { attachSensorViews, type SensorId } from "@/three/rover/sensors";

const LENGTH = SPEC.geometry.wheel_x.front * 2 + SPEC.wheel.radius * 2;
const WIDTH = SPEC.geometry.track + SPEC.wheel.width;
export const DIMENSIONS = { length: LENGTH, width: WIDTH, height: SPEC.geometry.mast.head_z + 0.025, wheelbase: SPEC.geometry.wheel_x.front * 2, track: SPEC.geometry.track, clearance: SPEC.geometry.body.bottom };

const approach = (a: number, b: number, step: number) => a + Math.sign(b - a) * Math.min(Math.abs(b - a), step);

/** Laboratuvar sahnesindeki rover: seçim, görünürlük ve eklem hareketleri */
export function BenchRover({ onRig }: { onRig: (r: RoverRig) => void }) {
  use(printed());
  const { rig, views } = useMemo(() => {
    const r = new RoverRig({ pickable: true });
    return { rig: r, views: attachSensorViews(r) };
  }, []);
  const joints = useRef(cloneJoints(REST));
  const explode = useRef(0);
  const down = useRef<[number, number] | null>(null);
  useEffect(() => {
    onRig(rig);
    if (import.meta.env.DEV) Object.assign(window, { __lab: useLab, __rig: rig });
    dust.value = 0;
    ledLevel.value = 0.35;
    (materials().led as THREE.MeshStandardMaterial).emissiveIntensity = 0.8;
  }, [rig, onRig]);

  const { selected, hovered, hidden, shell, focusOnly, sensors } = useLab();
  useEffect(() => {
    const ghost = new Set<string>();
    if (shell) SHELL.forEach((p) => ghost.add(p));
    if (focusOnly && selected) PARTS.forEach((p) => p.id !== selected && ghost.add(p.id));
    rig.show({ hidden, selected, hovered, ghost });
  }, [rig, hidden, selected, hovered, shell, focusOnly]);
  useEffect(() => {
    for (const [id, o] of Object.entries(views)) o.visible = sensors.has(id as SensorId);
  }, [views, sensors]);

  useFrame((_, dt) => {
    const s = useLab.getState();
    const j = joints.current;
    if (s.source === "twin") {
      readTwin(j);
      Object.assign(j.pose, { x: 0, y: 0, z: 0, yaw: 0 });
    } else {
      Object.assign(j.pose, REST.pose);
      j.pan = approach(j.pan, s.pan, 90 * dt);
      j.tilt = approach(j.tilt, s.tilt, 60 * dt);
      const speeds = [70, 60, 75, 100, 130];
      j.arm = j.arm.map((q, i) => approach(q, s.arm[i], speeds[i] * dt));
      j.gripper = approach(j.gripper, s.gripper, 60 * dt);
      j.wheels = j.wheels.map((w) => (w + s.wheelSpeed * dt) % (Math.PI * 200));
      const k = 1 - Math.exp(-dt * 6);
      const r = s.suspension * 0.24;
      j.rocker = [j.rocker[0] + (r - j.rocker[0]) * k, j.rocker[1] + (-r - j.rocker[1]) * k];
      j.bogie = [j.bogie[0] + (-r * 1.3 - j.bogie[0]) * k, j.bogie[1] + (r * 1.3 - j.bogie[1]) * k];
      j.drilling = s.drilling;
      j.samples = s.samples;
      j.carousel += ((-(s.samples % 6) * Math.PI) / 3 - j.carousel) * k * 0.4;
    }
    rig.update(j, dt);
    explode.current += (s.explode - explode.current) * (1 - Math.exp(-dt * 7));
    rig.explode(explode.current);
  });

  const part = (e: ThreeEvent<MouseEvent | PointerEvent>) => (e.object.userData.part as string | undefined) ?? null;
  return (
    <primitive
      object={rig.root}
      onPointerMove={(e: ThreeEvent<PointerEvent>) => {
        e.stopPropagation();
        const id = part(e);
        if (id !== useLab.getState().hovered) useLab.setState({ hovered: id });
      }}
      onPointerOut={() => useLab.setState({ hovered: null })}
      onPointerDown={(e: ThreeEvent<PointerEvent>) => {
        down.current = [e.clientX, e.clientY];
      }}
      onClick={(e: ThreeEvent<MouseEvent>) => {
        e.stopPropagation();
        const d = down.current;
        if (d && Math.hypot(e.clientX - d[0], e.clientY - d[1]) > 5) return; // sürükleme seçim sayılmaz
        const id = part(e);
        useLab.setState({ selected: id === useLab.getState().selected ? null : id });
      }}
    />
  );
}

/** Ana ölçüler: teknik resimdeki gibi oklu çizgiler (three.js ekseninde) */
export function Dimensions() {
  const l = LENGTH / 2;
  const w = WIDTH / 2;
  const h = DIMENSIONS.height;
  const rows: { a: [number, number, number]; b: [number, number, number]; ext: [number, number, number]; text: string }[] = [
    { a: [-l, 0.002, w + 0.16], b: [l, 0.002, w + 0.16], ext: [0, 0, -0.14], text: `${Math.round(LENGTH * 1000)} mm` },
    { a: [l + 0.16, 0.002, -w], b: [l + 0.16, 0.002, w], ext: [-0.14, 0, 0], text: `${Math.round(WIDTH * 1000)} mm` },
    { a: [-l - 0.12, 0, -w], b: [-l - 0.12, h, -w], ext: [0.06, 0, 0], text: `${Math.round(h * 1000)} mm` },
    { a: [0, 0, w + 0.05], b: [0, DIMENSIONS.clearance, w + 0.05], ext: [0, 0, -0.03], text: `Açıklık ${Math.round(DIMENSIONS.clearance * 1000)} mm` },
  ];
  const add = (p: [number, number, number], q: [number, number, number]) => p.map((v, i) => v + q[i]) as [number, number, number];
  return (
    <group>
      {rows.map((r) => (
        <group key={r.text}>
          <Line points={[r.a, r.b]} color="#f5b84b" lineWidth={1.4} />
          <Line points={[r.a, add(r.a, r.ext)]} color="#f5b84b" lineWidth={0.8} transparent opacity={0.5} />
          <Line points={[r.b, add(r.b, r.ext)]} color="#f5b84b" lineWidth={0.8} transparent opacity={0.5} />
          {[r.a, r.b].map((p, i) => (
            <mesh key={i} position={p}>
              <sphereGeometry args={[0.006, 10, 10]} />
              <meshBasicMaterial color="#f5b84b" />
            </mesh>
          ))}
          <Label center position={r.a.map((v, i) => (v + r.b[i]) / 2) as [number, number, number]}>
            <span className="num pointer-events-none whitespace-nowrap rounded-[3px] border border-amber/40 bg-void/85 px-1.5 py-0.5 text-[11.5px] font-medium text-amber">{r.text}</span>
          </Label>
        </group>
      ))}
    </group>
  );
}

const VIEWS: Record<ViewId, [number, number, number]> = { persp: [1.95, 0.97, 2.08], front: [3.1, 0.02, 0], side: [0, 0.02, 3.1], back: [-3.1, 0.02, 0], top: [0.001, 3.3, 0] };

export function goView(c: CameraControls | null, id: ViewId, explode: number) {
  const k = 1 + explode * 0.62;
  const y = 0.43 + explode * 0.12;
  const [px, py, pz] = VIEWS[id];
  void c?.setLookAt(px * k, py * k + y, pz * k, 0, y, 0, true);
}

export function focusPart(c: CameraControls | null, rig: RoverRig | null, id: string) {
  if (!c || !rig) return;
  const b = rig.bounds(id);
  if (b.isEmpty()) return;
  const center = b.getCenter(new THREE.Vector3());
  const r = Math.max(b.getSize(new THREE.Vector3()).length() / 2, 0.05);
  const dir = c.getPosition(new THREE.Vector3()).sub(center).normalize();
  if (dir.y < 0.1) dir.setY(0.2).normalize();
  const p = center.clone().addScaledVector(dir, Math.max(r * 4.2, 0.4));
  void c.setLookAt(p.x, p.y, p.z, center.x, center.y, center.z, true);
}

/** GLB yazıcısı veri dokularını birleştiremiyor. Bu dokular tuvale kopyalanır, malzemenin kendisi değişmez. */
function exportable(m: THREE.Material, done: Map<THREE.Texture, THREE.Texture>) {
  const out = m.clone();
  for (const [k, t] of Object.entries(m)) {
    if (!(t instanceof THREE.DataTexture)) continue;
    let c = done.get(t);
    if (!c) {
      const { data, width, height } = t.image as { data: Uint8Array; width: number; height: number };
      const el = document.createElement("canvas");
      [el.width, el.height] = [width, height];
      el.getContext("2d")!.putImageData(new ImageData(new Uint8ClampedArray(data), width, height), 0, 0);
      c = new THREE.CanvasTexture(el);
      Object.assign(c, { flipY: t.flipY, wrapS: t.wrapS, wrapT: t.wrapT, colorSpace: t.colorSpace, channel: t.channel });
      c.repeat.copy(t.repeat);
      c.offset.copy(t.offset);
      done.set(t, c);
    }
    Object.assign(out, { [k]: c });
  }
  return out;
}

export function useRigExport(rig: RefObject<RoverRig | null>) {
  return async () => {
    if (!rig.current) return;
    const [{ GLTFExporter }, { mergeVertices }] = await Promise.all([import("three/examples/jsm/exporters/GLTFExporter.js"), import("three/examples/jsm/utils/BufferGeometryUtils.js")]);
    const out = new RoverRig({ shadows: false });
    out.root.name = "IGDIR-EXPLORER-X";
    const shared = new Map<THREE.BufferGeometry, THREE.BufferGeometry>();
    const mats = new Map<THREE.Material, THREE.Material>();
    const textures = new Map<THREE.Texture, THREE.Texture>();
    out.root.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const own = o.material as THREE.Material;
      if (!mats.has(own)) mats.set(own, exportable(own, textures));
      o.material = mats.get(own)!;
      // Ekte yalnız parça kimliği kalır: malzeme başvurusu dosyaya bütün dokularıyla yeniden yazılıyordu
      o.userData = { part: o.userData.part };
      let g = shared.get(o.geometry);
      if (!g) {
        const src = o.geometry.clone();
        src.boundsTree = undefined;
        shared.set(o.geometry, (g = mergeVertices(src, 1e-5)));
      }
      o.geometry = g;
    });
    const buf = (await new GLTFExporter().parseAsync(out.root, { binary: true })) as ArrayBuffer;
    download(new Blob([buf], { type: "model/gltf-binary" }), "igdir-explorer-x.glb");
  };
}
