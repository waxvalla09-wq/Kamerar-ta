import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import type { Server } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, test } from "vitest";
import { hosting } from "../web/hosting.mjs";
import { Google, inspect, publish } from "../web/publish.mjs";
import { newKey, seal } from "../web/seal.mjs";
import { serve } from "../web/serve.mjs";
import { FakeCloud, project } from "./cloud";

const PASSWORD = "deneme-parolasi-1";
let cloud: FakeCloud;
let out: string;
let said: string[];
let asked: string[];

/** Derlenmiş sitenin en küçük hâli */
function site() {
  const dir = mkdtempSync(join(tmpdir(), "igdir-web-"));
  for (const d of ["gizli", "py/abc"]) mkdirSync(join(dir, d), { recursive: true });
  writeFileSync(join(dir, "index.html"), "<title>İĞDIR-EXPLORER X</title>");
  writeFileSync(join(dir, "py/liste.json"), JSON.stringify({ dir: "/py/abc/" }));
  writeFileSync(join(dir, "py/abc/python_stdlib.zip"), "PK");
  writeFileSync(join(dir, "gizli/sunucu.zip"), "PK sunucu");
  writeFileSync(join(dir, "gizli/ek.zip"), "PK ek");
  return dir;
}

beforeEach(async () => {
  cloud = await new FakeCloud().start();
  // Kullanıcının öteki siteleri
  cloud.projects.set("musteri-sitesi", project({ name: "Müşteri", apps: [{ appId: "1:9:web:9", displayName: "Müşteri" }], sites: new Map([["musteri-sitesi", { versions: new Map(), live: null }]]), signIn: true, accounts: [{ localId: "m1", email: "a@ornek.invalid", password: "gizli-parola" }] }));
  cloud.projects.set("blog-12345", project({ name: "Blog", labels: { firebase: "enabled" }, sites: new Map([["blog-12345", { versions: new Map(), live: null }]]) }));
  out = site();
  said = [];
  asked = [];
});
afterEach(() => {
  cloud.stop();
  rmSync(out, { recursive: true, force: true });
});

const google = () => new Google(async () => "belirtec", cloud.origins(), 1);
const run = (o: { password?: string; reset?: boolean } = {}) => {
  const sent: { config: ReturnType<typeof hosting> & { hosting: { site: string } }; project: string }[] = [];
  return publish({
    google: google(),
    out,
    password: async (question: string) => (asked.push(question), o.password ?? PASSWORD),
    deploy: async (config: never, id: string) => void sent.push({ config, project: id }),
    reset: o.reset,
    say: (line: string) => void said.push(line),
  }).then((r) => ({ ...r, sent: sent[0] }));
};
const others = () => JSON.stringify(["musteri-sitesi", "blog-12345"].map((id) => ({ ...cloud.projects.get(id), sites: [...cloud.projects.get(id)!.sites] })));

