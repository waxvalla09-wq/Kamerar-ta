import * as THREE from "three";
import * as tex from "./textures";

export type MatName =
  | "white" | "panel" | "graphite" | "alu" | "aluDark" | "titan" | "steel" | "carbon" | "rubber" | "black" | "gloss" | "lens" | "gold" | "copper"
  | "accent" | "red" | "yellow" | "orange" | "deck" | "decal" | "battery" | "pcbPi" | "pcbEsp" | "pcbDriver" | "pcbPower" | "pcbSensor" | "antenna" | "hazard"
  | "led" | "status" | "cable" | "sleeve" | "nylon" | "sample";

/** Araziye çıkınca yüzeylerde biriken toz. 0 temiz, 1 tozlu. */
export const dust = { value: 0 };
const dustColor = { value: new THREE.Color("#9a6a4a") };
/** Gece görüşü için far parlaklığı */
export const ledLevel = { value: 0.35 };

function dusty<T extends THREE.MeshStandardMaterial>(m: T): T {
  m.onBeforeCompile = (s) => {
    s.uniforms.uDust = dust;
    s.uniforms.uDustColor = dustColor;
    s.vertexShader = s.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vDustP; varying vec3 vDustN;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvDustP = position; vDustN = normal;");
    s.fragmentShader = s.fragmentShader
      .replace(
        "#include <common>",
        `#include <common>
varying vec3 vDustP; varying vec3 vDustN; uniform float uDust; uniform vec3 uDustColor; float dustAmount;
float dh(vec3 p){ p = fract(p*.3183099+.1); p *= 17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float dn(vec3 x){ vec3 i=floor(x), f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(dh(i),dh(i+vec3(1,0,0)),f.x),mix(dh(i+vec3(0,1,0)),dh(i+vec3(1,1,0)),f.x),f.y),mix(mix(dh(i+vec3(0,0,1)),dh(i+vec3(1,0,1)),f.x),mix(dh(i+vec3(0,1,1)),dh(i+vec3(1,1,1)),f.x),f.y),f.z); }`,
      )
      .replace(
        "#include <color_fragment>",
        `#include <color_fragment>
{ float n = dn(vDustP*26.)*.6 + dn(vDustP*85.)*.4; float up = smoothstep(.15, 1., normalize(vDustN).z);
  dustAmount = uDust * clamp(up*.55*smoothstep(.2,.7,n) + .42*smoothstep(.42,.8,n) + .12, 0., .9);
  diffuseColor.rgb = mix(diffuseColor.rgb, uDustColor*(.8+.4*n), dustAmount); }`,
      )
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, .96, dustAmount);")
      .replace("#include <metalnessmap_fragment>", "#include <metalnessmap_fragment>\nmetalnessFactor *= 1. - dustAmount;");
  };
  m.customProgramCacheKey = () => "igdir-dust";
  return m;
}

let cache: Record<MatName, THREE.Material> | null = null;

