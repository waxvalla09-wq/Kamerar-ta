// Web arayüzündeki 3B rover modelinden ROS ağlarını üretir (RViz ve Gazebo).
// Geliştirme sunucusu açık olmalı:  cd frontend && npm run dev
//
//   node scripts/meshes.mjs
import { mkdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const { chromium } = createRequire(join(root, "frontend/"))("playwright");
const base = process.env.BASE ?? "http://localhost:5173";
const out = join(root, "ros2_ws/src/igdir_description/meshes");

const browser = await chromium.launch();
const page = await browser.newPage();
await page.goto(base, { waitUntil: "domcontentloaded" });
const files = await page.evaluate(async (detail) => {
  const { linkMeshes } = await import("/src/three/rover/links.ts");
  const encode = (buf) => {
    const bytes = new Uint8Array(buf);
    let s = "";
    for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768));
    return btoa(s);
  };
  return Object.entries(await linkMeshes(detail)).map(([k, v]) => [k, encode(v)]);
}, Number(process.env.DETAIL ?? 0.45));
await browser.close();
mkdirSync(out, { recursive: true });
for (const [name, data] of files) {
  const buf = Buffer.from(data, "base64");
  writeFileSync(join(out, `${name}.glb`), buf);
  console.log(name.padEnd(14), `${(buf.length / 1024).toFixed(0)} KB`);
}
