import { expect, fresh, test } from "./fixtures";

test("modül sanal ortamda denenir, sonuç yenilenince kalır", async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto("/yazilim?modul=kol");
  const tile = page.getByRole("button", { name: /^Robot kol/ });
  await expect(tile).toHaveAttribute("aria-pressed", "true");
  await expect(tile).toContainText("Denenmedi");
  await expect(page.getByText("Bu modül bu bilgisayarda henüz denenmedi.")).toBeVisible();
  await page.getByRole("button", { name: "Dene", exact: true }).click();
  await expect(tile).toContainText(/Geçti \d+\/\d+/, { timeout: 60_000 });
  const table = page.getByRole("table").first();
  await expect(table.getByRole("img", { name: "Kaldı" })).toHaveCount(0);
  await expect(table.getByText("Ters ve ileri kinematik arasındaki en büyük fark")).toBeVisible();
  await page.reload();
  await expect(tile).toContainText(/Geçti \d+\/\d+/);
  await expect(page.getByRole("button", { name: "Yeniden dene" })).toBeVisible();

  await page.getByRole("tab", { name: "Nasıl çalışır" }).click();
  await page.getByRole("button", { name: "MERAK-5", exact: true }).first().click();
  await expect(page.getByRole("heading", { name: "MERAK-5", exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Kurulum" }).click();
  await expect(page.getByRole("heading", { name: "Bağımlılıklar" })).toBeVisible();
});

test("sıradaki denemeler durdurulabilir", async ({ page }) => {
  await page.goto("/yazilim?modul=python");
  await page.getByRole("button", { name: "Hepsini dene" }).click();
  await expect(page.getByText(/^\d+ deneme kaldı$/)).toBeVisible();
  await expect(page.getByText(/^Sırada, önünde \d+ deneme var$/)).toBeVisible();
  await page.getByRole("button", { name: "Hepsini durdur" }).click();
  await expect(page.getByText(/^10 modül: /)).toBeVisible({ timeout: 15_000 });
});

test("taslak projeye yazılmadan denenir ve geri alınır", async ({ page, server }) => {
  test.setTimeout(90_000);
  const read = async () => (await (await server.api.get("/api/software/source?path=backend/igdir/core/arm.py")).json()).code as string;
  const before = await read();
  await page.goto("/yazilim?modul=kol&gorunum=kaynak");
  await page.getByRole("list", { name: "Kaynak dosyalar" }).getByRole("button", { name: "core/arm.py" }).click();
  const editor = page.getByRole("textbox", { name: "arm.py" });
  await expect(editor).toContainText("import");
  await editor.press("Control+End");
  await editor.pressSequentially("def inverse(*a, **k): raise Unreachable('taslak')");
  await expect(page.getByText("Taslak", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Taslakla dene" }).click();
  const result = page.getByRole("region", { name: "Taslak denemesi" });
  await expect(result.getByText("Taslağın sonucu (core/arm.py)")).toBeVisible({ timeout: 60_000 });
  await expect(result.getByText("Değişiklik sınanmadı")).toHaveCount(0);
  await expect(result.getByRole("img", { name: "Kaldı" }).or(result.getByLabel("Kaldı")).first()).toBeVisible();
  expect(await read()).toBe(before);
  // Taslak tarayıcıda kalır, aslına dönünce silinir
  await page.reload();
  await page.getByRole("list", { name: "Kaynak dosyalar" }).getByRole("button", { name: "core/arm.py" }).click();
  await expect(editor).toContainText("import");
  await page.getByRole("button", { name: "Aslına dön" }).click();
  await expect(page.getByText("Taslak", { exact: true })).toHaveCount(0);
});

test("örnek betik çalışır, yeni betik kaydedilir, hata satırı gösterilir", async ({ page, server }) => {
  test.setTimeout(90_000);
  await fresh(server.api);
  await page.goto("/yazilim?bolum=betik");
  const log = page.getByRole("log", { name: "Betiğin çıktısı" });
  await page.getByText("En hızlı", { exact: true }).click();
  await page.getByRole("button", { name: /^Engelden kaç/ }).click();
  await page.getByRole("button", { name: "Çalıştır" }).click();
  await expect(log.getByText(/^Bitti: /)).toBeVisible({ timeout: 60_000 });
  await page.getByRole("tab", { name: "Grafikler (1)" }).click();
  await expect(page.getByRole("img", { name: /^Öndeki boşluk/ })).toBeVisible();

  await page.getByRole("button", { name: "Yeni betik" }).click();
  const editor = page.getByRole("textbox", { name: "Betik", exact: true });
  await editor.press("Control+End");
  await editor.pressSequentially("rover.poze()");
  await page.getByRole("button", { name: "Çalıştır" }).click();
  await expect(log.getByText(/rover\.poze diye bir komut yok\. rover\.pose mi demek istediniz\?/)).toBeVisible({ timeout: 30_000 });
  await log.getByRole("button", { name: "5. satır" }).click();
  await expect(page.locator(".cm-error-line")).toContainText("rover.poze()");

  await page.getByLabel("Betiğin adı").fill("Deneme betiği");
  await page.getByRole("button", { name: "Kaydet", exact: true }).click();
  await expect(page.getByText("Betik kaydedildi.")).toBeVisible();
  await page.reload();
  const saved = page.getByRole("button", { name: /^Deneme betiği \d/ });
  await expect(saved).toBeVisible();
  await expect(editor).toContainText("rover.poze()");

  // Kaydedilmemiş değişiklik sorulmadan atılmaz
  await editor.press("Control+End");
  await editor.pressSequentially("#");
  await page.getByRole("button", { name: /^Kare çiz/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Kaydetmeden aç" }).click();
  await expect(editor).toContainText("for side in range(4)");
  await page.getByRole("button", { name: "Deneme betiği betiğini sil" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Sil" }).click();
  await expect(saved).toHaveCount(0);
});

test("süren betik durdurulur, rover'a komut gitmez", async ({ page, server, rover }) => {
  await fresh(server.api);
  const start = rover().pose!;
  await page.goto("/yazilim?bolum=betik");
  await page.getByRole("button", { name: /^Kare çiz/ }).click();
  await page.getByText("5×", { exact: true }).click();
  await page.getByRole("button", { name: "Çalıştır" }).click();
  const log = page.getByRole("log", { name: "Betiğin çıktısı" });
  await expect(log.getByText(/^1\. kenar: /)).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Durdur", exact: true }).click();
  await expect(log.getByText("Betik durduruldu.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Çalıştır" })).toBeVisible();
  const now = rover().pose!;
  expect(Math.hypot(now.x - start.x, now.y - start.y)).toBeLessThan(0.02);
});
