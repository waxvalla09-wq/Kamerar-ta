import type { Page } from "playwright/test";
import { expect, test } from "./fixtures";

interface State {
  tier: string;
  prefs: { budget: number | null; usd_rate: number | null };
  totals: { total: number; count: number };
  lines: { item: string; option: string; offer: string | null; qty: number; included: boolean; source: string | null; unit_price: number | null }[];
  purchases: Record<string, { status: string; paid: number | null; note: string }>;
}

test.beforeEach(async ({ server, page }) => {
  for (const t of ["ekonomik", "orta", "gelismis"]) await server.api.delete(`/api/materials/lines?tier=${t}`);
  await server.api.put("/api/materials/prefs", { data: { tier: "orta", budget: null, usd_rate: null } });
  await page.goto("/malzeme");
  await expect(page.getByRole("heading", { name: "Malzeme ve satın alma" })).toBeVisible();
});

const row = (page: Page, item: string) => page.getByRole("listitem").filter({ has: page.getByRole("checkbox", { name: `${item} listede` }) });
/** Ayrıntı paneli. Adıyla aranır: tıklamadan sonra panel bir an önceki kalemi gösterebilir */
const detail = (page: Page, item: string) => page.getByRole("complementary", { name: `${item} ayrıntıları` });

test("üç yapılandırma arasında geçiş toplamı ve listeyi değiştirir", async ({ page, server }) => {
  const state = async () => (await (await server.api.get("/api/materials")).json()) as State;
  const before = (await state()).totals;
  await page.getByRole("radio", { name: /^Ekonomik/ }).click();
  await expect(page.getByRole("radio", { name: /^Ekonomik/ })).toHaveAttribute("aria-checked", "true");
  await expect.poll(async () => (await state()).tier).toBe("ekonomik");
  expect((await state()).totals.total).toBeLessThan(before.total);
  await page.getByRole("button", { name: "Yapılandırma farkları" }).click();
  await expect(page.getByRole("dialog")).toContainText("Jetson");
});

test("kalem çıkarma, adet, alternatif, satıcı ve elle fiyat toplamı günceller", async ({ page, server }) => {
  const state = async () => (await (await server.api.get("/api/materials")).json()) as State;
  const line = async (id: string) => (await state()).lines.find((l) => l.item === id)!;
  const t0 = (await state()).totals.total;
  const motor = row(page, "Redüktörlü motor, enkoderli");

  await motor.getByRole("checkbox").click();
  await expect.poll(async () => (await line("motor")).included).toBe(false);
  expect((await state()).totals.total).toBeLessThan(t0);
  await page.getByRole("button", { name: /değişikliği geri al/ }).click();
  await expect.poll(async () => (await state()).totals.total).toBe(t0);

  await motor.getByRole("button", { name: "Artır" }).click();
  await expect.poll(async () => (await line("motor")).qty).toBe(7);
  // Hızlı tıklamaların hepsi sayılır, sunucunun yanıtı beklenmez
  await motor.getByRole("button", { name: "Artır" }).click({ clickCount: 3, delay: 5 });
  await motor.getByRole("button", { name: "Azalt" }).click();
  await expect(motor.getByRole("textbox", { name: "Adet" })).toHaveValue("9");
  await expect.poll(async () => (await line("motor")).qty).toBe(9);
  await motor.getByRole("textbox", { name: "Adet" }).fill("8");
  await motor.getByRole("textbox", { name: "Adet" }).press("Enter");
  await expect.poll(async () => (await line("motor")).qty).toBe(8);
  await expect(page.getByText("Motor torku", { exact: false }).first()).toBeVisible();

  await motor.getByRole("button", { name: /Pololu 37D/ }).click();
  const panel = detail(page, "Redüktörlü motor, enkoderli");
  await expect(panel.getByRole("heading", { name: "Pololu 37D 100:1, 12 V" })).toBeVisible();
  await panel.getByRole("button", { name: "Fiyatı elle gir" }).first().click();
  await panel.getByLabel("Birim fiyat, KDV dahil TL").fill("2.500,50");
  await panel.getByRole("button", { name: "Kaydet" }).click();
  await expect.poll(async () => (await line("motor")).unit_price).toBe(2500.5);
  expect((await line("motor")).source).toBe("manuel");
  await expect(motor).toContainText("20.004");

  await panel.getByRole("listitem").filter({ hasText: "JGB37-520" }).getByRole("button", { name: "Bunu kullan" }).click();
  await expect.poll(async () => (await line("motor")).option).toBe("jgb37-60");
  await expect(panel.getByText("Tork değeri belgelenmemiş", { exact: false })).toBeVisible();
  await panel.getByRole("button", { name: "Öneriye dön" }).click();
  await expect.poll(async () => (await line("motor")).option).toBe("pololu-37d-100");

  await row(page, "Taban, bilek ve tutucu servosu").getByRole("button", { name: /DS3225/ }).click();
  const servo = await line("servo_orta");
  const sellers = detail(page, "Taban, bilek ve tutucu servosu").getByRole("radiogroup", { name: "Satıcı" });
  await sellers.getByRole("radio", { checked: false }).first().click();
  await expect.poll(async () => (await line("servo_orta")).offer).not.toBe(servo.offer);
  expect((await line("servo_orta")).unit_price).not.toBe(servo.unit_price);
});

