import { Html } from "@react-three/drei";
import { type ThreeEvent, useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { cx, fmt } from "@/lib/format";
import { LIDAR_RANGE } from "@/lib/spec";
import type { Terrain } from "@/lib/world";
import { useTelemetry } from "@/stores/telemetry";
import type { Stage } from "./WorldScene";

type P2 = [number, number];

/** Araziyi izleyen şerit. Tepe arkasında kalan bölümü soluk görünür. */
export function Ribbon({ world, points, color, width = 0.07, dash = 0, opacity = 0.95, flow = 0, lift = 0.05 }: { world: Terrain; points: P2[]; color: string; width?: number; dash?: number; opacity?: number; flow?: number; lift?: number }) {
  const { geo, front, back } = useMemo(() => {
    const pts: P2[] = [];
    for (let i = 0; i + 1 < points.length; i++) {
      const [a, b] = [points[i], points[i + 1]];
      const n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.2));
      for (let k = 0; k < n; k++) pts.push([a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n]);
    }
    if (points.length) pts.push(points[points.length - 1]);
    const n = pts.length;
    const pos = new Float32Array(n * 6);
    const side = new Float32Array(n * 6);
    const uv = new Float32Array(n * 4);
    const idx: number[] = [];
    let s = 0;
    for (let i = 0; i < n; i++) {
      const [x, y] = pts[i];
      const [px, py] = pts[Math.max(i - 1, 0)];
      const [qx, qy] = pts[Math.min(i + 1, n - 1)];
      const l = Math.hypot(qx - px, qy - py) || 1;
      const nx = -(qy - py) / l;
      const ny = (qx - px) / l;
      if (i) s += Math.hypot(x - px, y - py);
      for (const e of [0, 1]) {
        const k = e ? 1 : -1;
        const h = world.height(x, y);
        pos.set([x, h + lift, -y], i * 6 + e * 3);
        // Yan vektör: şerit yamaca yatık durur
        side.set([nx * k, (world.height(x + nx * k * width, y + ny * k * width) - h) / width, -ny * k], i * 6 + e * 3);
        uv.set([e ? 1 : -1, s], i * 4 + e * 2);
      }
      if (i + 1 < n) idx.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    geo.setAttribute("aSide", new THREE.BufferAttribute(side, 3));
    geo.setIndex(idx);
    const mat = (alpha: number, test: boolean) =>
      new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, depthTest: test, side: THREE.DoubleSide,
        uniforms: { uC: { value: new THREE.Color(color) }, uA: { value: alpha }, uT: { value: 0 }, uDash: { value: dash }, uW: { value: width }, uPx: { value: 0.001 } },
        vertexShader: `attribute vec3 aSide; uniform float uW, uPx; varying vec2 vU; varying float vK;
void main(){ float d = max(-(modelViewMatrix*vec4(position,1.)).z, .1); float w = max(uW, d*uPx*1.7); vK = w/uW; vU = uv;
 gl_Position = projectionMatrix*modelViewMatrix*vec4(position + aSide*w + vec3(0., d*.0012, 0.),1.); }`,
        fragmentShader: `varying vec2 vU; varying float vK; uniform vec3 uC; uniform float uA, uT, uDash;
void main(){ float e = 1.-smoothstep(.55,1.,abs(vU.x)); float a = e;
 if (uDash > 0.) { float D = uDash*exp2(ceil(log2(max(vK,1.)))); float f = fract((vU.y - uT*D/uDash)/D); a *= mix(.32, 1., smoothstep(.0,.12,f)*smoothstep(.62,.5,f)); }
 gl_FragColor = vec4(uC*1.15, a*uA);
 #include <colorspace_fragment>
}`,
      });
    return { geo, front: mat(opacity, true), back: mat(opacity * 0.2, false) };
  }, [world, points, color, width, dash, opacity, lift]);
  useEffect(
    () => () => {
      geo.dispose();
      front.dispose();
      back.dispose();
    },
    [geo, front, back],
  );
  useFrame(({ camera, size }, dt) => {
    front.uniforms.uPx.value = back.uniforms.uPx.value = (2 * Math.tan(((camera as THREE.PerspectiveCamera).fov * Math.PI) / 360)) / size.height;
    if (flow) {
      front.uniforms.uT.value += dt * flow;
      back.uniforms.uT.value = front.uniforms.uT.value;
    }
  });
  if (points.length < 2) return null;
  return (
    <group>
      <mesh geometry={geo} material={back} renderOrder={6} raycast={() => undefined} frustumCulled={false} />
      <mesh geometry={geo} material={front} renderOrder={7} raycast={() => undefined} frustumCulled={false} />
    </group>
  );
}

