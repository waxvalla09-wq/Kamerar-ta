import type { MissionRecord } from "../src/lib/types";
import { expect, fresh, test } from "./fixtures";

test.beforeEach(async ({ server, page }) => {
  await fresh(server.api);
  await page.goto("/simulasyon");
  await expect(page.locator("canvas").first()).toBeVisible();
  await expect(page.getByText("DEMO / SIMULATION")).toBeVisible();
});

test("klavye sürer, tuş bırakılınca rover durur", async ({ page, rover }) => {
  const a = rover();
  await page.keyboard.down("w");
  await expect.poll(() => rover().velocity!.v).toBeGreaterThan(0.15);
  await page.keyboard.up("w");
  await expect.poll(() => Math.abs(rover().velocity!.v!)).toBeLessThan(0.02);
  const b = rover();
  expect(Math.hypot(b.pose!.x - a.pose!.x, b.pose!.y - a.pose!.y)).toBeGreaterThan(0.05);
  await page.keyboard.down("ArrowLeft");
  await expect.poll(() => rover().velocity!.w).toBeGreaterThan(0.1);
  await page.keyboard.up("ArrowLeft");
});

test("koordinata gider, acil durdurma keser, serbest bırakılana kadar kıpırdamaz", async ({ page, rover }) => {
  const a = rover().pose!;
  await page.getByLabel("Hedef x (metre)").fill((a.x + 8).toFixed(1).replace(".", ","));
  await page.getByLabel("Hedef y (metre)").fill(a.y.toFixed(1).replace(".", ","));
  await page.getByRole("button", { name: "Git", exact: true }).click();
  await expect.poll(() => rover().nav?.goal).not.toBeNull();
  await expect.poll(() => rover().velocity!.v).toBeGreaterThan(0.1);
  await page.getByRole("button", { name: "ACİL DURDUR" }).click();
  await expect.poll(() => rover().estop).toBe(true);
  const stopped = rover().pose!;
  await page.keyboard.down("w");
  await page.waitForTimeout(700);
  await page.keyboard.up("w");
  const still = rover().pose!;
  expect(Math.hypot(still.x - stopped.x, still.y - stopped.y)).toBeLessThan(0.15);
  await page.getByRole("button", { name: "Durduruldu, serbest bırak" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Serbest bırak" }).click();
  await expect.poll(() => rover().estop).toBe(false);
});

test("arazi üretilir: hazır tür, tohum ve sürgüler", async ({ page, server }) => {
  const world = async () => (await (await server.api.get("/api/world")).json()) as { rev: number; params: Record<string, number>; craters: unknown[]; samples: unknown[] };
  await page.getByRole("tab", { name: "Arazi" }).click();
  const r0 = (await world()).rev;
  await page.getByRole("button", { name: /Krater/ }).first().click();
  await expect.poll(async () => (await world()).rev, { timeout: 30_000 }).toBeGreaterThan(r0);
  const r1 = (await world()).rev;
  await page.getByLabel("Tohum numarası").fill("4242");
  await page.getByRole("slider", { name: "Numune noktası" }).fill("9");
  await page.getByRole("slider", { name: "Krater" }).fill("2");
  await page.getByRole("button", { name: "Araziyi üret" }).click();
  await expect.poll(async () => (await world()).rev, { timeout: 30_000 }).toBeGreaterThan(r1);
  const w = await world();
  expect(w.params).toMatchObject({ seed: 4242, samples: 9, craters: 2 });
  expect(w.samples.length).toBe(9);
});

test("görev başlar, duraklar, sürer, biter ve geçmişte rotasıyla görünür", async ({ page, server, rover }) => {
  await page.getByRole("tab", { name: "Görev", exact: true }).click();
  await page.getByLabel("Görev adı").fill("Uçtan uca deneme");
  await page.getByRole("slider", { name: "Enerji bütçesi" }).fill("4");
  await page.getByRole("button", { name: "Görevi başlat" }).click();
  await expect(page.getByText("Etkin hedef")).toBeVisible();
  await page.getByRole("radio", { name: "8x" }).click();
  await expect.poll(() => rover().mission?.distance ?? 0, { timeout: 30_000 }).toBeGreaterThan(1);
  await page.getByRole("button", { name: "Duraklat" }).click();
  await expect.poll(() => rover().mission?.status).toBe("paused");
  const d = rover().mission!.distance;
  await page.waitForTimeout(600);
  expect(rover().mission!.distance - d).toBeLessThan(0.4);
  await page.getByRole("button", { name: "Sürdür" }).click();
  await expect.poll(() => rover().mission?.status).toBe("active");
  await page.getByRole("button", { name: "Görevi bitir" }).click();
  await expect.poll(() => rover().mission?.status).toBe("aborted");
  await expect(page.getByRole("button", { name: "Yeni görev hazırla" })).toBeVisible();
  await expect.poll(async () => ((await (await server.api.get("/api/missions")).json()) as MissionRecord[])[0]?.name).toBe("Uçtan uca deneme");
  await page.getByRole("tab", { name: "Geçmiş" }).click();
  await page.getByRole("button", { name: /Uçtan uca deneme/ }).first().click();
  await expect(page.getByText("Rota haritada sarı çizgiyle gösteriliyor.")).toBeVisible();
  await page.getByRole("button", { name: "Kaydı sil" }).click();
  await expect(page.getByRole("button", { name: /Uçtan uca deneme/ })).toHaveCount(0);
});
