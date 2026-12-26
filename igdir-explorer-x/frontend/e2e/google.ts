/** Web sürümünün testleri için Google'ın giriş sunucusunun ve paket ağının taklidi. Gerçek bir hesaba bağlanılmaz. */
import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import type { BrowserContext, Route } from "playwright/test";

const CACHE = resolve(import.meta.dirname, "../node_modules/.cache/igdir-web");
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*" };
const b64u = (o: unknown) => Buffer.from(JSON.stringify(o)).toString("base64url");

export class FakeGoogle {
  password = "deneme-parolasi-1";
  created = Date.now() - 60_000;
  changed = this.created;
  /** Bir sonraki isteklerde verilecek hata, örneğin "TOO_MANY_ATTEMPTS_TRY_LATER" */
  trouble: string | null = null;
  /** Ağ kapalı */
  down = false;
  /** Paket ağı: çalışıyor, bağlantıyı reddediyor ya da hiç yanıt vermiyor */
  packages: "açık" | "kapalı" | "sessiz" = "açık";
  readonly log: string[] = [];
  private readonly tokens = new Set<string>();

  /** key: şifreli sunucu paketinin anahtarı, belirteçle verilir */
  constructor(public key: string) {}

  private pass() {
    const refresh = `yenile-${crypto.randomUUID()}`;
    this.tokens.add(refresh);
    const id = `${b64u({ alg: "RS256" })}.${b64u({ paket: this.key, sub: "u1", exp: Math.floor(Date.now() / 1000) + 3600 })}.imza`;
    return { id, refresh };
  }

  /** Parola başka bir cihazda değişmiş gibi bütün oturumları düşürür */
  change(password: string) {
    this.password = password;
    this.changed = Date.now() + 3_600_000;
    this.tokens.clear();
  }

  async listen(context: BrowserContext) {
    const answer = (r: Route, json: unknown, status = 200) => r.fulfill({ status, headers: CORS, json });
    const refuse = (r: Route, message: string) => answer(r, { error: { code: 400, message } }, 400);
    await context.route(/^https:\/\/(identitytoolkit|securetoken)\.googleapis\.com\//, async (r) => {
      if (this.down) return r.abort("internetdisconnected");
      const q = r.request();
      if (q.method() === "OPTIONS") return r.fulfill({ status: 204, headers: CORS });
      const what = /accounts:(\w+)/.exec(q.url())?.[1] ?? "token";
      this.log.push(what);
      if (this.trouble) return refuse(r, this.trouble);
      if (what === "token") {
        const old = new URLSearchParams(q.postData() ?? "").get("refresh_token") ?? "";
        const p = this.pass();
        return this.tokens.has(old) ? answer(r, { id_token: p.id, refresh_token: old, expires_in: "3600" }) : refuse(r, "TOKEN_EXPIRED");
      }
      const body = q.postDataJSON() as { email?: string; password?: string };
      if (what === "signInWithPassword" && body.password !== this.password) return refuse(r, "INVALID_LOGIN_CREDENTIALS");
      if (what === "lookup") return answer(r, { users: [{ localId: "u1", createdAt: String(this.created), passwordUpdatedAt: this.changed }] });
      if (what === "update") this.change(body.password!);
      const p = this.pass();
      return answer(r, { idToken: p.id, refreshToken: p.refresh, localId: "u1", expiresIn: "3600" });
    });
    await context.route("https://cdn.jsdelivr.net/**", (r) => {
      if (this.packages === "sessiz") return;
      const file = join(CACHE, `pyc-${r.request().url().split("/").pop()}`);
      const open = !this.down && this.packages === "açık" && existsSync(file);
      return open ? r.fulfill({ headers: { ...CORS, "Cache-Control": "public, max-age=31536000", "Content-Type": "application/wasm" }, body: readFileSync(file) }) : r.abort();
    });
  }
}