/** Etkin rota. Rover ilerledikçe arkada kalan bölüm silinir. */
export function RouteLine({ world }: { world: Terrain }) {
  const points = useTelemetry((s) => s.route.points);
  const pose = useTelemetry((s) => s.rover?.pose);
  const rest = useMemo(() => {
    if (!points || !pose) return points ?? [];
    let best = 0;
    let d = Infinity;
    points.forEach(([x, y], i) => {
      const q = Math.hypot(x - pose.x, y - pose.y);
      if (q < d) [d, best] = [q, i];
    });
    return [[pose.x, pose.y] as P2, ...points.slice(best + 1)];
  }, [points, pose && Math.round(pose.x * 4), pose && Math.round(pose.y * 4)]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!rest.length) return null;
  return <Ribbon world={world} points={rest} color="#3fe0cf" dash={0.7} flow={0.9} width={0.06} />;
}

const STATUS = {
  open: { color: "#a9d8f5", text: "Açık" },
  sampled: { color: "#57d99a", text: "Alındı" },
  failed: { color: "#ff6b61", text: "Alınamadı" },
} as const;

function Beam({ color, height, active }: { color: string; height: number; active: boolean }) {
  const mat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
        uniforms: { uC: { value: new THREE.Color(color) }, uA: { value: active ? 0.75 : 0.34 } },
        vertexShader: "varying vec2 vU; void main(){ vU = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }",
        fragmentShader: "varying vec2 vU; uniform vec3 uC; uniform float uA; void main(){ gl_FragColor = vec4(uC, uA*pow(1.-vU.y,1.7)); }",
      }),
    [color, active],
  );
  useEffect(() => () => mat.dispose(), [mat]);
  return (
    <mesh position-y={height / 2} material={mat} renderOrder={5} raycast={() => undefined}>
      <cylinderGeometry args={[0.028, 0.028, height, 12, 1, true]} />
    </mesh>
  );
}

function Pulse({ color, radius = 0.55 }: { color: string; radius?: number }) {
  const mat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, depthTest: false, side: THREE.DoubleSide,
        uniforms: { uC: { value: new THREE.Color(color) }, uT: { value: 0 } },
        vertexShader: "varying vec2 vP; void main(){ vP = position.xy; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }",
        fragmentShader: `varying vec2 vP; uniform vec3 uC; uniform float uT; void main(){ float r = length(vP); float w = fwidth(r)*1.3;
 float a = (1.-smoothstep(w, w*2.2, abs(r-.62)))*.9; float p = fract(uT*.55); a += (1.-smoothstep(w*1.5, w*3., abs(r-.2-p*.78)))*(1.-p)*.7;
 float an = atan(vP.y,vP.x); a += step(.9, abs(cos(an*2.)))*(1.-smoothstep(w,w*2.,abs(r-.8)-.09))*.8; gl_FragColor = vec4(uC, a);
 #include <colorspace_fragment>
}`,
      }),
    [color],
  );
  useEffect(() => () => mat.dispose(), [mat]);
  useFrame((_, dt) => (mat.uniforms.uT.value += dt));
  return (
    <mesh rotation-x={-Math.PI / 2} position-y={0.08} material={mat} renderOrder={8} scale={radius} raycast={() => undefined}>
      <planeGeometry args={[2, 2]} />
    </mesh>
  );
}

export interface Pin {
  id: string;
  name: string;
  x: number;
  y: number;
  status: keyof typeof STATUS;
}
type PinProps = { selected?: string | null; onSelect?: (id: string) => void; labels?: boolean; scores?: Record<string, number> };

