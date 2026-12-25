import { CameraControls, ContactShadows, Environment, Lightformer } from "@react-three/drei";
import { Canvas, type CanvasProps, useThree } from "@react-three/fiber";
import { forwardRef, type ReactNode, Suspense, useEffect, useMemo, useState } from "react";
import * as THREE from "three";
import { softwareGL } from "@/lib/gl";
import { usePrefs } from "@/stores/prefs";
import { LabelContext, LabelLayer, useLabels } from "./labels";
import { Pace, useSoftDpr } from "./pace";
import { FirstFrame, Reveal } from "./reveal";

/** Stüdyo ışığı: üstte geniş yumuşak kutu, solda soğuk, sağda sıcak şerit. Dış HDR dosyası kullanılmaz. */
export function StudioLight({ intensity = 1 }: { intensity?: number }) {
  return (
    <Environment resolution={256} environmentIntensity={0.62 * intensity} frames={1}>
      <color attach="background" args={["#05090e"]} />
      <Lightformer form="rect" intensity={5} color="#eaf4ff" position={[0, 5, 0]} rotation-x={Math.PI / 2} scale={[7, 5, 1]} />
      <Lightformer form="rect" intensity={3.2} color="#fff1df" position={[4, 2.4, 3]} scale={[3, 3.6, 1]} target={[0, 0, 0]} />
      <Lightformer form="rect" intensity={6} color="#b4dff0" position={[-5, 1.4, -3]} scale={[0.8, 5, 1]} target={[0, 0, 0]} />
      <Lightformer form="rect" intensity={2.6} color="#86e2da" position={[3.5, 1, -5]} scale={[0.7, 4, 1]} target={[0, 0, 0]} />
      <Lightformer form="ring" intensity={2} color="#ffffff" position={[-3, 3, 4]} scale={1.4} target={[0, 0, 0]} />
      <Lightformer form="rect" intensity={0.5} color="#2c4256" position={[0, -3, 0]} rotation-x={-Math.PI / 2} scale={[10, 10, 1]} />
    </Environment>
  );
}

/** Ölçekli teknik zemin: 10 cm ince, 50 cm kalın çizgiler */
function Floor() {
  const mat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        vertexShader: "varying vec3 p; void main(){ vec4 w = modelMatrix*vec4(position,1.); p = w.xyz; gl_Position = projectionMatrix*viewMatrix*w; }",
        fragmentShader: `varying vec3 p;
float grid(vec2 q, float s, float w){ vec2 g = q/s; vec2 d = fwidth(g); vec2 a = abs(fract(g-.5)-.5)/d; return 1. - min(min(a.x,a.y)/w, 1.); }
void main(){ float r = length(p.xz); float fade = smoothstep(2.6, .5, r);
 float g = grid(p.xz,.1,1.)*.10 + grid(p.xz,.5,1.2)*.26; float ax = (1.-min(abs(p.z)/fwidth(p.z)/1.3,1.))*step(0.,p.x)*.5;
 vec3 c = mix(vec3(.40,.62,.78), vec3(.25,.88,.81), step(.01,ax)); gl_FragColor = vec4(c, max(g,ax)*fade);
#include <colorspace_fragment>
}`,
      }),
    [],
  );
  return (
    <mesh rotation-x={-Math.PI / 2} position-y={-0.0015} material={mat} renderOrder={-1}>
      <planeGeometry args={[6, 6]} />
    </mesh>
  );
}

export const Studio = forwardRef<CameraControls, { children: ReactNode; camera?: [number, number, number]; target?: [number, number, number]; floor?: boolean; canvas?: Partial<CanvasProps>; shadowOpacity?: number }>(function Studio(
  { children, camera = [1.35, 0.95, 1.5], target = [0, 0.36, 0], floor = true, canvas, shadowOpacity = 0.75 },
  ref,
) {
  const quality = usePrefs((s) => s.quality);
  const soft = softwareGL();
  const softDpr = useSoftDpr(0.75);
  const labels = useLabels();
  const [drawn, setDrawn] = useState(false);
  return (
    <Reveal drawn={drawn}>
      <Canvas
        dpr={soft ? softDpr : quality === "low" ? 1 : quality === "medium" ? [1, 1.5] : [1, 2]}
        frameloop={soft ? "never" : "always"}
        shadows={quality !== "low" ? "percentage" : false}
        camera={{ position: camera, fov: 32, near: 0.02, far: 60 }}
        gl={{ antialias: !soft, powerPreference: "high-performance", preserveDrawingBuffer: true }}
        onCreated={({ gl, scene, camera }) => {
          gl.toneMapping = THREE.NeutralToneMapping;
          gl.toneMappingExposure = 1.15;
          if (import.meta.env.DEV) Object.assign(window, { __dunya: { gl, scene, camera } });
        }}
        {...canvas}
      >
        <Pace fps={3} />
        <Suspense fallback={null}>
          <StudioLight />
          <directionalLight position={[2.4, 4.2, 2.2]} intensity={1.9} color="#fff4e6" castShadow shadow-mapSize={[2048, 2048]} shadow-bias={-0.0002} shadow-normalBias={0.004}>
            <orthographicCamera attach="shadow-camera" args={[-1.3, 1.3, 1.3, -1.3, 0.5, 9]} />
          </directionalLight>
          <directionalLight position={[-3, 2, -2.5]} intensity={0.8} color="#c6e4f2" />
          <LabelContext value={labels}>{children}</LabelContext>
          {floor && <Floor />}
          {floor && <ContactShadows position={[0, -0.001, 0]} scale={3.4} far={0.7} blur={2.2} opacity={shadowOpacity} resolution={512} color="#000000" />}
          <FirstFrame onChange={setDrawn} />
        </Suspense>
        <CameraControls ref={ref} makeDefault minDistance={0.25} maxDistance={6} smoothTime={0.28} draggingSmoothTime={0.09} dollySpeed={0.7} />
        <Aim target={target} camera={camera} />
      </Canvas>
      <LabelLayer store={labels} />
    </Reveal>
  );
});

function Aim({ target, camera }: { target: [number, number, number]; camera: [number, number, number] }) {
  const controls = useThree((s) => s.controls) as unknown as CameraControls | null;
  useEffect(() => {
    void controls?.setLookAt(...camera, ...target, false);
    if (import.meta.env.DEV) Object.assign(window, { __controls: controls });
  }, [controls]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}
