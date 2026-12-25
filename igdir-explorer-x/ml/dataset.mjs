// Algılayıcı için etiketli görüntü üretir.
// Çalışan geliştirme sunucusundaki Kamera sayfasının 3B sahnesini kullanır, her arazi için rastgele bakışlar çizer.
//
//   node ml/dataset.mjs <çıktı klasörü> <ilk tohum> <arazi sayısı> <arazi başına kare>
//
// Dikkat: Simülasyondaki arazi bu sırada değişir. Bitince varsayılan arazi geri yüklenir.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const { chromium } = createRequire(join(root, "frontend/"))("playwright");
const [out = "ml/data", first = "9000", worlds = "4", frames = "40"] = process.argv.slice(2);
const base = process.env.BASE ?? "http://localhost:5173";
const password = process.env.IGDIR_ADMIN_PASSWORD ?? readFileSync(join(root, ".env"), "utf8").match(/^IGDIR_ADMIN_PASSWORD=(.*)$/m)?.[1];
mkdirSync(out, { recursive: true });

const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 } });
const headers = { "X-Requested-With": "igdir", Origin: base };
const post = async (path, data) => {
  const r = await ctx.request.post(base + path, { headers, data });
  if (!r.ok()) throw new Error(`${path}: ${r.status()} ${await r.text()}`);
  return r.json();
};
await post("/api/auth/login", { password });
const page = await ctx.newPage();

let state = Number(first) * 7919 + 17;
const rnd = (a = 0, b = 1) => {
  state = (state + 0x6d2b79f5) | 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return a + (((t ^ (t >>> 14)) >>> 0) / 4294967296) * (b - a);
};

let count = 0;
for (let w = 0; w < Number(worlds); w++) {
  const seed = Number(first) + w;
  await post("/api/world", { seed, relief: rnd(0.25, 0.8), craters: Math.round(rnd(3, 9)), rock_density: rnd(0.35, 0.95), sand: rnd(0.15, 0.7), samples: 11, hazards: Math.round(rnd(2, 6)) });
  await page.goto(`${base}/kamera`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => window.__cams?.shared.stage?.rig && window.__cams.shared.world, null, { timeout: 90000 });
  await page.waitForTimeout(1500);
  // Arka plandaki canlı kareler durur, yalnızca istenen kareler çizilir
  await page.evaluate(() => (window.__cams.shared.busy = true));
  let night = false;
  for (let i = 0; i < Number(frames); i++) {
    const env = { elevation: rnd(9, 68), azimuth: rnd(0, 360), haze: rnd() < 0.7 ? rnd(0.05, 0.35) : rnd(0.35, 0.7) };
    if (i % 5 === 0) {
      const dark = rnd() < 0.14;
      if (dark !== night) await post("/api/rover/env", { night: dark });
      await page.evaluate((e) => window.__cams.useView.setState(e), env);
      await page.waitForTimeout(dark !== night ? 1600 : 350);
      night = dark;
    }
    const mast = rnd() < 0.42;
    const pose = { near: rnd(), idx: rnd(), dist: rnd(1.6, 11), dir: rnd(0, Math.PI * 2), off: rnd(-0.45, 0.45), x: rnd(-0.85, 0.85), y: rnd(-0.85, 0.85) };
    const view = { camera: mast ? "mast" : "front", tilt: mast ? rnd(-28, 4) : rnd(-16, -2), hfov: mast ? rnd(30, 100) : rnd(70, 115), width: 640, exposure: rnd(0.65, 1.5), noise: night ? rnd(0.08, 0.17) : rnd(0.02, 0.08), pan: 0, night };
    const r = await page.evaluate(
      ({ view, pose }) => {
        const { shared, renderSample, useView } = window.__cams;
        const { world } = shared;
        const lim = world.half - 3;
        // Yarısından çoğu bir numune alanına, kalanı kayalara ya da rastgele yöne bakar
        const list = pose.near < 0.5 ? world.data.samples.map((s) => [s.x, s.y]) : pose.near < 0.85 ? world.data.rocks.slice(0, 160).map((q) => [q[0], q[1]]) : null;
        let [x, y, yaw] = [pose.x * lim, pose.y * lim, pose.dir];
        if (list) {
          const t = list[Math.floor(pose.idx * list.length)];
          x = Math.max(-lim, Math.min(lim, t[0] - Math.cos(pose.dir) * pose.dist));
          y = Math.max(-lim, Math.min(lim, t[1] - Math.sin(pose.dir) * pose.dist));
          yaw = Math.atan2(t[1] - y, t[0] - x) + pose.off;
        }
        // Rover kayanın içinde duramaz
        for (const [rx, ry, r] of world.data.rocks) if (Math.hypot(rx - x, ry - y) < r + 0.45) return null;
        const { canvas, truth, pitch } = renderSample({ ...view, x, y, yaw, haze: useView.getState().haze });
        return { pitch, jpg: canvas.toDataURL("image/jpeg", 0.9), truth, x, y, yaw };
      },
      { view, pose },
    );
    if (!r) continue;
    const name = `${seed}-${String(i).padStart(3, "0")}`;
    writeFileSync(join(out, `${name}.jpg`), Buffer.from(r.jpg.split(",")[1], "base64"));
    writeFileSync(join(out, `${name}.json`), JSON.stringify({ ...view, x: r.x, y: r.y, yaw: r.yaw, pitch: r.pitch, truth: r.truth }));
    count++;
  }
  console.log(`arazi ${seed}: toplam ${count} kare`);
}
await post("/api/rover/env", { night: false });
if (!process.env.KEEP_WORLD) await post("/api/world", {});
await browser.close();
