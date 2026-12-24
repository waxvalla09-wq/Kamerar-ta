/** Giriş ekranındaki gezegen. three.js yüklenmeden, iki geçişli küçük bir WebGL2 çizimi:
 *  önce yüzey dokusu bir kez üretilir, sonra her karede küre üzerine aydınlatılarak yansıtılır. */

const VERT = `#version 300 es
void main(){ vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(p * 2. - 1., 0., 1.); }`;

const NOISE = `
float hash(vec3 p){ p = fract(p * .3183099 + vec3(.71,.113,.419)); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
vec3 hash3(vec3 p){ return vec3(hash(p), hash(p + 19.7), hash(p + 47.3)); }
float noise(vec3 x){ vec3 i = floor(x), f = fract(x); f = f*f*(3.-2.*f);
  return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z); }
float fbm(vec3 p, int n){ float a=.5, s=0.; for(int i=0;i<n;i++){ s += a*noise(p); p = p*2.03 + vec3(1.7,9.2,3.1); a *= .5; } return s; }`;

const BAKE = `#version 300 es
precision highp float;
uniform vec2 uRes; out vec4 o;
const float PI = 3.14159265;
${NOISE}
float craters(vec3 p, float seed){
  vec3 i = floor(p), f = fract(p); float h = 0.;
  for(int x=-1;x<=1;x++) for(int y=-1;y<=1;y++) for(int z=-1;z<=1;z++){
    vec3 g = vec3(x,y,z); vec3 r = hash3(i+g+seed);
    if (r.z < .42) continue;
    float R = .16 + .36*r.x*r.y; float d = length(g + .18 + .64*r - f)/R;
    if (d < 1.8){ float bowl = d < 1. ? (d*d - 1.)*.85 : 0.; h += (bowl + .38*exp(-pow((d-1.)/.17,2.)))*R; }
  }
  return h;
}
void main(){
  vec2 uv = gl_FragCoord.xy / uRes; float lon = (uv.x*2.-1.)*PI, lat = (uv.y-.5)*PI;
  vec3 p = vec3(cos(lat)*cos(lon), sin(lat), cos(lat)*sin(lon));
  float warp = fbm(p*2.3+3., 4);
  float cont = fbm(p*1.6 + warp*1.5, 5);
  float det = fbm(p*8.5 + cont*2., 5);
  float fine = fbm(p*41., 4);
  float canyon = pow(1. - abs(2.*fbm(p*vec3(1.7,4.2,1.7)+vec3(5.,1.,8.),5)-1.), 9.) * smoothstep(.65,.1,abs(lat));
  float h = cont*.5 + det*.22 + fine*.07 - canyon*.16;
  h += craters(p*6.5, 3.)*.16 + craters(p*15., 11.)*.085 + craters(p*37., 23.)*.035;
  vec3 basalt = vec3(.165,.112,.092), rust = vec3(.50,.262,.150), dust = vec3(.735,.478,.310);
  vec3 c = mix(basalt, rust, smoothstep(.36,.56,cont + (det-.5)*.25));
  c = mix(c, dust, smoothstep(.50,.72,det*.55 + warp*.5));
  c *= .72 + .56*fine; c = mix(c, basalt, canyon*.55);
  o = vec4(c, clamp(h, 0., 1.));
}`;

