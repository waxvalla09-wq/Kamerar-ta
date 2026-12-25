import * as THREE from "three";
import type { WorldModel } from "@/lib/world";
import { detailTextures } from "./detail";

export const MAX_HAZARDS = 10;
export const MAX_SITES = 12;
/** Bindirmelerin (rota, işaret, tarama noktaları) çizildiği katman. Kamera simülasyonu bu katmanı görmez. */
export const OVERLAY = 1;

const lin = (hex: string) => {
  const c = new THREE.Color(hex);
  return `vec3(${c.r.toFixed(4)},${c.g.toFixed(4)},${c.b.toFixed(4)})`;
};

/** Numune türlerinin yüzeydeki rengi: [toprak, damar] */
export const SITE_COLORS: Record<string, [string, string]> = {
  kil: ["#8f9a86", "#c2c9b0"],
  sulfat: ["#d8cdb9", "#f4eee2"],
  karbonat: ["#b9aa92", "#e2d6bd"],
  hematit: ["#56525c", "#8a8794"],
  bazalt: ["#3a3633", "#5b5551"],
  olivin: ["#6f7a3f", "#a9b356"],
};

export function terrainUniforms(world: WorldModel) {
  const { detail, normal } = detailTextures();
  // Zemin türleri: kanal başına bir ağırlık (regolit, kum, ana kaya, krater tabanı)
  const w = new Uint8Array(world.n * world.n * 4);
  for (let i = 0; i < world.types.length; i++) w[i * 4 + world.types[i]] = 255;
  const types = new THREE.DataTexture(w, world.n, world.n, THREE.RGBAFormat);
  types.magFilter = types.minFilter = THREE.LinearFilter;
  types.needsUpdate = true;
  const heights = new THREE.DataTexture(world.heights, world.n, world.n, THREE.RedFormat, THREE.FloatType);
  heights.needsUpdate = true;
  const cells = world.data.cells;
  const explored = new THREE.DataTexture(new Uint8Array(cells * cells), cells, cells, THREE.RedFormat);
  explored.magFilter = explored.minFilter = THREE.LinearFilter;
  explored.unpackAlignment = 1;
  explored.needsUpdate = true;

  const haz = Array.from({ length: MAX_HAZARDS }, () => new THREE.Vector4());
  const hazKind = new Array<number>(MAX_HAZARDS).fill(0);
  world.data.hazards.slice(0, MAX_HAZARDS).forEach((h, i) => {
    haz[i].set(h.x, h.y, h.r, 0);
    hazKind[i] = ["kum_tuzagi", "gevsek_yamac", "yarik"].indexOf(h.kind) + 1;
  });
  const site = Array.from({ length: MAX_SITES }, () => new THREE.Vector4(0, 0, -1, 0));
  const siteA = Array.from({ length: MAX_SITES }, () => new THREE.Color());
  const siteB = Array.from({ length: MAX_SITES }, () => new THREE.Color());
  world.data.samples.slice(0, MAX_SITES).forEach((s, i) => {
    site[i].set(s.x, s.y, 0.95, 0);
    const [a, b] = SITE_COLORS[s.kind] ?? SITE_COLORS.bazalt;
    siteA[i].set(a);
    siteB[i].set(b);
  });
  return {
    uDetail: { value: detail },
    uDetailN: { value: normal },
    uTypes: { value: types },
    uHeights: { value: heights },
    uExplored: { value: explored },
    uHalf: { value: world.half },
    uNodes: { value: world.n },
    /** x, y, yarıçap, bilinme (0 bilinmiyor, 1 biliniyor) */
    uHaz: { value: haz },
    uHazKind: { value: hazKind },
    uHazN: { value: Math.min(world.data.hazards.length, MAX_HAZARDS) },
    uSite: { value: site },
    uSiteA: { value: siteA },
    uSiteB: { value: siteB },
    uSiteN: { value: Math.min(world.data.samples.length, MAX_SITES) },
    /** Bindirmeler: 0 kapalı (kamera görüntüsü), 1 açık */
    uOverlay: { value: 1 },
    uMap: { value: 0 },
    uTime: { value: 0 },
  };
}
export type TerrainUniforms = ReturnType<typeof terrainUniforms>;

