import { Canvas } from "@react-three/fiber";
import { type ReactNode, useMemo } from "react";
import * as THREE from "three";
import { cx } from "@/lib/format";
import { useWorld, type WorldModel } from "@/lib/world";
import { usePrefs } from "@/stores/prefs";
import { useTelemetry } from "@/stores/telemetry";
import { type CameraMode, useView } from "@/stores/view";
import { Spinner } from "@/ui/controls";
import { LabelContext, LabelLayer, useLabels } from "@/three/labels";
import { Pace, softwareGL, useSoftDpr } from "@/three/pace";
import { FollowCamera } from "./FollowCamera";
import { GoalMarker, ObstacleMarker, RoverArrow, RouteLine, ScanCloud, TargetMarkers } from "./overlays";
import { createStage, type Stage, useEnvironment, WorldScene } from "./WorldScene";

/** Rover'ı bulunduğu yerde gösteren 3D görünümlerin ortak tuvali */
export function SceneCanvas({ className, exposure, children, wait }: { className?: string; exposure: number; children: ReactNode; /** Görüntünün üstünde duran bekleme yazısı */ wait?: ReactNode }) {
  const quality = usePrefs((s) => s.quality);
  const soft = softwareGL();
  const softDpr = useSoftDpr(0.6);
  const labels = useLabels();
  return (
    <div className={cx("absolute inset-0 bg-void", className)}>
      <Canvas
        dpr={soft ? softDpr : quality === "low" ? 1 : quality === "medium" ? [1, 1.5] : [1, 2]}
        frameloop={soft ? "never" : "always"}
        shadows={quality === "low" ? false : "percentage"}
        camera={{ fov: 38, near: 0.05, far: 1800, position: [0, 40, 40] }}
        gl={{ antialias: !soft, powerPreference: "high-performance", logarithmicDepthBuffer: false }}
        onCreated={({ gl, scene, camera }) => {
          gl.toneMapping = THREE.AgXToneMapping;
          gl.toneMappingExposure = exposure;
          if (import.meta.env.DEV) Object.assign(window, { __dunya: { gl, scene, camera } });
        }}
      >
        <LabelContext value={labels}>
          <Pace />
          {children}
        </LabelContext>
      </Canvas>
      <LabelLayer store={labels} />
      {wait && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center">
          <span className="flex items-center gap-2.5 text-[13px] text-soft">{wait}</span>
        </div>
      )}
    </div>
  );
}

export interface SceneProps<W> {
  className?: string;
  mode: CameraMode;
  distance?: number;
  offset?: number;
  rise?: number;
  children?: (world: W, stage: Stage) => ReactNode;
}

/** Simülasyonun ana görünümü: Mars arazisi, rover ve bindirmeler */
export function WorldCanvas({ className, mode, distance, offset, rise, children, selected, onSelect, scores }: SceneProps<WorldModel> & { scores?: Record<string, number>; selected?: string | null; onSelect?: (id: string) => void }) {
  const world = useWorld();
  const env = useEnvironment();
  const stage = useMemo(createStage, []);
  const view = useView();
  const known = useTelemetry((s) => s.rover !== null);
  return (
    <SceneCanvas
      className={className}
      exposure={1.5}
      wait={
        (!world || !known) && (
          <>
            <Spinner /> {world ? "Telemetri bekleniyor" : "Arazi yükleniyor"}
          </>
        )
      }
    >
      {world && (
        <>
          <WorldScene world={world} stage={stage} env={env}>
            {view.route && <RouteLine world={world} />}
            {view.targets && <TargetMarkers world={world} selected={selected} onSelect={onSelect} scores={scores} />}
            {view.scan && <ScanCloud world={world} stage={stage} />}
            <GoalMarker world={world} />
            <ObstacleMarker stage={stage} />
            <RoverArrow stage={stage} />
            {children?.(world, stage)}
          </WorldScene>
          <FollowCamera world={world} stage={stage} mode={mode} distance={distance} offset={offset} rise={rise} />
        </>
      )}
    </SceneCanvas>
  );
}
