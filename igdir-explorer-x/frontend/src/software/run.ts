import { create } from "zustand";
import type { P2 } from "@/doc/types";
import { ApiError, errorText, stream } from "@/lib/api";
import type { Level } from "@/lib/types";

type Event =
  | { t: "pose"; at: number; x: number; y: number; yaw: number; v: number }
  | { t: "route"; points: P2[] | null }
  | { t: "event"; at: number; level: Level; source: string; text: string }
  | { t: "print" | "log"; at: number; text: string }
  | { t: "plot"; name: string; at: number; value: number }
  | { t: "mark"; x: number; y: number; text: string }
  | { t: "sample"; at: number; id: string; kind: string; value: number; x: number; y: number }
  | { t: "error"; at: number | null; line: number | null; kind: string; text: string; detail?: string }
  | { t: "end"; ok: boolean; stats: Stats };

export interface Stats {
  time_s: number;
  distance_m: number;
  energy_wh: number;
  samples: { id: string; kind: string; value: number }[];
  from_home_m: number;
}
export interface Line {
  id: number;
  at: number | null;
  kind: "print" | "log" | "event" | "sample" | "error";
  text: string;
  level?: Level;
  source?: string;
  line?: number | null;
}
interface Run {
  status: "idle" | "running" | "done" | "failed" | "stopped";
  lines: Line[];
  track: P2[];
  pose: { x: number; y: number; yaw: number; v: number } | null;
  route: P2[] | null;
  marks: { x: number; y: number; text: string }[];
  samples: { id: string; name: string; x: number; y: number }[];
  plots: { name: string; points: P2[] }[];
  time: number;
  error: { line: number | null; text: string } | null;
  stats: Stats | null;
}
const EMPTY: Run = { status: "idle", lines: [], track: [], pose: null, route: null, marks: [], samples: [], plots: [], time: 0, error: null, stats: null };
export const useRun = create<Run>(() => EMPTY);

const MAX_TRACK = 3000;
const MAX_POINTS = 1500;
let abort: AbortController | null = null;
let lineId = 0;
/** Uzun izin her ikinci noktası atılır, çizim yavaşlamaz */
const thin = <T,>(a: T[], max: number) => (a.length > max ? a.filter((_, i) => i % 2 === 0 || i === a.length - 1) : a);

/** Gelen satırların hepsini tek seferde işler: hızlı betik bir saniyede binlerce olay üretebilir */
function apply(rows: Event[]) {
  useRun.setState((s) => {
    const lines: Line[] = [];
    const track: P2[] = [];
    const n: Partial<Run> = {};
    let plots = s.plots;
    for (const e of rows) {
      switch (e.t) {
        case "pose": {
          const last = track.at(-1) ?? s.track.at(-1);
          if (!last || last[0] !== e.x || last[1] !== e.y) track.push([e.x, e.y]);
          n.pose = { x: e.x, y: e.y, yaw: e.yaw, v: e.v };
          n.time = e.at;
          break;
        }
        case "route":
          n.route = e.points;
          break;
        case "print":
        case "log":
          lines.push({ id: ++lineId, at: e.at, kind: e.t, text: e.text });
          break;
        case "event":
          lines.push({ id: ++lineId, at: e.at, kind: "event", text: e.text, level: e.level, source: e.source });
          break;
        case "plot": {
          const i = plots.findIndex((p) => p.name === e.name);
          const old = i < 0 ? [] : plots[i].points;
          const p = { name: e.name, points: thin([...old, [e.at, e.value] as P2], MAX_POINTS) };
          plots = i < 0 ? [...plots, p] : plots.with(i, p);
          break;
        }
        case "mark":
          n.marks = [...(n.marks ?? s.marks), { x: e.x, y: e.y, text: e.text }];
          break;
        case "sample":
          n.samples = [...(n.samples ?? s.samples), { id: e.id, name: e.kind, x: e.x, y: e.y }];
          lines.push({ id: ++lineId, at: e.at, kind: "sample", text: `${e.id} hedefinden numune alındı: ${e.kind}` });
          break;
        case "error":
          n.error = { line: e.line, text: e.text };
          lines.push({ id: ++lineId, at: e.at, kind: "error", text: (e.kind ? `${e.kind}: ` : "") + e.text + (e.detail ? `\n${e.detail}` : ""), line: e.line });
          break;
        case "end":
          n.stats = e.stats;
          n.status = e.ok ? "done" : "failed";
      }
    }
    return { ...n, plots, lines: lines.length ? [...s.lines, ...lines] : s.lines, track: track.length ? thin([...s.track, ...track], MAX_TRACK) : s.track };
  });
}

export async function startRun(code: string, pace: number) {
  abort?.abort();
  const mine = (abort = new AbortController());
  useRun.setState({ ...EMPTY, status: "running" }, true);
  // Olaylar bir kare boyunca birikir, ekran kare başına en çok bir kez güncellenir
  let waiting: Event[] = [];
  let frame = 0;
  const flush = () => {
    frame = 0;
    const rows = waiting;
    waiting = [];
    if (abort === mine && rows.length) apply(rows);
  };
  try {
    await stream<Event>("/api/scripts/run", { code, pace }, (rows) => {
      waiting.push(...rows);
      frame ||= window.setTimeout(flush, 33);
    }, mine.signal);
    window.clearTimeout(frame);
    flush();
    if (abort === mine) useRun.setState((s) => (s.status === "running" ? { status: "failed" } : {}));
  } catch (e) {
    window.clearTimeout(frame);
    flush();
    if (abort !== mine) return;
    if (mine.signal.aborted) return useRun.setState({ status: "stopped" });
    const text = e instanceof ApiError ? e.message : `Bağlantı koptu: ${errorText(e)}`;
    useRun.setState((s) => ({ status: "failed", error: { line: null, text }, lines: [...s.lines, { id: ++lineId, at: null, kind: "error", text }] }));
  }
}

export const stopRun = () => abort?.abort();
export const clearRun = () => {
  abort?.abort();
  abort = null;
  useRun.setState(EMPTY, true);
};
