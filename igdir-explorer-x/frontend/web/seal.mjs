// Sunucunun kodunu şifreler ve sayfanın okuyacağı kimlik dosyasını yazar. Yayından hemen önce çalışır.
import { createCipheriv, createHash, randomBytes } from "node:crypto";
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

export const newKey = () => randomBytes(32).toString("base64");

/** key: 32 bayt, base64. identity: { apiKey, email } */
export function seal(out, key, identity) {
  const raw = Buffer.from(key, "base64");
  if (raw.length !== 32) throw new Error("Anahtar 32 bayt olmalı.");
  rmSync(join(out, "sunucu"), { recursive: true, force: true });
  mkdirSync(join(out, "sunucu"), { recursive: true });
  const files = {};
  for (const name of ["sunucu", "ek"]) {
    const iv = randomBytes(12); // aynı anahtarla her yayında yeni
    const c = createCipheriv("aes-256-gcm", raw, iv);
    c.setAAD(Buffer.from(name));
    const body = Buffer.concat([iv, c.update(readFileSync(join(out, "gizli", `${name}.zip`))), c.final(), c.getAuthTag()]);
    const file = `sunucu/${createHash("sha256").update(body).digest("hex").slice(0, 16)}.bin`;
    writeFileSync(join(out, file), body);
    files[name] = { url: `/${file}`, size: body.length };
  }
  writeFileSync(join(out, "kimlik.json"), JSON.stringify({ apiKey: identity.apiKey, email: identity.email, files }));
}