/** Numune hedefleri: durumuna göre renklenen işaret ve etiket */
export function Pins({ world, items, selected, onSelect, labels = true, scores }: { world: Terrain; items: Pin[] } & PinProps) {
  const active = useTelemetry((s) => s.rover?.mission?.target ?? null);
  return (
    <group>
      {items.map((s) => {
        const on = active === s.id;
        const c = on ? "#f5b84b" : STATUS[s.status].color;
        return (
          <group key={s.id} position={[s.x, world.height(s.x, s.y), -s.y]}>
            <Beam color={c} height={on ? 2.6 : 1.7} active={on} />
            {(on || selected === s.id) && <Pulse color={c} radius={0.9} />}
            {labels && (
              <Html position={[0, on ? 2.75 : 1.85, 0]} center zIndexRange={[4, 0]} pointerEvents={onSelect ? "auto" : "none"}>
                <button
                  type="button"
                  onClick={() => onSelect?.(s.id)}
                  className={cx("flex cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-[3px] border bg-void/80 px-1.5 py-0.5 text-[11.5px] leading-4 transition-colors", selected === s.id ? "border-cyan text-ink" : "border-white/15 text-soft hover:border-white/40 hover:text-ink")}
                >
                  <span className="font-semibold" style={{ color: c }}>
                    {s.id}
                  </span>
                  <span>{s.name}</span>
                  {scores?.[s.id] !== undefined && <span className="num font-medium text-ink">{fmt(scores[s.id])}</span>}
                </button>
              </Html>
            )}
          </group>
        );
      })}
    </group>
  );
}

/** Arazinin numune noktaları */
export function TargetMarkers({ world, ...rest }: { world: Terrain } & PinProps) {
  const targets = useTelemetry((s) => s.map?.targets);
  const items = useMemo(() => world.data.samples.map((s): Pin => ({ id: s.id, name: s.name, x: s.x, y: s.y, status: targets?.[s.id]?.status ?? "open" })), [world, targets]);
  return <Pins world={world} items={items} {...rest} />;
}

/** Uzaktan bakıldığında rover'ın yerini ve yönünü gösteren, ekranda sabit boyutlu ok */
export function RoverArrow({ stage }: { stage: Stage }) {
  const ref = useRef<THREE.Group>(null);
  const geo = useMemo(() => {
    const arrow = (k: number) => {
      const g = new THREE.ShapeGeometry(new THREE.Shape([new THREE.Vector2(1 * k, 0), new THREE.Vector2(-0.8 * k, 0.72 * k), new THREE.Vector2(-0.42 * k, 0), new THREE.Vector2(-0.8 * k, -0.72 * k)]));
      g.rotateX(-Math.PI / 2);
      return g;
    };
    return [arrow(1.42), arrow(1)];
  }, []);
  useEffect(() => () => geo.forEach((g) => g.dispose()), [geo]);
  useFrame(({ camera, size }) => {
    const g = ref.current;
    if (!g) return;
    const d = camera.position.distanceTo(stage.focus);
    g.visible = d > 24;
    g.position.copy(stage.focus).y += 0.5;
    g.rotation.y = stage.joints.pose.yaw;
    g.scale.setScalar(((d * Math.tan(((camera as THREE.PerspectiveCamera).fov * Math.PI) / 360) * 2) / size.height) * 11);
  });
  return (
    <group ref={ref} visible={false}>
      {geo.map((g, i) => (
        <mesh key={i} geometry={g} renderOrder={20 + i} raycast={() => undefined}>
          <meshBasicMaterial color={i ? "#e8f1f7" : "#04070c"} depthTest={false} transparent toneMapped={false} />
        </mesh>
      ))}
    </group>
  );
}

export function GoalMarker({ world }: { world: Terrain }) {
  // Canlı kipte rota gelmeden önce de operatörün verdiği hedef görünür
  const goal = useTelemetry((s) => s.rover?.nav?.goal ?? (s.mode === "live" ? s.route.goal : null));
  const target = useTelemetry((s) => s.rover?.mission?.target ?? null);
  if (!goal || target) return null;
  return (
    <group position={[goal[0], world.height(goal[0], goal[1]), -goal[1]]}>
      <Beam color="#3fe0cf" height={2} active />
      <Pulse color="#3fe0cf" radius={0.7} />
    </group>
  );
}

