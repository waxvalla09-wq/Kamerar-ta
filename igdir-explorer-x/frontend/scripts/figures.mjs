// Belgelerdeki resimleri uygulamanın kendi 3B modelinden ve sayfalarından üretir.
// Kullanım: geliştirme sunucuları açıkken (python3 yonet.py gelistir)  node scripts/figures.mjs [ad…]
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = join(dirname(fileURLToPath(import.meta.url)), "../..");
const out = process.env.IGDIR_FIGURES ?? join(root, "backend/igdir/data/figures");
const base = process.env.BASE ?? "http://localhost:5173";
const password = process.env.IGDIR_ADMIN_PASSWORD ?? readFileSync(join(root, ".env"), "utf8").match(/^IGDIR_ADMIN_PASSWORD=(.*)$/m)[1].replace(/^(["'])(.*)\1$/, "$2");
const only = process.argv.slice(2);
mkdirSync(out, { recursive: true });

const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const context = await browser.newContext({ viewport: { width: 1600, height: 1000 }, locale: "tr-TR" });
const headers = { "X-Requested-With": "igdir", Origin: base };
const login = await context.request.post(`${base}/api/auth/login`, { headers, data: { password } });
if (!login.ok()) throw new Error(`Giriş yapılamadı: ${login.status()}`);
const send = async (path, data) => {
  const r = await context.request.post(base + path, { headers, data });
  if (r.ok()) return r.json();
  console.warn(path, r.status(), await r.text());
};

/** 3B sayfayı tam kalitede açar. Tuval küçük tutulur, resim istenen boyda ayrıca çizilir */
async function scene(path) {
  const page = await context.newPage();
  await page.setViewportSize({ width: 960, height: 600 });
  page.on("pageerror", (e) => console.warn("sayfa hatası:", e.message));
  await page.addInitScript(() => sessionStorage.setItem("igdir-tam-cizim", "1"));
  await page.goto(base + path, { waitUntil: "domcontentloaded" });
  return page;
}

const save = (name, url) => {
  const data = Buffer.from(url.slice(url.indexOf(",") + 1), "base64");
  writeFileSync(join(out, name), data);
  console.log(name, `${Math.round(data.length / 1024)} kB`);
};

/** Arazide, verilen yerden bakan kamerayla tek kare. `eye` ve `at` rover'a göredir: ileri, sol, yukarı (m) */
async function terrain(page, name, { w, h, eye, at, fov = 30, exposure = 1.5, quality = 0.88 }) {
  const url = await page.evaluate(
    ({ w, h, eye, at, fov, exposure, quality }) => {
      const { gl, scene, camera } = window.__dunya;
      const pose = window.__stage.joints.pose;
      const f = window.__stage.focus;
      const put = ([a, b, c]) => [f.x + a * Math.cos(pose.yaw) - b * Math.sin(pose.yaw), f.y + c, f.z - a * Math.sin(pose.yaw) - b * Math.cos(pose.yaw)];
      const cam = camera.clone();
      cam.clearViewOffset();
      cam.fov = fov;
      cam.aspect = w / h;
      cam.position.set(...put(eye));
      cam.lookAt(...put(at));
      cam.updateProjectionMatrix();
      cam.updateMatrixWorld(true);
      gl.setPixelRatio(1);
      gl.setSize(w, h, false);
      gl.toneMappingExposure = exposure;
      gl.render(scene, cam);
      return gl.domElement.toDataURL("image/jpeg", quality);
    },
    { w, h, eye, at, fov, exposure, quality },
  );
  save(name, url);
}

/** Sahnenin güneşi ve bindirmeleri */
async function view(page, set) {
  await page.evaluate(async (p) => (await import("/src/stores/view.ts")).useView.getState().set(p), { scan: false, targets: false, hazards: false, route: false, ...set });
  await page.waitForTimeout(2500);
}

const figures = {
  /** Rover arazide: belge kapağı ve sunumun ilk slaytı */
  async arazi() {
    await send("/api/rover/reset", {});
    const page = await scene("/simulasyon");
    await page.waitForFunction(() => window.__dunya && window.__stage?.rig, null, { timeout: 90000 });
    await page.waitForTimeout(9000);
    await view(page, { azimuth: 60, elevation: 20, haze: 0.18 });
    await terrain(page, "hero.jpg", { w: 1800, h: 1200, eye: [2.3, 1.2, 0.2], at: [0, 0.12, 0.13] });
    await terrain(page, "hero-genis.jpg", { w: 1920, h: 1080, eye: [2.5, -1.7, 0.3], at: [-0.42, -0.62, 0.12] });
    await page.close();
  },
  /** Rover stüdyoda: bütün ve patlatılmış */
  async studyo() {
    const page = await scene("/laboratuvar");
    await page.waitForFunction(() => window.__lab && window.__rig && window.__controls, null, { timeout: 90000 });
    await page.waitForTimeout(6000);
    const shot = async (name, state, camera) => {
      await page.evaluate((p) => window.__lab.setState(p), state);
      await page.waitForTimeout(5000);
      save(name, await page.evaluate(studio, camera));
    };
    await shot("govde.jpg", { explode: 0 }, { eye: [1.95, 1.05, 1.9], at: [0, 0.41, 0], fov: 26.5, w: 1800, h: 1100, exposure: 1.4 });
    await shot("patlatilmis.jpg", { explode: 1 }, { eye: [2.9, 1.8, 2.9], at: [0.03, 0.55, 0.03], fov: 28, w: 1800, h: 1260, exposure: 1.75, floor: false });
    await page.close();
  },
  /** Simülasyon sayfası, otonom görev sürerken. Görev kaydı sonra silinir */
  async simulasyon() {
    await send("/api/rover/reset", {});
    const page = await context.newPage();
    await page.setViewportSize({ width: 1600, height: 1000 });
    await page.addInitScript(() => sessionStorage.setItem("igdir-tam-cizim", "1"));
    await page.goto(`${base}/simulasyon`, { waitUntil: "domcontentloaded" });
    await page.waitForFunction(() => window.__dunya && window.__stage?.rig, null, { timeout: 90000 });
    await view(page, { azimuth: 60, elevation: 24, haze: 0.18, scan: true, targets: true, hazards: true, route: true });
    const mission = await send("/api/missions", { name: "Örnek görev" });
    await page.waitForTimeout(26000);
    await page.screenshot({ path: join(out, "ekran-simulasyon.jpg"), type: "jpeg", quality: 86, timeout: 60000 });
    console.log("ekran-simulasyon.jpg");
    await page.close();
    await send("/api/missions/current/abort", {});
    await new Promise((r) => setTimeout(r, 1500)); // kayıt veritabanına yazılsın
    if (mission) await context.request.delete(`${base}/api/missions/${mission.id}`, { headers });
    await send("/api/rover/reset", {});
  },
};

/** Stüdyo sahnesinden tek kare. Sayfanın içinde çalışır, zemin rengi belgenin koyu yüzeyidir */
function studio({ eye, at, fov, w, h, exposure, floor = true }) {
  const { gl, scene, camera } = window.__dunya;
  let rover = window.__rig.root;
  while (rover.parent !== scene) rover = rover.parent;
  if (!floor) for (const o of scene.children) if (o !== rover && !o.isLight) o.visible = false;
  const cam = camera.clone();
  cam.fov = fov;
  cam.aspect = w / h;
  cam.position.set(...eye);
  cam.lookAt(...at);
  cam.updateProjectionMatrix();
  cam.updateMatrixWorld(true);
  gl.setPixelRatio(1);
  gl.setSize(w, h, false);
  gl.setClearColor("#0d1520", 1);
  gl.toneMappingExposure = exposure;
  gl.render(scene, cam);
  return gl.domElement.toDataURL("image/jpeg", 0.9);
}

for (const [name, make] of Object.entries(figures)) if (!only.length || only.includes(name)) await make();
await browser.close();
