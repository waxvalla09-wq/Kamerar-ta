import { useFrame, useThree } from "@react-three/fiber";
import { type ReactNode, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { gridCanvas, gridWalls } from "@/lib/gridmap";
import { G } from "@/lib/spec";
import type { GridMap } from "@/lib/types";
import type { FlatGround } from "@/lib/world";
import { usePrefs } from "@/stores/prefs";
import { useTelemetry } from "@/stores/telemetry";
import { StudioLight } from "@/three/Studio";
import { DETAIL, RoverTwin, type Stage } from "@/three/world/WorldScene";

const BACK = "#070c14";

/** Metre çizgili sonsuz zemin */
function Floor({ stage }: { stage: Stage }) {
  const ref = useRef<THREE.Mesh>(null);
  const mat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        uniforms: { uAt: { value: new THREE.Vector2() }, uFar: { value: 20 } },
        vertexShader: "varying vec3 p; void main(){ vec4 w = modelMatrix*vec4(position,1.); p = w.xyz; gl_Position = projectionMatrix*viewMatrix*w; }",
        fragmentShader: `varying vec3 p; uniform vec2 uAt; uniform float uFar;
float grid(vec2 q, float s, float w){ vec2 g = q/s; vec2 d = max(fwidth(g), 1e-5); vec2 a = abs(fract(g-.5)-.5)/d; return (1. - min(min(a.x,a.y)/w, 1.))*smoothstep(.6,.2,max(d.x,d.y)); }
void main(){ float r = length(p.xz-uAt); float fade = smoothstep(uFar, uFar*.15, r);
 float g = grid(p.xz,1.,1.)*.16 + grid(p.xz,5.,1.4)*.22;
 float ax = (1.-min(abs(p.z)/fwidth(p.z)/1.4,1.))*step(0.,p.x) + (1.-min(abs(p.x)/fwidth(p.x)/1.4,1.))*step(p.z,0.);
 vec3 c = mix(vec3(.40,.62,.78), vec3(.25,.88,.81), step(.01,ax)); gl_FragColor = vec4(c, max(g,ax*.5)*fade);
#include <colorspace_fragment>
}`,
      }),
    [],
  );
  useEffect(() => () => mat.dispose(), [mat]);
  useFrame(({ camera }) => {
    ref.current?.position.set(stage.focus.x, 0.004, stage.focus.z);
    mat.uniforms.uAt.value.set(stage.focus.x, stage.focus.z);
    mat.uniforms.uFar.value = Math.max(16, camera.position.distanceTo(stage.focus) * 2.4);
  });
  return (
    <mesh ref={ref} rotation-x={-Math.PI / 2} material={mat} renderOrder={1} raycast={() => undefined}>
      <planeGeometry args={[400, 400]} />
    </mesh>
  );
}

/** Rover'ın haritası yerde, engeller LiDAR'ın baktığı yüksekliğe kadar saydam duvar */
function MapLayer({ grid }: { grid: GridMap }) {
  const { texture, walls, wall } = useMemo(() => {
    const texture = new THREE.CanvasTexture(gridCanvas(grid));
    texture.magFilter = THREE.NearestFilter;
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 4;
    const e = gridWalls(grid);
    const n = e.length / 4;
    const pos = new Float32Array(n * 12);
    const idx = new Uint32Array(n * 6);
    for (let i = 0; i < n; i++) {
      const [x0, y0, x1, y1] = e.subarray(i * 4, i * 4 + 4);
      pos.set([x0, 0, -y0, x1, 0, -y1, x0, 1, -y0, x1, 1, -y1], i * 12);
      const a = i * 4;
      idx.set([a, a + 1, a + 2, a + 1, a + 3, a + 2], i * 6);
    }
    const walls = new THREE.BufferGeometry();
    walls.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    walls.setIndex(new THREE.BufferAttribute(idx, 1));
    const wall = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, side: THREE.DoubleSide,
      uniforms: { uH: { value: G.lidar.z } },
      vertexShader: "uniform float uH; varying float vH; void main(){ vH = position.y; gl_Position = projectionMatrix*modelViewMatrix*vec4(position.x, position.y*uH, position.z, 1.); }",
      fragmentShader: `varying float vH; void main(){ float top = smoothstep(1.-fwidth(vH)*2.2, 1.-fwidth(vH), vH);
 gl_FragColor = vec4(vec3(.66,.85,.96), mix(.30, .07, vH) + top*.55);
 #include <colorspace_fragment>
}`,
    });
    return { texture, walls, wall };
  }, [grid]);
  useEffect(
    () => () => {
      texture.dispose();
      walls.dispose();
      wall.dispose();
    },
    [texture, walls, wall],
  );
  const [w, h] = [grid.w * grid.res, grid.h * grid.res];
  return (
    <group>
      <mesh rotation-x={-Math.PI / 2} position={[grid.x + w / 2, 0.002, -(grid.y + h / 2)]} raycast={() => undefined}>
        <planeGeometry args={[w, h]} />
        <meshBasicMaterial map={texture} transparent depthWrite={false} toneMapped={false} />
      </mesh>
      <mesh geometry={walls} material={wall} renderOrder={4} frustumCulled={false} raycast={() => undefined} />
    </group>
  );
}

