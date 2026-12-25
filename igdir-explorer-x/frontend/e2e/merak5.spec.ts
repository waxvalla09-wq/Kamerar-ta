import { expect, fresh, test } from "./fixtures";

test.beforeEach(async ({ server }) => fresh(server.api));

test("görev yokken deneme değerlendirmesi ve ağırlıklar kararı yeniden hesaplar", async ({ page }) => {
  await page.goto("/merak5");
  await expect(page.getByText("Deneme değerlendirmesi", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: /Hedef .+:/ })).toBeVisible();
  await page.getByRole("radio", { name: "Tablo" }).click();
  await expect(page.getByRole("table").getByRole("row")).toHaveCount(6);
  await page.getByRole("radio", { name: "Grafik" }).click();
  await page.getByRole("slider", { name: "Kalan enerji" }).fill("1");
  await expect(page.getByText(/Üsse dönüş|Enerji yetersiz/).first()).toBeVisible();
  await expect(page.getByText("Deneme", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Başlangıç değerlerine dön" }).click();
  await expect(page.getByRole("heading", { name: /Hedef .+:/ })).toBeVisible();
});

test("görev kararları sıralanır, hafıza öğrenir ve silinir", async ({ page, server, rover }) => {
  test.setTimeout(150_000);
  await server.api.post("/api/rover/env", { data: { timescale: 8 } });
  expect((await server.api.post("/api/missions", { data: { name: "Karar denemesi", strategy: "merak5", profile: "dengeli", energy_budget_wh: 6, time_limit_s: 1200, risk_max: 0.25, reserve: 0.15 } })).ok()).toBe(true);
  await page.goto("/merak5");
  await expect.poll(() => rover().mission?.samples.length ?? 0, { timeout: 120_000 }).toBeGreaterThan(0);
  await expect(page.getByRole("list").getByRole("button", { name: /Hedef/ }).nth(1)).toBeVisible();
  await page.getByRole("list").getByRole("button", { name: /Hedef/ }).first().click();
  await expect(page.getByText(/^Karar 1:/)).toBeVisible();
  await server.api.post("/api/missions/current/abort");
  await page.getByRole("tab", { name: "Hafıza" }).click();
  await expect(page.getByText("Numune alındı").first()).toBeVisible();
  await page.getByRole("button", { name: "Hafızayı sil" }).click();
  await page.getByRole("dialog").getByRole("button", { name: /kaydı sil/ }).click();
  await expect(page.getByText("Hafıza boş")).toBeVisible();
});

test("kıyaslama dört stratejiyi aynı arazilerde çalıştırır", async ({ page }) => {
  test.setTimeout(150_000);
  await page.goto("/merak5");
  await page.getByRole("tab", { name: "Kıyaslama" }).click();
  await page.getByRole("slider", { name: "Arazi sayısı" }).fill("4");
  await page.getByRole("slider", { name: "Enerji bütçesi" }).fill("3");
  await page.getByRole("slider", { name: "Süre sınırı" }).fill("300");
  await page.getByRole("button", { name: "16 görevi simüle et" }).click();
  await expect(page.getByText("Simüle ediliyor")).toBeVisible();
  await expect(page.getByRole("table").getByRole("row")).toHaveCount(5, { timeout: 120_000 });
  await expect(page.getByText("4 arazi, 3,0 Wh, 5 dk")).toBeVisible({ timeout: 120_000 });
});
