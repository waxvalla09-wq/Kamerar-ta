import { spawnSync } from "node:child_process";
import { existsSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { newKey, seal } from "../web/seal.mjs";

const FRONT = resolve(import.meta.dirname, "..");
const WEB = process.env.IGDIR_E2E === "web";
/** Web sürümünde sunucunun kodu da pakete girer */
const SOURCES = WEB ? ["src", "public", "web", "../backend/igdir"] : ["src", "public", "../backend/igdir/data"];

/** Kaynak, derlemeden yeniyse arayüzü yeniden derler */
export default function build() {
  const out = join(FRONT, WEB ? "dist-web" : "dist");
  const page = join(out, "index.html");
  const newest = SOURCES.flatMap((d) => readdirSync(join(FRONT, d), { recursive: true, withFileTypes: true }).filter((f) => f.isFile() && !f.name.endsWith(".pyc")).map((f) => statSync(join(f.parentPath, f.name)).mtimeMs));
  if (!existsSync(page) || statSync(page).mtimeMs <= Math.max(...newest)) {
    const r = spawnSync("npm", ["run", WEB ? "build:web" : "build"], { cwd: FRONT, encoding: "utf8" });
    if (r.status !== 0) throw new Error(`Arayüz derlenemedi:\n${r.stdout}\n${r.stderr}`);
  }
  if (!WEB) return;
  // Her denemede yeni anahtar. Testler onu bu değişkenden okur (e2e/inpage.ts)
  process.env.IGDIR_E2E_KEY = newKey();
  seal(out, process.env.IGDIR_E2E_KEY, { apiKey: "sahte", email: "yetkili@deneme.invalid" });
}