export function materials(): Record<MatName, THREE.Material> {
  if (cache) return cache;
  const paint = tex.paintNormal();
  paint.repeat.set(26, 26);
  const brush = tex.brushed();
  brush.repeat.set(6, 6);
  const weave = tex.carbon();
  weave.repeat.set(16, 24);
  const crumple = tex.crumpleNormal();
  crumple.repeat.set(3, 2);
  const deckColor = tex.deckMap();
  const deckBump = tex.deckBump();
  for (const t of [deckColor, deckBump]) {
    // Güverte dokusu metre cinsinden UV kullanır
    t.repeat.set(1 / 0.5, 1 / 0.356);
    t.offset.set(0.5, 0.5);
  }
  const strip = tex.hazard();
  strip.repeat.set(4, 1);

  const std = (p: THREE.MeshStandardMaterialParameters) => dusty(new THREE.MeshStandardMaterial(p));
  const phys = (p: THREE.MeshPhysicalMaterialParameters) => dusty(new THREE.MeshPhysicalMaterial(p));
  const n = new THREE.Vector2(0.16, 0.16);

  cache = {
    white: phys({ color: "#e6eaec", roughness: 0.42, clearcoat: 0.3, clearcoatRoughness: 0.35, normalMap: paint, normalScale: n }),
    panel: phys({ color: "#c8d0d5", roughness: 0.48, clearcoat: 0.2, clearcoatRoughness: 0.4, normalMap: paint, normalScale: n }),
    graphite: std({ color: "#2b3238", metalness: 0.7, roughness: 0.44, normalMap: paint, normalScale: n }),
    alu: std({ color: "#c3cad0", metalness: 0.96, roughness: 0.34, roughnessMap: brush }),
    aluDark: std({ color: "#757e86", metalness: 0.92, roughness: 0.42, roughnessMap: brush }),
    titan: std({ color: "#a2978a", metalness: 0.95, roughness: 0.36 }),
    steel: std({ color: "#8d959c", metalness: 1, roughness: 0.28 }),
    carbon: phys({ map: weave, metalness: 0.35, roughness: 0.42, clearcoat: 0.85, clearcoatRoughness: 0.12 }),
    rubber: std({ color: "#14171a", roughness: 0.88 }),
    black: std({ color: "#1b2024", roughness: 0.52, metalness: 0.1 }),
    gloss: phys({ color: "#06080a", roughness: 0.08, clearcoat: 1, clearcoatRoughness: 0.04 }),
    lens: phys({ color: "#070b18", roughness: 0.03, metalness: 0.2, clearcoat: 1, clearcoatRoughness: 0, iridescence: 1, iridescenceIOR: 1.9, iridescenceThicknessMinimum: 180, iridescenceThicknessMaximum: 420, envMapIntensity: 2.2 }),
    gold: std({ color: "#d39a3a", metalness: 0.95, roughness: 0.3, normalMap: crumple, normalScale: new THREE.Vector2(1.1, 1.1) }),
    copper: std({ color: "#c07a48", metalness: 1, roughness: 0.32 }),
    accent: std({ color: "#1cb8a9", metalness: 0.75, roughness: 0.32 }),
    red: phys({ color: "#d3281f", roughness: 0.34, clearcoat: 0.6 }),
    yellow: phys({ color: "#eab52c", roughness: 0.42, clearcoat: 0.3 }),
    orange: std({ color: "#e06a1f", roughness: 0.55 }),
    deck: phys({ map: deckColor, bumpMap: deckBump, bumpScale: 1.2, roughness: 0.46, clearcoat: 0.22, clearcoatRoughness: 0.4 }),
    decal: std({ map: tex.sideDecal(), transparent: true, roughness: 0.5, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, depthWrite: false }),
    battery: std({ map: tex.batteryLabel(), roughness: 0.4 }),
    pcbPi: std({ map: tex.pcb("#0d5b3a", 0.66, 11, "Ana bilgisayar"), roughness: 0.45, metalness: 0.15 }),
    pcbEsp: std({ map: tex.pcb("#15191d", 0.5, 23, "ESP32 motor kontrol"), roughness: 0.45, metalness: 0.15 }),
    pcbDriver: std({ map: tex.pcb("#17304f", 0.74, 37, "2x10 A sürücü"), roughness: 0.45, metalness: 0.15 }),
    pcbPower: std({ map: tex.pcb("#1c2127", 0.6, 41, "12 V dağıtım", [[0.05, 0.1, 0.9, 0.16, "#b98a4a"]]), roughness: 0.45, metalness: 0.2 }),
    pcbSensor: std({ map: tex.pcb("#33215c", 1, 53, "IMU"), roughness: 0.45, metalness: 0.15 }),
    antenna: std({ map: tex.antennaFace(), roughness: 0.5, metalness: 0.25 }),
    hazard: std({ map: strip, roughness: 0.55 }),
    led: new THREE.MeshStandardMaterial({ color: "#eef6ff", emissive: "#dff1ff", emissiveIntensity: 1, roughness: 0.3 }),
    status: new THREE.MeshStandardMaterial({ color: "#0e3b38", emissive: "#3fe0cf", emissiveIntensity: 1.6, roughness: 0.4 }),
    cable: std({ color: "#101316", roughness: 0.62 }),
    sleeve: std({ color: "#1a7d76", roughness: 0.7 }),
    nylon: std({ color: "#ece7da", roughness: 0.6 }),
    sample: std({ color: "#8a5433", roughness: 0.95 }),
  };
  return cache;
}

// ------------------------------------------------------------------ vurgu ve röntgen kaplamaları

const FRES_V = `varying vec3 vN; varying vec3 vV; varying vec3 vP;
#include <common>
#include <logdepthbuf_pars_vertex>
void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.); vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); vP = position; gl_Position = projectionMatrix * mv;
#include <logdepthbuf_vertex>
}`;

function fresnel(color: string, base: number, gain: number, power: number, opts: Partial<THREE.ShaderMaterialParameters> = {}) {
  return new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(color) }, uBase: { value: base }, uGain: { value: gain }, uPower: { value: power }, uTime: { value: 0 } },
    vertexShader: FRES_V,
    fragmentShader: `varying vec3 vN; varying vec3 vV; varying vec3 vP; uniform vec3 uColor; uniform float uBase, uGain, uPower, uTime;
#include <common>
#include <logdepthbuf_pars_fragment>
void main(){
#include <logdepthbuf_fragment>
float f = pow(1. - abs(dot(normalize(vN), normalize(vV))), uPower); gl_FragColor = vec4(uColor, clamp(uBase + uGain * f, 0., 1.));
#include <colorspace_fragment>
}`,
    transparent: true,
    depthWrite: false,
    ...opts,
  });
}

export const highlight = {
  hover: fresnel("#a9d8f5", 0.1, 0.55, 1.6, { polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 }),
  select: fresnel("#3fe0cf", 0.2, 0.75, 1.5, { polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 }),
  /** Kılavuzda o adımda takılan parçalar: yalnız kenar ışığı, parçanın kendi rengi görünür kalır */
  focus: fresnel("#3fe0cf", 0.03, 0.5, 2.1, { polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 }),
};
export const xray = fresnel("#7fb4d6", 0.025, 0.3, 2.2);
