import { useMemo } from "react";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import { clamp } from "@/lib/format";
import { LOOK_TONE, useOrigin } from "@/lib/origin";
import { G } from "@/lib/spec";
import { useTelemetry } from "@/stores/telemetry";

export type FeedId = "front" | "arm" | "mast";
export type SourceId = "sim" | "browser" | `ros-${string}` | `usb-${string}`;
export type Detector = "off" | "sim" | "opencv";

export const FEEDS = [
  { id: "front", name: "Ön kamera", text: "Araziyi, engelleri ve hedefleri gösterir. Gövdeye sabittir.", range: [50, 125] },
  { id: "arm", name: "Kol kamerası", text: "Numune alınacak noktayı yakından gösterir. Kol ile birlikte hareket eder.", range: [30, 90] },
  { id: "mast", name: "Panoramik kamera", text: "Direğin tepesindedir. Görüntü üzerinde sürükleyerek döndürülür.", range: [16, 110] },
] as const;

export const feedOf = (id: FeedId) => FEEDS.find((f) => f.id === id)!;

export const RESOLUTIONS = [
  { h: 360, w: 640 },
  { h: 540, w: 960 },
  { h: 720, w: 1280 },
  { h: 1080, w: 1920 },
] as const;

export type BoxKind = "kaya" | "numune" | "tehlike" | "istasyon";

export interface Detection {
  id: string;
  kind: BoxKind;
  label: string;
  /** Görüntüye göre 0..1 aralığında x, y, genişlik, yükseklik */
  box: [number, number, number, number];
  conf: number;
  distance: number | null;
  /** derece, sol artı */
  bearing: number | null;
  /** Rover'ın önünde, aşılamayacak yükseklikte */
  threat?: boolean;
}

export interface Guide {
  /** Ön kamerada zemindeki uzaklık yayları ve teker koridoru: 0..1 koordinatlı çizgiler */
  lines: { d: number | null; pts: [number, number][] }[];
}

interface FeedState {
  main: FeedId;
  source: Record<FeedId, SourceId>;
  hfov: Record<FeedId, number>;
  height: number;
  exposure: number;
  /** Ön kameranın montaj açısı (derece). Yalnızca simülasyon görüntüsünü etkiler. */
  mount: number;
  lens: boolean;
  noise: boolean;
  detector: Detector;
  guides: boolean;
  hidden: BoxKind[];
  set: (p: Partial<FeedState>) => void;
}

export const useFeeds = create<FeedState>()(
  persist(
    (set) => ({
      main: "front",
      source: { front: "sim", arm: "sim", mast: "sim" },
      hfov: { front: 96, arm: 62, mast: 70 },
      height: 720,
      exposure: 1,
      mount: G.front_camera.tilt_deg,
      lens: true,
      noise: true,
      detector: "sim",
      guides: true,
      hidden: [],
      set,
    }),
    // Tarayıcı kamerası izin ister: kaynak seçimi saklanmaz, her açılışta simülasyonla başlanır
    { name: "igdir-kameralar", version: 1, partialize: ({ source: _s, set: _f, ...keep }) => keep },
  ),
);

/** Rover'daki kameraların yatay görüş açısı (derece). Ayrıntı: rover.yaml ve URDF */
export const ROVER_HFOV: Record<FeedId, number> = { front: 110, arm: 62, mast: 80 };

const ROVER: Record<FeedId, SourceId> = { front: "ros-on", arm: "ros-kol", mast: "ros-direk" };
const effective = (chosen: SourceId, feed: FeedId, live: boolean): SourceId => (live ? (chosen === "sim" ? ROVER[feed] : chosen) : chosen.startsWith("ros-") ? "sim" : chosen);

/** Görüntünün gerçekten geldiği yer. Canlı kipte simülasyon görüntüsü hiç çizilmez, yerine rover'ın kendi kamerası açılır. */
export const sourceOf = (feed: FeedId) => effective(useFeeds.getState().source[feed], feed, useTelemetry.getState().mode === "live");
export function useSources(): Record<FeedId, SourceId> {
  const chosen = useFeeds((s) => s.source);
  const live = useTelemetry((s) => s.mode === "live");
  return useMemo(() => ({ front: effective(chosen.front, "front", live), arm: effective(chosen.arm, "arm", live), mast: effective(chosen.mast, "mast", live) }), [chosen, live]);
}