describe("web sürümünün yayını", () => {
  test("ilk yayında yeni proje açılır, öteki projelere yazılmaz", async () => {
    const before = others();
    const r = await run();
    expect(r).toMatchObject({ project: "igdir-explorer-x", site: "igdir-explorer-x", url: "https://igdir-explorer-x.web.app", password: PASSWORD });
    expect(others()).toBe(before);
    expect(cloud.writes.filter((w) => !/projects\/igdir-explorer-x([/:]|$)|\/v1\/projects$|provisionFirebaseApp$/.test(w))).toEqual([]);
    // Site, uygulamadan ve girişten önce açılır: projenin varsayılan sitesi olur, adını Google seçmez
    const at = (part: string) => cloud.writes.findIndex((w) => w.includes(part));
    expect(at("/sites")).toBeLessThan(at("/webApps"));
    expect(at("/sites")).toBeLessThan(at("provisionFirebaseApp"));
    const p = cloud.projects.get("igdir-explorer-x")!;
    expect(p).toMatchObject({ labels: { igdir: "web" }, name: "IGDIR-EXPLORER X", firebase: true, signIn: true, permissions: { disabledUserSignup: true, disabledUserDeletion: true } });
    expect(p.accounts).toEqual([expect.objectContaining({ email: "yetkili@igdir-explorer-x.web.app", password: PASSWORD })]);
    expect(r.sent).toMatchObject({ project: "igdir-explorer-x", config: { hosting: { site: "igdir-explorer-x", public: out, ignore: ["gizli/**", "**/.*"] } } });
    expect(JSON.parse(readFileSync(join(out, "kimlik.json"), "utf8"))).toMatchObject({ apiKey: "anahtar-igdir-explorer-x", email: "yetkili@igdir-explorer-x.web.app" });
    // Parola ve anahtar hiçbir dosyaya ve iletiye yazılmaz
    const key = JSON.parse(p.accounts[0].customAttributes!).paket as string;
    for (const text of [readFileSync(join(out, "kimlik.json"), "utf8"), JSON.stringify(r.sent), said.join()]) {
      expect(text).not.toContain(PASSWORD);
      expect(text).not.toContain(key);
    }
  });

  test("ikinci yayın aynı projeyi, anahtarı ve parolayı kullanır", async () => {
    await run();
    const account = structuredClone(cloud.projects.get("igdir-explorer-x")!.accounts);
    asked = [];
    cloud.writes.length = 0;
    const r = await run();
    expect(r).toMatchObject({ project: "igdir-explorer-x", password: null });
    expect(asked).toEqual([]);
    expect(cloud.projects.get("igdir-explorer-x")!.accounts).toEqual(account);
    expect(cloud.writes.filter((w) => !w.endsWith(":lookup"))).toEqual([]);
    expect(cloud.projects.size).toBe(3);
  });

  test("parola değiştirilince anahtar aynı kalır, eski oturumlar düşer", async () => {
    await run();
    const [old] = structuredClone(cloud.projects.get("igdir-explorer-x")!.accounts);
    await run({ reset: true, password: "yeni-parola-12" });
    const [now] = cloud.projects.get("igdir-explorer-x")!.accounts;
    expect(now).toMatchObject({ password: "yeni-parola-12", customAttributes: old.customAttributes });
    expect(Number(now.validSince)).toBeGreaterThan(Date.now() / 1000 - 60);
    expect(asked).toEqual(["Sitenin giriş parolası", "Sitenin yeni giriş parolası"]);
  });

  test("kısa parola kabul edilmez, hesap açılmaz", async () => {
    await expect(run({ password: "kisa" })).rejects.toThrow("en az 10 karakter");
    expect(cloud.projects.get("igdir-explorer-x")!.accounts).toEqual([]);
    expect((await run()).project).toBe("igdir-explorer-x");
    expect(cloud.projects.size).toBe(3);
  });

  test("ad başkasındaysa sonuna ek gelir, site adı ayrıca denenir", async () => {
    cloud.taken.add("igdir-explorer-x");
    const r = await run();
    expect(r.project).toMatch(/^igdir-explorer-x-[0-9a-f]{4}$/);
    expect(r.sent.project).toBe(r.project);
    cloud.projects.delete(r.project);
    cloud.taken.clear();
    cloud.taken.add("igdir-explorer-x.web.app");
    expect((await run()).url).toBe("https://igdir-explorer-x-a1b2c.web.app");
  });

  test("listede henüz görünmeyen kendi projesini tanır, ikinci proje açmaz", async () => {
    await run();
    cloud.stale = true;
    await run();
    expect(cloud.projects.size).toBe(3);
  });

  test("aynı adlı ama etiketsiz projeye dokunmaz", async () => {
    cloud.projects.set("igdir-explorer-x", project({ name: "Elle açılmış" }));
    const before = JSON.stringify(cloud.projects.get("igdir-explorer-x"));
    const r = await run();
    expect(r.project).not.toBe("igdir-explorer-x");
    expect(JSON.stringify(cloud.projects.get("igdir-explorer-x"))).toBe(before);
  });

  test("silinmekte olan projeyi kullanmaz", async () => {
    await run();
    cloud.projects.get("igdir-explorer-x")!.state = "DELETE_REQUESTED";
    expect((await run()).project).toMatch(/^igdir-explorer-x-/);
  });

  test("yetkiler yayılırken bekler, kapalı hizmeti yalnız kendi projesinde açar", async () => {
    cloud.slow = 7;
    cloud.closed.add("identitytoolkit.googleapis.com");
    await run();
    expect(cloud.closed.size).toBe(0);
    expect(cloud.writes).toContain("serviceusage POST /v1/projects/igdir-explorer-x/services/identitytoolkit.googleapis.com:enable");
    expect(cloud.headers.map((h) => h["x-goog-user-project"]).filter((h) => h && h !== "igdir-explorer-x")).toEqual([]);
  });

  test("proje hakkı dolmuşsa ve koşullar onaylanmamışsa ne yapılacağı yazılır", async () => {
    cloud.refuse = { status: 429, message: "The project cannot be created because you have exceeded your allotted project quota." };
    await expect(run()).rejects.toThrow(/yeni proje açma hakkı kalmamış/);
    cloud.refuse = { status: 403, message: "Callers must accept Terms of Service" };
    await expect(run()).rejects.toThrow(/kullanım koşullarını onaylayın/);
    expect(cloud.projects.size).toBe(2);
  });

  test("başka projeye giden yazma isteği yollanmadan durur", async () => {
    const g = google();
    const tries: [string, string, string, object][] = [
      ["firebasehosting", "POST", "/v1beta1/projects/musteri-sitesi/sites?siteId=x", {}],
      ["identitytoolkit", "PATCH", "/admin/v2/projects/musteri-sitesi/config", {}],
      ["identitytoolkit", "POST", "/v1/projects/musteri-sitesi/accounts:update", {}],
      ["firebase", "POST", "/v1alpha/firebase:provisionFirebaseApp", { parent: "projects/musteri-sitesi" }],
      ["cloudresourcemanager", "POST", "/v1/projects", { projectId: "baska-proje", labels: { igdir: "web" } }],
      ["cloudresourcemanager", "DELETE", "/v1/projects/musteri-sitesi", {}],
      // Adı bizimkiyle başlayan başka proje
      ["firebasehosting", "POST", "/v1beta1/projects/igdir-explorer-x-baska/sites", {}],
    ];
    for (const own of ["", "igdir-explorer-x"]) {
      g.project = own;
      for (const t of tries) await expect(g.call(...t)).rejects.toThrow("Durduruldu");
    }
    expect(cloud.writes).toEqual([]);
  });
});

describe("yayındaki sitenin denetimi", () => {
  let server: Server;
  const open = async (hide = true) => {
    const config = hosting(out);
    if (!hide) config.hosting.ignore = [];
    server = await serve(config);
    return `http://127.0.0.1:${(server.address() as { port: number }).port}`;
  };
  afterEach(() => void server?.close());

  test("giriş yapar ve sunucu paketini açar", async () => {
    await run();
    const url = await open();
    await inspect(url, PASSWORD, `${cloud.url}/identitytoolkit`, 1);
    await expect(inspect(url, "yanlis-parola", `${cloud.url}/identitytoolkit`, 0)).rejects.toThrow("INVALID_LOGIN_CREDENTIALS");
    // Başka bir anahtarla şifrelenmiş paket yayında
    seal(out, newKey(), { apiKey: "anahtar-igdir-explorer-x", email: "yetkili@igdir-explorer-x.web.app" });
    await expect(inspect(url, PASSWORD, `${cloud.url}/identitytoolkit`, 0)).rejects.toThrow();
  });

  test("şifresiz paket yayına girmişse hemen durur", async () => {
    await run();
    await expect(inspect(await open(false), null, "", 1)).rejects.toThrow("Şifresiz sunucu paketi");
  });
});
