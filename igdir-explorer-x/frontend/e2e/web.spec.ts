/**
 * Yalnız web sürümünde olanlar: Google ile giriş, şifreli paket, tarayıcıdaki kayıtlar, tek sekme kuralı.
 * Öteki bütün sayfaların testleri iki sürümde ortaktır. Google ve paket ağı taklittir (`google.ts`).
 */
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { test as base, expect, type Page } from "playwright/test";
import { newKey } from "../web/seal.mjs";
import { Tab } from "./inpage";

const OUT = resolve(import.meta.dirname, "../dist-web");
const NEW = "e2e-yeni-parola";

const test = base.extend<{ secure: boolean; tab: Tab }>({
  secure: [false, { option: true }],
  tab: async ({ browser, viewport, secure }, use) => {
    const tab = await Tab.open(browser, { viewport, secure });
    await use(tab);
    await tab.close();
  },
});
// Her test kendi sunucusunu ve tarayıcı profilini açar, birbirini beklemesine gerek yoktur
test.describe.configure({ mode: "parallel" });

const box = (page: Page) => page.getByLabel("Parola", { exact: true });
const enter = async (page: Page, password: string) => {
  await box(page).fill(password);
  await page.keyboard.press("Enter");
};
/** Sunucunun işçisinden gelmiş gibi bir ileti */
const say = (page: Page, message: Record<string, string>) => page.evaluate((m) => (window as never as { e2eSay: (m: unknown) => void }).e2eSay(m), message);
/** Sayfanın saatini ileri alır, zamanlayıcılar gerçek hızında kalır */
const later = (page: Page, minutes: number) =>
  page.evaluate((ms) => {
    const real = Date.now;
    Date.now = () => real() + ms;
  }, minutes * 60_000);
const signIns = (tab: Tab) => tab.google.log.filter((w) => w === "signInWithPassword").length;

/** Sayfanın deposundaki giriş bilgisi */
const kept = (page: Page, change?: Record<string, number>) =>
  page.evaluate(
    (change) =>
      new Promise<Record<string, unknown> | null>((done) => {
        const ask = indexedDB.open("igdir");
        ask.onsuccess = () => {
          const shelf = ask.result.transaction("giris", "readwrite").objectStore("giris");
          const read = shelf.get("oturum");
          read.onsuccess = () => {
            if (change) shelf.put({ ...read.result, ...change }, "oturum");
            shelf.transaction.oncomplete = () => (ask.result.close(), done(read.result ?? null));
          };
        };
      }),
    change,
  );
/** Depodaki değişikliklerin metni */
const written = (page: Page) =>
  page.evaluate(
    () =>
      new Promise<string>((done) => {
        const ask = indexedDB.open("igdir");
        ask.onsuccess = () => {
          const all = ask.result.transaction("degisiklik").objectStore("degisiklik").getAll();
          all.onsuccess = () => (ask.result.close(), done(all.result.join("\n")));
        };
      }),
  );

test("yanlış parola sayılır, beşincide giriş kilitlenir, kilit sayfa yenilenince de sürer", async ({ tab }) => {
  const { page } = tab;
  await page.goto("/malzeme");
  await expect(page.getByText("YETKİLİ PERSONEL ERİŞİMİ")).toBeVisible();
  for (const left of [4, 3, 2, 1, 0]) {
    await enter(page, `yanlis-${left}`);
    await expect(page.getByRole("alert")).toContainText(left ? `Kilitlenmeden önce ${left} deneme hakkı kaldı.` : /Çok fazla hatalı deneme\. Giriş 00:\d\d sonra açılacak\./);
  }
  await expect(box(page)).toBeDisabled();
  expect(signIns(tab)).toBe(5);
  await page.reload();
  await enter(page, tab.google.password);
  await expect(page.getByRole("alert")).toContainText(/Çok fazla hatalı deneme/);
  expect(signIns(tab), "Kilitliyken parola Google'a gönderilmemeli").toBe(5);
});

test("Google'ın verdiği hatalar ve kesilen ağ nedeniyle söylenir, sonra giriş yapılır", async ({ tab }) => {
  const { page, google } = tab;
  await page.goto("/");
  const says = async (text: string) => {
    await enter(page, google.password);
    await expect(page.getByRole("alert")).toContainText(text);
  };
  google.trouble = "TOO_MANY_ATTEMPTS_TRY_LATER : Access to this account has been temporarily disabled";
  await says("Google, çok sayıda hatalı deneme yüzünden girişi geçici olarak durdurdu.");
  google.trouble = "PASSWORD_LOGIN_DISABLED";
  await says("Bu sitede parolayla giriş açılmamış.");
  google.trouble = null;
  google.down = true;
  await says("Google'ın giriş sunucusuna ulaşılamıyor. İnternet bağlantısını denetleyin.");
  google.down = false;
  await enter(page, google.password);
  await tab.ready();
});

