import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { expect, test } from "./fixtures";

test.use({ storageState: { cookies: [], origins: [] }, ignore: /401|403|429/ });

test("oturum yokken her adres giriş ekranını açar, doğru parola komuta merkezine alır", async ({ page, server }) => {
  await page.goto("/malzeme");
  await expect(page.getByText("YETKİLİ PERSONEL ERİŞİMİ")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Bölümler" })).toHaveCount(0);
  await page.getByLabel("Parola", { exact: true }).fill("yanlis-parola");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("alert")).toContainText(/hatalı|yanlış/i);
  await page.getByLabel("Parola", { exact: true }).fill(server.password);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("navigation", { name: "Bölümler" })).toBeVisible();
  const cookie = (await page.context().cookies()).find((c) => c.name === "igdir_session")!;
  expect(cookie).toMatchObject({ httpOnly: true, sameSite: "Strict" });
  expect(await page.evaluate(() => document.cookie)).toBe("");
});

test("sunucu oturumu kapattığında ekran kilitlenir, çıkış düğmesi oturumu siler", async ({ page, server }) => {
  const enter = async () => {
    await page.getByLabel("Parola", { exact: true }).fill(server.password);
    await page.keyboard.press("Enter");
    await expect(page.getByRole("navigation", { name: "Bölümler" })).toBeVisible();
  };
  await page.goto("/malzeme");
  await enter();
  await page.context().request.post(`${server.url}/api/auth/logout`, { headers: { "X-Requested-With": "igdir", Origin: server.url } });
  await expect(page.getByText("YETKİLİ PERSONEL ERİŞİMİ")).toBeVisible();
  await enter();
  await page.getByRole("button", { name: "Çıkış yap" }).click();
  await expect(page.getByText("YETKİLİ PERSONEL ERİŞİMİ")).toBeVisible();
  expect((await page.request.get("/api/system")).status()).toBe(401);
});

test("parola derlenmiş arayüz dosyalarında bulunmaz", () => {
  const root = resolve(import.meta.dirname, "../..");
  const dist = join(root, "frontend/dist");
  const files = readdirSync(dist, { recursive: true, withFileTypes: true }).filter((f) => f.isFile() && /\.(js|css|html|map)$/.test(f.name));
  const text = files.map((f) => readFileSync(join(f.parentPath, f.name), "utf8")).join("\n");
  expect(text).not.toContain("IGDIR_ADMIN_PASSWORD=");
  const env = join(root, ".env");
  const secret = existsSync(env) ? /^IGDIR_ADMIN_PASSWORD=(.+)$/m.exec(readFileSync(env, "utf8"))?.[1]?.trim() : undefined;
  if (secret) expect(text.includes(secret), "Parola arayüz dosyalarına sızmış").toBe(false);
});

test("art arda hatalı denemede giriş geçici olarak kilitlenir", async ({ page }) => {
  await page.goto("/");
  for (let i = 0; i < 6 && !(await page.getByText(/sn sonra|saniye sonra|kilit/i).count()); i++) {
    await page.getByLabel("Parola", { exact: true }).fill(`deneme-${i}`);
    await page.keyboard.press("Enter");
    await page.waitForTimeout(350);
  }
  await expect(page.getByText(/sn sonra|saniye sonra|kilit/i).first()).toBeVisible();
});