export function disposeUniforms(u: TerrainUniforms) {
  u.uTypes.value.dispose();
  u.uHeights.value.dispose();
  u.uExplored.value.dispose();
}

const HEAD = /* glsl */ `
varying vec3 vW; varying vec3 vNw;
uniform sampler2D uDetail, uDetailN, uTypes, uExplored;
uniform float uHalf, uOverlay, uMap, uTime;
uniform vec4 uHaz[${MAX_HAZARDS}]; uniform int uHazKind[${MAX_HAZARDS}]; uniform int uHazN;
uniform vec4 uSite[${MAX_SITES}]; uniform vec3 uSiteA[${MAX_SITES}]; uniform vec3 uSiteB[${MAX_SITES}]; uniform int uSiteN;
const mat2 ROT = mat2(.8,-.6,.6,.8);
vec2 gN; float gRough; float gAo;
#ifdef HAFIF
/* Hafif sürüm: 15 yerine 5 doku okuması */
vec3 groundColor(vec2 P, float up, float dist){
  vec4 d1 = texture2D(uDetail, ROT*P*.093), d2 = texture2D(uDetail, P*.61);
  vec4 w = texture2D(uTypes, (P + (d1.rg-.5)*vec2(2.4,1.2))/uHalf*.5+.5);
  float edge = smoothstep(uHalf-3., uHalf+3., max(abs(P.x),abs(P.y)));
  float sandy = smoothstep(.5,.66,d1.a);
  w = mix(w, vec4(1.-sandy, sandy, 0., 0.), edge);
  float rift = 0.;
  for (int i = 0; i < uHazN; i++) {
    float k = 1. - smoothstep(uHaz[i].z*.72, uHaz[i].z*1.05, distance(P, uHaz[i].xy));
    if (uHazKind[i] == 1) w = mix(w, vec4(0.,1.,0.,0.), k); else if (uHazKind[i] == 3) rift = max(rift, k);
  }
  w = mix(w, vec4(.35,0.,.65,0.), smoothstep(.055, .16, 1.-up)*.75);
  w /= max(dot(w, vec4(1.)), .001);
  float crk = texture2D(uDetail, P*.29).b, crack = smoothstep(.015, .13, crk);
  vec3 col = mix(${lin("#85604a")}, ${lin("#b98c69")}, smoothstep(.34,.66,d1.r))*(.74+.52*d2.r)*w.x
    + mix(${lin("#b08a66")}, ${lin("#cfab82")}, smoothstep(.32,.68,d1.r))*w.y
    + mix(${lin("#6f594b")}, ${lin("#a58a74")}, d2.r)*mix(.4, 1., crack)*w.z
    + mix(${lin("#634b3f")}, ${lin("#8c6b55")}, d1.r)*(.76+.48*d2.r)*w.w;
  col = mix(col, ${lin("#1b110c")}, (1.-crack)*rift*.8);
  for (int i = 0; i < uSiteN; i++) {
    float dd = distance(P, uSite[i].xy);
    if (dd < 1.7) {
      col = mix(col, mix(uSiteA[i], uSiteB[i], 1.-crack)*(.75+.5*d2.r), (1.-smoothstep(uSite[i].z*.55, uSite[i].z, dd+(d2.r-.5)*.9))*.93);
      col = mix(col, vec3(.012,.008,.006), (1.-smoothstep(.022,.032,dd))*uSite[i].w);
    }
  }
  gN = (texture2D(uDetailN, P*.47).rg*2.-1.)*.5;
  gAo = 1.; gRough = .96;
  return col;
}
#else
vec3 groundColor(vec2 P, float up, float dist){
  float nearF = 1. - smoothstep(14., 48., dist);
  vec4 d0 = texture2D(uDetail, P*.0173);
  vec4 d1 = texture2D(uDetail, ROT*P*.093);
  vec4 d2 = mix(vec4(.5,.0,.35,.5), texture2D(uDetail, P*.61), .25+.75*nearF);
  vec4 d3 = mix(vec4(.5,.0,.35,.5), texture2D(uDetail, ROT*P*2.3), nearF);
  vec2 Q = P + (d1.rg-.5)*vec2(2.4,1.2) + (d2.ra-.5)*.5;
  vec4 w = texture2D(uTypes, Q/uHalf*.5+.5);
  float edge = smoothstep(uHalf-3., uHalf+3., max(abs(P.x),abs(P.y)));
  float far1 = smoothstep(.5,.66,d0.r), far2 = smoothstep(.54,.7,d0.a*.4+d1.r*.6);
  w = mix(w, vec4(1.-max(far1,far2), far1*(1.-far2), far2, 0.), edge);

  float trapSand = 0., scree = 0., rift = 0.;
  for (int i = 0; i < uHazN; i++) {
    float k = 1. - smoothstep(uHaz[i].z*.72, uHaz[i].z*1.05, distance(Q, uHaz[i].xy));
    if (uHazKind[i] == 1) trapSand = max(trapSand, k); else if (uHazKind[i] == 2) scree = max(scree, k); else rift = max(rift, k);
  }
  w = mix(w, vec4(0.,1.,0.,0.), trapSand);
  // Dik yamaçlarda ince toz tutunamaz
  float bare = smoothstep(.055, .16, 1.-up + (d2.r-.5)*.05);
  w = mix(w, vec4(.35,0.,.65,0.), bare*.75);
  w /= max(dot(w, vec4(1.)), .001);

  float macro = d0.r*.6 + d1.r*.4;
  vec3 reg = mix(${lin("#85604a")}, ${lin("#b98c69")}, smoothstep(.34,.66,macro)) * (.74 + .52*d2.r);
  vec3 snd = mix(${lin("#b08a66")}, ${lin("#cfab82")}, smoothstep(.32,.68,d1.r)) * (.92 + .16*d3.a);
  vec2 cq = P*.29 + (d2.ra-.5)*.035;
  float crk = texture2D(uDetail, cq).b;
  float crack = smoothstep(.015, .13, crk);
  vec3 rck = mix(${lin("#6f594b")}, ${lin("#a58a74")}, smoothstep(.3,.72,macro*.5+d3.r*.5)) * (.8 + .4*d2.r);
  rck = mix(rck, reg*1.06, smoothstep(.58,.36,d2.r)*.6);
  rck *= mix(.34, 1., crack);
  vec3 flo = mix(${lin("#634b3f")}, ${lin("#8c6b55")}, d1.r) * (.76 + .48*d2.r);
  vec3 col = reg*w.x + snd*w.y + rck*w.z + flo*w.w;

  // Çakıl örtüsü
  float cover = (w.x*.62 + w.w*.95 + w.z*.25) * smoothstep(.40,.60,d1.a*.45+d1.r*.55) + .25*w.x;
  cover = clamp(max(cover, scree*1.1), 0., 1.)*(.12+.88*nearF);
  vec4 p1 = texture2D(uDetail, P*.83), p2 = texture2D(uDetail, ROT*P*2.1);
  float s1 = smoothstep(.03,.12,p1.g)*cover, s2 = smoothstep(.03,.14,p2.g)*cover*.85;
  float stone = max(s1, s2);
  vec3 stoneC = mix(${lin("#453832")}, ${lin("#927968")}, smoothstep(.36,.64,d3.r));
  col = mix(col, stoneC, stone*.8);

  vec2 nA = (texture2D(uDetailN, P*.83).ba*2.-1.)*s1*.85;
  vec2 nB = ((texture2D(uDetailN, ROT*P*2.1).ba*2.-1.)*ROT)*s2*.6;
  vec2 nF = (texture2D(uDetailN, P*.47).rg*2.-1.)*(.27 + .3*w.z) + ((texture2D(uDetailN, ROT*P*2.9).rg*2.-1.)*ROT)*.24;
  gN = nA + nB + nF*(1.-.55*w.y);

  // Rüzgâr dalgaları
  float ph = dot(P, vec2(.86,.5))*21. + (d0.r-.5)*24. + (d1.r-.5)*6. + (d2.r-.5)*2.4;
  float rf = smoothstep(2.2,.4,fwidth(ph))*w.y*(.2+.8*smoothstep(.38,.62,d1.a));
  gN += vec2(.86,.5)*cos(ph + .6*sin(ph))*.15*rf;
  col *= 1. - .06*rf*(.5-.5*sin(ph));

  // Çatlak kenarları
  float wz = max(w.z, rift);
  if (wz > .02) {
    vec2 e = vec2(.012, 0.);
    vec2 g = vec2(texture2D(uDetail, cq+e.xy*.6).b - crk, texture2D(uDetail, cq+e.yx*.6).b - crk);
    gN -= g*3.2*(1.-smoothstep(.1,.3,crk))*w.z;
    if (rift > .01) {
      float rk = texture2D(uDetail, P*.115 + (d2.ra-.5)*.03).b;
      float open = 1.-smoothstep(.012,.055,rk);
      col = mix(col, ${lin("#1b110c")}, open*rift*.92);
    }
  }

  // Numune alanları: türüne göre renkli yüzleme
  for (int i = 0; i < uSiteN; i++) {
    float dd = distance(P, uSite[i].xy);
    if (dd < 1.7) {
      float m = 1.-smoothstep(uSite[i].z*.55, uSite[i].z, dd + (d2.r-.5)*.9 + (d3.r-.5)*.3);
      float vein = smoothstep(.12,.02,crk);
      col = mix(col, mix(uSiteA[i], uSiteB[i], max(vein, smoothstep(.55,.75,d3.r)*.6))*(.75+.5*d3.r), m*.93);
      float hole = 1.-smoothstep(.022,.032,dd);
      col = mix(col, vec3(.012,.008,.006), hole*uSite[i].w);
      col = mix(col, uSiteA[i]*.75, (1.-smoothstep(.05,.13,dd+(d3.a-.5)*.05))*(1.-hole)*uSite[i].w*.8);
    }
  }
  gAo = mix(1., .72+.28*crack, w.z) * (1.-.18*stone*(1.-smoothstep(.1,.4,max(p1.g,p2.g))));
  gRough = .97 - .06*w.z - .05*stone;
  return col*gAo;
}
#endif
vec3 overlay(vec3 lit, vec2 P, float hgt){
  if (uMap > .001) {
    float inside = 1.-smoothstep(uHalf-.2, uHalf, max(abs(P.x),abs(P.y)));
    float ex = smoothstep(.2,.8,texture2D(uExplored, P/uHalf*.5+.5).r);
    float lum = dot(lit, vec3(.3,.55,.15));
    vec3 dim = mix(vec3(lum)*vec3(.40,.60,.78)*.55, lit*.92, ex);
    float a = hgt/.5, b = hgt/2.5;
    float fa = fwidth(a), fb = fwidth(b), flatK = smoothstep(.0002,.002,fa)*(1.-smoothstep(.35,.7,fa));
    float iso = (1.-min(abs(fract(a-.5)-.5)/max(fa,1e-4)/1.1,1.))*flatK;
    float isoB = (1.-min(abs(fract(b-.5)-.5)/max(fb,1e-4)/1.5,1.))*flatK;
    dim += vec3(.30,.72,.78)*(iso*.13+isoB*.26);
    vec2 g = P/10.; vec2 gd = abs(fract(g-.5)-.5)/fwidth(g);
    dim += vec3(.30,.55,.70)*(1.-min(min(gd.x,gd.y),1.))*.16;
    float rim = 1.-smoothstep(.0,.12,abs(ex-.5));
    dim += vec3(.16,.72,.66)*rim*.35;
    lit = mix(lit, mix(lit*vec3(.03,.045,.065), dim, inside), uMap);
  }
  for (int i = 0; i < uHazN; i++) {
    float r = uHaz[i].z, d = distance(P, uHaz[i].xy);
    if (d < r + .3 && uHaz[i].w > .01) {
      float px = fwidth(d);
      float line = 1.-smoothstep(.035+px, .035+px*2., abs(d-r));
      float dash = step(.35, fract(atan(P.y-uHaz[i].y, P.x-uHaz[i].x)*r*1.1));
      float s = (P.x+P.y)*1.5; float hatch = 1.-smoothstep(.10, .10+fwidth(s)*1.5, abs(fract(s)-.5));
      float fill = step(d, r);
      lit = mix(lit, vec3(1.,.42,.12), clamp(line*dash*.95 + fill*(hatch*.30+.07), 0., 1.)*uHaz[i].w);
    }
  }
  return lit;
}`;