test("paket ağı yanıt vermezse sitedeki kopyalar kullanılır", async ({ tab }) => {
  const own: string[] = [];
  tab.context.on("request", (r) => void (r.url().startsWith(`${tab.url}/py/`) && own.push(r.url().split("/").pop()!)));
  tab.google.packages = "sessiz";
  await tab.login();
  expect(own).toEqual(expect.arrayContaining(["pyodide.asm.wasm", "python_stdlib.zip"]));
  expect((await tab.api.get("/api/system")).status()).toBe(200);
});

test("anahtarı uymayan hesap paketi açamaz", async ({ tab }) => {
  const { page, google } = tab;
  const right = google.key;
  google.key = newKey();
  await page.goto("/");
  await enter(page, google.password);
  await expect(page.getByRole("alert")).toContainText("Hesabın anahtarı bu sitenin paketine uymuyor.", { timeout: 60_000 });
  await expect(page.getByRole("navigation", { name: "Bölümler" })).toHaveCount(0);
  google.key = right;
  await enter(page, google.password);
  await tab.ready();
});

test("sayfa yenilenince oturum ve kayıtlar kalır, çıkıştan sonra parola istenir", async ({ tab }) => {
  const { page, api } = tab;
  await tab.login();
  expect((await api.post("/api/scripts", { data: { name: "Kalıcı betik", code: "print(1)" } })).ok()).toBe(true);
  await page.reload();
  await expect(page.getByText("YETKİLİ PERSONEL ERİŞİMİ")).toHaveCount(0);
  await tab.ready();
  expect(await (await api.get("/api/scripts")).text()).toContain("Kalıcı betik");
  await page.getByRole("button", { name: "Çıkış yap" }).click();
  await expect(page.getByText("YETKİLİ PERSONEL ERİŞİMİ")).toBeVisible();
  expect(await kept(page)).toBeNull();
  await page.reload();
  await expect(page.getByText("YETKİLİ PERSONEL ERİŞİMİ")).toBeVisible();
  await enter(page, tab.google.password);
  await tab.ready();
  expect(await (await api.get("/api/scripts")).text()).toContain("Kalıcı betik");
});

test("30 dakika kullanılmayan oturum parola ister", async ({ tab }) => {
  const { page } = tab;
  await tab.login();
  await page.goto("about:blank");
  await page.goto("/kimlik.json"); // aynı depo, platform kapalı
  await kept(page, { seen: Date.now() - 31 * 60_000 });
  await page.goto("/");
  await expect(page.getByText("Oturum süreniz doldu. Devam etmek için yeniden giriş yapın.")).toBeVisible();
  expect(await kept(page)).toBeNull();
});

test("açık sayfada süre dolunca parola istenir, simülasyon kaldığı yerden sürer", async ({ tab }) => {
  const { page, api } = tab;
  // Oturumun süresini sayfa değil, işçideki sunucu bilir. Onun saatini ileri almak için dosyasına bir satır eklenir
  const clock = `addEventListener("message", (e) => { if (e.data.t !== "saat") return; e.stopImmediatePropagation(); const real = Date.now; Date.now = () => real() + e.data.ms; });`;
  await tab.context.route("**/assets/worker-*.js", async (r) => {
    const response = await r.fetch();
    await r.fulfill({ response, body: `${clock}\n${await response.text()}` });
  });
  await tab.login();
  const started = async () => ((await (await api.get("/api/system")).json()) as { started: number }).started;
  const before = await started();
  await page.evaluate(() => (window as never as { e2eTell: (m: unknown) => void }).e2eTell({ t: "saat", ms: 31 * 60_000 }));
  await later(page, 31);
  await expect(page.getByText("Oturum süreniz doldu. Devam etmek için yeniden giriş yapın.")).toBeVisible();
  await enter(page, tab.google.password);
  await tab.ready();
  expect(await started()).toBe(before);
});

