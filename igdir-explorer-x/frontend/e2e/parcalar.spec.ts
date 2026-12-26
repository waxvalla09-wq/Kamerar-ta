import { readFileSync } from "node:fs";
import type { Page } from "playwright/test";
import type { PrintsState } from "../src/prints/data";
import { expect, test } from "./fixtures";
import type { Server } from "./fixtures";

const state = async (server: Server) => (await (await server.api.get("/api/prints")).json()) as PrintsState;
const list = (page: Page) => page.getByRole("navigation", { name: "Baskı listesi" });
const open = async (page: Page, query = "") => {
  await page.goto(`/uretim/parcalar${query}`);
  await expect(page.getByRole("heading", { name: "Baskı parçaları", level: 1 })).toBeVisible({ timeout: 30_000 });
};
const get = async (page: Page, press: () => Promise<void>) => {
  const [file] = await Promise.all([page.waitForEvent("download", { timeout: 30_000 }), press()]);
  return { name: file.suggestedFilename(), data: readFileSync(await file.path()) };
};

test.beforeEach(async ({ server }) => {
  await server.api.delete("/api/materials/lines?tier=orta");
  await server.api.put("/api/materials/prefs", { data: { tier: "orta", budget: null, usd_rate: null } });
  const changed = (await state(server)).groups.flatMap((g) => g.dims).filter((d) => d.status === "elle");
  if (changed.length) await server.api.put("/api/prints/dims", { data: { values: Object.fromEntries(changed.map((d) => [d.id, null])) } });
});

test("bütün kalemler listelenir, seçilen parçanın STL, 3MF ve ZIP dosyası iner", async ({ page, server }) => {
  const s = await state(server);
  await open(page);
  await expect(page.getByText(`${s.totals.files} dosya, ${s.totals.copies} parça.`)).toBeVisible();
  for (const e of s.entries) await expect(list(page).getByRole("button", { name: e.name, exact: false }).first()).toBeVisible();

  const jant = s.entries.find((e) => e.id === "jant")!;
  const hub = jant.pieces.find((p) => p.id === "gobek")!;
  await list(page).getByRole("button", { name: jant.name }).first().click();
  await list(page).getByRole("button", { name: hub.name }).click();
  await expect(page).toHaveURL(/kalem=jant&parca=gobek/);
  await expect(page.getByRole("heading", { name: hub.name, level: 2 })).toBeVisible();
  await expect(page.getByText(`${hub.size.map((v) => Math.round(v)).join(" x ")} mm`).first()).toBeVisible();

  const stl = await get(page, () => page.getByRole("button", { name: "STL indir" }).click());
  expect(stl.name).toBe("02-jant-gobek-6adet.stl");
  expect(stl.data.length).toBe(84 + 50 * stl.data.readUInt32LE(80));
  const mf = await get(page, () => page.getByRole("button", { name: "3MF indir" }).click());
  expect([mf.name, mf.data.toString("latin1", 0, 2)]).toEqual(["02-jant-gobek-6adet.3mf", "PK"]);
  const zip = await get(page, () => page.getByRole("button", { name: "Kalemin hepsi" }).click());
  expect(zip.data.toString("latin1", 0, 2)).toBe("PK");
  for (const p of jant.pieces.filter((q) => q.needed)) expect(zip.data.includes(`02-jant-${p.id}-${p.qty}adet.stl`)).toBe(true);
  const all = await get(page, () => page.getByRole("button", { name: "Hepsini indir" }).click());
  expect(all.data.includes("BENI-OKU.txt")).toBe(true);
  await expect(page.getByText("Bütün dosyalar indirildi.")).toBeVisible();
});

test("ölçü değişince parça yeniden üretilir, sınır dışı değer kabul edilmez, başlangıca dönülür", async ({ page, server }) => {
  const before = await state(server);
  const dim = before.groups.flatMap((g) => g.dims).find((d) => d.id === "motor_cap")!;
  await open(page, "?gorunum=olculer");
  const field = page.getByRole("textbox", { name: dim.name });
  await field.fill("36,6");
  await field.press("Enter");
  await expect(page.getByRole("button", { name: `${dim.name}: başlangıç değerine dön` })).toBeVisible();
  await expect(page.getByText("Elle girilenler (1)")).toBeVisible();
  const after = await state(server);
  expect(after.groups.flatMap((g) => g.dims).find((d) => d.id === "motor_cap")).toMatchObject({ value: 36.6, status: "elle", start: dim.value });
  expect(after.revision).not.toBe(before.revision);

  await field.fill("900");
  await field.press("Enter");
  await expect(page.getByText(/arasında olmalı/)).toBeVisible();
  await expect(field).toHaveValue("36,6");

  // Parça ayrıntısı aynı ölçüyü gösterir, süre artık hacimden tahmindir
  await page.goto("/uretim/parcalar?kalem=motor_yuvasi_on");
  await expect(page.getByRole("textbox", { name: dim.name })).toHaveValue("36,6");
  await expect(page.getByText("Filaman ve süre hacimden tahmin edildi.")).toBeVisible();
  await page.getByRole("button", { name: `${dim.name}: başlangıç değerine dön` }).click();
  await expect(page.getByText(/sonucudur\. Süre yazıcınıza göre değişir\./)).toBeVisible();
  expect((await state(server)).revision).toBe(before.revision);
});