/** LiDAR'ın son turundaki yansımalar. Yakın olanlar sarı ve kırmızıya döner. */
export function ScanCloud({ world, stage, lift = 0.16 }: { world: Terrain; stage: Stage; /** Noktaların zeminden yüksekliği */ lift?: number }) {
  const scan = useTelemetry((s) => s.scan);
  const ref = useRef<THREE.Points>(null);
  const { geo, mat } = useMemo(() => {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(240 * 3), 3));
    geo.setAttribute("aD", new THREE.BufferAttribute(new Float32Array(240), 1));
    const mat = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false,
      uniforms: { uR: { value: LIDAR_RANGE } },
      vertexShader: "attribute float aD; varying float vD; void main(){ vD = aD; vec4 mv = modelViewMatrix*vec4(position,1.); gl_Position = projectionMatrix*mv; gl_PointSize = clamp(46./-mv.z, 3., 11.); if (aD < 0.) gl_Position = vec4(2.,2.,2.,1.); }",
      fragmentShader: `varying float vD; void main(){ float r = length(gl_PointCoord-.5); if (r > .5) discard;
 vec3 c = mix(vec3(1.,.15,.10), vec3(.92,.48,.07), smoothstep(.5,1.1,vD)); c = mix(c, vec3(.05,.75,.63), smoothstep(1.1,2.6,vD));
 gl_FragColor = vec4(c*1.3, .92*smoothstep(.5,.32,r)*mix(1.,.55,smoothstep(3.,12.,vD)));
 #include <colorspace_fragment>
}`,
    });
    return { geo, mat };
  }, []);
  useEffect(() => () => { geo.dispose(); mat.dispose(); }, [geo, mat]);
  useEffect(() => {
    if (!scan) return;
    const { x, y, z, yaw } = stage.joints.pose;
    const pos = geo.attributes.position as THREE.BufferAttribute;
    const d = geo.attributes.aD as THREE.BufferAttribute;
    const n = Math.min(scan.length, 240);
    for (let i = 0; i < n; i++) {
      const r = scan[i] < 0 ? -1 : scan[i] / 100;
      const a = -Math.PI + (i / n) * Math.PI * 2 + yaw;
      const px = x + Math.cos(a) * r;
      const py = y + Math.sin(a) * r;
      pos.setXYZ(i, px, Math.max(world.height(px, py) + lift, z + 0.05), -py);
      d.setX(i, r);
    }
    pos.needsUpdate = d.needsUpdate = true;
  }, [scan, geo, stage, world, lift]);
  return <points ref={ref} geometry={geo} material={mat} frustumCulled={false} renderOrder={6} raycast={() => undefined} />;
}

/** Fareyle arazide nokta seçme: imlecin altındaki koordinatı gösterir, tıklanınca bildirir. */
export function GroundPicker({ world, onPick }: { world: Terrain; onPick: (x: number, y: number) => void }) {
  const [at, setAt] = useState<[number, number, number] | null>(null);
  const down = useRef<P2 | null>(null);
  const hit = (e: ThreeEvent<PointerEvent | MouseEvent>) => {
    const { origin: o, direction: d } = e.ray;
    return world.raycast([o.x, -o.z, o.y], [d.x, -d.z, d.y]);
  };
  return (
    <>
      <mesh
        frustumCulled={false}
        onPointerMove={(e) => setAt(hit(e))}
        onPointerLeave={() => setAt(null)}
        onPointerDown={(e) => (down.current = [e.clientX, e.clientY])}
        onClick={(e) => {
          const p = down.current;
          if (p && Math.hypot(e.clientX - p[0], e.clientY - p[1]) > 5) return;
          const h = hit(e);
          if (h) onPick(h[0], h[1]);
        }}
      >
        <sphereGeometry args={[900, 8, 6]} />
        <meshBasicMaterial side={THREE.BackSide} colorWrite={false} depthWrite={false} depthTest={false} />
      </mesh>
      {at && (
        <group position={[at[0], at[2], -at[1]]}>
          <Pulse color="#f5b84b" radius={0.6} />
          <Html center zIndexRange={[6, 5]} pointerEvents="none">
            <span className="num block -translate-y-7 whitespace-nowrap rounded-[3px] bg-void/85 px-1.5 py-0.5 text-[11.5px] text-amber">
              {fmt(at[0], 1)}, {fmt(at[1], 1)}
            </span>
          </Html>
        </group>
      )}
    </>
  );
}

/** Rover'ın önündeki en yakın engel */
export function ObstacleMarker({ stage }: { stage: Stage }) {
  const o = useTelemetry((s) => s.rover?.obstacle);
  if (!o?.distance || o.level === "clear") return null;
  const { x, y, z, yaw } = stage.joints.pose;
  const a = yaw + ((o.bearing ?? 0) * Math.PI) / 180;
  const c = o.level === "stop" ? "#ff6b61" : "#f5b84b";
  return (
    <group position={[x + Math.cos(a) * o.distance, z + 0.25, -(y + Math.sin(a) * o.distance)]}>
      <Html center zIndexRange={[5, 0]} pointerEvents="none">
        <span className="num whitespace-nowrap rounded-[3px] border bg-void/85 px-1.5 py-0.5 text-[12px] font-semibold" style={{ color: c, borderColor: c }}>
          Engel {fmt(o.distance, 2)} m
        </span>
      </Html>
    </group>
  );
}
