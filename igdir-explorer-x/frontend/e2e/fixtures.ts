import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { type APIRequestContext, test as base, expect, type Page, request } from "playwright/test";
import type { RoverState } from "../src/lib/types";
import { Tab } from "./inpage";

const BACKEND = resolve(import.meta.dirname, "../../backend");
const PYTHON = process.env.IGDIR_PYTHON ?? join(BACKEND, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");

/** Aynı testler web sürümünde de çalışır: `playwright test -c playwright.web.config.ts` */
export const WEB = process.env.IGDIR_E2E === "web";

export interface Server {
  url: string;
  password: string;
  api: Pick<APIRequestContext, "get" | "post" | "put" | "delete">;
  /** Canlı kipte aranan rover köprüsünün kapısı. `startRover` çağrılana dek kapalıdır */
  bridge: number;
  state: Awaited<ReturnType<APIRequestContext["storageState"]>>;
}

const freePort = () =>
  new Promise<number>((ok) => {
    const s = createServer().listen(0, "127.0.0.1", () => {
      const { port } = s.address() as { port: number };
      s.close(() => ok(port));
    });
  });

/** Rover köprüsünü taklit eden programı başlatır. Dönen işlev durdurur. `speed`: zaman kaç kat hızlı aksın */
export async function startRover({ bridge }: Server, { source = "sanal", speed = 1 } = {}) {
  const run = spawn(PYTHON, ["-m", "igdir.robot.fake", "--port", String(bridge), "--kaynak", source, "--hiz", String(speed)], { cwd: BACKEND, env: { ...process.env, OMP_NUM_THREADS: "1" }, stdio: ["ignore", "pipe", "inherit"] });
  await new Promise<void>((ok, no) => {
    run.stdout.once("data", () => ok());
    run.once("exit", () => no(new Error("Sahte rover başlamadı.")));
  });
  return () => void run.kill();
}

/** Sunucudan gelen son telemetri. Tarayıcıdan bağımsız kendi bağlantısını kullanır */
type Rover = () => RoverState;

/** Testin sonunda tarayıcı konsolunda beklenmeyen hata kalmadığını denetler */
async function quiet(page: Page, ignore: RegExp | null, use: () => Promise<void>) {
  const errors: string[] = [];
  const add = (t: string) => void (ignore?.test(t) || errors.push(t));
  const thrown = (e: Error) => add(e.message);
  const said = (m: { type(): string; text(): string }) => m.type() === "error" && add(m.text());
  page.on("pageerror", thrown).on("console", said);
  await use();
  page.off("pageerror", thrown).off("console", said);
  expect(errors, "Tarayıcı konsolunda hata").toEqual([]);
}

// Yazılımla çizilen 3B sahne testleri yavaşlatmasın diye en hafif çizim ayarı seçilir
const PREFS = { name: "igdir-tercihler", value: JSON.stringify({ state: { quality: "low", callouts: true }, version: 0 }) };

type Fixtures = { ignore: RegExp | null; rover: Rover };
type Shared = { server: Server; own: string };

const local = base.extend<Fixtures, Shared>({
  /** Sunucuyu sonraki testler için kullanılmaz bırakan dosya, başında `test.use({ own: "ad" })` der ve kendi sunucusunu alır */
  own: ["", { option: true, scope: "worker" }],
  /** Tarayıcı konsolunda beklenen hatalar */
  ignore: [null, { option: true }],
  server: [
    async ({}, use) => {
      const dir = mkdtempSync(join(tmpdir(), "igdir-e2e-"));
      const [port, bridge, password] = [await freePort(), await freePort(), randomBytes(9).toString("hex")];
      const url = `http://127.0.0.1:${port}`;
      const env = { ...process.env, IGDIR_DATA_DIR: dir, IGDIR_ADMIN_PASSWORD: password, IGDIR_ADMIN_PASSWORD_HASH: "", IGDIR_PRICE_CHECK_ENABLED: "false", IGDIR_USB_CAMERA_ENABLED: "false", IGDIR_ROSBRIDGE_URL: `ws://127.0.0.1:${bridge}`, IGDIR_ALLOW_HARDWARE_COMMANDS: "true", OMP_NUM_THREADS: "1" };
      const run = spawn(PYTHON, ["-m", "igdir.server", "--kapi", String(port)], { cwd: BACKEND, env, stdio: ["ignore", "ignore", "inherit"] });
      for (let i = 0; ; i++) {
        if (await fetch(`${url}/api/auth/session`).then((r) => r.ok, () => false)) break;
        if (i > 150 || run.exitCode !== null) throw new Error("Test sunucusu başlamadı.");
        await new Promise((r) => setTimeout(r, 150));
      }
      const api = await request.newContext({ baseURL: url, extraHTTPHeaders: { "X-Requested-With": "igdir", Origin: url } });
      expect((await api.post("/api/auth/login", { data: { password } })).ok()).toBe(true);
      await use({ url, password, api, bridge, state: { ...(await api.storageState()), origins: [{ origin: url, localStorage: [PREFS] }] } });
      await api.dispose();
      run.kill();
      rmSync(dir, { recursive: true, force: true });
    },
    { scope: "worker" },
  ],
  rover: async ({ server }, use) => {
    const cookie = server.state.cookies.map((c) => `${c.name}=${c.value}`).join("; ");
    // Node'un WebSocket'i başlık kabul eder, tarayıcı tipi bunu bilmez
    const ws = new WebSocket(`${server.url.replace("http", "ws")}/ws/telemetry`, { headers: { cookie, origin: server.url } } as unknown as string[]);
    let last: RoverState | null = null;
    ws.onmessage = (e) => {
      const m = JSON.parse(String(e.data));
      if (m.type === "state") last = m.data;
    };
    await expect.poll(() => last !== null, { message: "Telemetri gelmedi" }).toBe(true);
    await use(() => last!);
    ws.close();
  },
  baseURL: ({ server }, use) => use(server.url),
  storageState: ({ server }, use) => use(server.state),
  page: ({ page, ignore }, use) => quiet(page, ignore, () => use(page)),
});

/** Web sürümü: bir işçinin testleri aynı tarayıcı profilini kullanır, her test sayfayı yeniden açarak başlar */
const inPage = base.extend<Fixtures & { renew: void }, Shared & { tab: Tab }>({
  own: ["", { option: true, scope: "worker" }],
  ignore: [null, { option: true }],
  tab: [
    async ({ browser }, use) => {
      const tab = await Tab.open(browser);
      await tab.login();
      await use(tab);
      await tab.close();
    },
    { scope: "worker" },
  ],
  server: [
    async ({ tab }, use) => {
      const bridge = await freePort();
      await tab.api.put("/api/system/rover", { data: { url: `ws://127.0.0.1:${bridge}` } });
      await use({ url: tab.url, password: tab.google.password, api: tab.api as unknown as Server["api"], bridge, state: { cookies: [], origins: [] } });
    },
    { scope: "worker" },
  ],
  renew: [
    async ({ tab, viewport }, use) => {
      await tab.page.setViewportSize(viewport!);
      await tab.page.evaluate(({ name, value }) => (localStorage.clear(), sessionStorage.clear(), localStorage.setItem(name, value)), PREFS);
      tab.last = null;
      await tab.page.goto(tab.url);
      await tab.ready();
      await use();
    },
    { auto: true, timeout: 60_000 },
  ],
  page: async ({ tab, ignore }, use) => {
    const page = new Proxy(tab.page, {
      get(target, name) {
        if (name === "goto") return (path: string) => tab.go(path);
        const v = Reflect.get(target, name) as unknown;
        return typeof v === "function" ? v.bind(target) : v;
      },
    });
    await quiet(tab.page, ignore, () => use(page));
  },
  rover: async ({ tab }, use) => {
    await expect.poll(() => tab.last !== null, { message: "Telemetri gelmedi" }).toBe(true);
    await use(() => tab.last!);
  },
});

export const test = WEB ? (inPage as unknown as typeof local) : local;

/** Görevi bitirir, rover'ı küçük ve hafif bir arazinin üssüne alır, ayarları başlangıca döndürür */
export async function fresh(api: Server["api"], seed = 7) {
  await api.post("/api/missions/current/abort");
  await api.post("/api/rover/estop/release");
  await api.post("/api/rover/stop");
  expect((await api.post("/api/world", { data: { seed, size: 64, relief: 0.35, craters: 3, rock_density: 0.3, sand: 0.3, samples: 5, hazards: 1, gravity: "earth" } })).ok()).toBe(true);
  await api.delete("/api/merak5/memory");
  await api.post("/api/rover/env", { data: { timescale: 1, speed_limit: 0.4, safety: true, night: false } });
}

export { expect };
