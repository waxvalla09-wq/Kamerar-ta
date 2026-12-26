import { defineConfig } from "playwright/test";

// Her işçi kendi sunucusunu boş bir veri klasörüyle başlatır (e2e/fixtures.ts). Derlenmiş arayüz sınanır.
export default defineConfig({
  testDir: "e2e",
  testIgnore: "web.spec.ts",
  outputDir: "e2e/out",
  globalSetup: "./e2e/build.ts",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  workers: Number(process.env.E2E_WORKERS ?? 2),
  reporter: [["list"]],
  use: {
    locale: "tr-TR",
    viewport: { width: 1440, height: 900 },
    trace: "off",
    actionTimeout: 15_000,
    // Ekran kartı olmayan makinelerde WebGL yazılımla çizilir. Tarayıcı kamerası yerine deneme görüntüsü verilir.
    launchOptions: { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] },
  },
});
