import { useMemo, useRef } from "react";
import { useShownTargets } from "@/live/targets";
import { gridBounds } from "@/lib/gridmap";
import { useOrigin } from "@/lib/origin";
import { G } from "@/lib/spec";
import type { GridMap } from "@/lib/types";
import { FlatGround } from "@/lib/world";
import { useTelemetry } from "@/stores/telemetry";
import { useView } from "@/stores/view";
import { FollowCamera } from "@/three/world/FollowCamera";
import { GoalMarker, ObstacleMarker, Pins, RoverArrow, RouteLine, ScanCloud } from "@/three/world/overlays";
import { SceneCanvas, type SceneProps } from "@/three/world/WorldCanvas";
import { createStage } from "@/three/world/WorldScene";
import { LiveScene } from "./LiveScene";

/** Kuş bakışı görünümün kadrajı: haritanın bilinen bölgesi */
const groundOf = (grid: GridMap | null) => {
  const b = grid && gridBounds(grid);
  return b ? new FlatGround(Math.max(b[2] - b[0], b[3] - b[1], 6) * 0.95, [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]) : new FlatGround(8);
};

/** Canlı kipin 3D görünümü. Arazi yoktur: rover'ın haritası, taraması ve kamerasının gördüğü taşlar çizilir. */
export function LiveCanvas({ className, mode, distance, offset, rise, children, selected, onSelect }: SceneProps<FlatGround> & { selected?: string | null; onSelect?: (id: string) => void }) {
  const stage = useMemo(createStage, []);
  const view = useView();
  const grid = useTelemetry((s) => s.grid);
  const pose = useTelemetry((s) => !!s.rover?.pose);
  const origin = useOrigin();
  const targets = useShownTargets();
  // Harita her yenilendiğinde kamera yerinden oynamasın: kadraj yalnız görünüm değişince hesaplanır
  const latest = useRef(grid);
  latest.current = grid;
  const known = grid !== null;
  const ground = useMemo(() => groundOf(latest.current), [mode, known]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <SceneCanvas className={className} exposure={1.25} wait={!pose && <span className="mt-40 rounded-[4px] bg-void/80 px-3 py-1.5 text-[13px] text-soft">{origin.id === "nolink" || origin.id === "lost" ? "Rover bağlı değil" : "Rover konum bildirmiyor"}</span>}>
      <LiveScene ground={ground} stage={stage}>
        {view.route && <RouteLine world={ground} />}
        {view.targets && <Pins world={ground} items={targets} selected={selected} onSelect={onSelect} />}
        {view.scan && pose && <ScanCloud world={ground} stage={stage} lift={G.lidar.z} />}
        <GoalMarker world={ground} />
        {pose && <ObstacleMarker stage={stage} />}
        {pose && <RoverArrow stage={stage} />}
        {children?.(ground, stage)}
      </LiveScene>
      <FollowCamera world={ground} stage={stage} mode={mode} distance={distance} offset={offset} rise={rise} />
    </SceneCanvas>
  );
}
