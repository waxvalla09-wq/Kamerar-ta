import { deflateSync } from "node:zlib";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { useSession } from "@/stores/session";
import { bit, connectTelemetry, frames, useTelemetry } from "@/stores/telemetry";

class Socket {
  static OPEN = 1;
  static all: Socket[] = [];
  readyState = 1;
  onopen?: () => void;
  onmessage?: (e: { data: string }) => void;
  onclose?: (e: { code: number }) => void;
  constructor(readonly url: string) {
    Socket.all.push(this);
  }
  send() {}
  close() {}
  say(m: object) {
    this.onmessage!({ data: JSON.stringify(m) });
  }
}
const last = () => Socket.all.at(-1)!;
const hello = (mode: "demo" | "live") => ({ type: "hello", mode, world_rev: 1, timescale: 1, armed: false, hardware_commands: false });
const state = (mode: "demo" | "live", data: object | null) => ({ type: "state", ts: 1, mode, link: { connected: true, url: "", error: null }, timescale: 1, armed: false, data });
const now = () => useTelemetry.getState();

let stop: () => void;
beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("window", globalThis);
  vi.stubGlobal("location", { protocol: "https:", host: "rover.local" });
  vi.stubGlobal("WebSocket", Socket);
  Socket.all = [];
  stop = connectTelemetry();
  last().onopen!();
});
afterEach(() => {
  stop();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("telemetri bağlantısı", () => {
  test("HTTPS sayfası şifreli bağlantı açar", () => expect(last().url).toBe("wss://rover.local/ws/telemetry"));

  test("demo kipinden canlı kipe simülasyon verisi taşınmaz", () => {
    last().say(hello("demo"));
    last().say(state("demo", { velocity: { v: 0.3, w: 0 }, pose: { x: 1, y: 2, yaw: 0 } }));
    last().say({ type: "scan", ranges: [1, 2, 3] });
    last().say({ type: "decision", decision: { chosen: "A" } });
    last().say({ type: "events", events: [{ seq: 1, text: "eski" }] });
    expect(now()).toMatchObject({ mode: "demo", scan: [1, 2, 3], decision: { chosen: "A" } });
    last().say(hello("live"));
    expect(now()).toMatchObject({ mode: "live", rover: null, scan: null, map: null, grid: null, decision: null, events: [], history: [], route: { points: null, goal: null } });
    expect([frames.prev, frames.next]).toEqual([null, null]);
  });

  test("rover verisi kesilince ekranda eski değer kalmaz", () => {
    last().say(hello("live"));
    last().say(state("live", { velocity: { v: 0.2, w: 0 } }));
    last().say(state("live", null));
    expect(now().rover).toBeNull();
    expect(frames.next).toBeNull();
  });

  test("yeniden gönderilen olay iki kez yazılmaz", () => {
    last().say({ type: "events", reset: true, events: [{ seq: 1 }, { seq: 2 }] });
    last().say({ type: "events", events: [{ seq: 2 }, { seq: 3 }] });
    expect(now().events.map((e) => e.seq)).toEqual([1, 2, 3]);
  });

  test("kopunca artan aralıklarla yeniden bağlanır", () => {
    const waits: number[] = [];
    for (let i = 0; i < 8; i++) {
      const n = Socket.all.length;
      last().onclose!({ code: 1006 });
      expect(now().socket).toBe("lost");
      let t = 0;
      for (; Socket.all.length === n; t += 50) vi.advanceTimersByTime(50);
      waits.push(t);
    }
    expect(waits[0]).toBe(500);
    expect(waits.every((w, i) => !i || w >= waits[i - 1])).toBe(true);
    expect(waits.at(-1)).toBe(8000);
  });

  test("oturum bitince yeniden bağlanmaz, giriş istenir", () => {
    useSession.setState({ status: "active", expired: false });
    last().onclose!({ code: 4401 });
    vi.advanceTimersByTime(60_000);
    expect(Socket.all).toHaveLength(1);
    expect(useSession.getState().status).toBe("anonymous");
  });

  test("geç açılan eski harita yenisinin üzerine yazılmaz", async () => {
    vi.useRealTimers();
    const grid = (rev: number, v: number) => ({ type: "grid", grid: { rev, w: 2, h: 2, res: 0.05, x: 0, y: 0, data: deflateSync(new Int8Array(4).fill(v)).toString("base64") } });
    last().say(grid(1, 100));
    last().say(grid(2, 0));
    await vi.waitFor(() => expect(now().grid?.rev).toBe(2));
    await new Promise((r) => setTimeout(r, 20));
    expect([...now().grid!.cells]).toEqual([0, 0, 0, 0]);
  });
});

test("maske bitleri numpy.packbits sırasıyla okunur", () => {
  // np.packbits([1,0,0,0,0,0,1,1, 0,1])
  const packed = new Uint8Array([0b10000011, 0b01000000]);
  expect(Array.from({ length: 10 }, (_, i) => bit(packed, i))).toEqual([1, 0, 0, 0, 0, 0, 1, 1, 0, 1]);
});