/** light: zayıf ekran kartları ve yazılımsal çizim için sade yüzey */
export function terrainMaterial(uniforms: TerrainUniforms, light = false) {
  const m = new THREE.MeshStandardMaterial({ roughness: 1, metalness: 0 });
  if (light) m.defines = { ...m.defines, HAFIF: "" };
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vW; varying vec3 vNw;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvW = (modelMatrix*vec4(position,1.)).xyz; vNw = normal;");
    s.fragmentShader = s.fragmentShader
      .replace("#include <common>", `#include <common>\n${HEAD}`)
      .replace("#include <color_fragment>", "vec3 nW = normalize(vNw); vec2 gP = vec2(vW.x, -vW.z); diffuseColor.rgb = groundColor(gP, nW.y, length(vViewPosition));")
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = gRough;")
      .replace(
        "#include <normal_fragment_maps>",
        `{ vec3 T = normalize(vec3(1.,0.,0.) - nW*nW.x), B = normalize(vec3(0.,0.,-1.) + nW*nW.z);
  float nearK = 1. - .55*smoothstep(18., 70., length(vViewPosition));
  vec3 n = normalize(nW + (T*gN.x + B*gN.y)*nearK); normal = normalize((viewMatrix*vec4(n,0.)).xyz); }`,
      )
      .replace("#include <opaque_fragment>", "if (uOverlay > .5) outgoingLight = overlay(outgoingLight, gP, vW.y);\n#include <opaque_fragment>");
  };
  m.customProgramCacheKey = () => (light ? "igdir-terrain-hafif" : "igdir-terrain");
  return m;
}

