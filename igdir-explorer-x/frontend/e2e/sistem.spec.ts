import { readFileSync } from "node:fs";
import { request } from "playwright/test";
import { expect, startRover, test, WEB } from "./fixtures";

const NEW = "e2e-yeni-parola";

test.describe(() => {
  test.use({ ignore: /400/ });
  test("parola değişir, yanlış parola reddedilir", async ({ page, server }) => {
    test.skip(WEB, "Web sürümünün parolasını Google tutar: web.spec.ts");
    const login = async (password: string) => {
      const api = await request.newContext({ baseURL: server.url, extraHTTPHeaders: { "X-Requested-With": "igdir", Origin: server.url } });
      const status = (await api.post("/api/auth/login", { data: { password } })).status();
      await api.dispose();
      return status;
    };
    await page.goto("/sistem");
    await expect(page.getByText("İlk kurulum parolası hâlâ geçerli")).toBeVisible();
    const box = page.getByRole("region", { name: "Parola", exact: true });
    const save = box.getByRole("button", { name: "Parolayı değiştir" });
    await box.getByLabel("Şimdiki parola").fill("yanlis-parola");
    await box.getByLabel("Yeni parola", { exact: true }).fill("kisa");
    await expect(save).toBeDisabled();
    await box.getByLabel("Yeni parola", { exact: true }).fill(NEW);
    await box.getByLabel("Yeni parola, tekrar").fill(NEW);
    await save.click();
    await expect(page.getByText("Mevcut parola hatalı.")).toBeVisible();
    await box.getByLabel("Şimdiki parola").fill(server.password);
    try {
      await save.click();
      await expect(page.getByText("Parola değiştirildi, öteki oturumlar kapatıldı.")).toBeVisible();
      await expect(page.getByText("Eski kurulum parolası .env dosyasında duruyor")).toBeVisible();
      expect(await login(server.password)).toBe(401);
      expect(await login(NEW)).toBe(200);
    } finally {
      // Sayfa ile test istemcisi aynı oturumu kullanır, oturum açık kalır
      await server.api.post("/api/auth/password", { data: { current: NEW, new: server.password } });
    }
    expect(await login(server.password)).toBe(200);
  });
});

test("öteki oturum kapatılır", async ({ page, server }) => {
  test.skip(WEB, "Web sürümünün sunucusunda tek oturum vardır");
  await server.api.delete("/api/auth/sessions");
  const other = await request.newContext({ baseURL: server.url, extraHTTPHeaders: { "X-Requested-With": "igdir", Origin: server.url }, userAgent: "Mozilla/5.0 (Android 16) Firefox/149.0" });
  await other.post("/api/auth/login", { data: { password: server.password } });
  await page.goto("/sistem");
  const box = page.getByRole("region", { name: "Açık oturumlar" });
  await expect(box.getByRole("listitem")).toHaveCount(2);
  await expect(box.getByRole("listitem").filter({ hasText: "Bu oturum" }).getByRole("button")).toHaveCount(0);
  await box.getByRole("listitem").filter({ hasText: "Firefox, Android" }).getByRole("button", { name: "Kapat" }).click();
  await expect(box.getByRole("listitem")).toHaveCount(1);
  expect((await other.get("/api/system")).status()).toBe(401);
  await other.dispose();
  // Kapatma, denetim kaydına düşer
  const log = page.getByRole("region", { name: "Denetim kaydı" });
  await expect(log.getByRole("row", { name: /Oturum kapatıldı/ }).first()).toBeVisible();
  await log.getByRole("radio", { name: "Rover" }).click();
  await expect(log.getByRole("row", { name: /Oturum kapatıldı/ })).toHaveCount(0);
});

test("rover adresi denenir, kaydedilir ve geri alınır", async ({ page, server }) => {
  await page.goto("/sistem?bolum=rover");
  const box = page.getByRole("region", { name: "Rover bağlantısı" });
  await expect(box).toBeInViewport();
  const field = box.getByLabel("Köprünün adresi");
  await expect(field).toHaveValue(`ws://127.0.0.1:${server.bridge}`);
  await field.fill(`127.0.0.1:${server.bridge}`);
  await box.getByRole("button", { name: "Bağlantıyı dene" }).click();
  await expect(box.getByText(WEB ? "Bu cihazda çalışan bir köprü bulunamadı." : "Bilgisayar açık ama bu kapıda köprü çalışmıyor.")).toBeVisible();
  const stop = await startRover(server);
  await box.getByRole("button", { name: "Bağlantıyı dene" }).click();
  await expect(box.getByText("Rover yazılımı sanal kartlarla çalışıyor.")).toBeVisible();
  stop();
  await field.fill("10.1.2.3");
  await box.getByRole("button", { name: "Kaydet" }).click();
  await expect(field).toHaveValue("ws://10.1.2.3:9090");
  await page.reload();
  await expect(field).toHaveValue("ws://10.1.2.3:9090");
  const back = box.getByRole("button", { name: /^(Dosyadaki|İlk) adrese dön/ });
  await back.click();
  await expect(field).toHaveValue(`ws://127.0.0.1:${WEB ? 9090 : server.bridge}`);
  await expect(back).toHaveCount(0);
  if (WEB) await server.api.put("/api/system/rover", { data: { url: `ws://127.0.0.1:${server.bridge}` } });
});

test("sunucu ölçülür ve yedek iner", async ({ page }) => {
  await page.goto("/sistem?bolum=sunucu");
  const box = page.getByRole("region", { name: "Sunucu", exact: true });
  await expect(box.getByRole("img", { name: WEB ? /^Telemetri döngüsünün yükü, son değer \d/ : /^İşlemci, son değer \d/ })).toBeVisible();
  await expect(box.getByText("Açık ekran")).toBeVisible();
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Yedeği indir" }).click()]);
  expect(file.suggestedFilename()).toMatch(/^igdir-explorer-x-yedek-\d{4}-\d\d-\d\d\.db$/);
  expect(readFileSync(await file.path()).subarray(0, 15).toString()).toBe("SQLite format 3");
});
