import { readFileSync } from "node:fs";
import { expect, fresh, test } from "./fixtures";

test.beforeEach(async ({ page }) => {
  await page.goto("/laboratuvar");
  await expect(page.locator("canvas[data-engine]")).toBeVisible();
});

test("parça seçme, gizleme, yalnız gösterme ve bağlantılar", async ({ page }) => {
  await page.getByLabel("Parça ara").fill("lidar");
  await page.getByRole("button", { name: "LiDAR", exact: true }).click();
  await expect(page.getByRole("heading", { name: "LiDAR" })).toBeVisible();
  await expect(page.getByText("Slamtec RPLIDAR C1")).toBeVisible();
  await page.getByRole("button", { name: "Gizle", exact: true }).click();
  await expect(page.getByRole("button", { name: "Hepsini göster" })).toBeVisible();
  await page.getByRole("button", { name: "Hepsini göster" }).click();
  await page.getByRole("button", { name: "LiDAR", exact: true }).click();
  await page.getByRole("link", { name: "Uygun ürünleri gör" }).click();
  await expect(page).toHaveURL(/malzeme\?parca=lidar/);
  await page.goto("/laboratuvar?parca=motor");
  await expect(page.getByRole("heading", { name: /Redüktörlü motor/ })).toBeVisible();
});

test("görünümler, patlatılmış görünüm ve ölçüler", async ({ page }) => {
  for (const v of ["Ön", "Yan", "Arka", "Üst", "Perspektif"]) await page.getByRole("button", { name: v, exact: true }).click();
  await page.getByRole("slider", { name: "Patlatılmış görünüm" }).fill("0.8");
  await expect(page.getByText("%80")).toBeVisible();
  await page.getByRole("button", { name: "Ölçüleri göster" }).click();
  await expect(page.getByText(/720 mm/).first()).toBeVisible();
  await page.getByRole("button", { name: "Görünümü sıfırla" }).click();
  await expect(page.getByText("%0", { exact: true })).toBeVisible();
});

test("tezgâhta eklemler ve numune döngüsü", async ({ page }) => {
  await page.getByRole("tab", { name: "Hareket" }).click();
  await page.getByRole("button", { name: "Tekerleri döndür" }).click();
  await expect(page.getByRole("button", { name: "Tekerleri durdur" })).toBeVisible();
  await page.getByRole("slider", { name: "Omuz" }).fill("60");
  await expect(page.getByText("60°", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Numune döngüsü" }).click();
  await expect(page.getByRole("button", { name: "Döngü sürüyor" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Numune döngüsü" })).toBeEnabled({ timeout: 40_000 });
});

test("dijital ikiz kipinde komut simülasyona gider", async ({ page, server, rover }) => {
  await fresh(server.api);
  await page.getByRole("radio", { name: "Dijital ikiz" }).click();
  await page.getByRole("tab", { name: "Hareket" }).click();
  await page.getByRole("button", { name: "Hazır", exact: true }).click();
  await expect.poll(() => rover().arm!.q[1], { timeout: 30_000 }).toBeCloseTo(24, 0);
  await page.getByRole("slider", { name: "Dönüş", exact: true }).fill("40");
  await expect.poll(() => rover().mast!.pan, { timeout: 30_000 }).toBeCloseTo(40, 0);
});

test("model GLB olarak iner ve geri yüklenir", async ({ page }) => {
  await page.getByRole("tab", { name: "Görünüm" }).click();
  const [file] = await Promise.all([page.waitForEvent("download", { timeout: 60_000 }), page.getByRole("button", { name: "GLB indir" }).click()]);
  const path = await file.path();
  const glb = readFileSync(path);
  expect(glb.subarray(0, 4).toString()).toBe("glTF");
  expect(glb.length).toBeLessThan(30e6);
  await page.locator("input[type=file]").setInputFiles({ name: "rover.glb", mimeType: "model/gltf-binary", buffer: glb });
  await expect(page.getByRole("button", { name: "Rover modeline dön" })).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Rover modeline dön" }).click();
  await page.locator("input[type=file]").setInputFiles({ name: "bozuk.glb", mimeType: "model/gltf-binary", buffer: Buffer.from("bozuk") });
  await expect(page.getByText(/Dosya okunamadı/)).toBeVisible();
  const [png] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Görüntü kaydet" }).click()]);
  expect(png.suggestedFilename()).toBe("rover-goruntu.png");
});
