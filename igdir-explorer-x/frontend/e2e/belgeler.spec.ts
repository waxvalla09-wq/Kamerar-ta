import { readFileSync } from "node:fs";
import type { Page } from "playwright/test";
import { expect, fresh, test, WEB } from "./fixtures";

const library = async (api: { get: (p: string) => Promise<{ json: () => Promise<{ groups: { items: { id: string; title: string; file: string }[] }[] }> }> }) => (await (await api.get("/api/documents")).json()).groups.flatMap((g) => g.items);

/** Düğmeye basınca inen dosyanın adı ve başlangıcı. Web sürümünde belgeyi tarayıcı üretir, ilki uzun sürer */
async function pdf(page: Page, press: () => Promise<void>) {
  const [file] = await Promise.all([page.waitForEvent("download", { timeout: WEB ? 90_000 : 15_000 }), press()]);
  return { name: file.suggestedFilename(), head: readFileSync(await file.path()).subarray(0, 4).toString() };
}

test("belgeler listelenir, okunur ve PDF olarak iner", async ({ page, server }) => {
  const items = await library(server.api);
  await page.goto("/belgeler");
  for (const d of items) await expect(page.getByRole("link", { name: d.title, exact: true })).toBeVisible();

  const doc = items.find((d) => d.id === "otr")!;
  expect(await pdf(page, () => page.getByRole("button", { name: `${doc.title}, PDF indir` }).click())).toEqual({ name: doc.file, head: "%PDF" });

  await page.getByRole("link", { name: doc.title, exact: true }).click();
  await expect(page).toHaveURL(/\?belge=otr$/);
  await expect(page.getByRole("heading", { level: 1, name: doc.title })).toBeVisible();
  // Bölüm listesi hem sayfayı kaydırır hem bulunulan yeri gösterir
  const nav = page.getByRole("navigation", { name: "Belgenin bölümleri" });
  await expect(nav.getByRole("button", { name: /Özet/ })).toHaveAttribute("aria-current", "true");
  await nav.getByRole("button", { name: /Riskler/ }).click();
  await expect(page.getByRole("heading", { name: /Riskler/ })).toBeInViewport();
  await expect(nav.getByRole("button", { name: /Riskler/ })).toHaveAttribute("aria-current", "true");
  expect(await pdf(page, () => page.getByRole("button", { name: "PDF indir", exact: true }).click())).toEqual({ name: doc.file, head: "%PDF" });
  await page.getByRole("link", { name: "Belgeler", exact: true }).last().click();
  await expect(page.getByRole("heading", { level: 1, name: "Belge ve rapor merkezi" })).toBeVisible();
});

test("her belge ekranda açılır", async ({ page, server }) => {
  test.setTimeout(90_000);
  for (const d of await library(server.api)) {
    await page.goto(`/belgeler?belge=${d.id}`);
    await expect(page.getByRole("heading", { level: 1, name: d.title })).toBeVisible();
    // Yatay taşma yok
    expect(await page.locator("#icerik").evaluate((e) => e.scrollWidth - e.clientWidth), d.id).toBeLessThanOrEqual(0);
  }
});

test("kapak bilgileri kaydedilir ve belgeye girer", async ({ page }) => {
  await page.goto("/belgeler");
  await page.getByRole("button", { name: "Kapak bilgileri" }).click();
  const box = page.getByRole("dialog");
  await box.getByLabel("Takım adı").fill("Deneme Takımı");
  await box.getByLabel("Okul ya da kurum").fill("Örnek Lisesi");
  await box.getByRole("button", { name: "Üye ekle" }).click();
  await box.getByLabel("1. üyenin adı").fill("Örnek Kişi");
  await box.getByLabel("1. üyenin görevi").fill("Mekanik");
  await box.getByRole("button", { name: "Üye ekle" }).click(); // adı boş bırakılan satır kaydedilmez
  await box.getByRole("button", { name: "Kaydet" }).click();
  await expect(box).toBeHidden();
  await expect(page.getByText("Kapakta: Deneme Takımı, Örnek Lisesi")).toBeVisible();
  await page.getByRole("link", { name: "Ön tasarım raporu", exact: true }).click();
  await expect(page.getByText("Deneme Takımı").first()).toBeVisible();
  await expect(page.getByRole("row", { name: /Örnek Kişi.*Mekanik/ })).toBeVisible();
});

