import { useEffect, useRef, useState } from "react";
import { useTelemetry } from "@/stores/telemetry";
import { type FeedId, feedFps, publish, type SourceId, useFeedInfo, useFeeds, useStamp } from "./feeds";

const reason = (e: unknown) => {
  const name = e instanceof DOMException ? e.name : "";
  if (name === "NotAllowedError") return "Tarayıcı kamera izni vermedi. Adres çubuğundaki kamera simgesinden izin verebilirsiniz.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "Bu bilgisayarda kamera bulunamadı.";
  if (name === "NotReadableError") return "Kamera başka bir uygulama tarafından kullanılıyor.";
  return navigator.mediaDevices ? "Kamera açılamadı." : "Tarayıcı kamerası yalnızca localhost ya da HTTPS adresinde açılır.";
};

/** Gerçek görüntü kaynağı: bu bilgisayarın kamerası ya da sunucudan gelen MJPEG akışı (USB, ROS 2) */
export function RealFeed({ feed, source, onState }: { feed: FeedId; source: SourceId; onState: (error: string | null) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const img = useRef<HTMLImageElement>(null);
  const [alive, setAlive] = useState(true);
  const report = useRef(onState);
  report.current = onState;
  const mark = useStamp(source);
  const burn = useRef<string | null>(null);
  burn.current = mark.sim ? mark.text : null;

  // Köprü kopukken yayın istenmez, bağlanınca kendiliğinden açılır
  const cut = useTelemetry((s) => source.startsWith("ros-") && !s.link?.connected);
  useEffect(() => {
    if (cut) report.current("Rover bağlı değil.");
  }, [cut]);

  useEffect(() => {
    if (source !== "browser") return;
    let stream: MediaStream | null = null;
    let off = false;
    report.current(null);
    (async () => {
      try {
        if (!navigator.mediaDevices) throw new Error();
        stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
        if (off || !video.current) return stream.getTracks().forEach((t) => t.stop());
        video.current.srcObject = stream;
        await video.current.play();
      } catch (e) {
        if (!off) report.current(reason(e));
      }
    })();
    return () => {
      off = true;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [source]);

  useEffect(() => {
    let raf = 0;
    let at = 0;
    const loop = (now: number) => {
      raf = requestAnimationFrame(loop);
      if (now - at < 30) return;
      const v = video.current;
      const i = img.current;
      const [el, w, h] = v ? ([v, v.videoWidth, v.videoHeight] as const) : ([i, i?.naturalWidth ?? 0, i?.naturalHeight ?? 0] as const);
      if (!el || !w || !h || (v && v.readyState < 2)) return;
      at = now;
      publish(feed, el, 0, 0, w, h, burn.current);
      if (useFeeds.getState().main === feed) {
        const info = useFeedInfo.getState();
        if (info.size[0] !== w || info.size[1] !== h || info.truth.length || info.guide || Math.abs(info.fps - feedFps(feed)) > 1) useFeedInfo.setState({ size: [w, h], truth: [], guide: null, fps: feedFps(feed) });
      }
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [feed, source]);

  const hidden = "pointer-events-none fixed left-0 top-0 -z-10 h-[180px] w-[320px] opacity-0";
  if (source === "browser") return <video ref={video} muted playsInline aria-hidden className={hidden} />;
  return alive && !cut ? (
    <img
      ref={img}
      key={source}
      src={`/api/cameras/${source}/stream`}
      alt=""
      aria-hidden
      className={hidden}
      onLoad={() => report.current(null)}
      onError={() => {
        report.current(source.startsWith("ros-") ? "Rover bu kameradan görüntü göndermiyor." : "Görüntü akışı kesildi ya da kaynak bağlı değil.");
        setAlive(false);
        window.setTimeout(() => setAlive(true), 3000);
      }}
    />
  ) : null;
}
