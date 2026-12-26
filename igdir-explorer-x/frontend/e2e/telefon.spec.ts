import { NAV } from "../src/app/nav";
import { expect, fresh, test } from "./fixtures";

test.use({ viewport: { width: 390, height: 844 } });

test("telefon genişliğinde hiçbir sayfa yana taşmaz", async ({ page, server }) => {
  test.setTimeout(110_000);
  await fresh(server.api);
  const prints = ["", "?gorunum=olculer", "?gorunum=metal"].map((q) => ({ path: `/uretim/parcalar${q}`, title: "Baskı parçaları" }));
  for (const { path, title } of [...NAV, ...prints]) {
    await page.goto(path);
    await expect(page.getByRole("heading").first(), title).toBeVisible();
    await page.waitForTimeout(400);
    // Sayfanın kendisi de içerik alanı da kaymamalı
    const over = await page.evaluate(() => [document.documentElement, document.getElementById("icerik")!].map((e) => e.scrollWidth - e.clientWidth));
    expect(Math.max(...over), `${title} (${path})`).toBeLessThanOrEqual(0);
  }
});
