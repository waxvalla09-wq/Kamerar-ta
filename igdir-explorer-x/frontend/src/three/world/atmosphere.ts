import * as THREE from "three";

export interface EnvSettings {
  /** Güneş yüksekliği (derece). Gece kipinde yok sayılır. */
  elevation: number;
  azimuth: number;
  /** Toz yoğunluğu 0-1 */
  haze: number;
  night: boolean;
}

const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(Math.max((x - a) / (b - a), 0), 1);
  return t * t * (3 - 2 * t);
};
const c = (hex: string) => new THREE.Color(hex);
const blend = (a: THREE.Color, b: THREE.Color, t: number) => a.clone().lerp(b, t);

export function direction(azimuth: number, elevation: number) {
  const a = (azimuth * Math.PI) / 180;
  const e = (elevation * Math.PI) / 180;
  return new THREE.Vector3(Math.cos(e) * Math.cos(a), Math.sin(e), -Math.cos(e) * Math.sin(a));
}

/** Işık, gökyüzü ve sis renkleri tek yerden hesaplanır: hepsi birbiriyle uyumlu kalır. */
export function atmosphere({ elevation, azimuth, haze, night }: EnvSettings) {
  const el = night ? -14 : elevation;
  const day = smooth(-7, 16, el);
  const low = 1 - smooth(4, 26, el);
  const horizonDay = blend(c("#d9ab7e"), c("#c58a58"), haze);
  const zenithDay = blend(c("#8d6a52"), c("#b07a4f"), haze * 0.9);
  // Mars'ta gün batımı mavimsidir: ince toz mavi ışığı öne saçar
  const horizonLow = blend(c("#8d7466"), c("#8a6347"), haze);
  const zenithLow = c("#3b3230");
  const horizon = blend(c("#0a1019"), blend(horizonDay, horizonLow, low), day);
  const zenith = blend(c("#02040a"), blend(zenithDay, zenithLow, low), day);
  const ground = blend(c("#0a0908"), c("#7d4c30"), day);
  const sun = direction(azimuth, Math.max(el, -14));
  const moon = direction(azimuth + 150, 46);
  const lit = smooth(-3, 9, el);
  return {
    day,
    sun,
    key: lit > 0.02 ? sun : moon,
    keyColor: lit > 0.02 ? blend(c("#ffd2a0"), c("#fff1dc"), 1 - low) : c("#9db8dc"),
    keyIntensity: lit > 0.02 ? 4.6 * lit * (1 - 0.72 * haze) * (0.55 + 0.45 * (1 - low)) : 0.32 * (1 - 0.6 * haze),
    ambient: 0.1 + 0.62 * day * (1 + haze * 0.5),
    horizon,
    zenith,
    ground,
    glow: blend(c("#6f93b8"), c("#ffdcae"), 1 - low),
    sunVisible: smooth(-2, 2, el) * (1 - 0.75 * haze),
    fog: blend(horizon, zenith, 0.12),
    fogDensity: 0.0032 + 0.006 * haze + 0.095 * haze ** 3,
    stars: (1 - smooth(0, 0.35, day)) * (1 - haze),
    shadows: 1,
  };
}
export type Atmosphere = ReturnType<typeof atmosphere>;

/** Gökyüzü kubbesi: kameranın sonsuz uzağında çizilir. */
export function skyMaterial() {
  return new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    depthTest: true,
    fog: false,
    uniforms: {
      uSun: { value: new THREE.Vector3(0, 1, 0) },
      uZenith: { value: new THREE.Color() },
      uHorizon: { value: new THREE.Color() },
      uGround: { value: new THREE.Color() },
      uGlow: { value: new THREE.Color() },
      uSunVis: { value: 1 },
      uStars: { value: 0 },
      uDisk: { value: 1 },
    },
    vertexShader: `varying vec3 vDir;
void main(){ vDir = (modelMatrix * vec4(position, 0.)).xyz; vec4 p = projectionMatrix * vec4(mat3(viewMatrix) * vDir, 1.); gl_Position = p.xyww; }`,
    fragmentShader: `varying vec3 vDir;
uniform vec3 uSun, uZenith, uHorizon, uGround, uGlow; uniform float uSunVis, uStars, uDisk;
float h31(vec3 p){ p = fract(p*.1031); p += dot(p, p.zyx+31.32); return fract((p.x+p.y)*p.z); }
void main(){
  vec3 d = normalize(vDir);
  float up = clamp(d.y, 0., 1.);
  vec3 col = mix(uHorizon, uZenith, 1. - pow(1. - up, 2.6));
  float mu = max(dot(d, uSun), 0.);
  col += uGlow * uSunVis * (pow(mu, 6.)*.20 + pow(mu, 48.)*.30 + pow(mu, 420.)*.7);
  col += vec3(1., .97, .92) * uSunVis * uDisk * smoothstep(.99988, .99995, mu) * 14.;
  if (uStars > .01 && d.y > -.02) {
    vec3 q = d*210.; vec3 id = floor(q); float r = h31(id);
    float s = smoothstep(.62, .0, length(fract(q)-.5)) * step(.9925, r) * (.25 + 1.6*pow(h31(id+7.), 4.));
    float band = exp(-pow(dot(d, normalize(vec3(.35,.5,-.79)))*3.1, 2.));
    col += (s*vec3(.86,.93,1.) + band*vec3(.016,.02,.034)) * uStars * smoothstep(-.02, .18, d.y);
  }
  col = mix(col, uGround, smoothstep(.0, -.09, d.y));
  gl_FragColor = vec4(col, 1.);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`,
  });
}

export function applySky(m: THREE.ShaderMaterial, a: Atmosphere) {
  m.uniforms.uSun.value.copy(a.sun);
  m.uniforms.uZenith.value.copy(a.zenith);
  m.uniforms.uHorizon.value.copy(a.horizon);
  m.uniforms.uGround.value.copy(a.ground);
  m.uniforms.uGlow.value.copy(a.glow);
  m.uniforms.uSunVis.value = a.sunVisible;
  m.uniforms.uStars.value = a.stars;
}