/** Görüntünün üstüne yazılan kaynak. Gazebo'dan ve sanal karttan gelen görüntü de simülasyondur. */
export function useStamp(source: SourceId): { text: string; sim: boolean; tone: "amber" | "cyan" | "mute" | "alert" } {
  const origin = useOrigin();
  if (source === "sim") return { text: "SIMULATION", sim: true, tone: "amber" };
  if (!source.startsWith("ros-")) return { text: "GERÇEK KAMERA", sim: false, tone: "cyan" };
  return { text: origin.stamp, sim: origin.look === "sim", tone: LOOK_TONE[origin.look] };
}

/** Çizim döngüsünün saniyede birkaç kez güncellediği sonuçlar */
export const useFeedInfo = create<{ truth: Detection[]; guide: Guide | null; fps: number; size: [number, number] }>(() => ({ truth: [], guide: null, fps: 0, size: [1280, 720] }));

// ------------------------------------------------------------------ görüntü çıkışları

const sinks: Record<FeedId, Map<HTMLCanvasElement, boolean>> = { front: new Map(), arm: new Map(), mast: new Map() };

export function addSink(feed: FeedId, canvas: HTMLCanvasElement, main: boolean) {
  sinks[feed].set(canvas, main);
  return () => void sinks[feed].delete(canvas);
}

interface Grab {
  feed: FeedId;
  width: number;
  done: (c: HTMLCanvasElement) => void;
}
let grabs: Grab[] = [];

/** Bir sonraki kareyi üzerine yazı eklenmeden verilen genişlikte kopyalar. */
export const grabFrame = (feed: FeedId, width: number) =>
  new Promise<HTMLCanvasElement>((done, fail) => {
    const g = { feed, width, done };
    grabs.push(g);
    window.setTimeout(() => {
      if (grabs.includes(g)) {
        grabs = grabs.filter((x) => x !== g);
        fail(new Error("Kamera görüntüsü gelmiyor."));
      }
    }, 6000);
  });

const beats = new Map<FeedId, number[]>();

/** Üretilen kareyi ekrandaki tuvallere dağıtır. Simülasyon karelerine SIMULATION damgası basılır. */
export function publish(feed: FeedId, src: CanvasImageSource, sx: number, sy: number, sw: number, sh: number, stamp: string | null) {
  for (const g of grabs.filter((q) => q.feed === feed)) {
    const c = document.createElement("canvas");
    c.width = g.width;
    c.height = Math.round((g.width * sh) / sw);
    c.getContext("2d")!.drawImage(src, sx, sy, sw, sh, 0, 0, c.width, c.height);
    grabs = grabs.filter((q) => q !== g);
    g.done(c);
  }
  for (const [c, main] of sinks[feed]) {
    const w = main ? Math.round(sw) : 384;
    const h = main ? Math.round(sh) : 216;
    if (c.width !== w || c.height !== h) {
      c.width = w;
      c.height = h;
    }
    const x = c.getContext("2d")!;
    x.drawImage(src, sx, sy, sw, sh, 0, 0, w, h);
    if (stamp) {
      const f = clamp(h * 0.03, 11, 26);
      x.font = `600 ${f}px "Inter Variable", sans-serif`;
      x.textBaseline = "middle";
      const tw = x.measureText(stamp).width;
      x.fillStyle = "rgba(4,7,12,.72)";
      x.fillRect(f * 0.8, f * 0.8, tw + f * 1.1, f * 1.7);
      x.fillStyle = "#f5b84b";
      x.fillText(stamp, f * 1.35, f * 1.7);
    }
  }
  const now = performance.now();
  const s = beats.get(feed) ?? [];
  s.push(now);
  while (s.length > 2 && now - s[0] > 2000) s.shift();
  beats.set(feed, s);
}

/** Son saniyelerde kare geldi mi? */
export const feedAlive = (feed: FeedId) => performance.now() - (beats.get(feed)?.at(-1) ?? -1e9) < 5000;

export const feedFps = (feed: FeedId) => {
  const s = beats.get(feed);
  if (!s || s.length < 2 || performance.now() - s[s.length - 1] > 3000) return 0;
  return ((s.length - 1) * 1000) / (s[s.length - 1] - s[0]);
};
