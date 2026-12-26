// Web sürümünü yayındaki başlıklarla açar: Firebase Hosting'in kurallarını (hosting.mjs) uygular.
//
//   node web/serve.mjs [kapı]
import { createReadStream, existsSync, readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".wasm": "application/wasm", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".zip": "application/zip", ".glb": "model/gltf-binary", ".webmanifest": "application/manifest+json", ".png": "image/png" };

/** Firebase'in yol kalıbı: `**` her şey, `*` tek klasörün içi */
const pattern = (s) => new RegExp(`^${s.startsWith("/") || s.startsWith("**") ? "" : "/"}${s.replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*\*/g, "\0").replace(/\*/g, "[^/]*").replace(/\0/g, ".*")}$`);

export function serve(config, port = 0) {
  const { public: root, headers, rewrites, ignore } = config.hosting;
  const rules = headers.map((h) => ({ at: pattern(h.source), set: h.headers }));
  const hidden = ignore.map(pattern);
  const server = createServer((req, res) => {
    const path = decodeURIComponent(new URL(req.url, "http://x").pathname);
    let file = join(root, normalize(path));
    if (path === "/") file = join(root, "index.html");
    if (hidden.some((h) => h.test(path)) || !file.startsWith(resolve(root)) || !existsSync(file) || !statSync(file).isFile()) file = rewrites.some((r) => pattern(r.source).test(path)) ? join(root, "index.html") : null;
    for (const r of rules) if (r.at.test(path)) for (const h of r.set) res.setHeader(h.key, h.value);
    if (!file) return res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" }).end("Sayfa bulunamadı.");
    res.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream", "Content-Length": statSync(file).size });
    createReadStream(file).pipe(res);
  });
  return new Promise((done) => server.listen(port, "127.0.0.1", () => done(server)));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const config = JSON.parse(readFileSync(new URL("../dist-web.firebase.json", import.meta.url), "utf8"));
  const server = await serve(config, Number(process.argv[2] ?? 4173));
  console.log(`http://127.0.0.1:${server.address().port}`);
}
