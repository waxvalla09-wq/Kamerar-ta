import * as THREE from "three";
import { mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { WorldModel } from "@/lib/world";
import type { Quality } from "@/stores/prefs";
import { detailTextures } from "./detail";
import { SITE_COLORS, type TerrainUniforms } from "./terrain";

const lcg = (seed: number) => () => {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
};

const hash = (x: number, y: number, z: number, s: number) => {
  let h = Math.imul(x | 0, 374761393) ^ Math.imul(y | 0, 668265263) ^ Math.imul(z | 0, 2147483647) ^ Math.imul(s, 1274126177);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
};
function noise3(x: number, y: number, z: number, s: number) {
  const i = Math.floor(x);
  const j = Math.floor(y);
  const k = Math.floor(z);
  const f = (t: number) => t * t * (3 - 2 * t);
  const u = f(x - i);
  const v = f(y - j);
  const w = f(z - k);
  const m = (a: number, b: number, t: number) => a + (b - a) * t;
  const q = (a: number, b: number, c: number) => hash(i + a, j + b, k + c, s);
  return m(m(m(q(0, 0, 0), q(1, 0, 0), u), m(q(0, 1, 0), q(1, 1, 0), u), v), m(m(q(0, 0, 1), q(1, 0, 1), u), m(q(0, 1, 1), q(1, 1, 1), u), v), w) * 2 - 1;
}

/** Yüzeyleri kırılmış, köşeleri rüzgârla aşınmış kaya. Yatay yarıçap 1, tepe y = 1, alt yarısı gömülü. */
function rock(variant: number, detail: number) {
  const r = lcg(900 + variant * 77);
  const g = mergeVertices(new THREE.IcosahedronGeometry(1, detail).deleteAttribute("uv").deleteAttribute("normal"), 1e-4);
  const p = g.attributes.position as THREE.BufferAttribute;
  const stretch = new THREE.Vector3(1, 0.75 + r() * 0.5, 0.62 + r() * 0.38);
  const lean = (r() - 0.5) * 0.7;
  // Rastgele yönlü kırık yüzeyler: komşu düzlemlerin kesişimi keskin sırtlar oluşturur
  const cuts = Array.from({ length: 13 + variant * 2 }, (_, i) => {
    const t = i * 2.399963 + r() * 0.9;
    const z = -0.35 + r() * 1.2;
    const s = Math.sqrt(Math.max(1 - Math.min(z, 0.98) ** 2, 0));
    return { n: new THREE.Vector3(s * Math.cos(t), Math.min(z, 0.98), s * Math.sin(t)).normalize(), d: 0.52 + r() * 0.36 };
  });
  const layered = variant === 1 || variant === 4;
  const v = new THREE.Vector3();
  const dir = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    dir.fromBufferAttribute(p, i).normalize();
    // Yumuşak en küçük değer: sırtlar bıçak gibi değil, aşınmış görünür
    let acc = Math.exp(-14 * 1.02);
    for (const c of cuts) {
      const d = dir.dot(c.n);
      if (d > 0.08) acc += Math.exp(-14 * (c.d / d));
    }
    const len = -Math.log(acc) / 14;
    v.copy(dir).multiplyScalar(len);
    const f = 0.1 * noise3(v.x * 2.1 + 5, v.y * 2.1, v.z * 2.1, variant) + 0.05 * noise3(v.x * 5.2, v.y * 5.2, v.z * 5.2, variant + 9) + 0.022 * noise3(v.x * 12, v.y * 12, v.z * 12, variant + 19);
    v.multiplyScalar(1 + f).multiply(stretch);
    v.x += v.y * lean;
    if (layered) {
      const y = v.y * 6 + 0.7 * noise3(v.x * 1.7, v.y * 1.7, v.z * 1.7, 4);
      const e = y - Math.floor(y);
      const k = 1 - 0.09 * (e < 0.3 ? 1 - e / 0.3 : 0);
      v.x *= k;
      v.z *= k;
    }
    p.setXYZ(i, v.x, v.y, v.z);
  }
  // En geniş yeri zeminin biraz üstünde kalır: kaya toprağa oturmuş görünür
  g.translate(0, 0.4, 0);
  g.computeBoundingBox();
  const b = g.boundingBox!;
  const w = Math.max(-b.min.x, b.max.x, -b.min.z, b.max.z);
  g.scale(1 / w, 1 / b.max.y, 1 / w);
  g.computeVertexNormals();
  return g;
}

const cache = new Map<string, THREE.BufferGeometry>();
export const rockGeometry = (variant: number, detail: number) => {
  const k = `${variant}:${detail}`;
  return cache.get(k) ?? cache.set(k, rock(variant, detail)).get(k)!;
};

