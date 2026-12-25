import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { type APIRequestContext, test as base, expect, request } from "playwright/test";

const BACKEND = resolve(import.meta.dirname, "../../backend");
const PYTHON = process.env.IGDIR_PYTHON ?? join(BACKEND, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");

export interface Server {
  url: string;
  password: string;
  api: APIRequestContext;
  state: Awaited<ReturnType<APIRequestContext["storageState"]>>;
}

const freePort = () =>
  new Promise<number>((ok) => {
    const s = createServer().listen(0, "127.0.0.1", () => {
      const { port } = s.address() as { port: number };
      s.close(() => ok(port));
    });
  });

export const test = base.extend<{ ignore: RegExp | null }, { server: Server }>({
  /** Tarayıcı konsolunda beklenen hatalar */
  ignore: [null, { option: true }],
  server: [
    async ({}, use) => {
      const dir = mkdtempSync(join(tmpdir(), "igdir-e2e-"));
      const [port, password] = [await freePort(), randomBytes(9).toString("hex")];
      const url = `http://127.0.0.1:${port}`;
      const env = { ...process.env, IGDIR_DATA_DIR: dir, IGDIR_ADMIN_PASSWORD: password, IGDIR_ADMIN_PASSWORD_HASH: "", IGDIR_PRICE_CHECK_ENABLED: "false", IGDIR_USB_CAMERA_ENABLED: "false", OMP_NUM_THREADS: "1" };
      const run = spawn(PYTHON, ["-m", "uvicorn", "igdir.server.main:app", "--port", String(port), "--log-level", "warning"], { cwd: BACKEND, env, stdio: ["ignore", "inherit", "inherit"] });
      for (let i = 0; ; i++) {
        if (await fetch(`${url}/api/auth/session`).then((r) => r.ok, () => false)) break;
        if (i > 150 || run.exitCode !== null) throw new Error("Test sunucusu başlamadı.");
        await new Promise((r) => setTimeout(r, 150));
      }
      const api = await request.newContext({ baseURL: url, extraHTTPHeaders: { "X-Requested-With": "igdir", Origin: url } });
      expect((await api.post("/api/auth/login", { data: { password } })).ok()).toBe(true);
      await use({ url, password, api, state: await api.storageState() });
      await api.dispose();
      run.kill();
      rmSync(dir, { recursive: true, force: true });
    },
    { scope: "worker" },
  ],
  baseURL: ({ server }, use) => use(server.url),
  storageState: ({ server }, use) => use(server.state),
  page: async ({ page, ignore }, use) => {
    const errors: string[] = [];
    const add = (t: string) => ignore?.test(t) || errors.push(t);
    page.on("pageerror", (e) => add(e.message));
    page.on("console", (m) => m.type() === "error" && add(m.text()));
    await use(page);
    expect(errors, "Tarayıcı konsolunda hata").toEqual([]);
  },
});

export { expect };
