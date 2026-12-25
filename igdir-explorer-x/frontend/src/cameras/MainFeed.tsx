import { Camera, Circle, CircleStop, Maximize } from "lucide-react";
import { type PointerEvent as RPointerEvent, useCallback, useEffect, useRef, useState } from "react";
import { clamp, cx, fmt } from "@/lib/format";
import { download } from "@/lib/download";
import { useMovement } from "@/live/permission";
import { useMast } from "@/stores/mast";
import { useTelemetry } from "@/stores/telemetry";
import { Button, IconButton } from "@/ui/controls";
import { Note, toast } from "@/ui/surface";
import { addSink, type Detection, feedAlive, type FeedId, feedOf, grabFrame, ROVER_HFOV, useFeedInfo, useFeeds, useSources, useStamp } from "./feeds";
import { Osd } from "./Osd";

export function useSink(feed: FeedId, main: boolean) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => (ref.current ? addSink(feed, ref.current, main) : undefined), [feed, main]);
  return ref;
}

/** Seçili kameranın büyük görüntüsü: fotoğraf, video kaydı, tam ekran. Direk kamerası sürüklenerek döner. */
export function MainFeed({ boxes, error, compact }: { boxes: Detection[]; error?: string | null; /** Küçük pencerede yalnız görüntü, çerçeveler ve düğmeler */ compact?: boolean }) {
  const { main, hfov, source: chosen, set } = useFeeds();
  const source = useSources()[main];
  const stamp = useStamp(source);
  const live = useTelemetry((s) => s.mode === "live");
  const free = useMovement().ok;
  const size = useFeedInfo((s) => s.size);
  const canvas = useSink(main, true);
  const frame = useRef<HTMLDivElement>(null);
  const mast = useMast();
  const drag = useRef<{ x: number; y: number; pan: number; tilt: number } | null>(null);
  // Bilgisayara takılı ayrı bir kamera direkle birlikte dönmez
  const turning = main === "mast" && (source === "sim" || (source === "ros-direk" && free));
  const view = source.startsWith("ros-") ? ROVER_HFOV[main] : hfov[main];
  const [recorder, setRecorder] = useState<MediaRecorder | null>(null);
  useEffect(() => () => recorder?.stop(), [recorder]);

  const photo = useCallback(async () => {
    try {
      const c = await grabFrame(main, size[0]);
      const x = c.getContext("2d")!;
      const p = useTelemetry.getState().rover?.pose;
      const f = Math.max(13, c.height * 0.024);
      const text = [stamp.text, feedOf(main).name, p ? `x ${fmt(p.x, 1)} m, y ${fmt(p.y, 1)} m` : "", new Date().toLocaleString("tr-TR")].filter(Boolean).join("   ");
      x.font = `600 ${f}px "Inter Variable", sans-serif`;
      x.fillStyle = "rgba(4,7,12,.74)";
      x.fillRect(0, c.height - f * 2, c.width, f * 2);
      x.fillStyle = { amber: "#f5b84b", cyan: "#3fe0cf", mute: "#a3b6c5", alert: "#ff6a5a" }[stamp.tone];
      x.textBaseline = "middle";
      x.fillText(text, f, c.height - f);
      c.toBlob((b) => b && download(b, `${main}-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.png`), "image/png");
      toast("Fotoğraf indirildi.");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Fotoğraf alınamadı.", "critical");
    }
  }, [main, size, stamp]);

  const record = () => {
    if (recorder) {
      recorder.stop();
      setRecorder(null);
      return;
    }
    const c = canvas.current;
    if (!c || !("MediaRecorder" in window)) return toast("Bu tarayıcı video kaydını desteklemiyor.", "warning");
    if (!feedAlive(main)) return toast("Görüntü henüz gelmedi.", "warning");
    const type = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm", "video/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
    const r = new MediaRecorder(c.captureStream(25), { mimeType: type, videoBitsPerSecond: 8_000_000 });
    const parts: Blob[] = [];
    r.ondataavailable = (e) => e.data.size && parts.push(e.data);
    r.onstop = () => {
      if (!parts.length) return toast("Kayıtta görüntü yok. Kamera görüntüsü gelirken yeniden deneyin.", "warning");
      download(new Blob(parts, { type: r.mimeType }), `${main}-${Date.now()}.${r.mimeType.includes("mp4") ? "mp4" : "webm"}`);
      toast("Video indirildi.");
    };
    r.start(500);
    // Kayıt, ekrandaki kareyle hemen başlar; yavaş aygıtta sonraki kare beklenmez
    c.getContext("2d")!.drawImage(c, 0, 0);
    setRecorder(r);
  };

  const move = (e: RPointerEvent) => {
    const d = drag.current;
    if (!d || !frame.current) return;
    const w = frame.current.clientWidth;
    mast.go(d.pan + ((e.clientX - d.x) / w) * view, d.tilt + ((e.clientY - d.y) / w) * view);
  };

  return (
    <div className="grid min-h-0 flex-1 place-items-center max-lg:block lg:[container-type:size]">
      <div
        ref={frame}
        className={cx("group relative overflow-hidden rounded-[6px] border border-line bg-void max-lg:w-full", turning && "cursor-grab touch-none active:cursor-grabbing")}
        style={{ aspectRatio: `${size[0]} / ${size[1]}`, width: `min(100cqw, calc(100cqh * ${size[0] / size[1]}))` }}
        tabIndex={turning ? 0 : undefined}
        aria-label={turning ? "Panoramik görüntü. Döndürmek için sürükleyin ya da ok tuşlarını kullanın." : undefined}
        onKeyDown={(e) => {
          if (!turning) return;
          const step = { ArrowLeft: [6, 0], ArrowRight: [-6, 0], ArrowUp: [0, 4], ArrowDown: [0, -4] }[e.key];
          if (!step) return;
          e.preventDefault();
          mast.go(mast.pan + step[0], mast.tilt + step[1]);
        }}
        onPointerDown={(e) => {
          if (!turning || (e.target as HTMLElement).closest("button")) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { x: e.clientX, y: e.clientY, pan: mast.pan, tilt: mast.tilt };
        }}
        onPointerMove={move}
        onPointerUp={() => (drag.current = null)}
        onPointerCancel={() => (drag.current = null)}
        onWheel={(e) => {
          const [a, b] = feedOf(main).range;
          if (source === "sim") set({ hfov: { ...hfov, [main]: clamp(Math.round(hfov[main] + Math.sign(e.deltaY) * 2), a, b) } });
        }}
      >
        <canvas ref={canvas} className="absolute inset-0 size-full" role="img" aria-label={`${feedOf(main).name} görüntüsü`} />
        <Osd feed={main} boxes={boxes} compact={compact} />
        {error && (
          <div className="absolute inset-0 grid place-items-center bg-void/85 p-6">
            <Note level="warning" title="Görüntü yok" className="max-w-[420px]" actions={!live && <Button size="sm" onClick={() => set({ source: { ...chosen, [main]: "sim" } })}>Simülasyona dön</Button>}>
              {error}
            </Note>
          </div>
        )}
        <div className={cx("absolute flex items-center gap-1 rounded-[5px] bg-void/60 p-0.5", compact ? "right-1.5 top-1.5" : "right-3 top-3")}>
          {recorder && <span className="live-dot mx-2 size-2 rounded-full bg-alert text-alert" role="status" aria-label="Kayıt sürüyor" />}
          <IconButton label="Fotoğraf çek" onClick={() => void photo()}>
            <Camera className="size-4" />
          </IconButton>
          <IconButton label={recorder ? "Kaydı bitir ve indir" : "Video kaydet"} active={!!recorder} onClick={record}>
            {recorder ? <CircleStop className="size-4" /> : <Circle className="size-4" />}
          </IconButton>
          <IconButton label="Tam ekran" onClick={() => (document.fullscreenElement ? void document.exitFullscreen() : void frame.current?.requestFullscreen())}>
            <Maximize className="size-4" />
          </IconButton>
        </div>
        {!compact && <p className="absolute left-3 top-[52px] text-[13px] font-medium text-ink [text-shadow:0_1px_3px_#04070c] max-sm:hidden">{feedOf(main).name}</p>}
      </div>
    </div>
  );
}