test("sunum tuşlarla ve tıklamayla ilerler, Esc ile kapanır", async ({ page }) => {
  await page.goto("/belgeler?belge=sunum");
  const show = page.getByRole("dialog", { name: "Sunum" });
  const slides = page.getByRole("button", { name: /^\d+\. slayt/ });
  await expect(slides.first()).toBeVisible();
  const total = await slides.count();
  await page.getByRole("button", { name: "Sunumu başlat" }).click();
  await expect(show.getByText(`1 / ${total}`)).toBeVisible();
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Space");
  await expect(show.getByText(`3 / ${total}`).first()).toBeVisible();
  await page.keyboard.press("PageUp");
  await expect(show.getByText(`2 / ${total}`).first()).toBeVisible();
  const { width, height } = page.viewportSize()!;
  await page.mouse.click(width * 0.7, height * 0.5);
  await expect(show.getByText(`3 / ${total}`).first()).toBeVisible();
  await page.mouse.click(width * 0.1, height * 0.5);
  await expect(show.getByText(`2 / ${total}`).first()).toBeVisible();
  await page.keyboard.press("End");
  await expect(show.getByText(`${total} / ${total}`).first()).toBeVisible();
  await expect(show.getByRole("button", { name: "Sonraki slayt" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(show).toBeHidden();
  // Slayta tıklayınca sunum oradan başlar
  await page.getByRole("button", { name: /^4\. slayt/ }).click();
  await expect(show.getByText(`4 / ${total}`).first()).toBeVisible();
  await show.getByRole("button", { name: "Sunumu kapat" }).click();
  await expect(show).toBeHidden();
});

test("biten görevin raporu simülasyondan ve listeden açılır", async ({ page, server, rover }) => {
  test.setTimeout(60_000);
  await fresh(server.api);
  await server.api.post("/api/rover/env", { data: { timescale: 8 } });
  const id = (await (await server.api.post("/api/missions", { data: { name: "Rapor denemesi", energy_budget_wh: 8 } })).json()).id as string;
  await expect.poll(() => rover().mission?.distance ?? 0, { timeout: 30_000 }).toBeGreaterThan(2);
  await server.api.post("/api/missions/current/abort");
  await server.api.post("/api/rover/env", { data: { timescale: 1 } });
  await expect.poll(async () => (await server.api.get(`/api/missions/${id}/report`)).ok()).toBe(true);

  await page.goto("/belgeler");
  await page.getByRole("link", { name: "Rapor denemesi", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Görev raporu: Rapor denemesi" })).toBeVisible();
  await expect(page.getByText("Bu görev simülasyonda yürüdü.")).toBeVisible();
  const file = await pdf(page, () => page.getByRole("button", { name: "PDF indir", exact: true }).click());
  expect(file).toEqual({ name: `igdir-explorer-x-gorev-raporu-${id}.pdf`, head: "%PDF" });

  await page.goto("/simulasyon");
  await page.getByRole("tab", { name: "Geçmiş" }).click();
  await page.getByRole("button", { name: /Rapor denemesi/ }).click();
  await page.getByRole("link", { name: "Görev raporunu aç" }).last().click();
  await expect(page).toHaveURL(new RegExp(`/belgeler\\?gorev=${id}$`));
});

test.describe(() => {
  test.use({ ignore: /404/ });
  test("olmayan belge ve rapor hatayı söyler", async ({ page }) => {
    await page.goto("/belgeler?belge=yok");
    await expect(page.getByText("Böyle bir belge yok.")).toBeVisible();
    await page.goto("/belgeler?gorev=yok");
    await expect(page.getByText("Görev kaydı bulunamadı.")).toBeVisible();
  });
});
