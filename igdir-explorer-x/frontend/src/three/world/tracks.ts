import * as THREE from "three";
import { G, WHEEL_R, WHEEL_W, WHEELS } from "@/lib/spec";
import type { WorldModel } from "@/lib/world";
import { frames, useTelemetry } from "@/stores/telemetry";

/**
 * Rover'ın geçtiği yolun izi. Kayıt, 3D sahne açık olmasa da sürer; sayfa değişince iz kaybolmaz.
 * Her örnek: x, y, yaw, kat edilen yol.
 */
const CAP = 2600;
const STEP = 0.06;
const path = new Float32Array(CAP * 4);
let head = 0;
let total = 0;
let epoch = 0;
let last: { x: number; y: number; yaw: number } | null = null;

export const trackLog = {
  get total() {
    return total;
  },
  get epoch() {
    return epoch;
  },
  clear() {
    head = total = 0;
    last = null;
    epoch++;
  },
  push(x: number, y: number, yaw: number) {
    if (last) {
      const d = Math.hypot(x - last.x, y - last.y);
      if (d > 1.5) this.clear();
      else if (d < STEP && Math.abs(Math.atan2(Math.sin(yaw - last.yaw), Math.cos(yaw - last.yaw))) < 0.09) return;
    }
    const s = last ? path[((head + CAP - 1) % CAP) * 4 + 3] + Math.max(Math.hypot(x - last.x, y - last.y), 0.02) : 0;
    path.set([x, y, yaw, s], head * 4);
    head = (head + 1) % CAP;
    total++;
    last = { x, y, yaw };
  },
};

useTelemetry.subscribe((s, p) => {
  if (s.worldRev !== p.worldRev || s.mode !== p.mode) trackLog.clear();
  const pose = frames.next?.pose;
  if (pose) trackLog.push(pose.x, pose.y, pose.yaw);
});

/** Altı teker izini tek ağda çizen şerit. Zemini hem koyulaştırır hem aydınlatır (2x çarpımsal karışım). */
export class TrackRibbons {
  readonly mesh: THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>;
  private pos: THREE.BufferAttribute;
  private uv: THREE.BufferAttribute;
  private seen = 0;
  private epoch = -1;

  constructor(private world: WorldModel) {
    const verts = CAP * 6 * 2;
    this.pos = new THREE.BufferAttribute(new Float32Array(verts * 3), 3).setUsage(THREE.DynamicDrawUsage);
    this.uv = new THREE.BufferAttribute(new Float32Array(verts * 3), 3).setUsage(THREE.DynamicDrawUsage);
    const idx = new Uint32Array((CAP - 1) * 6 * 6);
    let k = 0;
    for (let w = 0; w < 6; w++)
      for (let i = 0; i + 1 < CAP; i++) {
        const a = (w * CAP + i) * 2;
        idx.set([a, a + 1, a + 2, a + 1, a + 3, a + 2], k);
        k += 6;
      }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", this.pos);
    g.setAttribute("track", this.uv);
    g.setIndex(new THREE.BufferAttribute(idx, 1));
    const m = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -2,
      polygonOffsetUnits: -2,
      side: THREE.DoubleSide,
      blending: THREE.CustomBlending,
      blendSrc: THREE.DstColorFactor,
      blendDst: THREE.SrcColorFactor,
      uniforms: { uSun: { value: new THREE.Vector3(0.4, 0.6, 0) }, uFar: { value: 46 } },
      vertexShader: `attribute vec3 track; varying vec3 vT; varying float vD; varying vec3 vP;
void main(){ vT = track; vP = position; vec4 mv = modelViewMatrix*vec4(position,1.); vD = length(mv.xyz); gl_Position = projectionMatrix*mv; }`,
      // Tırnak aralığı tekerin üzerindeki 26 tırnakla aynıdır
      fragmentShader: `varying vec3 vT; varying float vD; varying vec3 vP; uniform vec3 uSun; uniform float uFar;
float h(vec2 p){ return fract(sin(dot(floor(p), vec2(12.98,78.23)))*43758.5); }
void main(){
  if (vT.z < .5) discard;
  float across = vT.x; float s = vT.y;
  float edge = smoothstep(1., .78, abs(across));
  float ph = (s + .006*sin(across*5.))/${((2 * Math.PI * WHEEL_R) / 26).toFixed(5)};
  float aa = clamp(1.6 - fwidth(ph)*1.8, 0., 1.);
  float bar = sin(ph*6.2831853);
  float relief = bar*(.10 + .10*uSun.y)*aa;
  float rim = smoothstep(.72,.9,abs(across))*(1.-smoothstep(.9,1.,abs(across)))*sign(across)*-uSun.z*.10;
  float n = (h(vP.xz*70.)-.5)*.07*aa;
  float v = .5 - edge*(.085 + relief*.8 - n) + rim;
  v = mix(v, .5, smoothstep(uFar*.4, uFar, vD));
  gl_FragColor = vec4(vec3(v)*vec3(1.01,1.,.985), 1.);
}`,
    });
    this.mesh = new THREE.Mesh(g, m);
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 1;
    this.mesh.raycast = () => undefined;
  }

  private write(slot: number) {
    const x = path[slot * 4];
    const y = path[slot * 4 + 1];
    const yaw = path[slot * 4 + 2];
    const s = path[slot * 4 + 3];
    const c = Math.cos(yaw);
    const n = Math.sin(yaw);
    WHEELS.forEach((w, k) => {
      const at = (k * CAP + slot) * 2;
      for (const e of [0, 1]) {
        const by = (w.side * G.track) / 2 + (e ? 1 : -1) * (WHEEL_W / 2 + 0.006);
        const px = x + c * w.x - n * by;
        const py = y + n * w.x + c * by;
        this.pos.setXYZ(at + e, px, this.world.height(px, py) + 0.004, -py);
        this.uv.setXYZ(at + e, e ? 1 : -1, s + w.x, 1);
      }
    });
  }

  /** Halka arabelleğin ucunda en yeni iz ile en eski iz birbirine bağlanmasın diye arada iki görünmez kare bırakılır */
  private gap(slot: number, from: number) {
    for (let k = 0; k < 6; k++)
      for (const e of [0, 1]) {
        const at = (k * CAP + slot) * 2 + e;
        const src = (k * CAP + from) * 2 + e;
        this.pos.setXYZ(at, this.pos.getX(src), this.pos.getY(src), this.pos.getZ(src));
        this.uv.setXYZ(at, 0, 0, 0);
      }
  }

  update(sun: THREE.Vector3) {
    const u = this.mesh.material.uniforms.uSun.value as THREE.Vector3;
    const yaw = frames.next?.pose?.yaw ?? 0;
    u.set(sun.x, sun.x * Math.cos(yaw) - sun.z * Math.sin(yaw), -sun.x * Math.sin(yaw) - sun.z * Math.cos(yaw));
    if (this.epoch !== epoch) {
      this.epoch = epoch;
      this.seen = Math.max(total - CAP + 2, 0);
      (this.uv.array as Float32Array).fill(0);
      this.uv.needsUpdate = true;
    }
    if (this.seen === total) return;
    if (total - this.seen > CAP - 2) this.seen = total - CAP + 2;
    for (; this.seen < total; this.seen++) this.write(this.seen % CAP);
    this.gap(total % CAP, (total + CAP - 1) % CAP);
    this.gap((total + 1) % CAP, (total + 2) % CAP);
    this.pos.needsUpdate = this.uv.needsUpdate = true;
  }

  dispose() {
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
}
