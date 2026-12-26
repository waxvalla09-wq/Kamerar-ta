import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { type APIRequestContext, test as base, expect, request } from "playwright/test";
import type { RoverState } from "../src/lib/types";

const BACKEND = resolve(import.meta.dirname, "../../backend");
const PYTHON = process.env.IGDIR_PYTHON ?? join(BACKEND, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");

export interface Server {
  url: string;
  password: string;
  api: APIRequestContext;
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

export const test = base.extend<{ ignore: RegExp | null; rover: Rover }, { server: Server; own: string }>({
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
      // Yazılımla çizilen 3B sahne testleri yavaşlatmasın diye en hafif çizim ayarı seçilir
      const prefs = { name: "igdir-tercihler", value: JSON.stringify({ state: { quality: "low", callouts: true }, version: 0 }) };
      await use({ url, password, api, bridge, state: { ...(await api.storageState()), origins: [{ origin: url, localStorage: [prefs] }] } });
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
  page: async ({ page, ignore }, use) => {
    const errors: string[] = [];
    const add = (t: string) => ignore?.test(t) || errors.push(t);
    page.on("pageerror", (e) => add(e.message));
    page.on("console", (m) => m.type() === "error" && add(m.text()));
    await use(page);
    expect(errors, "Tarayıcı konsolunda hata").toEqual([]);
  },
});

/** Görevi bitirir, rover'ı küçük ve hafif bir arazinin üssüne alır, ayarları başlangıca döndürür */
export async function fresh(api: APIRequestContext, seed = 7) {
  await api.post("/api/missions/current/abort");
  await api.post("/api/rover/estop/release");
  await api.post("/api/rover/stop");
  expect((await api.post("/api/world", { data: { seed, size: 64, relief: 0.35, craters: 3, rock_density: 0.3, sand: 0.3, samples: 5, hazards: 1, gravity: "earth" } })).ok()).toBe(true);
  await api.delete("/api/merak5/memory");
  await api.post("/api/rover/env", { data: { timescale: 1, speed_limit: 0.4, safety: true, night: false } });
}

export { expect };
