import * as THREE from "three";
import { clamp } from "@/lib/format";

/** Mercek kenarlarında boşluk kalmaması için sahne biraz daha geniş açıyla çizilir */
export const MARGIN = 1.06;
const RAD = Math.PI / 180;

const step = (a: number, b: number, v: number) => {
  const t = clamp((v - a) / (b - a), 0, 1);
  return t * t * (3 - 2 * t);
};
/** Fıçı bozulması: açı genişledikçe artar */
export const lensK = (hfov: number, on: boolean) => (on ? 0.2 * step(40, 110, hfov) : 0);

/** Bozulmamış görüntü konumu → mercekten geçmiş görüntü konumu. x kenarı 1 olacak biçimde ölçeklidir. */
export function bend(x: number, y: number, k: number): [number, number] {
  const s = Math.hypot(x, y);
  if (!k || !s) return [x, y];
  let r = s;
  for (let i = 0; i < 6; i++) r -= ((r * (1 + k * r * r)) / (1 + k) - s) / ((1 + 3 * k * r * r) / (1 + k));
  return [(x * r) / s, (y * r) / s];
}

/** Yatay görüş açısını dikeye çevirir (derece) */
export const vfov = (hfov: number, aspect: number) => (2 * Math.atan(Math.tan((hfov * RAD) / 2) / aspect)) / RAD;

const VERT = "varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }";
const FRAG = `varying vec2 vUv; uniform sampler2D uMap; uniform float uK, uAspect, uNoise, uVig, uSeed, uGain;
float h(vec2 p){ vec3 q = fract(vec3(p.xyx)*.1031); q += dot(q, q.yzx+33.33); return fract((q.x+q.y)*q.z); }
vec2 lens(float k){ vec2 p = (vUv*2.-1.)*vec2(1.,1./uAspect); vec2 q = p*(1.+k*dot(p,p))/(1.+k); return q*vec2(1.,uAspect)/${MARGIN.toFixed(3)}*.5+.5; }
void main(){
 vec2 p = (vUv*2.-1.)*vec2(1.,1./uAspect); float r2 = dot(p,p);
 vec3 c = uK > 0. ? vec3(texture2D(uMap, lens(uK*1.02)).r, texture2D(uMap, lens(uK)).g, texture2D(uMap, lens(uK*.98)).b) : texture2D(uMap, lens(0.)).rgb;
 c *= uGain*mix(1., 1./pow(1.+r2*.34, 2.), uVig);
 gl_FragColor = vec4(c, 1.);
 #include <tonemapping_fragment>
 #include <colorspace_fragment>
 vec2 g = gl_FragCoord.xy + uSeed*vec2(37.,91.);
 vec3 n = vec3(h(g)+h(g+11.7), h(g+23.1)+h(g+31.9), h(g+47.3)+h(g+59.5)) - 1.;
 float lum = dot(gl_FragColor.rgb, vec3(.3,.59,.11));
 gl_FragColor.rgb += (n*.6 + (n.r)*.4)*uNoise*(.35+.65*(1.-lum));
}`;

/** Sahne görüntüsünü gerçek bir kamera algılayıcısından geçmiş gibi işler */
export class SensorPass {
  readonly target: THREE.WebGLRenderTarget;
  private scene = new THREE.Scene();
  private cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private mat = new THREE.ShaderMaterial({
    vertexShader: VERT, fragmentShader: FRAG, depthTest: false, depthWrite: false,
    uniforms: { uMap: { value: null }, uK: { value: 0 }, uAspect: { value: 16 / 9 }, uNoise: { value: 0 }, uVig: { value: 1 }, uSeed: { value: 0 }, uGain: { value: 1 } },
  });
  private mesh = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.mat);

  constructor(samples: number) {
    this.target = new THREE.WebGLRenderTarget(16, 16, { samples, type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter });
    this.mesh.frustumCulled = false;
    this.scene.add(this.mesh);
  }

  /** Kareyi varsayılan çizim yüzeyinin sol alt köşesine yazar */
  draw(gl: THREE.WebGLRenderer, scene: THREE.Scene, cam: THREE.Camera, w: number, h: number, o: { k: number; noise: number; lens: boolean; exposure: number; gain: number }) {
    if (this.target.width !== w || this.target.height !== h) this.target.setSize(w, h);
    gl.setRenderTarget(this.target);
    gl.render(scene, cam);
    gl.setRenderTarget(null);
    const u = this.mat.uniforms;
    u.uMap.value = this.target.texture;
    u.uK.value = o.k;
    u.uAspect.value = w / h;
    u.uNoise.value = o.noise;
    u.uVig.value = o.lens ? 1 : 0;
    u.uGain.value = o.gain;
    u.uSeed.value = (u.uSeed.value + 1) % 97;
    const base = gl.toneMappingExposure;
    gl.toneMappingExposure = base * o.exposure;
    gl.setViewport(0, 0, w, h);
    gl.render(this.scene, this.cam);
    gl.toneMappingExposure = base;
  }

  dispose() {
    this.target.dispose();
    this.mat.dispose();
    this.mesh.geometry.dispose();
  }
}

const X = new THREE.Vector3();
const Z = new THREE.Vector3();

/** Three.js kamerasını rover üzerindeki bir gözün (yerel +x ileri, +z yukarı) yerine koyar. tilt: ek yukarı açı (radyan) */
export function aim(cam: THREE.PerspectiveCamera, eye: THREE.Object3D, hfov: number, aspect: number, tilt = 0, near = 0.03) {
  eye.updateWorldMatrix(true, false);
  const m = eye.matrixWorld;
  X.setFromMatrixColumn(m, 0).normalize();
  Z.setFromMatrixColumn(m, 2).normalize();
  cam.position.setFromMatrixPosition(m).addScaledVector(X, 0.012);
  if (tilt) {
    const x = X.clone();
    X.multiplyScalar(Math.cos(tilt)).addScaledVector(Z, Math.sin(tilt));
    Z.multiplyScalar(Math.cos(tilt)).addScaledVector(x, -Math.sin(tilt));
  }
  cam.up.copy(Z);
  cam.lookAt(cam.position.clone().add(X));
  cam.aspect = aspect;
  cam.near = near;
  cam.far = 1800;
  cam.fov = (2 * Math.atan((Math.tan((hfov * RAD) / 2) * MARGIN) / aspect)) / RAD;
  cam.updateProjectionMatrix();
  cam.updateMatrixWorld();
}