test("parola değişir, eskisi artık geçmez", async ({ tab }) => {
  const { page, google } = tab;
  const old = google.password;
  await tab.login();
  await tab.go("/sistem");
  await expect(page.getByText("İlk kurulum parolası hâlâ geçerli")).toBeVisible();
  const form = page.getByRole("region", { name: "Parola", exact: true });
  const save = form.getByRole("button", { name: "Parolayı değiştir" });
  await form.getByLabel("Şimdiki parola").fill("yanlis-parola");
  await form.getByLabel("Yeni parola", { exact: true }).fill(NEW);
  await form.getByLabel("Yeni parola, tekrar").fill(NEW);
  await save.click();
  await expect(page.getByText("Mevcut parola hatalı.")).toBeVisible();
  await form.getByLabel("Şimdiki parola").fill(old);
  await save.click();
  await expect(page.getByText("Parola değiştirildi, öteki oturumlar kapatıldı.")).toBeVisible();
  await expect(page.getByText("İlk kurulum parolası hâlâ geçerli")).toHaveCount(0);
  await page.getByRole("button", { name: "Çıkış yap" }).click();
  await enter(page, old);
  await expect(page.getByRole("alert")).toContainText("Parola hatalı.");
  await enter(page, NEW);
  await tab.ready();
});

test("parola başka cihazda değişince bu cihazdaki oturum kapanır", async ({ tab }) => {
  const { page, google } = tab;
  await tab.login();
  google.change(NEW);
  await later(page, 6);
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await expect(page.getByText("Parola değiştirildiği için oturum kapandı. Yeni parolayla giriş yapın.")).toBeVisible();
  await enter(page, NEW);
  await tab.ready();
});

test("aynı anda tek sekmede çalışır, platform öteki sekmeye alınabilir", async ({ tab }) => {
  await tab.login();
  const second = await tab.context.newPage();
  await second.goto("/");
  await expect(second.getByRole("heading", { name: "Platform başka bir sekmede açık" })).toBeVisible();
  await second.getByRole("button", { name: "Burada aç" }).click();
  await tab.ready(second);
  await expect(tab.page.getByRole("heading", { name: "Platform başka bir sekmede açık" })).toBeVisible();
  await second.close();
  await tab.page.getByRole("button", { name: "Burada aç" }).click();
  await tab.ready();
});

test("ağ yokken açılan sayfa bağlantıyı bekler, gelince parola sormadan açılır", async ({ tab }) => {
  const { page, google } = tab;
  await tab.login();
  google.down = true;
  await page.reload();
  await expect(page.getByText("Google'ın giriş sunucusuna ulaşılamıyor. Bağlantı kurulunca giriş açılacak.")).toBeVisible();
  google.down = false;
  await tab.ready();
});

test("sayfa kapanınca yarıda kalan görev geçmişe yazılır", async ({ tab }) => {
  const { page, api } = tab;
  await tab.login();
  expect((await api.post("/api/missions", { data: { name: "Yarım kalan", strategy: "nearest", energy_budget_wh: 6, time_limit_s: 900 } })).ok()).toBe(true);
  await expect.poll(() => written(page), { timeout: 40_000 }).toContain("yarim_gorev");
  await page.getByRole("navigation", { name: "Bölümler" }).getByRole("link", { name: "Simülasyon" }).click();
  const asked: string[] = [];
  page.on("dialog", (d) => (asked.push(d.type()), d.accept()));
  await page.reload();
  await tab.ready();
  expect(asked).toEqual(["beforeunload"]);
  const said = JSON.stringify(await (await api.get("/api/missions")).json());
  expect(said).toContain("Yarım kalan");
  expect(said).toContain("aborted");
});

test("yedek iner ve geri yüklenir", async ({ tab }, info) => {
  const { page, api } = tab;
  const names = async () => ((await (await api.get("/api/scripts")).json()) as { scripts: { name: string }[] }).scripts.map((s) => s.name);
  await tab.login();
  await api.post("/api/scripts", { data: { name: "Yedekteki", code: "print(1)" } });
  await tab.go("/sistem?bolum=yedek");
  const down = page.waitForEvent("download");
  await page.getByRole("button", { name: "Yedeği indir" }).click();
  const file = info.outputPath("yedek.db");
  await (await down).saveAs(file);
  await api.post("/api/scripts", { data: { name: "Sonradan", code: "print(2)" } });
  expect((await names()).sort()).toEqual(["Sonradan", "Yedekteki"]);

  await page.getByLabel("Yedek dosyası").setInputFiles({ name: "bozuk.db", mimeType: "application/octet-stream", buffer: Buffer.from("bu bir yedek degil") });
  await page.getByRole("dialog").getByRole("button", { name: "Geri yükle" }).click();
  await expect(page.getByText(/Yedek dosyası okunamadı/)).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: "Vazgeç" }).click();

  await page.getByLabel("Yedek dosyası").setInputFiles({ name: "yedek.db", mimeType: "application/octet-stream", buffer: readFileSync(file) });
  const opened = page.waitForEvent("load", { timeout: 60_000 });
  await page.getByRole("dialog").getByRole("button", { name: "Geri yükle" }).click();
  await opened;
  await tab.ready();
  expect(await names()).toEqual(["Yedekteki"]);
});