const CHUNK = 48;
const SKIRT = 0.5;

/** Parça başına üç ayrıntı düzeyi. Aynı köşe dizisini farklı indislerle kullanır. */
function chunkIndex(step: number) {
  const s = CHUNK + 1;
  const idx: number[] = [];
  for (let j = 0; j < CHUNK; j += step)
    for (let i = 0; i < CHUNK; i += step) {
      const a = j * s + i;
      const b = a + step;
      const c = a + step * s;
      const d = c + step;
      idx.push(a, b, d, a, d, c);
    }
  // Etek: farklı ayrıntı düzeylerinin arasındaki boşlukları kapatır
  const edges: number[][] = [[], [], [], []];
  for (let k = 0; k <= CHUNK; k += step) {
    edges[0].push(k);
    edges[1].push(CHUNK * s + CHUNK - k);
    edges[2].push((CHUNK - k) * s);
    edges[3].push(k * s + CHUNK);
  }
  const base = s * s;
  const under = (v: number, e: number) => {
    const j = Math.floor(v / s);
    const i = v % s;
    return base + e * s + (e < 2 ? i : j);
  };
  edges.forEach((e, n) => {
    for (let k = 0; k + 1 < e.length; k++) {
      const a = e[k];
      const b = e[k + 1];
      const c = under(a, n);
      const d = under(b, n);
      idx.push(a, c, b, b, c, d);
    }
  });
  return new THREE.Uint16BufferAttribute(idx, 1);
}

