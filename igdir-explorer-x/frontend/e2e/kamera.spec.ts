import type { Page } from "playwright/test";
import { expect, fresh, test, WEB } from "./fixtures";

const feed = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

test.beforeEach(async ({ server, page }) => {
  await fresh(server.api);
  await page.goto("/kamera");
  await expect(page.getByRole("img", { name: "Ön kamera görüntüsü" })).toBeVisible();
});

test("ön kamera: görüş açısı, çözünürlük, algılama ve fotoğraf", async ({ page }) => {
  await expect(page.getByText("SIMULATION", { exact: true }).first()).toBeVisible();
  await page.getByRole("slider", { name: "Görüş açısı (yatay)" }).fill("70");
  await expect(page.getByText("70°").first()).toBeVisible();
  await page.getByLabel("Çözünürlük").selectOption({ index: 0 });
  await expect(page.getByRole("listitem").filter({ hasText: /Kaya|Numune/ }).first()).toBeVisible({ timeout: 30_000 });
  const [photo] = await Promise.all([page.waitForEvent("download", { timeout: 30_000 }), page.getByRole("button", { name: "Fotoğraf çek" }).click()]);
  expect(photo.suggestedFilename()).toMatch(/^front-.*\.png$/);

  await page.getByRole("radio", { name: "OpenCV" }).click();
  await expect(page.getByText(/\d+ ms/).first()).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Algılayıcının başarımı" }).click();
  await expect(page.getByRole("dialog")).toContainText("Gerçek kamerada ölçülmedi");
  await expect(page.getByRole("dialog").getByRole("row")).toHaveCount(3);
});

test("panoramik kamera: düğme, klavye, sürükleme, otomatik tarama", async ({ page, rover }) => {
  await feed(page, "Panoramik kamera").click();
  await page.getByRole("button", { name: "Öne bak" }).click();
  await expect.poll(() => Math.abs(rover().mast!.pan!)).toBeLessThan(1);
  await page.getByRole("button", { name: "Sola bak" }).click();
  await expect.poll(() => rover().mast!.pan).toBeCloseTo(10, 0);
  const view = page.getByLabel(/Panoramik görüntü\. Döndürmek/);
  await view.focus();
  await page.keyboard.press("ArrowLeft");
  await expect.poll(() => rover().mast!.pan).toBeCloseTo(16, 0);
  const box = (await view.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 220, box.y + box.height / 2, { steps: 6 });
  await page.mouse.up();
  await expect.poll(() => rover().mast!.pan!).toBeGreaterThan(22);
  await page.getByRole("button", { name: "Otomatik tara" }).click();
  await expect.poll(() => rover().mast!.auto).toBe(true);
});

test("360° panorama üretilir ve indirilebilir", async ({ page }) => {
  await feed(page, "Panoramik kamera").click();
  // Yarıda kapatılan çizim durur, pencere kendiliğinden geri açılmaz
  const start = page.getByRole("button", { name: "360° panorama" });
  await start.click();
  await expect(page.getByRole("dialog", { name: "360° panorama" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.waitForTimeout(2500);
  await expect(page.getByRole("dialog")).toHaveCount(0);

  await start.click();
  await expect(page.getByAltText(/360 derecelik/)).toBeVisible({ timeout: 60_000 });
  const size = await page.getByAltText(/360 derecelik/).evaluate((i: HTMLImageElement) => [i.naturalWidth, i.naturalHeight]);
  expect(size[0] / size[1]).toBeGreaterThan(3);
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("dialog").getByRole("link", { name: "İndir" }).click()]);
  expect(file.suggestedFilename()).toMatch(/^panorama-.*\.jpg$/);
});

test("kol kamerası hazır pozlarla numune alanına iner", async ({ page, rover }) => {
  await feed(page, "Kol kamerası").click();
  await page.getByRole("button", { name: "İnceleme" }).click();
  await expect.poll(() => rover().arm!.busy, { timeout: 30_000 }).toBe(false);
  await expect.poll(() => rover().arm!.tip![2], { timeout: 30_000 }).toBeLessThan(0.45);
  await expect(page.getByText(/Kol ucu: önde/)).toBeVisible();
});

test("tarayıcı kamerası simülasyondan ayrı etiketlenir, OpenCV aynı görüntüde çalışır", async ({ page }) => {
  await page.getByLabel("Kaynak").selectOption("browser");
  await expect(page.getByText("GERÇEK KAMERA").first()).toBeVisible();
  await expect(page.getByText(WEB ? /Görüntü bu cihazdan çıkmaz/ : /OpenCV algılama açıkken/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Kaya", exact: true })).toBeVisible();
  await page.getByRole("radio", { name: "OpenCV" }).click();
  await expect(page.getByText(/\d+ ms/).first()).toBeVisible({ timeout: 30_000 });
  await page.getByLabel("Kaynak").selectOption("sim");
  await expect(page.getByText("GERÇEK KAMERA")).toHaveCount(0);
});

test("video kaydı indirilir", async ({ page }) => {
  await expect.poll(() => page.locator("canvas[role=img]").evaluate((c: HTMLCanvasElement) => c.width), { timeout: 30_000 }).toBeGreaterThan(400);
  await page.getByRole("button", { name: "Video kaydet" }).click();
  await expect(page.getByRole("status", { name: "Kayıt sürüyor" })).toBeVisible();
  await page.waitForTimeout(2500);
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Kaydı bitir ve indir" }).click()]);
  expect(file.suggestedFilename()).toMatch(/\.(webm|mp4)$/);
});