test("betik ağa, sitenin kayıtlarına ve sunucunun dosyalarına ulaşamaz", async ({ tab }) => {
  await tab.login();
  const code = `
import js
print("açık:", [n for n in ("fetch", "XMLHttpRequest", "WebSocket", "EventSource", "indexedDB", "caches", "Worker", "BroadcastChannel", "importScripts") if hasattr(js, n)])
print("depo:", hasattr(js.navigator, "storage"), hasattr(js.navigator, "locks"))
def dene(ad, is_):
    try:
        is_()
        print(ad, "YAPILDI")
    except BaseException as e:
        print(ad, type(e).__name__)
dene("eval", lambda: js.eval("1 + 1"))
import socket
dene("soket", lambda: socket.create_connection(("127.0.0.1", 80), 1))
dene("yaz", lambda: open("/proje/backend/igdir/core/arm.py", "w"))
dene("oku", lambda: open("/veri/igdir.db"))
`;
  const lines = (await (await tab.api.post("/api/scripts/run", { data: { code } })).text())
    .trim()
    .split("\n")
    .map((l) => JSON.parse(l) as { t: string; text?: string });
  const said = lines.filter((l) => l.t === "print").map((l) => l.text);
  expect(said.slice(0, 2)).toEqual(["açık: []", "depo: False False"]);
  expect(said.slice(2)).toHaveLength(4);
  for (const s of said.slice(2)) expect(s).not.toContain("YAPILDI");
});

test("sunucu durursa nedeni ve yeniden başlatma düğmesi görünür", async ({ tab }) => {
  const { page } = tab;
  await tab.login();
  await say(page, { t: "yazilamadi", text: "Yer kalmadı." });
  await expect(page.getByRole("alert").filter({ hasText: "Yeni kayıtlar saklanamıyor" })).toContainText("Yer kalmadı.");
  await say(page, { t: "olmadi", text: "Platformun sunucusu durdu.", detail: "RangeError: bellek bitti" });
  const bar = page.getByRole("alert").filter({ hasText: "Platformun sunucusu durdu" });
  await expect(bar).toContainText("bellek bitti");
  await bar.getByRole("button", { name: "Yeniden başlat" }).click();
  await tab.ready();
});

test.describe("yayındaki gibi güvenli adreste", () => {
  test.use({ secure: true });
  test("platform açılır, şifresiz rover adresi denenmeden reddedilir", async ({ tab }) => {
    const { page } = tab;
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message)).on("console", (m) => m.type() === "error" && errors.push(m.text()));
    await tab.login();
    expect(await page.evaluate(() => isSecureContext && location.protocol)).toBe("https:");
    await tab.go("/sistem?bolum=rover");
    const form = page.getByRole("region", { name: "Rover bağlantısı" });
    await form.getByLabel("Köprünün adresi").fill("192.168.1.50");
    await form.getByRole("button", { name: "Bağlantıyı dene" }).click();
    await expect(form.getByText(/Tarayıcı, güvenli sayfadan şifresiz adrese izin vermez/)).toBeVisible();
    expect(errors).toEqual([]);
  });
});

test("yayınlanan dosyalarda sunucunun kodu, anahtar ve parola bulunmaz", async ({ tab }) => {
  const files = readdirSync(OUT, { recursive: true, withFileTypes: true })
    .filter((f) => f.isFile() && !f.parentPath.includes("gizli"))
    .map((f) => join(f.parentPath, f.name));
  const env = resolve(import.meta.dirname, "../../.env");
  const password = existsSync(env) ? /^IGDIR_ADMIN_PASSWORD=(.+)$/m.exec(readFileSync(env, "utf8"))?.[1]?.trim() : undefined;
  const secrets = ["class Merak5", "def evaluate(self", "igdir/core/merak5.py", process.env.IGDIR_E2E_KEY!, ...(password ? [password] : [])];
  for (const f of files) {
    const data = readFileSync(f);
    for (const s of secrets) expect(data.includes(s), `${f.slice(OUT.length)} dosyasında gizli kalması gereken bir şey var`).toBe(false);
  }
  expect(Object.keys(JSON.parse(readFileSync(join(OUT, "kimlik.json"), "utf8"))).sort()).toEqual(["apiKey", "email", "files"]);
  for (const path of ["/gizli/sunucu.zip", "/gizli/ek.zip", "/olmayan-sayfa", "/.env"]) expect((await fetch(tab.url + path)).status, path).toBe(404);
});