export function buildTerrain(world: WorldModel, material: THREE.Material, detail = 1) {
  const { n, res, half, heights } = world;
  const group = new THREE.Group();
  const s = CHUNK + 1;
  const levels = [1, 2, 4].map(chunkIndex);
  const parts = (n - 1) / CHUNK;
  const at = (i: number, j: number) => heights[Math.min(Math.max(j, 0), n - 1) * n + Math.min(Math.max(i, 0), n - 1)];
  for (let cj = 0; cj < parts; cj++)
    for (let ci = 0; ci < parts; ci++) {
      const total = s * s + 4 * s;
      const pos = new Float32Array(total * 3);
      const nor = new Float32Array(total * 3);
      const put = (k: number, i: number, j: number, drop: number) => {
        const gx = ci * CHUNK + i;
        const gy = cj * CHUNK + j;
        const dx = (at(gx + 1, gy) - at(gx - 1, gy)) / (2 * res);
        const dy = (at(gx, gy + 1) - at(gx, gy - 1)) / (2 * res);
        const l = 1 / Math.hypot(dx, dy, 1);
        pos.set([-half + gx * res, at(gx, gy) - drop, half - gy * res], k * 3);
        nor.set([-dx * l, l, dy * l], k * 3);
      };
      for (let j = 0; j < s; j++) for (let i = 0; i < s; i++) put(j * s + i, i, j, 0);
      for (let k = 0; k < s; k++) {
        put(s * s + k, k, 0, SKIRT);
        put(s * s + s + k, k, CHUNK, SKIRT);
        put(s * s + 2 * s + k, 0, k, SKIRT);
        put(s * s + 3 * s + k, CHUNK, k, SKIRT);
      }
      const P = new THREE.BufferAttribute(pos, 3);
      const Q = new THREE.BufferAttribute(nor, 3);
      const lod = new THREE.LOD();
      const c = new THREE.Vector3(-half + (ci + 0.5) * CHUNK * res, 0, half - (cj + 0.5) * CHUNK * res);
      c.y = world.height(c.x, -c.z);
      lod.position.copy(c);
      levels.forEach((index, l) => {
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", P);
        g.setAttribute("normal", Q);
        g.setIndex(index);
        const m = new THREE.Mesh(g, material);
        m.position.copy(c).negate();
        m.receiveShadow = true;
        m.raycast = () => undefined;
        lod.addLevel(m, [0, 24, 52][l] * detail);
      });
      group.add(lod);
    }
  return group;
}

/** Çalışma alanının dışındaki tepeler: ufka kadar kesintisiz sürer */
export function buildHorizon(world: WorldModel, material: THREE.Material) {
  const { nodes, axis } = world.data.outer;
  const h = world.outer;
  const pos = new Float32Array(nodes * nodes * 3);
  for (let j = 0; j < nodes; j++) for (let i = 0; i < nodes; i++) pos.set([axis[i], h[j * nodes + i], -axis[j]], (j * nodes + i) * 3);
  const idx: number[] = [];
  const hide = world.half - 4;
  for (let j = 0; j + 1 < nodes; j++)
    for (let i = 0; i + 1 < nodes; i++) {
      if (Math.max(Math.abs(axis[i]), Math.abs(axis[i + 1]), Math.abs(axis[j]), Math.abs(axis[j + 1])) < hide) continue;
      const a = j * nodes + i;
      idx.push(a, a + 1, a + nodes + 1, a, a + nodes + 1, a + nodes);
    }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  const m = new THREE.Mesh(g, material);
  m.receiveShadow = false;
  m.frustumCulled = false;
  m.raycast = () => undefined;
  return m;
}
