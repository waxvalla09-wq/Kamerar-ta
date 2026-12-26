import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Suspense, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { softwareGL } from "@/lib/gl";
import { G } from "@/lib/spec";
import { useWorld, type WorldModel } from "@/lib/world";
import { usePrefs } from "@/stores/prefs";
import { useTelemetry } from "@/stores/telemetry";
import { useView } from "@/stores/view";
import { Pace } from "@/three/pace";
import { createStage, type Stage, useEnvironment, WorldScene } from "@/three/world/WorldScene";
import { FEEDS, type FeedId, feedFps, publish, RESOLUTIONS, sourceOf, useFeedInfo, useFeeds } from "./feeds";
import { aim, lensK, SensorPass } from "./sensor";
import { groundGuide, truthBoxes } from "./truth";

const IDS = FEEDS.map((f) => f.id);
const RAD = Math.PI / 180;
const ASPECT = 16 / 9;

/** Kameralar ve arayüzün geri kalanı aynı kare içinde aynı sahneyi görsün diye tek çizim döngüsü kullanılır */
export const shared: { stage: Stage | null; world: WorldModel | null; gl: THREE.WebGLRenderer | null; scene: THREE.Scene | null; busy: boolean } = { stage: null, world: null, gl: null, scene: null, busy: false };

function Loop({ world, stage, single }: { world: WorldModel; stage: Stage; single: boolean }) {
  const gl = useThree((s) => s.gl);
  const scene = useThree((s) => s.scene);
  const quality = usePrefs((s) => s.quality);
  const soft = softwareGL();
  const big = useMemo(() => new SensorPass(soft || quality === "low" ? 0 : 4), [soft, quality]);
  const small = useMemo(() => new SensorPass(soft ? 0 : 4), [soft]);
  const cams = useMemo(() => ({ front: new THREE.PerspectiveCamera(), arm: new THREE.PerspectiveCamera(), mast: new THREE.PerspectiveCamera() }), []);
  const last = useRef<Record<FeedId, number>>({ front: 0, arm: 0, mast: 0 });
  const measured = useRef(0);

  useEffect(() => () => big.dispose(), [big]);
  useEffect(() => () => small.dispose(), [small]);
  useEffect(() => {
    Object.assign(shared, { stage, world, gl, scene });
    gl.shadowMap.autoUpdate = false;
    return () => {
      gl.shadowMap.autoUpdate = true;
      Object.assign(shared, { stage: null, world: null, gl: null, scene: null });
    };
  }, [gl, scene, stage, world]);

  useFrame(() => {
    const rig = stage.rig;
    if (!rig || shared.busy) return;
    const s = useFeeds.getState();
    const { night } = useTelemetry.getState().rover ?? {};
    const now = performance.now();
    const late = single ? undefined : IDS.filter((id) => id !== s.main && sourceOf(id) === "sim" && now - last.current[id] > (soft ? 2500 : 110)).sort((a, b) => last.current[a] - last.current[b])[0];
    const due = [...(sourceOf(s.main) === "sim" ? [s.main] : []), ...(late ? [late] : [])];
    if (due.length) gl.shadowMap.needsUpdate = true;
    for (const id of due) {
      last.current[id] = now;
      const main = id === s.main;
      const h = main ? (soft ? Math.min(s.height, 540) : s.height) : 216;
      const w = Math.round(h * ASPECT);
      const k = lensK(s.hfov[id], s.lens);
      aim(cams[id], rig.eyes[id], s.hfov[id], ASPECT, id === "front" ? (s.mount - G.front_camera.tilt_deg) * RAD : 0, id === "arm" ? 0.012 : 0.03);
      (main ? big : small).draw(gl, scene, cams[id], w, h, { k, lens: s.lens, exposure: s.exposure, gain: night ? 1.9 : 1, noise: s.noise ? (night ? 0.15 : 0.035) : 0 });
      publish(id, gl.domElement, 0, gl.domElement.height - h, w, h, "SIMULATION");
      if (main && now - measured.current > 180) {
        measured.current = now;
        useFeedInfo.setState({
          truth: truthBoxes(world, cams[id], k, stage.joints, useTelemetry.getState().map, h, useView.getState().haze, !!night),
          guide: id === "front" ? groundGuide(cams[id], k, rig.body) : null,
          fps: feedFps(id),
          size: [w, h],
        });
      }
    }
  }, 1);
  return null;
}

/** Üç kameranın görüntüsünü üreten gizli 3B sahne. Kareler görünen tuvallere kopyalanır. `single`: yalnız seçili kamera çizilir. */
export function FeedRenderer({ single = false }: { single?: boolean }) {
  const world = useWorld();
  const env = useEnvironment();
  const stage = useMemo(createStage, []);
  const height = useFeeds((s) => s.height);
  const quality = usePrefs((s) => s.quality);
  const soft = softwareGL();
  const h = soft ? Math.min(height, 540) : height;
  const w = RESOLUTIONS.find((r) => r.h === h)!.w;
  return (
    <div aria-hidden className="pointer-events-none fixed left-0 top-0 -z-10 opacity-0" style={{ width: w, height: h }}>
      <Canvas
        dpr={1}
        frameloop={soft ? "never" : "always"}
        shadows={quality === "low" ? false : "percentage"}
        gl={{ antialias: false, powerPreference: "high-performance", alpha: false }}
        onCreated={({ gl }) => {
          gl.toneMapping = THREE.AgXToneMapping;
          gl.toneMappingExposure = 1.5;
        }}
      >
        <Pace fps={2} />
        {world && (
          <Suspense fallback={null}>
            <WorldScene world={world} stage={stage} env={env} overlay={false} />
            <Loop world={world} stage={stage} single={single} />
          </Suspense>
        )}
      </Canvas>
    </div>
  );
}