const DRAW = `#version 300 es
precision highp float;
uniform sampler2D uMap; uniform vec3 uPlanet; uniform float uTime, uFade, uScale; out vec4 o;
const float PI = 3.14159265;
${NOISE}
float h2(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7)))*43758.5453); }
vec3 stars(vec2 px){
  vec3 c = vec3(0.);
  for(int k=0;k<2;k++){ float s = k==0 ? 46. : 101.; vec2 g = px/s, i = floor(g); float r = h2(i + float(k)*37.);
    if (r > (k==0 ? .78 : .6)){ vec2 q = vec2(h2(i+3.1), h2(i+7.7))*.8+.1; float d = length((fract(g)-q)*s);
      float b = pow(h2(i+11.3), 4.)*(k==0 ? 1. : 1.5); float tw = .82+.18*sin(uTime*(.6+r*1.8)+r*60.);
      c += exp(-d*d*(k==0 ? 1.7 : .9)) * (.12+b) * tw * mix(vec3(1.,.87,.74), vec3(.74,.88,1.), h2(i+5.9)); } }
  return c;
}
vec2 suv(vec3 q){ return vec2(atan(q.z, q.x)/(2.*PI)+.5, asin(clamp(q.y,-1.,1.))/PI+.5); }
void main(){
  vec2 frag = gl_FragCoord.xy / uScale; vec2 px = frag - uPlanet.xy; float R = uPlanet.z, d = length(px)/R;
  vec3 L = normalize(vec3(-.80,.50,-.34));
  vec3 atm = vec3(.42,.66,.88);
  vec3 col = vec3(.0011,.0024,.0046) + stars(frag)*smoothstep(1.,1.05,d);
  float haze = exp(-(d-1.)*60.)*.42 + exp(-(d-1.)*13.)*.045;
  col += atm * haze * step(1.,d) * smoothstep(-.35,.75,dot(normalize(px), L.xy));
  float edge = smoothstep(1.+1./R, 1.-1./R, d);
  if (edge > 0.){
    vec2 p = px/R; float dd = min(dot(p,p), .99999); vec3 n = vec3(p, sqrt(1.-dd));
    float a = uTime*.0055 + 2.2, t = .30; mat3 spin = mat3(cos(a),0.,-sin(a), 0.,1.,0., sin(a),0.,cos(a)); mat3 tilt = mat3(1.,0.,0., 0.,cos(t),-sin(t), 0.,sin(t),cos(t));
    mat3 M = spin*tilt; vec3 T = normalize(cross(vec3(0.,1.,0.001), n)), B = cross(n, T);
    float e = .0024; vec3 q = M*n;
    vec2 uv = suv(q); const float lod = 0.;
    vec4 s0 = textureLod(uMap, uv, lod);
    float hx = textureLod(uMap, suv(M*normalize(n+T*e)), lod).a - s0.a, hy = textureLod(uMap, suv(M*normalize(n+B*e)), lod).a - s0.a;
    float g = noise(q*260.)*.6 + noise(q*610.)*.4;
    vec3 N = normalize(n - (T*hx + B*hy)/e*.20);
    float day = smoothstep(-.10,.22,dot(n,L)), lam = max(dot(N,L),0.);
    vec3 c = s0.rgb*(.80+.40*g)*(lam*2.1*vec3(1.,.90,.78) + .010*vec3(.45,.75,1.))*mix(.5,1.,day);
    float rim = pow(1.-n.z, 2.6);
    c = mix(c, atm*(.04+.55*day), rim*.5*day);
    c += vec3(.55,.24,.12)*exp(-pow(dot(n,L)/.07,2.))*.035;
    col = mix(col, c, edge);
  }
  col = pow(col*uFade, vec3(.4545)); col += (h2(gl_FragCoord.xy+fract(uTime))-.5)/255.;
  o = vec4(col, 1.);
}`;

function program(gl: WebGL2RenderingContext, frag: string) {
  const p = gl.createProgram();
  for (const [type, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, frag]] as const) {
    const s = gl.createShader(type)!;
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) ?? "gölgelendirici hatası");
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) ?? "program hatası");
  return p;
}

export interface PlanetFrame {
  x: number;
  y: number;
  r: number;
}

/** Tuvali canlandırır. Durdurma işlevi döndürür; WebGL2 yoksa null. */
export function mountPlanet(canvas: HTMLCanvasElement, layout: (w: number, h: number) => PlanetFrame, still: boolean): (() => void) | null {
  const gl = canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "low-power" });
  if (!gl) return null;
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  const soft = /swiftshader|llvmpipe|software/i.test(info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : "");
  const [TW, TH] = soft ? [1024, 512] : [4096, 2048];
  const STRIPS = soft ? 4 : 16;

  const bake = program(gl, BAKE);
  const draw = program(gl, DRAW);
  gl.bindVertexArray(gl.createVertexArray());
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, TW, TH);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  const fbo = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);

  const u = (n: string) => gl.getUniformLocation(draw, n);
  const loc = { planet: u("uPlanet"), time: u("uTime"), fade: u("uFade"), scale: u("uScale") };
  let raf = 0;
  let strip = 0;
  let last = 0;
  let start = 0;
  const scale = soft ? 0.5 : Math.min(window.devicePixelRatio || 1, 1.5);

  const frame = (now: number) => {
    raf = requestAnimationFrame(frame);
    if (strip < STRIPS) {
      // Doku birkaç kareye bölünerek üretilir; zayıf ekran kartlarında donma olmaz
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      gl.viewport(0, 0, TW, TH);
      gl.enable(gl.SCISSOR_TEST);
      gl.scissor(0, (TH / STRIPS) * strip, TW, TH / STRIPS);
      gl.useProgram(bake);
      gl.uniform2f(gl.getUniformLocation(bake, "uRes"), TW, TH);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.disable(gl.SCISSOR_TEST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      strip++;
      start = now;
      return;
    }
    if (now - last < 32) return;
    last = now;
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    const bw = Math.max(1, Math.round(w * scale));
    const bh = Math.max(1, Math.round(h * scale));
    if (canvas.width !== bw || canvas.height !== bh) {
      canvas.width = bw;
      canvas.height = bh;
    }
    gl.viewport(0, 0, bw, bh);
    gl.useProgram(draw);
    const p = layout(w, h);
    const fade = still ? 1 : Math.min((now - start) / 1400, 1);
    gl.uniform3f(loc.planet, p.x, h - p.y, p.r);
    gl.uniform1f(loc.time, still ? 40 : (now - start) / 1000 + 40);
    gl.uniform1f(loc.fade, fade * fade * (3 - 2 * fade));
    gl.uniform1f(loc.scale, scale);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (still) cancelAnimationFrame(raf);
  };
  raf = requestAnimationFrame(frame);
  return () => {
    cancelAnimationFrame(raf);
    gl.getExtension("WEBGL_lose_context")?.loseContext();
  };
}
