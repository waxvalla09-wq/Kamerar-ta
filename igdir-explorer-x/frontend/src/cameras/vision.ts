import { useEffect } from "react";
import { create } from "zustand";
import { ApiError, errorText } from "@/lib/api";
import { G } from "@/lib/spec";
import { useSession } from "@/stores/session";
import { useTelemetry } from "@/stores/telemetry";
import { type Detection, type FeedId, grabFrame, ROVER_HFOV, sourceOf, useFeedInfo, useFeeds } from "./feeds";
import { lensK } from "./sensor";

export interface VisionResult {
  detections: Detection[];
  ms: number;
  method: string;
  size: [number, number];
}

interface VisionState {
  result: VisionResult | null;
  error: string | null;
  /** Son karelerde doğru bulunan, yanlış bulunan ve kaçırılan sayısı (yalnızca simülasyonda ölçülebilir) */
  score: { hit: number; wrong: number; missed: number; frames: number } | null;
}
export const useVision = create<VisionState>(() => ({ result: null, error: null, score: null }));

type Box = Detection["box"];
export function iou(a: Box, b: Box) {
  const w = Math.min(a[0] + a[2], b[0] + b[2]) - Math.max(a[0], b[0]);
  const h = Math.min(a[1] + a[3], b[1] + b[3]) - Math.max(a[1], b[1]);
  if (w <= 0 || h <= 0) return 0;
  return (w * h) / (a[2] * a[3] + b[2] * b[3] - w * h);
}

/** Algılayıcı sonuçlarını sahnedeki gerçek nesnelerle eşleştirir */
export function compare(found: Detection[], truth: Detection[], minConf = 0.5) {
  const used = new Set<Detection>();
  let hit = 0;
  let wrong = 0;
  for (const d of [...found].sort((a, b) => b.conf - a.conf)) {
    if (d.kind !== "kaya" && d.kind !== "numune") continue;
    let best: Detection | null = null;
    let score = 0.25;
    for (const t of truth) {
      const s = iou(d.box, t.box);
      if (t.kind === d.kind && !used.has(t) && s > score) [best, score] = [t, s];
    }
    if (best) {
      used.add(best);
      if (best.conf >= minConf) hit++;
    } else wrong++;
  }
  const missed = truth.filter((t) => (t.kind === "kaya" || t.kind === "numune") && t.conf >= minConf && !used.has(t)).length;
  return { hit, wrong, missed };
}

async function detect(canvas: HTMLCanvasElement, query: Record<string, string | number>): Promise<VisionResult> {
  const blob = await new Promise<Blob>((ok, no) => canvas.toBlob((b) => (b ? ok(b) : no(new Error("Kare kodlanamadı."))), "image/jpeg", 0.9));
  const url = `/api/vision/detect?${new URLSearchParams(Object.entries(query).map(([k, v]) => [k, String(v)]))}`;
  const res = await fetch(url, { method: "POST", body: blob, headers: { "Content-Type": "image/jpeg", "X-Requested-With": "igdir" } });
  if (res.status === 401) useSession.getState().expire();
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.detail?.code ?? "http", data?.detail?.message ?? `Sunucu hatası (${res.status}).`);
  return data as VisionResult;
}

/** Ana kameranın karelerini düzenli aralıkla sunucudaki OpenCV algılayıcısına gönderir */
export function useOpenCv(enabled: boolean, feed: FeedId) {
  useEffect(() => {
    useVision.setState({ result: null, error: null, score: null });
    if (!enabled || feed === "arm") return;
    let off = false;
    const recent: ReturnType<typeof compare>[] = [];
    (async () => {
      while (!off) {
        const t0 = performance.now();
        try {
          const canvas = await grabFrame(feed, 640);
          const { truth } = useFeedInfo.getState();
          const s = useFeeds.getState();
          const source = sourceOf(feed);
          const sim = source === "sim";
          const { mast, detections } = useTelemetry.getState().rover ?? {};
          const result = await detect(canvas, {
            camera: feed,
            hfov: !source.startsWith("ros-") ? s.hfov[feed] : ((feed === "front" && detections?.hfov) || ROVER_HFOV[feed]),
            tilt: feed === "mast" ? (mast?.tilt ?? 0) : sim ? s.mount : G.front_camera.tilt_deg,
            pan: feed === "mast" ? (mast?.pan ?? 0) : 0,
            k: sim ? lensK(s.hfov[feed], s.lens) : 0,
          });
          if (off) return;
          if (sim) {
            recent.push(compare(result.detections, truth));
            if (recent.length > 20) recent.shift();
          }
          const sum = recent.reduce((a, r) => ({ hit: a.hit + r.hit, wrong: a.wrong + r.wrong, missed: a.missed + r.missed }), { hit: 0, wrong: 0, missed: 0 });
          useVision.setState({ result, error: null, score: sim ? { ...sum, frames: recent.length } : null });
        } catch (e) {
          if (off) return;
          useVision.setState({ error: errorText(e) });
          await new Promise((r) => window.setTimeout(r, 1500));
        }
        await new Promise((r) => window.setTimeout(r, Math.max(60, 380 - (performance.now() - t0))));
      }
    })();
    return () => {
      off = true;
    };
  }, [enabled, feed]);
}
