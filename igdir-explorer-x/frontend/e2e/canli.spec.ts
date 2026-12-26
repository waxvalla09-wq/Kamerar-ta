import type { Locator, Page } from "playwright/test";
import type { LinkStatus, LiveTarget, MissionRecord } from "../src/lib/types";
import { expect, fresh, type Server, startRover, test, WEB } from "./fixtures";

let stop: (() => void) | null = null;
const mode = async (server: Server, m: "demo" | "live") => expect((await server.api.post("/api/ops/mode", { data: { mode: m } })).ok()).toBe(true);

test.afterEach(async ({ server }) => {
  await mode(server, "demo");
  stop?.();
  stop = null;
});

const map = (page: Page) => page.getByRole("img", { name: "Rover'ın çevresinin üstten haritası" });
/** Harita rover'ı ortada tutar: rover'dan dx, dy metre uzaktaki noktaya tıklar. `span`: kısa kenara sığan metre */
async function clickMap(canvas: Locator, dx: number, dy: number, span: number) {
  const b = (await canvas.boundingBox())!;
  const k = Math.min(b.width, b.height) / span;
  await canvas.click({ position: { x: b.width / 2 + dx * k, y: b.height / 2 - dy * k } });
}

/** Canlı kipi açar, sahte rover'a bağlanır */
async function connect(server: Server, page: Page, speed = 1) {
  stop = await startRover(server, { speed });
  await mode(server, "live");
  await server.api.put("/api/live/targets", { data: { targets: [] } });
  await page.goto("/canli");
  await expect(page.getByText("SANAL KART", { exact: true })).toBeVisible();
}
async function permit(page: Page) {
  await page.getByRole("button", { name: "Hareket izni ver" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "İzni aç" })).toBeDisabled();
  await dialog.getByLabel("Onaylamak için ONAY yazın").fill("onay");
  await dialog.getByRole("button", { name: "İzni aç" }).click();
  await expect(page.getByText("HAREKET İZNİ AÇIK")).toBeVisible();
}

test("demo kipinde ikizi sürer, haritadan hedef verir", async ({ server, page, rover }) => {
  await fresh(server.api);
  await page.goto("/canli");
  await expect(page.getByText("DEMO / SIMULATION")).toBeVisible();
  await expect(page.getByRole("button", { name: /Hareket izni/ })).toHaveCount(0);
  await expect.poll(() => page.getByRole("img", { name: "Ön kamera görüntüsü" }).evaluate((c: HTMLCanvasElement) => c.getContext("2d")!.getImageData(c.width / 2, c.height - 4, 1, 1).data[3])).toBe(255);
  await page.keyboard.down("w");
  await expect.poll(() => rover().velocity!.v).toBeGreaterThan(0.1);
  await page.keyboard.up("w");
  await expect.poll(() => rover().velocity!.v).toBeLessThan(0.02);
  const at = rover().pose!;
  await page.getByRole("radio", { name: "Hedef ver" }).click();
  await clickMap(map(page), 3, 2, 26);
  await page.getByRole("dialog", { name: "Hedefi onayla" }).getByRole("button", { name: "Git" }).click();
  await expect.poll(() => rover().nav?.goal?.[0]).toBeCloseTo(at.x + 3, 0);
  await expect(page.getByText(/Hedefe gidiyor/)).toBeVisible();
  await page.getByRole("button", { name: "Dur", exact: true }).click();
  await expect.poll(() => rover().nav?.goal ?? null).toBeNull();
});

test("rover yokken ne yapılacağını söyler, rover açılınca kendiliğinden bağlanır", async ({ server, page }) => {
  await mode(server, "live");
  await page.goto("/canli");
  const help = page.getByRole("heading", { name: "Rover bekleniyor" });
  await expect(help).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "CANLI KİP, BAĞLANTI YOK" })).toHaveAttribute("data-origin", "nolink");
  if (WEB) await expect(page.getByText(/Web sürümü yalnız wss:\/\/ ile başlayan/)).toBeVisible();
  else await expect(page.getByRole("button", { name: "Hareket izni ver" })).toBeDisabled();
  await page.getByRole("radio", { name: "Gazebo" }).click();
  await expect(page.getByText("ros2 launch igdir_bringup sim.launch.py")).toBeVisible();
  stop = await startRover(server, { source: "gazebo" });
  await expect(help).toBeHidden({ timeout: 25_000 });
  await expect(page.getByText("GAZEBO SİMÜLASYONU")).toBeVisible();
});

