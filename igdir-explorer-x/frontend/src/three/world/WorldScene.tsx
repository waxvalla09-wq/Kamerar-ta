import { useFrame, useThree } from "@react-three/fiber";
import { type ReactNode, type RefObject, use, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { Terrain, WorldModel } from "@/lib/world";
import { usePrefs } from "@/stores/prefs";
import { bit, useTelemetry } from "@/stores/telemetry";
import { useView } from "@/stores/view";
import { cloneJoints, readTwin, REST } from "@/three/rover/joints";
import { dust, ledLevel, materials } from "@/three/rover/materials";
import { printed } from "@/three/rover/printed";
import { type Joints, RoverRig } from "@/three/rover/rig";
import { applySky, type Atmosphere, atmosphere, type EnvSettings, skyMaterial } from "./atmosphere";
import { buildPebbles, buildRocks, buildSiteStones, rockMaterial } from "./rocks";
import { buildStation } from "./station";
import { buildHorizon, buildTerrain, disposeUniforms, terrainMaterial, terrainUniforms } from "./terrain";
import { TrackRibbons } from "./tracks";

/** Sahnenin kare kare okuduğu ortak durum. React'i yeniden çizdirmez. */
export interface Stage {
  rig: RoverRig | null;
  joints: Joints;
  /** Rover'ın three.js eksenindeki konumu */
  focus: THREE.Vector3;
}
export const createStage = (): Stage => ({ rig: null, joints: cloneJoints(REST), focus: new THREE.Vector3() });

/** Güneş, gökyüzü, sis ve yansıma haritası */
function Atmosphere3D({ a, stage, shadows }: { a: Atmosphere; stage: Stage; shadows: 0 | 2048 | 4096 }) {
  const { gl, scene } = useThree();
  const sky = useMemo(() => skyMaterial(), []);
  const light = useRef<THREE.DirectionalLight>(null);
  const target = useMemo(() => new THREE.Object3D(), []);
  const span = shadows === 4096 ? 17 : 12;

  useEffect(() => {
    applySky(sky, a);
    const fog = new THREE.FogExp2(a.fog, a.fogDensity);
    scene.fog = fog;
    const pm = new THREE.PMREMGenerator(gl);
    const probe = new THREE.Scene();
    const m = skyMaterial();
    applySky(m, a);
    m.uniforms.uDisk.value = 0;
    m.uniforms.uStars.value = 0;
    probe.add(new THREE.Mesh(new THREE.SphereGeometry(10, 32, 16), m));
    const rt = pm.fromScene(probe, 0.02, 0.1, 40);
    scene.environment = rt.texture;
    scene.environmentIntensity = THREE.MathUtils.lerp(5, 0.6, a.day);
    m.dispose();
    pm.dispose();
    return () => {
      if (scene.environment === rt.texture) scene.environment = null;
      if (scene.fog === fog) scene.fog = null;
      rt.dispose();
    };
  }, [a, gl, scene, sky]);
  useEffect(() => () => sky.dispose(), [sky]);

  useFrame(() => {
    const l = light.current;
    if (!l) return;
    // Gölge alanı ikişer metrelik adımlarla kayar: kenarlar titremez
    const x = Math.round(stage.focus.x / 2) * 2;
    const z = Math.round(stage.focus.z / 2) * 2;
    target.position.set(x, stage.focus.y, z);
    l.position.copy(target.position).addScaledVector(a.key, 60);
    target.updateMatrixWorld();
  });

  return (
    <>
      <mesh material={sky} frustumCulled={false} renderOrder={-10} raycast={() => undefined}>
        <sphereGeometry args={[1, 32, 16]} />
      </mesh>
      <primitive object={target} />
      <directionalLight ref={light} target={target} color={a.keyColor} intensity={a.keyIntensity} castShadow={shadows > 0} shadow-mapSize={[shadows || 512, shadows || 512]} shadow-bias={-0.0004} shadow-normalBias={0.02} shadow-radius={2.2}>
        <orthographicCamera key={span} attach="shadow-camera" args={[-span, span, span, -span, 20, 110]} />
      </directionalLight>
    </>
  );
}

/** Arazi, kayalar ve istasyon. Yalnızca arazi değişince yeniden kurulur. */
function Ground({ world, overlay, density }: { world: WorldModel; overlay: boolean; density: number }) {
  const quality = usePrefs((s) => s.quality);
  const u = useMemo(() => terrainUniforms(world), [world]);
  const built = useMemo(() => {
    const ground = terrainMaterial(u, quality === "low");
    const stone = rockMaterial();
    const g = new THREE.Group();
    g.add(buildTerrain(world, ground, quality === "low" ? 0.35 : quality === "medium" ? 1 : 1.6));
    g.add(buildHorizon(world, ground));
    g.add(buildRocks(world, stone, quality));
    g.add(buildSiteStones(world, stone));
    if (quality !== "low") g.add(buildPebbles(u, quality === "high" ? 9000 : 3600));
    g.add(buildStation(world));
    return { g, ground, stone };
  }, [world, u, quality]);
  useEffect(
    () => () => {
      built.g.traverse((o) => {
        if (o instanceof THREE.InstancedMesh) o.dispose();
        else if (o instanceof THREE.Mesh && o.material === built.ground) o.geometry.dispose();
      });
      built.ground.dispose();
      built.stone.dispose();
    },
    [built],
  );
  useEffect(() => () => disposeUniforms(u), [u]);

  const map = useTelemetry((s) => s.map);
  const { hazards, explored, camera } = useView();
  useEffect(() => {
    u.uOverlay.value = overlay ? 1 : 0;
    world.data.hazards.slice(0, u.uHaz.value.length).forEach((h, i) => (u.uHaz.value[i].w = overlay && hazards && (map ? map.hazards.has(h.id) : h.known_from_orbit) ? 1 : 0));
    world.data.samples.slice(0, u.uSite.value.length).forEach((s, i) => (u.uSite.value[i].w = map?.targets[s.id]?.status === "sampled" ? 1 : 0));
    if (map) {
      const t = u.uExplored.value;
      const d = t.image.data as Uint8Array;
      for (let i = 0; i < d.length; i++) d[i] = bit(map.explored, i) * 255;
      t.needsUpdate = true;
    }
  }, [u, world, map, overlay, hazards]);
  useFrame(({ scene }, dt) => {
    u.uTime.value += dt;
    const want = overlay && (explored || camera === "map") ? 1 : 0;
    u.uMap.value += (want - u.uMap.value) * Math.min(dt * 5, 1);
    // Harita görünümünde sis, uzaktaki izohipsleri örtmesin
    if (scene.fog instanceof THREE.FogExp2) scene.fog.density = density * (1 - 0.97 * u.uMap.value);
  });
  return <primitive object={built.g} />;
}

function Tracks({ world, a }: { world: WorldModel; a: Atmosphere }) {
  const r = useMemo(() => new TrackRibbons(world), [world]);
  useEffect(() => () => r.dispose(), [r]);
  useFrame(() => r.update(a.key));
  return <primitive object={r.mesh} />;
}

/** Dijital ikizin ayrıntı düzeyi: laboratuvardaki tam model 431 bin üçgendir */
export const DETAIL = { low: 0.3, medium: 0.6, high: 1 } as const;

/** Telemetriyi izleyen rover: gövde, süspansiyon, tekerler, kol ve direk gerçek zamanlı hareket eder */
export function RoverTwin({ world, stage, night, shadows, detail }: { world: Terrain; stage: Stage; night: boolean; shadows: boolean; detail: number }) {
  use(printed());
  const rig = useMemo(() => new RoverRig({ shadows, detail }), [shadows, detail]);
  const lamp = useMemo(() => {
    const l = new THREE.SpotLight("#e8f2ff", 0, 16, 0.62, 0.7, 1.3);
    l.position.set(0.31, 0, 0.37);
    l.target.position.set(3, 0, 0.02);
    rig.body.add(l, l.target);
    return l;
  }, [rig]);
  useEffect(() => {
    stage.rig = rig;
    const { x, y, yaw } = world.data.base;
    Object.assign(stage.joints.pose, { x, y, z: world.height(x, y), yaw });
    dust.value = 0.24;
    return () => {
      if (stage.rig === rig) stage.rig = null;
    };
  }, [rig, stage, world]);
  useEffect(() => {
    ledLevel.value = night ? 1 : 0.2;
    (materials().led as THREE.MeshStandardMaterial).emissiveIntensity = night ? 9 : 0.5;
    lamp.intensity = night ? 34 : 0;
  }, [night, lamp]);
  useFrame((_, dt) => {
    readTwin(stage.joints, performance.now(), world.station);
    rig.update(stage.joints, Math.min(dt, 0.1));
    const p = stage.joints.pose;
    stage.focus.set(p.x, p.z + 0.4, -p.y);
  }, -2);
  return <primitive object={rig.root} />;
}

export function useEnvironment(): EnvSettings {
  const night = useTelemetry((s) => s.rover?.night ?? false);
  const { elevation, azimuth, haze } = useView();
  return useMemo(() => ({ elevation, azimuth, haze, night }), [elevation, azimuth, haze, night]);
}

export function WorldScene({ world, stage, overlay = true, env, children }: { world: WorldModel; stage: Stage; overlay?: boolean; env: EnvSettings; children?: ReactNode }) {
  const quality = usePrefs((s) => s.quality);
  const tracks = useView((s) => s.tracks);
  const a = useMemo(() => atmosphere(env), [env]);
  return (
    <>
      <Atmosphere3D a={a} stage={stage} shadows={quality === "low" ? 0 : quality === "medium" ? 2048 : 4096} />
      <Ground world={world} overlay={overlay} density={a.fogDensity} />
      {tracks && <Tracks world={world} a={a} />}
      <RoverTwin world={world} stage={stage} night={env.night} shadows={quality !== "low"} detail={DETAIL[quality]} />
      {children}
    </>
  );
}

export type StageRef = RefObject<Stage>;
