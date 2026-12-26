import { defineConfig } from "playwright/test";
import base from "./playwright.config";

// Aynı testler sunucusuz web sürümünde. Python sunucusu sayfanın içinde çalışır, Google'ın yerini taklidi alır (e2e/google.ts).
process.env.IGDIR_E2E = "web";

export default defineConfig({
  ...base,
  // Asıl sürümün girişi ve oturum çerezi. Web sürümünün girişi web.spec.ts'te denenir
  testIgnore: ["giris.spec.ts", "kilit.spec.ts"],
  outputDir: "e2e/out-web",
  timeout: 150_000,
  expect: { timeout: 25_000 },
});
