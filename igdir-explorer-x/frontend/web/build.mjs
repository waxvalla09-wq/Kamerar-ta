// Web sürümünü derler: arayüz, Python çekirdeği, paketler ve sunucunun kodu.
//
//   node web/build.mjs            dist-web/ klasörüne
//   node web/build.mjs --python   yalnız Python dosyaları (arayüz geliştirirken)
//
// Sunucunun kodu burada şifrelenmez, `dist-web/gizli/` altında durur ve yayına girmez. Şifreleme yayın sırasında yapılır (seal.mjs).
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { loadPyodide } from "pyodide";
import { hosting } from "./hosting.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const front = resolve(here, "..");
const root = resolve(front, "..");
const cache = join(front, "node_modules/.cache/igdir-web");
export const OUT = join(front, "dist-web");
const pins = JSON.parse(readFileSync(join(here, "paketler.json"), "utf8"));
const sha = (data) => createHash("sha256").update(data).digest("hex");
const mb = (n) => `${(n / 1e6).toFixed(1).replace(".", ",")} MB`;

/** Dosyayı önbelleğe indirir. İçeriği kayıtlı özete uymuyorsa kullanılmaz. */
async function fetchPinned(url, sha256, name = basename(url)) {
  const file = join(cache, name);
  if (existsSync(file) && sha(readFileSync(file)) === sha256) return file;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url} indirilemedi: ${res.status}`);
  const data = Buffer.from(await res.arrayBuffer());
  if (sha(data) !== sha256) throw new Error(`${name} beklenen dosya değil (sha256 uymuyor).`);
  writeFileSync(file, data);
  return file;
}

async function python() {
  mkdirSync(cache, { recursive: true });
  const npm = join(front, "node_modules/pyodide");
  const version = JSON.parse(readFileSync(join(npm, "package.json"), "utf8")).version;
  if (version !== pins.pyodide) throw new Error(`npm paketi pyodide ${version}, paketler.json ${pins.pyodide} bekliyor.`);
  const remote = [...Object.entries(pins.core).map(([file, p]) => ({ file, ...p })), ...Object.values(pins.binary)];
  await Promise.all([
    ...remote.map((p) => fetchPinned(pins.cdn + p.file, p.sha256, `pyc-${p.file}`)),
    ...[...Object.values(pins.pure), pins.scipy].map((p) => fetchPinned(p.url, p.sha256)),
  ]);

  const work = join(cache, "cikti");
  const py = await loadPyodide({ stdout() {}, env: { HOME: "/tmp" } });
  for (const [at, dir] of [["/kaynak", root], ["/onbellek", cache]]) py.mountNodeFS(at, dir);
  py.runPython(readFileSync(join(here, "paketle.py"), "utf8"));
  const made = JSON.parse(py.globals.get("build")("/kaynak", "/onbellek", "/onbellek/cikti", JSON.stringify(pins)));

  // Klasör adı içeriğe bağlıdır: yeni sürüm eskisinin önbelleğiyle karışmaz
  const parts = [...remote.map((p) => p.sha256), ...Object.values(made.packages).map((p) => p.sha256), sha(readFileSync(join(npm, "pyodide.asm.mjs")))];
  const dir = `py/${sha(parts.join()).slice(0, 12)}`;
  const target = join(OUT, dir);
  rmSync(join(OUT, "py"), { recursive: true, force: true });
  rmSync(join(OUT, "gizli"), { recursive: true, force: true });
  mkdirSync(target, { recursive: true });
  mkdirSync(join(OUT, "gizli"), { recursive: true });
  for (const f of ["pyodide.mjs", "pyodide.asm.mjs"]) cpSync(join(npm, f), join(target, f));
  // Paket ağına ulaşılamazsa bu kopyalar kullanılır
  for (const p of remote) cpSync(join(cache, `pyc-${p.file}`), join(target, p.file));
  for (const p of Object.values(made.packages)) cpSync(join(work, p.file), join(target, p.file));
  for (const name of Object.keys(made.project)) cpSync(join(work, `${name}.zip`), join(OUT, "gizli", `${name}.zip`));
  for (const [from, to] of [["manifold.js", "manifold.mjs"], ["manifold.wasm", "manifold.wasm"]]) cpSync(join(front, "node_modules/manifold-3d", from), join(target, to));

  // Ağdan inen bayt sayısı: paket ağı sıkıştırarak gönderir, sitedeki arşivler zaten sıkışıktır
  const info = (p, remote) => [p.file, { sha256: p.sha256, size: p.size, transfer: p.transfer ?? p.size, remote }];
  const list = {
    dir: `/${dir}/`, cdn: pins.cdn, python: pins.pyodide,
    files: Object.fromEntries([...remote.map((p) => info(p, true)), ...Object.values(made.packages).map((p) => info(p, false))]),
    packages: Object.fromEntries(Object.entries({ ...pins.binary, scipy: made.packages.scipy }).map(([name, p]) => [name, { version: p.version, file: p.file, sha256: p.sha256 }])),
    // Betik scipy'nin burada bulunmayan bir bölümünü isterse tam paket indirilir
    full: { scipy: pins.full.scipy },
  };
  writeFileSync(join(OUT, "py/liste.json"), JSON.stringify(list));
  console.log(`Python: ${Object.entries(made.packages).map(([n, p]) => `${n} ${mb(p.size)}`).join(", ")}, sunucu ${mb(made.project.sunucu.size)}, ek ${mb(made.project.ek.size)}`);
}

function site() {
  execFileSync(process.execPath, [join(front, "node_modules/vite/bin/vite.js"), "build", "--mode", "web", "--outDir", OUT, "--emptyOutDir", "false", "--logLevel", "warn"], { cwd: front, stdio: "inherit" });
  cpSync(join(here, "site"), OUT, { recursive: true });
  // Bilinmeyen adreste de platform açılır, yanıtın kodu 404 olur
  cpSync(join(OUT, "index.html"), join(OUT, "404.html"));
  const figures = join(root, "backend/igdir/data/figures");
  mkdirSync(join(OUT, "belge"), { recursive: true });
  for (const f of readdirSync(figures)) if (f.endsWith(".jpg")) cpSync(join(figures, f), join(OUT, "belge", f));
}

const total = (dir) => readdirSync(dir, { recursive: true, withFileTypes: true }).reduce((n, f) => n + (f.isFile() ? statSync(join(f.parentPath, f.name)).size : 0), 0);

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const only = process.argv.includes("--python");
  if (!only) {
    rmSync(OUT, { recursive: true, force: true });
    mkdirSync(OUT, { recursive: true });
  }
  await Promise.all([python(), only ? null : site()]);
  writeFileSync(join(front, "dist-web.firebase.json"), JSON.stringify(hosting(OUT), null, 2));
  console.log(`Web sürümü hazır: ${OUT} (${mb(total(OUT))})`);
  process.exit(0);
}