/** Stereo kameranın yerde gördüğü taşlar, ölçülen boyut ve renkle */
function Stones() {
  const seen = useTelemetry((s) => s.rover?.stones);
  if (!seen) return null;
  return (
    <group>
      {seen.stones.map((s, i) => (
        <mesh key={i} position={[s.x, s.size / 2, -s.y]} scale={s.size / 2} castShadow>
          <icosahedronGeometry args={[1, 1]} />
          <meshStandardMaterial color={s.color} roughness={0.7} />
        </mesh>
      ))}
    </group>
  );
}

/** Canlı kipin sahnesi. Yalnız rover'dan gelen veriyi gösterir: harita, tarama, taşlar ve rover'ın kendisi. */
export function LiveScene({ ground, stage, children }: { ground: FlatGround; stage: Stage; children?: ReactNode }) {
  const quality = usePrefs((s) => s.quality);
  const grid = useTelemetry((s) => s.grid);
  const light = useRef<THREE.DirectionalLight>(null);
  const target = useMemo(() => new THREE.Object3D(), []);
  const { scene } = useThree();
  useEffect(() => {
    const fog = new THREE.Fog(BACK, 14, 60);
    scene.background = new THREE.Color(BACK);
    scene.fog = fog;
    return () => {
      scene.background = null;
      if (scene.fog === fog) scene.fog = null;
    };
  }, [scene]);
  useFrame(({ camera }) => {
    const x = Math.round(stage.focus.x * 2) / 2;
    const z = Math.round(stage.focus.z * 2) / 2;
    target.position.set(x, 0, z);
    light.current?.position.set(x + 2.4, 4.6, z + 2.2);
    target.updateMatrixWorld();
    // Uzaktan (harita görünümü) bakınca sis haritayı örtmesin
    const d = camera.position.distanceTo(stage.focus);
    if (scene.fog instanceof THREE.Fog) Object.assign(scene.fog, { near: 14 + d * 1.6, far: 60 + d * 3 });
  });
  return (
    <>
      <StudioLight />
      <primitive object={target} />
      <directionalLight ref={light} target={target} intensity={1.9} color="#fff4e6" castShadow={quality !== "low"} shadow-mapSize={[2048, 2048]} shadow-bias={-0.0002} shadow-normalBias={0.006}>
        <orthographicCamera attach="shadow-camera" args={[-1.6, 1.6, 1.6, -1.6, 0.5, 10]} />
      </directionalLight>
      <directionalLight position={[-3, 2, -2.5]} intensity={0.8} color="#c6e4f2" />
      {grid && <MapLayer grid={grid} />}
      <Floor stage={stage} />
      <mesh rotation-x={-Math.PI / 2} position-y={0.006} receiveShadow raycast={() => undefined}>
        <planeGeometry args={[400, 400]} />
        <shadowMaterial opacity={0.5} />
      </mesh>
      <RoverTwin world={ground} stage={stage} night={false} shadows={quality !== "low"} detail={DETAIL[quality]} />
      <Stones />
      {children}
    </>
  );
}
