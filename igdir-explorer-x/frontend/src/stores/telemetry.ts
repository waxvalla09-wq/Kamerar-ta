import { create } from "zustand";
import type { Decision, LogEvent, MapState, Mode, RoverState } from "@/lib/types";
import { useSession } from "./session";

export type SocketStatus = "connecting" | "open" | "lost";

export interface Sample {
  t: number;
  speed: number | null;
  power: number | null;
  soc: number | null;
  voltage: number | null;
  motor: number | null;
  cpu: number | null;
}

interface TelemetryState {
  socket: SocketStatus;
  latency: number | null;
  mode: Mode;
  worldRev: number;
  timescale: number;
  armed: boolean;
  hardwareCommands: boolean;
  link: { connected: boolean; url: string; error: string | null } | null;
  /** Arayüz metinleri için yaklaşık 7 Hz'de güncellenen durum */
  rover: RoverState | null;
  scan: number[] | null;
  map: MapState | null;
  route: { points: [number, number][] | null; goal: [number, number] | null };
  decision: Decision | null;
  events: LogEvent[];
  history: Sample[];
}

const HISTORY = 240;

export const useTelemetry = create<TelemetryState>(() => ({
  socket: "connecting",
  latency: null,
  mode: "demo",
  worldRev: 0,
  timescale: 1,
  armed: false,
  hardwareCommands: false,
  link: null,
  rover: null,
  scan: null,
  map: null,
  route: { points: null, goal: null },
  decision: null,
  events: [],
  history: [],
}));

/** 3D sahneler React'i yeniden çizdirmeden bu ham kareleri okur ve aralarını doldurur. */
export const frames: { prev: RoverState | null; next: RoverState | null; prevAt: number; nextAt: number } = { prev: null, next: null, prevAt: 0, nextAt: 0 };

function unpack(b64: string): Uint8Array {
  const raw = atob(b64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

/** numpy.packbits biçimindeki maskeden tek bit okur */
export const bit = (packed: Uint8Array, i: number) => (packed[i >> 3] >> (7 - (i & 7))) & 1;

let ws: WebSocket | null = null;
let retry = 0;
let timer = 0;
let pingTimer = 0;
let wanted = false;
let lastUi = 0;
let lastSample = 0;

function onMessage(raw: string) {
  const m = JSON.parse(raw);
  const now = performance.now();
  switch (m.type) {
    case "state": {
      const data = m.data as RoverState | null;
      frames.prev = frames.next;
      frames.prevAt = frames.nextAt;
      frames.next = data;
      frames.nextAt = now;
      if (now - lastUi > 140 || !data) {
        lastUi = now;
        useTelemetry.setState({ rover: data, mode: m.mode, link: m.link, timescale: m.timescale, armed: m.armed });
      }
      if (data && now - lastSample > 500) {
        lastSample = now;
        const temps = data.wheels?.temp.filter((v): v is number => v !== null) ?? [];
        const s: Sample = {
          t: m.ts,
          speed: data.velocity?.v ?? null,
          power: data.battery?.power ?? null,
          soc: data.battery?.soc ?? null,
          voltage: data.battery?.voltage ?? null,
          motor: temps.length ? Math.max(...temps) : null,
          cpu: data.computer?.cpu ?? null,
        };
        useTelemetry.setState((st) => ({ history: [...st.history.slice(-HISTORY + 1), s] }));
      }
      break;
    }
    case "scan":
      useTelemetry.setState({ scan: m.ranges });
      break;
    case "map":
      useTelemetry.setState({
        map: { explored: unpack(m.explored), rocks: unpack(m.rocks), hazards: new Set(m.hazards), targets: Object.fromEntries(m.targets.map((t: { id: string }) => [t.id, t])) },
      });
      break;
    case "route":
      useTelemetry.setState({ route: { points: m.points, goal: m.goal } });
      break;
    case "decision":
      useTelemetry.setState({ decision: m.decision });
      break;
    case "events":
      useTelemetry.setState((s) => {
        if (m.reset) return { events: m.events };
        const last = s.events.at(-1)?.seq ?? 0;
        return { events: [...s.events, ...m.events.filter((e: LogEvent) => (e.seq ?? 0) > last)].slice(-200) };
      });
      break;
    case "hello": {
      const changed = m.mode !== useTelemetry.getState().mode;
      useTelemetry.setState({
        mode: m.mode, worldRev: m.world_rev, timescale: m.timescale, armed: m.armed, hardwareCommands: m.hardware_commands,
        ...(changed ? { history: [], events: [], rover: null, scan: null, map: null, decision: null, route: { points: null, goal: null } } : {}),
      });
      if (changed) frames.prev = frames.next = null;
      break;
    }
    case "world":
      frames.prev = frames.next = null;
      useTelemetry.setState({ worldRev: m.rev, map: null, decision: null, route: { points: null, goal: null }, events: [] });
      break;
    case "pong":
      useTelemetry.setState({ latency: performance.now() - m.t });
      break;
  }
}

function open() {
  if (!wanted) return;
  const url = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/telemetry`;
  const sock = new WebSocket(url);
  ws = sock;
  sock.onopen = () => {
    retry = 0;
    useTelemetry.setState({ socket: "open" });
    pingTimer = window.setInterval(() => send({ type: "ping", t: performance.now() }), 2000);
  };
  sock.onmessage = (e) => onMessage(e.data as string);
  sock.onclose = (e) => {
    window.clearInterval(pingTimer);
    if (ws !== sock) return;
    ws = null;
    if (e.code === 4401) {
      useSession.getState().expire();
      return;
    }
    if (!wanted) return;
    useTelemetry.setState({ socket: "lost", latency: null });
    timer = window.setTimeout(open, Math.min(500 * 1.7 ** retry++, 8000));
  };
}

export function connectTelemetry() {
  wanted = true;
  useTelemetry.setState({ socket: "connecting" });
  open();
  return () => {
    wanted = false;
    window.clearTimeout(timer);
    window.clearInterval(pingTimer);
    ws?.close();
    ws = null;
    frames.prev = frames.next = null;
    useTelemetry.setState({ rover: null, history: [], events: [], decision: null, map: null, scan: null });
  };
}

export function send(msg: Record<string, unknown>) {
  if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
}