test("montaj görünümünde parça seçilir, denetim çakışma olmadığını yazar", async ({ page }) => {
  test.slow();
  await open(page, "?kalem=panel_yan&yer=montaj");
  const view = page.getByRole("region", { name: "3B görünüm" });
  await expect(view.getByText("Montaj kuruluyor")).toHaveCount(0, { timeout: 60_000 });
  await expect(view.getByText(/Başka bir parçaya tıklayıp/)).toBeVisible();
  const box = (await view.boundingBox())!;
  // Kadrajın ortasının biraz altında ön teker vardır. Çizim yazılımla yapıldığı için sahne geç gelebilir
  await expect(async () => {
    await page.mouse.click(box.x + box.width * 0.55, box.y + box.height * 0.55);
    await expect(page).toHaveURL(/kalem=(?!panel_yan)\w+.*parca=\w+/, { timeout: 1500 });
  }).toPass({ timeout: 60_000 });
  await expect(list(page).locator("[aria-current=true]")).toBeVisible();

  await page.getByRole("button", { name: "Montajı denetle" }).click();
  await expect(page.getByRole("status").filter({ hasText: "17 duruş denendi, çakışan parça yok." })).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Ayrıntı" }).click();
  await expect(page.getByRole("dialog", { name: "Montaj denetimi" })).toContainText("gerçek montajın yerine geçmez");
});

test("plaka çizimi DXF olarak iner, cıvata dökümü sunucudakiyle aynıdır", async ({ page, server }) => {
  const s = await state(server);
  await open(page, "?gorunum=metal");
  const deck = s.plates.find((p) => p.id === "guverte")!;
  await expect(page.getByRole("img", { name: /kesim çizimi$/ })).toHaveCount(4);
  const dxf = await get(page, () => page.getByRole("button", { name: `${deck.name} DXF dosyasını indir` }).click());
  expect(dxf.name).toBe("guverte-1adet-3mm.dxf");
  expect(dxf.data.toString("ascii")).toMatch(/AC1009[\s\S]*KESIM[\s\S]*EOF/);
  const rows = page.getByRole("table").getByRole("row");
  await expect(rows).toHaveCount(s.screws.length + 1);
  for (const [i, c] of s.screws.entries()) await expect(rows.nth(i + 1)).toHaveText(`${c.size}${c.qty}${c.nuts || "—"}`);

  // Boya tıklayınca malzeme listesinde o cıvatanın ürünü açılır
  await page.getByRole("link", { name: "M8 x 60" }).click();
  await expect(page).toHaveURL(/\/malzeme\?kalem=vida_m8$/);
  await expect(page.getByRole("heading", { name: "M8 x 60" })).toBeVisible();
});

test("malzeme seçimi baskı listesini değiştirir, uymayan ürün uyarı verir", async ({ page, server }) => {
  expect((await server.api.put("/api/materials/lines/matkap_motoru", { data: { tier: "orta", included: false } })).ok()).toBe(true);
  expect((await server.api.put("/api/materials/lines/karbon_boru", { data: { tier: "orta", option: "karbon-20" } })).ok()).toBe(true);
  await open(page, "?kalem=matkap_kaplini");
  await expect(page.getByText("Bu parçayı basmanız gerekmiyor")).toBeVisible();
  await expect(page.getByText("Malzeme listenizde bu kalem yok: Numune matkabı motoru.")).toBeVisible();
  await expect(list(page).getByRole("button", { name: /gerekmez$/ }).first()).toBeVisible();
  await page.goto("/uretim/parcalar?kalem=direk_flansi");
  await expect(page.getByText("Direk ve ön kol 30 mm boruya göre çizildi.")).toBeVisible();
  await page.getByRole("link", { name: "Malzeme listesinde değiştir" }).click();
  await expect(page).toHaveURL(/\/malzeme\?kalem=karbon_boru/);
});

test("kılavuz adımı basılacak dosyaları listeler ve indirir", async ({ page, server }) => {
  const s = await state(server);
  await page.goto("/uretim?adim=teker");
  const text = page.getByRole("article", { name: "Altı tekerlekli hareket sistemi" });
  for (const id of ["jant", "lastik"]) await expect(text.getByRole("link", { name: s.entries.find((e) => e.id === id)!.name, exact: true })).toBeVisible({ timeout: 30_000 });
  const tyre = s.entries.find((e) => e.id === "lastik")!;
  const zip = await get(page, () => text.getByRole("button", { name: `${tyre.name} dosyalarını indir` }).click());
  expect(zip.data.includes("lastik")).toBe(true);
  await text.getByRole("link", { name: tyre.name, exact: true }).click();
  await expect(page).toHaveURL(/\/uretim\/parcalar\?kalem=lastik/);
  await expect(page.getByRole("heading", { name: "Baskı parçaları", level: 1 })).toBeVisible({ timeout: 30_000 });
});