export function rockMaterial() {
  const { detail, normal } = detailTextures();
  const m = new THREE.MeshStandardMaterial({ color: "#ffffff", roughness: 0.93, metalness: 0 });
  m.onBeforeCompile = (s) => {
    s.uniforms.uDetail = { value: detail };
    s.uniforms.uDetailN = { value: normal };
    s.vertexShader = s.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vRp; varying vec3 vRn; varying float vLow;")
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
#ifdef USE_INSTANCING
  vec4 rw = instanceMatrix*vec4(position,1.); vRp = rw.xyz; vLow = rw.y - instanceMatrix[3].y;
  vec3 sc = vec3(dot(instanceMatrix[0].xyz,instanceMatrix[0].xyz), dot(instanceMatrix[1].xyz,instanceMatrix[1].xyz), dot(instanceMatrix[2].xyz,instanceMatrix[2].xyz));
  vRn = normalize(mat3(instanceMatrix)*(normal/sc));
#else
  vRp = position; vRn = normal; vLow = position.y;
#endif`,
      );
    s.fragmentShader = s.fragmentShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vRp; varying vec3 vRn; varying float vLow; uniform sampler2D uDetail, uDetailN; vec3 rW;")
      .replace(
        "#include <color_fragment>",
        `#include <color_fragment>
{ rW = pow(abs(normalize(vRn)), vec3(4.)); rW /= rW.x+rW.y+rW.z;
  vec4 a = texture2D(uDetail, vRp.zy*1.1)*rW.x + texture2D(uDetail, vRp.xz*1.1)*rW.y + texture2D(uDetail, vRp.xy*1.1)*rW.z;
  vec4 b = texture2D(uDetail, vRp.zy*4.3)*rW.x + texture2D(uDetail, vRp.xz*4.3)*rW.y + texture2D(uDetail, vRp.xy*4.3)*rW.z;
  diffuseColor.rgb *= (.62+.62*a.r)*(.8+.4*b.r);
  float dst = smoothstep(.45,.95,normalize(vRn).y + (a.r-.5)*.7)*.72 + smoothstep(.10,.0,vLow+(b.r-.5)*.06)*.8;
  diffuseColor.rgb = mix(diffuseColor.rgb, ${"vec3(.36,.215,.125)"}*(.8+.4*b.a), clamp(dst,0.,.9));
  diffuseColor.rgb *= mix(.55, 1., smoothstep(-.02,.13,vLow)); }`,
      )
      .replace(
        "#include <normal_fragment_maps>",
        `{ vec2 x1 = texture2D(uDetailN, vRp.zy*1.7).rg*2.-1., y1 = texture2D(uDetailN, vRp.xz*1.7).rg*2.-1., z1 = texture2D(uDetailN, vRp.xy*1.7).rg*2.-1.;
  vec3 bump = vec3(0.,x1.y,x1.x)*rW.x + vec3(y1.x,0.,y1.y)*rW.y + vec3(z1.x,z1.y,0.)*rW.z;
  normal = normalize(normal + (viewMatrix*vec4(bump*.55,0.)).xyz); }`,
      );
  };
  m.customProgramCacheKey = () => "igdir-rock";
  return m;
}

const ROCK_A = new THREE.Color("#5d4a40");
const ROCK_B = new THREE.Color("#94806f");
const ROCK_C = new THREE.Color("#4a4644");

/** [büyük, orta, küçük] kayanın ağ ayrıntısı */
const MESH: Record<Quality, [number, number, number]> = { low: [4, 2, 1], medium: [9, 5, 3], high: [14, 8, 4] };

/** Arazideki bütün kayalar. Büyükler ayrıntılı, küçükler sade ağ kullanır. */
export function buildRocks(world: WorldModel, material: THREE.Material, quality: Quality) {
  const group = new THREE.Group();
  const bins = new Map<string, number[]>();
  world.data.rocks.forEach(([, , r, , , v], i) => {
    const d = MESH[quality][r > 0.42 ? 0 : r > 0.17 ? 1 : 2];
    const k = `${v}:${d}`;
    (bins.get(k) ?? bins.set(k, []).get(k)!).push(i);
  });
  const o = new THREE.Object3D();
  const col = new THREE.Color();
  for (const [k, list] of bins) {
    const [v, d] = k.split(":").map(Number);
    const mesh = new THREE.InstancedMesh(rockGeometry(v, d), material, list.length);
    list.forEach((i, n) => {
      const [x, y, r, h, yaw, , tint] = world.data.rocks[i];
      const e = r * 0.6;
      const z = Math.min(world.height(x, y), world.height(x + e, y), world.height(x - e, y), world.height(x, y + e), world.height(x, y - e));
      o.position.set(x, z * 0.5 + world.height(x, y) * 0.5, -y);
      o.rotation.set(0, yaw, 0);
      o.scale.set(r, h, r);
      o.updateMatrix();
      mesh.setMatrixAt(n, o.matrix);
      mesh.setColorAt(n, tint > 0.86 ? ROCK_C : col.copy(ROCK_A).lerp(ROCK_B, tint));
    });
    mesh.castShadow = d > 3 || quality === "high";
    mesh.receiveShadow = true;
    mesh.raycast = () => undefined;
    mesh.computeBoundingSphere();
    group.add(mesh);
  }
  return group;
}