test("bütçe, dolar kuru ve satın alma durumu kaydedilir", async ({ page, server }) => {
  const state = async () => (await (await server.api.get("/api/materials")).json()) as State;
  await page.getByLabel("Bütçe, TL").fill("50.000");
  await page.getByLabel("Bütçe, TL").press("Enter");
  await expect(page.getByText(/Liste bütçeyi .* aşıyor/)).toBeVisible();
  await page.getByLabel("Bir ABD doları kaç TL").fill("42,5");
  await page.getByLabel("Bir ABD doları kaç TL").press("Enter");
  await expect.poll(async () => (await state()).prefs).toMatchObject({ budget: 50000, usd_rate: 42.5 });

  await row(page, "LiDAR").getByRole("button", { name: /RPLIDAR/ }).click();
  const panel = detail(page, "LiDAR");
  await panel.getByRole("radio", { name: "Sipariş verildi" }).click();
  await panel.getByLabel("Ödenen toplam tutar").fill("4.595,00");
  await panel.getByLabel("Satın alma notu").fill("Kargo 3 gün");
  await panel.getByLabel("Satın alma notu").blur();
  await expect.poll(async () => (await state()).purchases.lidar).toMatchObject({ status: "siparis", paid: 4595, note: "Kargo 3 gün" });
  await expect(row(page, "LiDAR").getByLabel("Sipariş verildi")).toBeVisible();
  await page.getByRole("radio", { name: "Alınacaklar" }).click();
  await expect(row(page, "LiDAR")).toHaveCount(0);
  await page.reload();
  await expect(page.getByLabel("Bütçe, TL")).toHaveValue("50.000");
});

test("arama, süzgeçler ve parça bağlantısı", async ({ page, server }) => {
  const { items } = (await (await server.api.get("/api/materials/catalog")).json()) as { items: { category: string; parts: string[] }[] };
  const rows = page.getByRole("checkbox", { name: / listede$/ });
  await page.getByLabel("Katalogda ara").fill("vnh5019");
  await expect(rows).toHaveCount(1);
  await page.getByLabel("Katalogda ara").fill("böyle bir ürün yok");
  await expect(page.getByText("Eşleşen kalem yok")).toBeVisible();
  await page.getByRole("button", { name: "Bütün kataloğu göster" }).click();
  await expect(rows).toHaveCount(items.length);
  await page.getByRole("button", { name: /Robotik kol/ }).click();
  await expect(page).toHaveURL(/kategori=E/);
  await expect(rows).toHaveCount(items.filter((i) => i.category === "E").length);
  await page.goto("/malzeme?parca=lidar");
  await expect(rows).toHaveCount(items.filter((i) => i.parts.includes("lidar")).length);
  await page.getByRole("button", { name: "Parça süzgecini kaldır" }).click();
  await expect.poll(() => rows.count()).toBeGreaterThan(40);
});

test("liste Excel için indirilir, fiyat denetimi kapalıyken düğme bunu söyler", async ({ page }) => {
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Excel için indir" }).click()]);
  expect(file.suggestedFilename()).toBe("malzeme-listesi-orta.csv");
  const check = page.getByRole("button", { name: "Fiyatları doğrula" }).first();
  await expect(check).toBeDisabled();
  await expect(check).toHaveAttribute("title", "Sunucu ayarlarında kapalı");
});

test("yavaş bilgisayarda tıklanan kalem hemen açılır", async ({ page }) => {
  // Telemetri akarken ertelenen çizim hep baştan başlıyordu. Panel 5 saniye eski kalemde kalıyor, işaretler yanlış ürüne gidiyordu.
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 8 });
  for (const [item, product] of [["LiDAR", /RPLIDAR/], ["Redüktörlü motor, enkoderli", /Pololu 37D/], ["Ana bilgisayar", /Raspberry Pi 5/]] as const) {
    await row(page, item).getByRole("button", { name: product }).click();
    await expect(detail(page, item)).toBeVisible({ timeout: 3000 });
  }
  await cdp.detach();
});

test("telefonda ayrıntı ayrı bir panelde açılıp kapanır", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const panel = page.getByRole("complementary");
  await expect(panel).toBeHidden();
  await row(page, "LiDAR").getByRole("button", { name: /RPLIDAR/ }).click();
  await expect(panel).toBeVisible();
  await panel.getByRole("button", { name: "Ayrıntıyı kapat" }).click();
  await expect(panel).toBeHidden();
  const overflow = await page.evaluate(() => document.querySelector("main")!.scrollWidth - document.querySelector("main")!.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});
