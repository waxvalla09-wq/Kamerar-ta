import { spawnSync } from "node:child_process";
import { existsSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";

const FRONT = resolve(import.meta.dirname, "..");

/** Kaynak, derlemeden yeniyse arayüzü yeniden derler */
export default function build() {
  const out = join(FRONT, "dist/index.html");
  const newest = ["src", "../backend/igdir/data"].flatMap((d) => readdirSync(join(FRONT, d), { recursive: true, withFileTypes: true }).filter((f) => f.isFile()).map((f) => statSync(join(f.parentPath, f.name)).mtimeMs));
  if (existsSync(out) && statSync(out).mtimeMs > Math.max(...newest)) return;
  const r = spawnSync("npm", ["run", "build"], { cwd: FRONT, encoding: "utf8" });
  if (r.status !== 0) throw new Error(`Arayüz derlenemedi:\n${r.stdout}\n${r.stderr}`);
}
