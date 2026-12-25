import * as THREE from "three";
import { G } from "@/lib/spec";
import type { RoverRig } from "./rig";

export type SensorId = "lidar" | "kamera" | "on_kamera" | "kol_kamera" | "ultrasonik";

/** Laboratuvarda gösterilen görüş alanları. Uzun menziller sahneye sığması için kısaltılır, gerçek değer etikette yazar. */
export const SENSOR_VIEWS: { id: SensorId; name: string; note: string; color: string }[] = [
  { id: "lidar", name: "LiDAR", note: "360°, 12 m (görselde 1,9 m)", color: "#3fe0cf" },
  { id: "kamera", name: "Direk kamerası", note: "75° yatay, 9 m (görselde 1,8 m)", color: "#a9d8f5" },
  { id: "on_kamera", name: "Ön kamera", note: "100° yatay", color: "#6f9be8" },
  { id: "ultrasonik", name: "Ultrasonik", note: "15° yarım açı, 3 m (görselde 0,7 m)", color: "#f5b84b" },
  { id: "kol_kamera", name: "Kol kamerası", note: "62° yatay, yakın alan", color: "#d8609b" },
];

const fade = (color: string, opacity: number, inner = 0) =>
  new THREE.ShaderMaterial({
    uniforms: { c: { value: new THREE.Color(color) }, o: { value: opacity }, i: { value: inner } },
    vertexShader: "varying float d; attribute float depth; void main(){ d = depth; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }",
    fragmentShader: "uniform vec3 c; uniform float o, i; varying float d; void main(){ gl_FragColor = vec4(c, o*pow(1.-d, 1.4)*smoothstep(0., .04+i, d));\n#include <colorspace_fragment>\n}",
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
  });

/** Yerel +x yönüne bakan piramit görüş hacmi */
function frustum(h: number, v: number, len: number, color: string) {
  const g = new THREE.Group();
  const y = Math.tan((h * Math.PI) / 360) * len;
  const z = Math.tan((v * Math.PI) / 360) * len;
  const c = [[len, y, z], [len, -y, z], [len, -y, -z], [len, y, -z]];
  const pos: number[] = [];
  const depth: number[] = [];
  for (let i = 0; i < 4; i++) {
    pos.push(0, 0, 0, ...c[i], ...c[(i + 1) % 4]);
    depth.push(0, 1, 1);
  }
  const face = new THREE.BufferGeometry();
  face.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  face.setAttribute("depth", new THREE.Float32BufferAttribute(depth.map((d) => d * 0.96), 1));
  g.add(new THREE.Mesh(face, fade(color, 0.2)));
  const line: number[] = [];
  for (let i = 0; i < 4; i++) line.push(0, 0, 0, ...c[i], ...c[i], ...c[(i + 1) % 4]);
  for (const k of [0.33, 0.66]) for (let i = 0; i < 4; i++) line.push(...c[i].map((q) => q * k), ...c[(i + 1) % 4].map((q) => q * k));
  const lg = new THREE.BufferGeometry();
  lg.setAttribute("position", new THREE.Float32BufferAttribute(line, 3));
  g.add(new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.5, depthWrite: false })));
  return g;
}

function cone(half: number, len: number, color: string) {
  const n = 28;
  const r = Math.tan(half) * len;
  const pos: number[] = [];
  const depth: number[] = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2;
    const b = ((i + 1) / n) * Math.PI * 2;
    pos.push(0, 0, 0, len, r * Math.cos(a), r * Math.sin(a), len, r * Math.cos(b), r * Math.sin(b));
    depth.push(0, 0.97, 0.97);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("depth", new THREE.Float32BufferAttribute(depth, 1));
  return new THREE.Mesh(g, fade(color, 0.42));
}

function sweep(color: string, R: number) {
  const g = new THREE.Group();
  const geo = new THREE.CircleGeometry(R, 96);
  const mat = new THREE.ShaderMaterial({
    uniforms: { c: { value: new THREE.Color(color) }, R: { value: R }, t: { value: 0 } },
    vertexShader: "varying vec2 p; void main(){ p = position.xy; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }",
    fragmentShader: `uniform vec3 c; uniform float R, t; varying vec2 p;
void main(){ float r = length(p)/R; float a = atan(p.y,p.x); float s = fract((t - a)/6.2831853); float beam = pow(1.-s, 9.);
 float rays = smoothstep(.72,1.,cos(a*60.))*.10; float rings = smoothstep(.985,1.,cos(r*4.*3.14159*2.))*.35;
 gl_FragColor = vec4(c, (rays + rings*.35 + beam*.42 + .03)*pow(1.-r,.8)*smoothstep(.03,.06,r));
#include <colorspace_fragment>
}`,
    transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
  });
  const m = new THREE.Mesh(geo, mat);
  m.onBeforeRender = () => {
    mat.uniforms.t.value = performance.now() / 420;
  };
  g.add(m);
  return g;
}

export function attachSensorViews(rig: RoverRig) {
  const color = (id: SensorId) => SENSOR_VIEWS.find((s) => s.id === id)!.color;
  const lidar = sweep(color("lidar"), 1.9);
  lidar.position.set(G.lidar.x, G.lidar.y, G.lidar.z);
  rig.body.add(lidar);
  const mast = frustum(75, 47, 1.8, color("kamera"));
  rig.eyes.mast.add(mast);
  const front = frustum(100, 68, 0.9, color("on_kamera"));
  rig.eyes.front.add(front);
  const arm = frustum(62, 48, 0.34, color("kol_kamera"));
  rig.eyes.arm.add(arm);
  const us = new THREE.Group();
  for (const [x, y, z, r] of [[0.295, 0.08, 0.326, 0], [0.295, -0.08, 0.326, 0], [-0.295, 0.028, 0.312, Math.PI], [-0.295, -0.028, 0.312, Math.PI]]) {
    const c = cone((15 * Math.PI) / 180, 0.7, color("ultrasonik"));
    c.position.set(x, y, z);
    c.rotation.z = r;
    us.add(c);
  }
  rig.body.add(us);
  const all: Record<SensorId, THREE.Object3D> = { lidar, kamera: mast, on_kamera: front, kol_kamera: arm, ultrasonik: us };
  for (const o of Object.values(all)) {
    o.visible = false;
    o.traverse((c) => {
      c.raycast = () => undefined;
      c.renderOrder = 4;
      c.userData.helper = true;
    });
  }
  return all;
}
