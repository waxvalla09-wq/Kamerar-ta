import type { CameraControls } from "@react-three/drei";
import { type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { Expand, FlaskConical, RotateCcw, Shrink } from "lucide-react";
import { type RefObject, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import * as THREE from "three";
import { cx } from "@/lib/format";
import { PART, PARTS } from "@/lib/parts";
import { softwareGL } from "@/lib/gl";
import { cloneJoints, REST } from "@/three/rover/joints";
import { dust, highlight, ledLevel, materials } from "@/three/rover/materials";
import { RoverRig } from "@/three/rover/rig";
import { Studio } from "@/three/Studio";
import { Button } from "@/ui/controls";
import type { GuideStep, Vec } from "./data";

/** Rover ekseni (x ileri, y sol, z yukarı) → three.js */
const three = ([x, y, z]: Vec): Vec => [x, z, -y];
const calm = () => softwareGL() || window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export interface Marker {
  no: number;
  item: string;
  name: string;
  at: Vec;
}

/** O adıma kadar takılmış parçalar. Adımın kendi parçaları açık konumdan yerine oturur. */
function Assembly({ step, order, markers, points, apart, hovered, onHover, onPick, onRig }: { step: GuideStep; order: Map<string, number>; markers: Marker[]; points: RefObject<THREE.Vector3[]>; apart: boolean; hovered: string | null; onHover: (part: string | null) => void; onPick: (part: string) => void; onRig: (r: RoverRig) => void }) {
  const rig = useMemo(() => new RoverRig({ pickable: true }), []);
  const joints = useRef(cloneJoints(REST));
  const open = useRef(0);
  const wait = useRef(0);
  const glow = useRef(0);
  const down = useRef<[number, number] | null>(null);
  useEffect(() => {
    onRig(rig);
    dust.value = 0;
    ledLevel.value = 0.35;
    (materials().led as THREE.MeshStandardMaterial).emissiveIntensity = 0.8;
  }, [rig, onRig]);

  const own = useMemo(() => new Set(PARTS.filter((p) => p.step === step.id).map((p) => p.id)), [step]);
  useEffect(() => {
    const ghost = new Set(step.view.ghost);
    const hidden = new Set(step.view.hide);
    for (const p of PARTS) if (order.get(p.step)! > step.no && !ghost.has(p.id)) hidden.add(p.id);
    rig.show({ hidden, ghost, focus: new Set(step.view.focus), selected: null });
    // Kadraj, parçalar yerindeyken ve kol bu adımın duruşundayken ölçülür
    rig.explode(0);
    rig.update({ ...joints.current, arm: step.view.arm ?? REST.arm }, 0);
    points.current = markers.map((m) => new THREE.Vector3(...three(m.at)));
    for (const id of step.view.focus.length && !step.view.whole ? step.view.focus : PARTS.map((p) => p.id)) {
      const { min, max } = rig.bounds(id);
      if (!hidden.has(id) && min.x < max.x) for (let i = 0; i < 8; i++) points.current.push(new THREE.Vector3(i & 1 ? max.x : min.x, i & 2 ? max.y : min.y, i & 4 ? max.z : min.z));
    }
    glow.current = 1;
    if (!calm()) [open.current, wait.current] = [0.62, 0.45];
  }, [rig, step, order]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => rig.show({ hovered }), [rig, hovered]);

  useFrame((_, raw) => {
    // Açılış hareketi uzun süren ilk karede atlanmasın diye adım kısılır. Yazılımsal çizimde açılış yoktur, kareler ise seyrektir
    const dt = Math.min(raw, calm() ? 1 : 0.1);
    const j = joints.current;
    const arm = step.view.arm ?? REST.arm;
    const k = calm() ? 1 : 1 - Math.exp(-dt * 4);
    j.arm = j.arm.map((q, i) => q + (arm[i] - q) * k);
    rig.update(j, dt);
    wait.current = Math.max(wait.current - dt, 0);
    if (!wait.current) open.current += ((apart ? 1 : 0) - open.current) * (1 - Math.exp(-dt * (apart ? 5 : 3)));
    rig.explode(open.current, own.size ? own : undefined);
    glow.current *= Math.exp(-dt * 0.9);
    highlight.focus.uniforms.uGain.value = 0.34 + glow.current * 0.6;
    highlight.focus.uniforms.uBase.value = glow.current * 0.16;
  });

  const part = (e: ThreeEvent<MouseEvent | PointerEvent>) => (e.object.userData.part as string | undefined) ?? null;
  return (
    <primitive
      object={rig.root}
      onPointerMove={(e: ThreeEvent<PointerEvent>) => (e.stopPropagation(), onHover(part(e)))}
      onPointerOut={() => onHover(null)}
      onPointerDown={(e: ThreeEvent<PointerEvent>) => (down.current = [e.clientX, e.clientY])}
      onClick={(e: ThreeEvent<MouseEvent>) => {
        e.stopPropagation();
        const d = down.current;
        if (d && Math.hypot(e.clientX - d[0], e.clientY - d[1]) > 5) return;
        const id = part(e);
        if (id) onPick(id);
      }}
    />
  );
}

const GAP = 25;
/** Numaraları takılma noktalarının üstüne taşır. Üst üste gelenler iter, uzaklaşan numara noktasına ince çizgiyle bağlanır. */
function Project({ markers, layer }: { markers: Marker[]; layer: RefObject<HTMLDivElement | null> }) {
  const v = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ camera, size }) => {
    const el = layer.current;
    if (!el) return;
    const at = markers.map((m) => {
      v.set(...three(m.at)).project(camera);
      return [(v.x * 0.5 + 0.5) * size.width, (0.5 - v.y * 0.5) * size.height, v.z] as const;
    });
    const p = at.map(([x, y]) => [x, y]);
    for (let n = 0; n < 24; n++)
      for (let i = 0; i < p.length; i++)
        for (let j = i + 1; j < p.length; j++) {
          let dx = p[j][0] - p[i][0];
          let dy = p[j][1] - p[i][1];
          let d = Math.hypot(dx, dy);
          if (d >= GAP) continue;
          if (d < 0.5) [dx, dy, d] = [Math.cos(j * 2.4), Math.sin(j * 2.4), 1];
          const k = (GAP - d) / 2 / d;
          p[i][0] -= dx * k;
          p[i][1] -= dy * k;
          p[j][0] += dx * k;
          p[j][1] += dy * k;
        }
    p.forEach(([x, y], i) => {
      const [ax, ay, z] = at[i];
      const out = z > 1 || ax < 4 || ay < 4 || ax > size.width - 4 || ay > size.height - 4;
      const b = el.children[i + 1] as HTMLElement | undefined;
      if (b) {
        b.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%)`;
        b.style.visibility = out ? "hidden" : "visible";
      }
      el.children[0].children[i]?.setAttribute("d", out || Math.hypot(x - ax, y - ay) < 9 ? "" : `M${ax},${ay}L${x},${y}`);
    });
    el.style.opacity = "1";
  });
  return null;
}

/** Bakış yönü adımdan gelir. Uzaklık, konu olan parçalar ve numaralar alana sığacak kadar seçilir. */
function Shot({ step, points, controls, nonce }: { step: GuideStep; points: RefObject<THREE.Vector3[]>; controls: RefObject<CameraControls | null>; nonce: number }) {
  const aspect = useThree((s) => s.size.width / Math.max(s.size.height, 1));
  const ready = useThree((s) => s.controls);
  const first = useRef(true);
  const shape = Math.round(aspect * 20);
  useEffect(() => {
    if (!ready || !points.current.length) return;
    const dir = new THREE.Vector3(...three(step.view.camera)).sub(new THREE.Vector3(...three(step.view.target))).normalize();
    const right = new THREE.Vector3(0, 1, 0).cross(dir).normalize();
    const up = dir.clone().cross(right);
    const tan = Math.tan(THREE.MathUtils.degToRad(16));
    // Her nokta için "bu uzaklıkta kenara değer" koşulu çözülür, dört kenarın en sıkısı uzaklığı ve merkezi verir
    const [tx, ty] = [tan * aspect * 0.92, tan * 0.8];
    const edge = { r: -Infinity, l: -Infinity, u: -Infinity, d: -Infinity };
    for (const c of points.current) {
      const [x, y, z] = [c.dot(right), c.dot(up), c.dot(dir)];
      edge.r = Math.max(edge.r, z + x / tx);
      edge.l = Math.max(edge.l, z - x / tx);
      edge.u = Math.max(edge.u, z + y / ty);
      edge.d = Math.max(edge.d, z - y / ty);
    }
    const plane = Math.max((edge.r + edge.l) / 2, (edge.u + edge.d) / 2);
    const mid = right.multiplyScalar((tx * (edge.r - edge.l)) / 2).addScaledVector(up, (ty * (edge.u - edge.d)) / 2);
    const depth = points.current.reduce((n, c) => n + c.dot(dir), 0) / points.current.length;
    mid.addScaledVector(dir, depth);
    const eye = mid.clone().addScaledVector(dir, Math.max(plane - depth, 0.45));
    void controls.current?.setLookAt(eye.x, eye.y, eye.z, mid.x, mid.y, mid.z, !first.current && !calm());
    first.current = false;
  }, [step, ready, shape, nonce]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

export function Stage({ step, order, markers, active, onActive, onPick, className }: { step: GuideStep; order: Map<string, number>; markers: Marker[]; active: string | null; onActive: (item: string | null) => void; onPick: (item: string) => void; className?: string }) {
  const controls = useRef<CameraControls>(null);
  const layer = useRef<HTMLDivElement>(null);
  const points = useRef<THREE.Vector3[]>([]);
  const [apart, setApart] = useState(false);
  const [part, setPart] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);
  useEffect(() => setApart(false), [step]);
  const onRig = useCallback((r: RoverRig) => {
    if (import.meta.env.DEV) Object.assign(window, { __rig: r });
  }, []);
  const itemOf = (id: string) => {
    const base = PART.get(id)?.base;
    return step.mounts.find((m) => m.part === base)?.item ?? null;
  };
  // Listede üstüne gelinen kalemin parçası modelde de parlar
  const mount = step.mounts.find((m) => m.item === active);
  const hovered = part ?? (mount?.part && !mount.at ? (PARTS.find((p) => p.base === mount.part)?.id ?? null) : null);
  const own = PARTS.some((p) => p.step === step.id && p.id !== "sasi");

  const close = (m: Marker) => {
    const c = controls.current;
    if (!c) return;
    const [x, y, z] = three(m.at);
    const dir = c.getPosition(new THREE.Vector3()).sub(new THREE.Vector3(x, y, z)).normalize().multiplyScalar(0.62);
    void c.setLookAt(x + dir.x, y + Math.max(dir.y, 0.12), z + dir.z, x, y, z, true);
  };

  return (
    <div className={cx("relative overflow-hidden rounded-[6px] border border-line bg-[radial-gradient(90%_70%_at_50%_42%,#111d2a,#070c14_70%)]", className)}>
      <Studio ref={controls} camera={three(step.view.camera)} target={three(step.view.target)}>
        <Assembly step={step} order={order} markers={markers} points={points} apart={apart} hovered={hovered} onHover={setPart} onPick={(id) => itemOf(id) && onPick(itemOf(id)!)} onRig={onRig} />
        <Shot step={step} points={points} controls={controls} nonce={nonce} />
        {!apart && <Project markers={markers} layer={layer} />}
      </Studio>
      {!apart && markers.length > 0 && (
        <div ref={layer} className="pointer-events-none absolute inset-0 overflow-hidden opacity-0">
          <svg className="absolute inset-0 size-full" aria-hidden>
            {markers.map((m) => <path key={m.item} fill="none" stroke="var(--color-cyan)" strokeWidth={1.2} strokeOpacity={0.75} />)}
          </svg>
          {markers.map((m) => (
            <button
              key={m.item}
              type="button"
              aria-label={`${m.no}. ${m.name}`}
              title={m.name}
              onPointerEnter={() => onActive(m.item)}
              onPointerLeave={() => onActive(null)}
              onClick={() => (onPick(m.item), close(m))}
              className={cx("pointer-events-auto absolute left-0 top-0 grid size-[22px] place-items-center", active === m.item && "z-10")}
            >
              <span
                className={cx(
                  "num grid size-[22px] place-items-center rounded-full border text-[11.5px] font-semibold leading-none shadow-[0_2px_8px_rgb(0_0_0/0.6)] transition-[scale,background,color] duration-150",
                  active === m.item ? "scale-125 border-cyan bg-cyan text-void" : "border-cyan/80 bg-void/90 text-cyan hover:scale-110",
                )}
              >
                {m.no}
              </span>
            </button>
          ))}
        </div>
      )}
      <div className="pointer-events-none absolute inset-x-2 top-2 flex items-start justify-between gap-3">
        <p className="max-w-[38ch] rounded-[4px] bg-void/75 px-2 py-1 text-[12.5px] leading-[18px] text-soft">{part ? <span className="font-medium text-ink">{PART.get(part)?.name}</span> : step.view.focus.length ? "Turkuaz kenarlı parçalar bu adımın konusu." : "Rover'ın tamamı."}</p>
      </div>
      <div className="absolute inset-x-3 bottom-3 flex flex-wrap gap-1.5">
        {own && (
          <Button size="sm" className="!bg-void/80" icon={apart ? <Shrink className="size-3.5" /> : <Expand className="size-3.5" />} onClick={() => setApart((v) => !v)}>
            {apart ? "Yerine tak" : "Parçaları ayır"}
          </Button>
        )}
        <Button size="sm" className="!bg-void/80" icon={<RotateCcw className="size-3.5" />} onClick={() => setNonce((n) => n + 1)}>
          Görünümü sıfırla
        </Button>
        {step.view.focus[0] && (
          <Link to={`/laboratuvar?parca=${step.view.focus[0]}`} className="inline-flex h-8 items-center gap-1.5 rounded-[4px] border border-line-strong bg-void/80 px-2.5 text-[13px] font-medium text-ink transition-colors hover:border-cyan/70">
            <FlaskConical className="size-3.5" /> Laboratuvarda incele
          </Link>
        )}
      </div>
    </div>
  );
}
