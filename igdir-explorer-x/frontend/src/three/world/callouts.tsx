import { Html } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { type ReactNode, useRef, useState } from "react";
import * as THREE from "three";
import { cx, fmt } from "@/lib/format";
import { G } from "@/lib/spec";
import { useTelemetry } from "@/stores/telemetry";
import type { RoverRig } from "@/three/rover/rig";
import type { Stage } from "./WorldScene";

type V3 = [number, number, number];

/** Rover'ın bir parçasına kılavuz çizgisiyle bağlı canlı değer. Etiket, rover'ın dışına bakan yanda durur. */
function Callout({ stage, pick, at = [0, 0, 0], rise, reach = 46, title, children, tone }: { stage: Stage; pick: (r: RoverRig) => THREE.Object3D; at?: V3; rise: number; reach?: number; title: string; children: ReactNode; tone?: string }) {
  const ref = useRef<THREE.Group>(null);
  const v = useRef(new THREE.Vector3());
  const [side, setSide] = useState<1 | -1>(1);
  useFrame(({ camera }) => {
    const rig = stage.rig;
    const g = ref.current;
    if (!rig || !g) return;
    const o = pick(rig);
    o.updateWorldMatrix(true, false);
    g.position.set(...at).applyMatrix4(o.matrixWorld);
    const x = v.current.copy(g.position).project(camera).x;
    const c = v.current.copy(stage.focus).project(camera).x;
    // Küçük bir ölü bölge, etiketin iki yan arasında gidip gelmesini önler
    if (Math.abs(x - c) > 0.02) setSide(x > c ? 1 : -1);
    // Html konumunu 0 önceliğinde hesaplar: bağlantı noktası ondan önce güncellenmeli
  }, -0.5);
  const w = reach * side;
  return (
    <group ref={ref}>
      <Html zIndexRange={[3, 0]} pointerEvents="none">
        <svg width="1" height="1" className="absolute overflow-visible" aria-hidden>
          <circle r="3" fill="#04070c" stroke="#a9d8f5" strokeWidth="1.4" />
          <path d={`M${3 * side} ${-Math.sign(rise) * 2}L${w * 0.5} ${-rise}H${w}`} fill="none" stroke="#a9d8f5" strokeOpacity=".75" />
        </svg>
        <div className={cx("absolute whitespace-nowrap", side < 0 && "text-right")} style={{ top: -rise - 17, ...(side > 0 ? { left: w + 6 } : { right: -w + 6 }) }}>
          <div className="text-[11.5px] leading-4 text-ice/85 [text-shadow:0_1px_3px_#04070c,0_0_8px_#04070c]">{title}</div>
          <div className={cx("num text-[14px] font-semibold leading-[18px] [text-shadow:0_1px_3px_#04070c,0_0_10px_#04070c]", tone ?? "text-ink")}>{children}</div>
        </div>
      </Html>
    </group>
  );
}

const HOLD = "Veri yok";

export function RoverCallouts({ stage }: { stage: Stage }) {
  const r = useTelemetry((s) => s.rover);
  if (!r) return null;
  const b = r.battery;
  const near = r.obstacle?.distance ?? null;
  return (
    <>
      <Callout stage={stage} pick={(q) => q.eyes.mast} rise={26} title="Stereo kamera">
        {r.mast ? `${fmt(r.mast.pan)}° / ${fmt(r.mast.tilt)}°` : HOLD}
      </Callout>
      <Callout stage={stage} pick={(q) => q.eyes.lidar} rise={52} reach={58} title="Önündeki engel" tone={r.obstacle?.level === "stop" ? "text-alert" : r.obstacle?.level === "slow" ? "text-amber" : undefined}>
        {r.devices.lidar !== "ok" ? HOLD : near === null ? "Yok" : `${fmt(near, 2)} m`}
      </Callout>
      <Callout stage={stage} pick={(q) => q.body} at={[-0.12, G.body.width / 2, G.body.bottom + 0.06]} rise={-44} reach={64} title="Batarya">
        {b?.voltage != null ? `${fmt(b.voltage, 2)} V, ${fmt(b.current, 1)} A` : HOLD}
      </Callout>
      <Callout stage={stage} pick={(q) => q.body} at={[G.arm_base.x + 0.04, G.arm_base.y, G.arm_base.z + 0.36]} rise={-10} reach={60} title="Robot kol">
        {r.arm ? (r.arm.step ?? (r.arm.busy ? "Hareket ediyor" : "Hazır")) : HOLD}
      </Callout>
    </>
  );
}
