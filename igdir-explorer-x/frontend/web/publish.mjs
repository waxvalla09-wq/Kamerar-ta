// Web sürümünü Firebase Hosting'e yayınlar (ücretsiz plan yeter).
//
//   node web/publish.mjs                kendi projesini bulur, yoksa açar. Kurar ve yayınlar
//   node web/publish.mjs --parola       ayrıca sitenin giriş parolasını değiştirir
//   node web/publish.mjs --giris [KOD]  tarayıcısı olmayan makinede Google girişi: önce bağlantıyı verir, sonra kodu alır
//   node web/publish.mjs --cikis        bu makinedeki Google girişini siler
//
// Hesaptaki öteki projelere dokunmaz. Projeyi kendisi açar ve açarken etiketler, sonra yalnız bu etiketi taşıyan projeye yazar.
// Her adım yinelenebilir: yarıda kalırsa yeniden çalıştırınca kaldığı yerden sürer.
import { spawnSync } from "node:child_process";
import { createDecipheriv, randomBytes } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { createInterface } from "node:readline/promises";
import { Writable } from "node:stream";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { hosting } from "./hosting.mjs";
import { newKey, seal } from "./seal.mjs";

const front = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const FIREBASE = "16.0.1";
const NAME = "igdir-explorer-x";
/** Google bu adlarda Türkçe harf kabul etmez */
const TITLE = "IGDIR-EXPLORER X";
/** Platformun kendi projesi bu etiketle ve adının başlangıcıyla tanınır */
const LABEL = ["igdir", "web"];
const MIN_PASSWORD = 10;

const isOwn = (p) => p?.labels?.[LABEL[0]] === LABEL[1] && p.projectId?.startsWith(NAME);

// ---------------------------------------------------------------- Google'ın yönetim adresleri

/** Google'a giden istekler. Yazan istekler yalnız `project` için geçerlidir, başka projeye gidecek olan burada durur. */
export class Google {
  project = "";
  /** Proje az önce açıldıysa yetkiler Google'ın sunucularına birkaç saniyede yayılır, o sırada 403 ve 404 beklenir */
  fresh = false;

  /** token: erişim belirtecini veren işlev. origins: her hizmetin adresi. pause: denemeler arası bekleme, ms */
  constructor(token, origins, pause = 2000) {
    Object.assign(this, { token, origins, pause });
  }

  allowed(method, path, body) {
    if (method === "GET") return true;
    if (path === "/v1/projects") return isOwn(body);
    if (!this.project) return false;
    if (path === "/v1alpha/firebase:provisionFirebaseApp") return body.parent === `projects/${this.project}`;
    return new RegExp(`^/[^/]+(/v2)?/projects/${this.project}([/:?]|$)`).test(path);
  }