/** Numune alanlarına serpilen, türün rengini taşıyan küçük parçalar */
export function buildSiteStones(world: WorldModel, material: THREE.Material) {
  const sites = world.data.samples;
  const per = 26;
  const mesh = new THREE.InstancedMesh(rockGeometry(3, 3), material, sites.length * per);
  const o = new THREE.Object3D();
  const col = new THREE.Color();
  sites.forEach((s, si) => {
    const r = lcg(4000 + si * 31 + world.data.params.seed);
    const [a, b] = SITE_COLORS[s.kind] ?? SITE_COLORS.bazalt;
    for (let i = 0; i < per; i++) {
      const ang = r() * Math.PI * 2;
      // Tam merkez, numune alınabilmesi için açık bırakılır
      const rad = 0.17 + r() * 0.85;
      const x = s.x + rad * Math.cos(ang);
      const y = s.y + rad * Math.sin(ang);
      const q = 0.018 + r() ** 3 * 0.07;
      o.position.set(x, world.height(x, y), -y);
      o.rotation.set(r(), r() * 6.28, r());
      o.scale.set(q, q * (0.6 + r() * 0.5), q * (0.7 + r() * 0.5));
      o.updateMatrix();
      mesh.setMatrixAt(si * per + i, o.matrix);
      mesh.setColorAt(si * per + i, col.set(a).lerp(new THREE.Color(b), r()));
    }
  });
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.raycast = () => undefined;
  mesh.frustumCulled = false;
  return mesh;
}

/** Kameranın çevresini saran çakıl halısı: köşe gölgelendiricisi taşları kamerayla birlikte sarar. */
export function buildPebbles(u: TerrainUniforms, count: number, span = 15) {
  const base = rockGeometry(2, 1);
  const g = new THREE.InstancedBufferGeometry();
  g.index = base.index;
  g.setAttribute("position", base.attributes.position);
  g.setAttribute("normal", base.attributes.normal);
  const r = lcg(77);
  const a = new Float32Array(count * 4);
  for (let i = 0; i < count; i++) a.set([r() * span, r() * span, 0.006 + r() ** 5 * 0.034, r()], i * 4);
  g.setAttribute("seed", new THREE.InstancedBufferAttribute(a, 4));
  g.instanceCount = count;
  const m = new THREE.MeshStandardMaterial({ roughness: 0.95 });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, { uHeights: u.uHeights, uTypes: u.uTypes, uHalf: u.uHalf, uNodes: u.uNodes, uSpan: { value: span } });
    s.vertexShader = s.vertexShader
      .replace(
        "#include <common>",
        `#include <common>
attribute vec4 seed; varying vec3 vPc; uniform sampler2D uHeights, uTypes; uniform float uHalf, uSpan; uniform int uNodes;
float hAt(ivec2 q){ return texelFetch(uHeights, clamp(q, ivec2(0), ivec2(uNodes-1)), 0).r; }
float ground(vec2 P){ vec2 f = (P+uHalf)/(2.*uHalf)*float(uNodes-1); ivec2 i = ivec2(floor(f)); vec2 t = fract(f);
  float a = hAt(i), b = hAt(i+ivec2(1,0)), c = hAt(i+ivec2(0,1)), d = hAt(i+ivec2(1,1));
  return t.x >= t.y ? a+(b-a)*t.x+(d-b)*t.y : a+(d-c)*t.x+(c-a)*t.y; }`,
      )
      .replace(
        "#include <beginnormal_vertex>",
        `vec2 cam = vec2(cameraPosition.x, -cameraPosition.z);
vec2 P = cam + mod(seed.xy - cam, uSpan) - uSpan*.5;
float yaw = seed.w*37.; mat2 rot = mat2(cos(yaw), sin(yaw), -sin(yaw), cos(yaw));
vec4 tw = texture2D(uTypes, P/uHalf*.5+.5);
float keep = 1. - .93*tw.y; float fadeP = 1. - smoothstep(uSpan*.34, uSpan*.49, distance(P, cam));
float sz = seed.z * step(seed.w, keep) * fadeP * step(max(abs(P.x),abs(P.y)), uHalf-.3);
vec3 objectNormal = normal; objectNormal.xz = rot*objectNormal.xz;`,
      )
      .replace(
        "#include <begin_vertex>",
        `vec3 transformed = position*sz*vec3(1.,.55+.4*fract(seed.w*13.),.8); transformed.xz = rot*transformed.xz;
transformed += vec3(P.x, ground(P), -P.y);
vPc = mix(vec3(.10,.055,.036), vec3(.36,.20,.125), fract(seed.w*91.7))*(.6+.4*clamp(position.y*1.5+.4,0.,1.));`,
      );
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec3 vPc;").replace("#include <color_fragment>", "diffuseColor.rgb = vPc;");
  };
  m.customProgramCacheKey = () => "igdir-pebble";
  const mesh = new THREE.Mesh(g, m);
  mesh.frustumCulled = false;
  mesh.receiveShadow = true;
  mesh.raycast = () => undefined;
  return mesh;
}
