import { expect, test } from "./fixtures";

// Kilit adrese konur ve bütün testler aynı adresten bağlanır. Ortak sunucuda çalışsa sonraki testler giriş yapamazdı.
test.use({ own: "kilit", storageState: { cookies: [], origins: [] }, ignore: /401|429/ });

test("beş hatalı denemede giriş kilitlenir, süre dolmadan doğru parola da kabul edilmez", async ({ page, server }) => {
  await page.goto("/");
  const box = page.getByLabel("Parola", { exact: true });
  for (const left of [4, 3, 2, 1, 0]) {
    await box.fill(`yanlis-${left}`);
    await page.keyboard.press("Enter");
    await expect(page.getByRole("alert")).toContainText(left ? `Kilitlenmeden önce ${left} deneme hakkı kaldı.` : /Çok fazla hatalı deneme\. Giriş 00:\d\d sonra açılacak\./);
  }
  await expect(box).toBeDisabled();
  await expect(page.getByRole("button", { name: "Sisteme gir" })).toBeDisabled();
  expect((await server.api.post("/api/auth/login", { data: { password: server.password } })).status()).toBe(429);
});