  /** once: 403 ve 404 yanıtı aranan şeyin olmadığını söyler, yeniden denenmez */
  async call(service, method, path, body, { once = false } = {}) {
    if (!this.allowed(method, path, body)) throw new Error(`Durduruldu: bu istek platformun kendi projesine gitmiyor (${method} ${path}).`);
    // Bu iki hizmet, isteğin hangi projenin kotasından sayılacağını sorar
    const quota = this.project && (service === "serviceusage" || path.startsWith("/admin/")) ? { "x-goog-user-project": this.project } : {};
    for (let tries = 1; ; tries++) {
      const res = await fetch(this.origins[service] + path, {
        method,
        headers: { Authorization: `Bearer ${await this.token()}`, ...quota, ...(body ? { "Content-Type": "application/json" } : {}) },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) return data;
      const closed = data.error?.details?.some((d) => d.reason === "SERVICE_DISABLED");
      const passing = res.status === 429 || res.status >= 500 || closed || (this.fresh && !once && [403, 404].includes(res.status));
      if (!passing || tries >= 10) throw Object.assign(new Error(explain(res.status, data.error?.message)), { status: res.status });
      if (closed && this.project && tries === 1) await this.enable(service);
      await sleep(this.pause * Math.min(tries, 5));
    }
  }

  /** Uzun süren işlemin bitmesini bekler. */
  async done(service, version, op) {
    for (let i = 0; !op.done; i++) {
      if (i > 90) throw new Error("Google işlemi zamanında bitirmedi. Komutu yeniden çalıştırın.");
      await sleep(this.pause);
      op = await this.call(service, "GET", `/${version}/${op.name}`);
    }
    if (op.error) throw Object.assign(new Error(explain(0, op.error.message)), { status: op.error.code === 6 ? 409 : 500 });
    return op.response ?? {};
  }

  async enable(service) {
    await this.done("serviceusage", "v1", await this.call("serviceusage", "POST", `/v1/projects/${this.project}/services/${service}.googleapis.com:enable`, {}));
  }
}

/** Google'ın iletisi. Yapılacak bir şey varsa önce o söylenir. */
function explain(status, message = `Google ${status} yanıtı verdi.`) {
  if (status === 401) return `Google girişi geçersiz ya da süresi dolmuş. Yeniden giriş yapın.\n(${message})`;
  if (/terms of service/i.test(message)) return `Önce https://console.cloud.google.com adresini aynı Google hesabıyla bir kez açıp kullanım koşullarını onaylayın.\n(${message})`;
  return message;
}

/** Yanıt "yok" diyorsa null */
const missing = (e) => {
  if (![403, 404].includes(e.status)) throw e;
  return null;
};

// ---------------------------------------------------------------- adımlar

/** Kendi projesini bulur, yoksa açar. Öteki projeler listelenmez. */
async function findProject(g, say) {
  const use = (id, what) => {
    g.project = id;
    say(`${what}: ${id}`);
  };
  // Süzgece güvenmek yerine etikete burada da bakılır
  const { projects = [] } = await g.call("cloudresourcemanager", "GET", `/v1/projects?filter=labels.${LABEL.join(":")}`);
  const own = projects.filter((p) => isOwn(p) && p.lifecycleState === "ACTIVE");
  if (own.length > 1) throw new Error(`Bu hesapta platformun birden çok projesi var: ${own.map((p) => p.projectId).join(", ")}. Kullanılmayanı Firebase konsolundan silin.`);
  if (own.length) return use(own[0].projectId, "Proje bulundu");
  for (let i = 0; ; i++) {
    const id = i ? `${NAME}-${randomBytes(2).toString("hex")}` : NAME;
    try {
      await g.done("cloudresourcemanager", "v1", await g.call("cloudresourcemanager", "POST", "/v1/projects", { projectId: id, name: TITLE, labels: Object.fromEntries([LABEL]) }));
      g.fresh = true;
      return use(id, "Yeni proje açıldı");
    } catch (e) {
      if (/quota|limit/i.test(e.message)) throw new Error(`Google hesabınızda yeni proje açma hakkı kalmamış. Kullanmadığınız bir projeyi Firebase konsolundan silin ya da ek hak isteyin: https://support.google.com/code/contact/project_quota_increase\n(${e.message})`);
      if (e.status !== 409 || i > 4) throw e;
      // Az önce açılan proje listede hemen görünmez. Bizim değilse adı başka biri almıştır
      const p = await g.call("cloudresourcemanager", "GET", `/v1/projects/${id}`, undefined, { once: true }).catch(missing);
      if (isOwn(p) && p.lifecycleState === "ACTIVE") return use(id, "Proje bulundu");
    }
  }
}

/** Firebase'i, web uygulamasını ve siteyi hazırlar. */
async function prepare(g, say) {
  const p = `projects/${g.project}`;
  if (!(await g.call("firebase", "GET", `/v1beta1/${p}`, undefined, { once: true }).catch(missing))) {
    await g.done("firebase", "v1beta1", await g.call("firebase", "POST", `/v1beta1/${p}:addFirebase`, {})).catch((e) => {
      if (e.status !== 409) throw e; // 409: zaten eklenmiş
    });
    say("Projeye Firebase eklendi.");
  }
  // Projenin ilk sitesi varsayılan sitedir. Google, web uygulamasından ve girişten önce açılmasını ister, yoksa adını kendisi seçer
  const { sites = [] } = await g.call("firebasehosting", "GET", `/v1beta1/${p}/sites`);
  let site = sites.find((s) => s.type === "DEFAULT_SITE") ?? sites[0];
  for (let i = 0, id = g.project; !site; i++) {
    try {
      site = await g.call("firebasehosting", "POST", `/v1beta1/${p}/sites?siteId=${id}`, {});
      say(`Site açıldı: ${id}`);
    } catch (e) {
      if (![400, 409].includes(e.status) || i > 4) throw e; // adı başka biri almış
      id = /try something like `([a-z0-9-]+)`/.exec(e.message)?.[1] ?? `${NAME}-${randomBytes(2).toString("hex")}`;
    }
  }
  const { apps = [] } = await g.call("firebase", "GET", `/v1beta1/${p}/webApps`);
  const app = apps.find((a) => a.displayName === TITLE) ?? (await g.done("firebase", "v1beta1", await g.call("firebase", "POST", `/v1beta1/${p}/webApps`, { displayName: TITLE })));
  const { apiKey } = await g.call("firebase", "GET", `/v1beta1/${p}/webApps/${app.appId}/config`);
  return { app: app.appId, site: site.name.split("/").pop(), url: site.defaultUrl, apiKey };
}

/** Parolayla girişi açar, dışarıdan hesap açmayı kapatır. */
async function openSignIn(g, app, say) {
  const p = `projects/${g.project}`;
  const read = (o) => g.call("identitytoolkit", "GET", `/admin/v2/${p}/config`, undefined, o);
  let config = await read({ once: true }).catch(missing);
  if (!config?.signIn?.email?.enabled) {
    const ask = { appNamespace: app, parent: p, webInput: {}, firebaseAuthInput: { emailAuthProviderMode: "PROVIDER_ENABLED" } };
    await g.done("firebase", "v1beta1", await g.call("firebase", "POST", "/v1alpha/firebase:provisionFirebaseApp", ask));
    say("Parolayla giriş açıldı.");
    config = await read().catch(missing);
  }
  if (config?.client?.permissions?.disabledUserSignup) return;
  // Kapanmazsa da güvenlidir: başka bir hesap sunucu paketinin anahtarını taşımaz
  const permissions = { disabledUserSignup: true, disabledUserDeletion: true };
  const mask = Object.keys(permissions).map((k) => `client.permissions.${k}`);
  await g.call("identitytoolkit", "PATCH", `/admin/v2/${p}/config?updateMask=${mask}`, { client: { permissions } }).catch((e) => say(`Dışarıdan hesap açma kapatılamadı, giriş yine de korunur (${e.message}).`));
}

/** Tek hesabı açar ya da parolasını değiştirir. Dönen: sunucu paketinin anahtarı, hesapta durur ve hep aynı kalır. */
async function openAccount(g, password, reset, say) {
  const at = `/v1/projects/${g.project}/accounts`;
  const email = `yetkili@${g.project}.web.app`; // yalnız kimlik adıdır, posta gönderilmez
  const user = (await g.call("identitytoolkit", "POST", `${at}:lookup`, { email: [email] })).users?.[0];
  let key = JSON.parse(user?.customAttributes || "{}").paket;
  let localId = user?.localId;
  let known = null;
  if (!user || reset) {
    known = await password(user ? "Sitenin yeni giriş parolası" : "Sitenin giriş parolası");
    if (known.length < MIN_PASSWORD) throw new Error(`Parola en az ${MIN_PASSWORD} karakter olmalı.`);
    if (user) await g.call("identitytoolkit", "POST", `${at}:update`, { localId, password: known, validSince: String(Math.floor(Date.now() / 1000)) });
    else localId = (await g.call("identitytoolkit", "POST", at, { email, password: known, emailVerified: true })).localId;
    say(user ? "Giriş parolası değişti, açık oturumlar kapanacak." : "Giriş hesabı açıldı.");
  }
  if (!key) {
    key = newKey();
    await g.call("identitytoolkit", "POST", `${at}:update`, { localId, customAttributes: JSON.stringify({ paket: key }) });
  }
  return { email, key, password: known };
}

/** Yayındaki siteyi ziyaretçi gibi denetler. Parola biliniyorsa giriş yapıp sunucu paketini de açar. */
export async function inspect(url, password, signIn, pause = 4000) {
  const get = async (path) => {
    const res = await fetch(url + path, { redirect: "manual" });
    if (!res.ok) throw new Error(`${path} açılmadı (${res.status}).`);
    return res;
  };
  const look = async () => {
    const page = await get("/");
    if (!(await page.text()).includes("İĞDIR-EXPLORER X")) throw new Error("Adreste başka bir sayfa var.");
    if (!page.headers.get("content-security-policy")?.includes("frame-ancestors 'none'")) throw new Error("Sayfa güvenlik başlıkları olmadan geliyor.");
    const id = await (await get("/kimlik.json")).json();
    const list = await (await get("/py/liste.json")).json();
    await (await get(`${list.dir}python_stdlib.zip`)).body.cancel();
    const sealed = Buffer.from(await (await get(id.files.sunucu.url)).arrayBuffer());
    if (sealed.length !== id.files.sunucu.size) throw new Error("Sunucu paketi eksik.");
    if (!password) return;
    const res = await fetch(`${signIn}/v1/accounts:signInWithPassword?key=${id.apiKey}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: id.email, password, returnSecureToken: true }) });
    const pass = await res.json();
    if (!res.ok) throw new Error(`Giriş denemesi olmadı: ${pass.error?.message ?? res.status}`);
    const { paket = "" } = JSON.parse(Buffer.from(pass.idToken.split(".")[1], "base64url"));
    const d = createDecipheriv("aes-256-gcm", Buffer.from(paket, "base64"), sealed.subarray(0, 12)).setAAD(Buffer.from("sunucu")).setAuthTag(sealed.subarray(-16));
    d.update(sealed.subarray(12, -16));
    d.final(); // anahtar bu paketin değilse hata verir
  };
  for (let i = 0; ; i++) {
    if ((await fetch(`${url}/gizli/sunucu.zip`).catch(() => null))?.ok) throw new Error("Şifresiz sunucu paketi yayına girmiş. Siteyi Firebase konsolundan hemen kapatın.");
    try {
      return await look();
    } catch (e) {
      // Yeni adres ve giriş ayarı dünyaya birkaç dakikada yayılabilir
      if (i >= 40) throw e;
      await sleep(pause);
    }
  }
}

/**
 * Bütün adımlar. `password(soru)` yalnız hesap açılırken ya da parola değiştirilirken çağrılır,
 * `deploy(config, project)` hazırlanan klasörü yükler.
 */
export async function publish({ google, out, password, deploy, reset = false, say = console.log }) {
  await findProject(google, say);
  const { app, site, url, apiKey } = await prepare(google, say);
  await openSignIn(google, app, say);
  const account = await openAccount(google, password, reset, say);
  seal(out, account.key, { apiKey, email: account.email });
  const config = hosting(out);
  config.hosting.site = site;
  await deploy(config, google.project);
  return { project: google.project, site, url, password: account.password };
}

// ---------------------------------------------------------------- komut satırı

/** Firebase'in resmi aracı. Google girişi ve dosya yükleme onunla yapılır. */
function tool() {
  const home = join(front, "node_modules/.cache/igdir-firebase");
  const at = join(home, "node_modules/firebase-tools");
  if (!existsSync(at) || JSON.parse(readFileSync(join(at, "package.json"), "utf8")).version !== FIREBASE) {
    console.log("Firebase'in resmi aracı indiriliyor (yaklaşık 250 MB, bir kez)");
    mkdirSync(home, { recursive: true });
    const npm = spawnSync("npm", ["install", "--prefix", home, `firebase-tools@${FIREBASE}`, "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund", "--loglevel=error"], { stdio: "inherit", shell: process.platform === "win32" });
    if (npm.status !== 0) throw new Error("Firebase aracı indirilemedi.");
  }
  const load = createRequire(import.meta.url);
  const api = load(join(at, "lib/api.js"));
  return {
    home,
    run: (...args) => spawnSync(process.execPath, [join(at, "lib/bin/firebase.js"), ...args], { cwd: home, stdio: "inherit" }).status === 0,
    auth: load(join(at, "lib/auth.js")),
    origins: { firebase: api.firebaseApiOrigin(), firebasehosting: api.hostingApiOrigin(), identitytoolkit: api.identityOrigin(), cloudresourcemanager: api.resourceManagerOrigin(), serviceusage: api.serviceUsageOrigin() },
  };
}

/** Parolayı ekrana yazmadan sorar. */
async function askHidden(question) {
  if (process.env.IGDIR_WEB_PASSWORD) return process.env.IGDIR_WEB_PASSWORD;
  if (!process.stdin.isTTY) throw new Error("Parola sorulamıyor. IGDIR_WEB_PASSWORD ortam değişkeniyle verin.");
  let hide = false;
  const output = new Writable({ write: (text, _, done) => (hide || process.stdout.write(text), done()) });
  const rl = createInterface({ input: process.stdin, output, terminal: true });
  const ask = async (text) => {
    hide = false;
    const answer = rl.question(text);
    hide = true;
    const got = await answer;
    process.stdout.write("\n");
    return got;
  };
  try {
    for (;;) {
      const first = await ask(`${question} (en az ${MIN_PASSWORD} karakter, yazdığınız görünmez): `);
      if (first.length < MIN_PASSWORD) console.log(`En az ${MIN_PASSWORD} karakter olmalı.`);
      else if ((await ask("Yeniden: ")) !== first) console.log("İki yazım aynı değil.");
      else return first;
    }
  } finally {
    rl.close();
  }
}

async function main(args) {
  const out = join(front, "dist-web");
  const { home, run, auth, origins } = tool();
  if (args[0] === "--giris") return run("login", ...(args[1] ? [args[1]] : []), "--non-interactive");
  if (args[0] === "--cikis") return run("logout", "--non-interactive");
  if (!existsSync(join(out, "gizli/sunucu.zip"))) throw new Error("Web sürümü derlenmemiş. Önce: npm run build:web");
  if (!auth.getGlobalDefaultAccount()) {
    const screen = process.platform !== "linux" || process.env.DISPLAY || process.env.WAYLAND_DISPLAY;
    if (!process.stdin.isTTY || !run("login", ...(screen ? [] : ["--no-localhost"]))) throw new Error("Google hesabıyla giriş yapılmadı.");
  }
  const token = async () => (await auth.getAccessToken(auth.getGlobalDefaultAccount().tokens.refresh_token, [])).access_token;
  const site = await publish({
    google: new Google(token, origins),
    out,
    password: askHidden,
    reset: args.includes("--parola"),
    deploy(config, project) {
      const file = join(home, "firebase.json");
      writeFileSync(file, JSON.stringify(config));
      if (!run("deploy", "--only", "hosting", "--project", project, "--config", file, "--non-interactive")) throw new Error("Dosyalar yüklenemedi.");
    },
  });
  console.log("Yayındaki site denetleniyor");
  await inspect(site.url, site.password, origins.identitytoolkit);
  console.log(`\nSite yayında: ${site.url}\nYönetim: https://console.firebase.google.com/project/${site.project}/overview`);
  return true;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  try {
    process.exit((await main(process.argv.slice(2))) ? 0 : 1);
  } catch (e) {
    console.error(`\n${e.message}`);
    process.exit(1);
  }
}
