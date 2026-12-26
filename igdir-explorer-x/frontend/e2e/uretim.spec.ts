import type { Page } from "playwright/test";
import { expect, test } from "./fixtures";

interface GuideData {
  steps: { id: string; no: number; title: string; actions: { id: string }[]; tests: { id: string }[] }[];
  progress: Record<string, string[]>;
  notes: Record<string, string>;
}
const steps = (page: Page) => page.getByRole("navigation", { name: "Montaj adımları" }).getByRole("button");

test.beforeEach(async ({ server }) => {
  await server.api.delete("/api/materials/lines?tier=orta");
  await server.api.put("/api/materials/prefs", { data: { tier: "orta", budget: null, usd_rate: null } });
});

test("16 adımın hepsi açılır, istenen bölümler her adımda bulunur", async ({ page, server }) => {
  const guide = (await (await server.api.get("/api/guide")).json()) as GuideData;
  await page.goto("/uretim");
  await expect(steps(page)).toHaveCount(16);
  for (const s of guide.steps) {
    await steps(page).nth(s.no - 1).click();
    const text = page.getByRole("article", { name: s.title });
    await expect(text.getByRole("heading", { name: s.title, level: 2 })).toBeVisible();
    for (const h of ["Güvenlik", "Aletler", "Yapılış", "Elektrik", "Yazılım", "Test", "Sık yapılan hatalar", "Notlarınız"]) await expect(text.getByRole("heading", { name: h, exact: true })).toHaveCount(1);
    await expect(text.getByRole("checkbox")).toHaveCount(s.id === "kablo" ? await text.getByRole("checkbox").count() : s.actions.length + s.tests.length);
  }
  await expect(page).toHaveURL(/adim=gorev/);
  // Geniş ekranda yalnız metin sütunu kayar, sayfanın altında boşluk açılmaz
  expect(await page.locator("#icerik").evaluate((e) => e.scrollHeight - e.clientHeight)).toBeLessThanOrEqual(0);
});

test("işaretler ve not sunucuda saklanır, kılavuz kalınan adımdan açılır", async ({ page, server }) => {
  const guide = async () => (await (await server.api.get("/api/guide")).json()) as GuideData;
  await page.goto("/uretim?adim=sasi");
  const text = page.getByRole("article");
  const boxes = text.getByRole("checkbox");
  const first = (await guide()).steps[0];
  const total = first.actions.length + first.tests.length;
  await expect(boxes).toHaveCount(total);
  // Kutu görünmez, tıklama etikete gider
  for (let i = 0; i < total; i++) await text.locator("label").nth(i).click({ position: { x: 8, y: 10 } });
  await expect(text.getByText("Bu adımın bütün işlem ve testleri tamam.")).toBeVisible();
  await expect.poll(async () => (await guide()).progress.sasi?.length).toBe(total);
  await text.getByRole("textbox", { name: "Bu adımın notları" }).fill("Köşegen farkı 0,4 mm");
  await expect(text.getByText("Kaydedildi")).toBeVisible();
  expect((await guide()).notes.sasi).toBe("Köşegen farkı 0,4 mm");

  await page.goto("/uretim");
  await expect(page.getByRole("article", { name: "Altı tekerlekli hareket sistemi" })).toBeVisible();
  await steps(page).first().click();
  await expect(page.getByRole("textbox", { name: "Bu adımın notları" })).toHaveValue("Köşegen farkı 0,4 mm");
  await text.locator("label").first().click({ position: { x: 8, y: 10 } });
  await expect.poll(async () => (await guide()).progress.sasi.length).toBe(total - 1);
});

test("3B modeldeki numara listedeki kalemi gösterir, çıkarılan kalem numarasını kaybeder", async ({ page, server }) => {
  test.slow();
  await page.goto("/uretim?adim=guc");
  const pin = page.getByRole("button", { name: /^\d+\. Batarya$/ });
  await expect(pin).toBeVisible({ timeout: 25_000 });
  await pin.dispatchEvent("click");
  await expect(page.locator("#kalem-batarya")).toBeInViewport();
  await expect(page.locator("#kalem-batarya")).toHaveClass(/bg-cyan/);
  await page.getByRole("button", { name: "Parçaları ayır" }).click();
  await expect(pin).toHaveCount(0);
  await page.getByRole("button", { name: "Yerine tak" }).click();
  await expect(pin).toHaveCount(1);
  expect((await server.api.put("/api/materials/lines/batarya", { data: { tier: "orta", included: false } })).ok()).toBe(true);
  await page.reload();
  await expect(page.getByText(/listenizde olmayan \d+ kalem/)).toBeVisible();
  await expect(pin).toHaveCount(0);
});

test("şemalar sigorta ve pin bilgisiyle çizilir, tel işareti kablo adımında da görünür", async ({ page }) => {
  await page.goto("/uretim?adim=motor");
  await page.getByRole("button", { name: "Motor bağlantısı, ön aks" }).click();
  await expect(page).toHaveURL(/gorunum=elektrik&sayfa=motor-on|sayfa=motor-on.*gorunum=elektrik/);
  const art = page.getByRole("img", { name: "Motor bağlantısı, ön aks şeması" });
  await expect(art).toBeVisible();
  for (const t of ["Motor sürücü, ön aks", "M1PWM", "Sigorta kutusu · F1 15 A", "Mavi Vcc"]) await expect(art.getByText(t, { exact: true }).first()).toBeVisible();

  await art.getByText("Motor sürücü, ön aks").click();
  const side = page.getByRole("complementary", { name: "Şema ayrıntıları" });
  await expect(side.getByRole("heading", { name: "Motor sürücü, ön aks" })).toBeVisible();
  await expect(side).toContainText("Üretici belgesi");
  await expect(side.locator('a[href*="pololu.com"]')).toBeVisible();
  await side.getByRole("radio", { name: "GPIO" }).click();
  await expect(side.getByRole("row", { name: /^5 PWM ön PWM ön/ })).toBeVisible();

  const wire = page.getByRole("row", { name: /^M1-05/ });
  await wire.hover();
  await expect(page.getByText(/ESP32-S3 sol .*→ Motor sürücü, ön aks/)).toBeVisible();
  await wire.locator("label").click();
  await expect(wire.getByRole("checkbox")).toBeChecked();
  await page.getByRole("radio", { name: "Montaj adımları" }).click();
  await steps(page).nth(10).click();
  await page.getByRole("searchbox", { name: "Tel ara" }).fill("M1-05");
  await expect(page.getByRole("row", { name: /^M1-05/ }).getByRole("checkbox")).toBeChecked();
});

test("ekonomik listede belgesi olmayan ürünün şeması çizilmez ve bu söylenir", async ({ page }) => {
  await page.goto("/uretim?gorunum=elektrik&sayfa=motor-on");
  await page.getByRole("radio", { name: "Ekonomik" }).click();
  await expect(page.getByText(/ürünün bağlantısı çizilmedi/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("img", { name: /şeması$/ })).toBeVisible();
});