test("izinsiz kıpırdamaz, izinle sürülür, acil durdurma izni düşürür", async ({ server, page, rover }) => {
  await connect(server, page);
  const v = () => Math.abs(rover()?.velocity?.v ?? 0);
  await page.locator("body").click({ position: { x: 5, y: 5 } });
  await page.keyboard.down("w");
  await page.waitForTimeout(700);
  await page.keyboard.up("w");
  expect(rover().odometer ?? 0).toBeLessThan(0.02);
  if (WEB) {
    // Web sürümü gerçek rover'ı yalnız izler ve durdurur
    await page.getByRole("button", { name: "Donanım komutları kapalı" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "ACİL DURDUR" }).click();
    await expect.poll(() => rover().estop).toBe(true);
    return;
  }
  await permit(page);
  await page.keyboard.down("w");
  await expect.poll(v).toBeGreaterThan(0.1);
  expect(v()).toBeLessThan(0.25); // seçili en yüksek hız 0,2 m/s
  await page.keyboard.up("w");
  await expect.poll(v).toBeLessThan(0.02);
  await page.getByRole("button", { name: "ACİL DURDUR" }).click();
  await expect(page.getByText("HAREKET İZNİ AÇIK")).toBeHidden();
  await expect.poll(() => rover().estop).toBe(true);
  await expect(page.getByRole("button", { name: "Hareket izni ver" })).toBeVisible();
});

test("haritadan hedef, görülen taş ve gerçek görev", async ({ server, page, rover }) => {
  test.skip(WEB, "Web sürümü gerçek rover'a hareket komutu göndermez");
  await connect(server, page, 5);
  await permit(page);
  await page.getByRole("radio", { name: "Hedef ver" }).click();
  await clickMap(map(page), 1.2, 1, 8);
  await page.getByRole("dialog", { name: "Hedefi onayla" }).getByRole("button", { name: "Git" }).click();
  await expect(page.getByText("Hedefe varıldı.")).toBeVisible();
  expect(Math.hypot(rover().pose!.x - 1.2, rover().pose!.y - 1)).toBeLessThan(0.3);

  // Kamera artık 2,6; 2,2 noktasındaki taşı görüyor
  await page.getByRole("button", { name: "Görülen 1 taş" }).click();
  const list = async () => ((await (await server.api.get("/api/live/targets")).json()) as { targets: LiveTarget[] }).targets;
  await expect.poll(async () => (await list()).length).toBe(1);
  await page.getByRole("button", { name: /^A Kil/ }).click();
  await page.getByLabel("Beklenen tür").selectOption({ label: "Hematit küreciği" });
  await page.getByLabel("x", { exact: true }).fill("2,62");
  await page.getByLabel("y", { exact: true }).click();
  await expect.poll(list).toEqual([expect.objectContaining({ id: "A", kind: "hematit", x: 2.62, y: 2.2 })]);

  await page.getByRole("button", { name: "Görevi başlat" }).click();
  await expect(page.getByText("Sürüyor", { exact: true })).toBeVisible();
  await expect(page.getByRole("radio", { name: "Hedef ver" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Yeni görev hazırla" })).toBeVisible({ timeout: 45_000 });
  await expect(page.getByText("Tüp 1, alındı")).toBeVisible();
  const saved = (await (await server.api.get("/api/missions")).json()) as MissionRecord[];
  expect(saved.find((m) => m.mode === "live")).toMatchObject({ status: "completed", world: { source: "sanal" } });
  await page.getByRole("button", { name: "Yeni görev hazırla" }).click();
  await expect(page.getByRole("button", { name: "Görevi başlat" })).toBeVisible();
});

test("ROS 2 ağı düğümleri ve ölçülen hızları gösterir", async ({ server, page }) => {
  await connect(server, page);
  await page.getByRole("tab", { name: "ROS 2 ağı" }).click();
  await page.getByRole("button", { name: "ekf, robot_localization" }).click();
  await expect(page.getByText("ros2_ws/src/igdir_bringup/config/ekf.yaml")).toBeVisible();
  const row = page.getByRole("row", { name: /^\/odometry\/filtered/ });
  await expect(row).toContainText("ekf");
  await expect(row).toContainText(/\d+ Hz/);
  const link = (await (await server.api.get("/api/ops/link")).json()) as LinkStatus;
  expect(link.commands.map((c) => c.topic)).toContain("/cmd_vel");
  for (const c of link.commands) await expect(page.getByRole("row", { name: new RegExp(`^${c.topic} `) })).not.toContainText("—");
});
