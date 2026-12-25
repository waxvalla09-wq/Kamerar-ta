import { useQuery } from "@tanstack/react-query";
import { Camera, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Circle, CircleStop, Crosshair, Download, Maximize, ScanSearch } from "lucide-react";
import { type PointerEvent as RPointerEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { addSink, type BoxKind, type Detection, type Detector, feedAlive, FEEDS, type FeedId, grabFrame, RESOLUTIONS, type SourceId, useFeedInfo, useFeeds } from "@/cameras/feeds";
import { FeedRenderer, shared } from "@/cameras/FeedRenderer";
import { Osd } from "@/cameras/Osd";
import { capturePanorama } from "@/cameras/panorama";
import { RealFeed } from "@/cameras/RealFeed";
import { useOpenCv, useVision } from "@/cameras/vision";
import { api } from "@/lib/api";
import { clamp, cx, date, fmt, pct } from "@/lib/format";
import { G } from "@/lib/spec";
import { download } from "@/lib/download";
import { LightControls } from "@/sim/ViewMenu";
import { useTelemetry } from "@/stores/telemetry";
import { useView } from "@/stores/view";
import { softwareGL } from "@/three/pace";
import { Button, IconButton, Segmented, Select, Slider, Switch } from "@/ui/controls";
import { Row } from "@/ui/readouts";
import { Dialog, LoadError, Loading, Note, Plate, Tag, toast, useAction } from "@/ui/surface";

// Algılayıcı eğitim verisi üreten betik (ml/dataset.mjs) sayfadaki sahneyi bu kapıdan kullanır
if (import.meta.env.DEV) void import("@/cameras/sample").then((m) => Object.assign(window, { __cams: { ...m, shared, useView } }));

const feedOf = (id: FeedId) => FEEDS.find((f) => f.id === id)!;

export default function Cameras() {
  const s = useFeeds();
  const [error, setError] = useState<Partial<Record<FeedId, string | null>>>({});
  const vision = useVision();
  const truth = useFeedInfo((q) => q.truth);
  const real = s.source[s.main] !== "sim";
  const cv = s.detector === "opencv";
  useOpenCv(cv, s.main);
  const list = useMemo(() => {
    const src = cv ? (vision.result?.detections ?? []) : s.detector === "sim" && !real ? truth : [];
    return src.filter((d) => !s.hidden.includes(d.kind)).slice(0, 40);
  }, [cv, vision.result, truth, s.detector, s.hidden, real]);

  return (
    <div className="flex min-h-full flex-col gap-3 p-3 lg:grid lg:h-full lg:grid-cols-[minmax(0,1fr)_328px] 2xl:grid-cols-[minmax(0,1fr)_360px]">
      <FeedRenderer />
      {FEEDS.map((f) => s.source[f.id] !== "sim" && <RealFeed key={f.id + s.source[f.id]} feed={f.id} source={s.source[f.id]} onState={(e) => setError((q) => ({ ...q, [f.id]: e }))} />)}

      <div className="flex min-h-0 min-w-0 flex-col gap-3">
        <MainFeed boxes={list} error={real ? error[s.main] : null} />
        <div className="grid shrink-0 grid-cols-3 gap-3">
          {FEEDS.map((f) => (
            <Thumb key={f.id} id={f.id} error={s.source[f.id] !== "sim" ? error[f.id] : null} />
          ))}
        </div>
      </div>

      <div className="flex min-h-0 flex-col gap-3 lg:overflow-y-auto [&>*]:shrink-0">
        <AimPlate feed={s.main} />
        <PicturePlate feed={s.main} />
        <DetectPlate list={list} />
        <Plate title="Işık ve hava" meta={real ? "yalnızca simülasyon" : undefined}>
          <LightControls />
        </Plate>
      </div>
    </div>
  );
}

function useSink(feed: FeedId, main: boolean) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => (ref.current ? addSink(feed, ref.current, main) : undefined), [feed, main]);
  return ref;
}

function MainFeed({ boxes, error }: { boxes: Detection[]; error?: string | null }) {
  const { main, hfov, source, set } = useFeeds();
  const size = useFeedInfo((s) => s.size);
  const canvas = useSink(main, true);
  const frame = useRef<HTMLDivElement>(null);
  const mast = useMast();
  const drag = useRef<{ x: number; y: number; pan: number; tilt: number } | null>(null);
  const turning = main === "mast" && source.mast === "sim";
  const [recorder, setRecorder] = useState<MediaRecorder | null>(null);
  useEffect(() => () => recorder?.stop(), [recorder]);

  const photo = useCallback(async () => {
    try {
      const c = await grabFrame(main, size[0]);
      const x = c.getContext("2d")!;
      const p = useTelemetry.getState().rover?.pose;
      const f = Math.max(13, c.height * 0.024);
      const text = [source[main] === "sim" ? "SIMULATION" : "GERÇEK KAMERA", feedOf(main).name, p ? `x ${fmt(p.x, 1)} m, y ${fmt(p.y, 1)} m` : "", new Date().toLocaleString("tr-TR")].filter(Boolean).join("   ");
      x.font = `600 ${f}px "Inter Variable", sans-serif`;
      x.fillStyle = "rgba(4,7,12,.74)";
      x.fillRect(0, c.height - f * 2, c.width, f * 2);
      x.fillStyle = source[main] === "sim" ? "#f5b84b" : "#3fe0cf";
      x.textBaseline = "middle";
      x.fillText(text, f, c.height - f);
      c.toBlob((b) => b && download(b, `${main}-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.png`), "image/png");
      toast("Fotoğraf indirildi.");
    } catch (e) {
      toast(e instanceof Error ? e.message : "Fotoğraf alınamadı.", "critical");
    }
  }, [main, size, source]);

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
    mast.go(d.pan + ((e.clientX - d.x) / w) * hfov.mast, d.tilt + ((e.clientY - d.y) / w) * hfov.mast);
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
          if (source[main] === "sim") set({ hfov: { ...hfov, [main]: clamp(Math.round(hfov[main] + Math.sign(e.deltaY) * 2), a, b) } });
        }}
      >
        <canvas ref={canvas} className="absolute inset-0 size-full" role="img" aria-label={`${feedOf(main).name} görüntüsü`} />
        <Osd feed={main} boxes={boxes} />
        {error && (
          <div className="absolute inset-0 grid place-items-center bg-void/85 p-6">
            <Note level="warning" title="Görüntü yok" className="max-w-[420px]" actions={<Button size="sm" onClick={() => set({ source: { ...source, [main]: "sim" } })}>Simülasyona dön</Button>}>
              {error}
            </Note>
          </div>
        )}
        <div className="absolute right-3 top-3 flex items-center gap-1 rounded-[5px] bg-void/60 p-0.5">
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
        <p className="absolute left-3 top-[52px] text-[13px] font-medium text-ink [text-shadow:0_1px_3px_#04070c] max-sm:hidden">{feedOf(main).name}</p>
      </div>
    </div>
  );
}

function Thumb({ id, error }: { id: FeedId; error?: string | null }) {
  const { main, source, set } = useFeeds();
  const ref = useSink(id, false);
  const on = main === id;
  const f = feedOf(id);
  return (
    <button type="button" aria-pressed={on} onClick={() => set({ main: id })} className={cx("group relative overflow-hidden rounded-[6px] border text-left transition-colors", on ? "border-cyan" : "border-line hover:border-line-strong")}>
      <canvas ref={ref} className="block aspect-video w-full bg-plate lg:max-h-[180px] lg:object-cover" aria-hidden />
      {error && <span className="absolute inset-0 grid place-items-center bg-void/80 px-3 text-center text-[12px] text-amber">Görüntü yok</span>}
      <span className="absolute inset-x-0 bottom-0 flex items-end justify-between gap-2 bg-gradient-to-t from-void/90 to-transparent px-2.5 pb-1.5 pt-6">
        <span className={cx("text-[13px] font-medium", on ? "text-cyan" : "text-ink")}>{f.name}</span>
        {source[id] !== "sim" && <Tag tone="cyan">Gerçek</Tag>}
      </span>
    </button>
  );
}

// ------------------------------------------------------------------ kamera yönü

/** Direk komutları: ara değerler arayüzde hemen görünür, sunucuya en çok saniyede sekiz kez gider */
function useMast() {
  const real = useTelemetry((s) => s.rover?.mast);
  const [want, setWant] = useState<{ pan: number; tilt: number } | null>(null);
  const timer = useRef(0);
  const next = useRef<{ pan: number; tilt: number } | null>(null);
  const flush = useCallback(() => {
    if (!next.current) {
      timer.current = 0;
      window.setTimeout(() => !timer.current && setWant(null), 900);
      return;
    }
    const { pan, tilt } = next.current;
    next.current = null;
    void api.post("/api/rover/mast", { pan, tilt }).catch((e) => toast(e.message, "critical"));
    timer.current = window.setTimeout(flush, 125);
  }, []);
  const go = useCallback(
    (pan: number, tilt: number) => {
      const p = { pan: clamp(pan, G_PAN[0], G_PAN[1]), tilt: clamp(tilt, G_TILT[0], G_TILT[1]) };
      setWant(p);
      next.current = p;
      if (!timer.current) flush();
    },
    [flush],
  );
  return { pan: want?.pan ?? real?.pan ?? 0, tilt: want?.tilt ?? real?.tilt ?? 0, auto: real?.auto ?? false, go };
}
const G_PAN = [-170, 170] as const;
const G_TILT = [-45, 40] as const;

function AimPlate({ feed }: { feed: FeedId }) {
  const f = feedOf(feed);
  return (
    <Plate title={f.name}>
      <p className="mb-3 text-[13px] leading-5 text-soft">{f.text}</p>
      {feed === "mast" && <MastAim />}
      {feed === "front" && <FrontAim />}
      {feed === "arm" && <ArmAim />}
    </Plate>
  );
}

function MastAim() {
  const m = useMast();
  const [auto] = useAction(() => api.post("/api/rover/mast", { auto: true }), "Direk kendiliğinden tarıyor.");
  const [pano, setPano] = useState<{ p: number; url?: string } | null>(null);
  const capture = async () => {
    setPano({ p: 0 });
    try {
      const c = await capturePanorama((p) => setPano({ p }), softwareGL() ? { height: 360, slices: 48 } : undefined);
      const blob = await new Promise<Blob | null>((r) => c.toBlob(r, "image/jpeg", 0.92));
      setPano({ p: 1, url: blob ? URL.createObjectURL(blob) : undefined });
    } catch (e) {
      setPano(null);
      toast(e instanceof Error ? e.message : "Panorama üretilemedi.", "critical");
    }
  };
  const close = () => {
    if (pano?.url) URL.revokeObjectURL(pano.url);
    setPano(null);
  };
  return (
    <div className="space-y-2.5">
      <div className="flex items-center gap-4">
        <div className="grid shrink-0 grid-cols-3 gap-0.5 rounded-[5px] border border-line bg-void/50 p-1">
          <span />
          <IconButton label="Yukarı bak" onClick={() => m.go(m.pan, m.tilt + 5)}>
            <ChevronUp className="size-4" />
          </IconButton>
          <span />
          <IconButton label="Sola bak" onClick={() => m.go(m.pan + 10, m.tilt)}>
            <ChevronLeft className="size-4" />
          </IconButton>
          <IconButton label="Öne bak" onClick={() => m.go(0, -8)}>
            <Crosshair className="size-4" />
          </IconButton>
          <IconButton label="Sağa bak" onClick={() => m.go(m.pan - 10, m.tilt)}>
            <ChevronRight className="size-4" />
          </IconButton>
          <span />
          <IconButton label="Aşağı bak" onClick={() => m.go(m.pan, m.tilt - 5)}>
            <ChevronDown className="size-4" />
          </IconButton>
          <span />
        </div>
        <div className="min-w-0 flex-1 space-y-2">
          <Slider label="Yatay" min={G_PAN[0]} max={G_PAN[1]} value={Math.round(m.pan)} onChange={(v) => m.go(v, m.tilt)} display={`${fmt(m.pan)}°`} />
          <Slider label="Dikey" min={G_TILT[0]} max={G_TILT[1]} value={Math.round(m.tilt)} onChange={(v) => m.go(m.pan, v)} display={`${fmt(m.tilt)}°`} />
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <Button size="sm" variant={m.auto ? "amber" : "line"} onClick={() => void auto()}>
          {m.auto ? "Otomatik tarıyor" : "Otomatik tara"}
        </Button>
        <Button size="sm" busy={!!pano && !pano.url} onClick={() => void capture()}>
          360° panorama
        </Button>
      </div>
      <Dialog
        open={!!pano}
        onClose={close}
        width={1180}
        title="360° panorama"
        footer={
          pano?.url && (
            <a href={pano.url} download={`panorama-${Date.now()}.jpg`} className="inline-flex h-9 items-center gap-2 rounded-[4px] bg-cyan px-3.5 text-[13px] font-medium text-void hover:bg-[#7cf2e5]">
              <Download className="size-4" />
              İndir
            </a>
          )
        }
      >
        {pano?.url ? (
          <div className="overflow-x-auto rounded-[4px]">
            <img src={pano.url} alt="Rover'ın çevresinin 360 derecelik simülasyon görüntüsü" className="h-[min(56dvh,560px)] w-auto max-w-none" />
          </div>
        ) : (
          <div className="py-10 text-center" role="status">
            <p>Çevre dilim dilim çiziliyor</p>
            <div className="mx-auto mt-3 h-1.5 w-64 overflow-hidden rounded-[2px] bg-line">
              <div className="h-full bg-cyan transition-[width]" style={{ width: `${(pano?.p ?? 0) * 100}%` }} />
            </div>
          </div>
        )}
      </Dialog>
    </div>
  );
}

function FrontAim() {
  const { mount, guides, set } = useFeeds();
  return (
    <div className="space-y-2">
      <Slider label="Montaj açısı" min={-35} max={15} value={mount} onChange={(v) => set({ mount: v })} display={`${fmt(mount)}°`} hint={mount === G.front_camera.tilt_deg ? "Tasarımdaki açı." : `Tasarımda ${fmt(G.front_camera.tilt_deg)}°. Bu ayar yalnızca simülasyon görüntüsünü değiştirir.`} />
      <Switch checked={guides} onChange={(v) => set({ guides: v })} label="Uzaklık çizgileri" hint="Zeminde 1, 2 ve 4 metre; kesik çizgiler teker koridoru." />
    </div>
  );
}

function ArmAim() {
  const poses = useQuery({ queryKey: ["arm-poses"], queryFn: () => api.get<{ id: string; name: string; q: number[] }[]>("/api/rover/arm/poses"), staleTime: Infinity });
  const arm = useTelemetry((s) => s.rover?.arm);
  const [go, busy] = useAction((pose: string) => api.post("/api/rover/arm", { pose }));
  const near = (q: number[]) => !!arm && q.every((v, i) => Math.abs(v - (arm.q[i] ?? 999)) < 3);
  const home = poses.data?.find((p) => p.id === "home");
  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap gap-1.5">
        {poses.data?.map((p) => (
          <Button key={p.id} size="sm" variant={near(p.q) ? "amber" : "line"} disabled={busy} onClick={() => void go(p.id)}>
            {p.name}
          </Button>
        ))}
      </div>
      {home && near(home.q) && <p className="text-[12.5px] leading-[18px] text-amber">Kol katlı, kamera zemini görmüyor. Zemini görmek için İnceleme pozunu seçin.</p>}
      {arm?.tip && <p className="num text-[12.5px] text-faint">Kol ucu: önde {fmt(arm.tip[0] * 100)} cm, yerden {fmt(arm.tip[2] * 100)} cm</p>}
    </div>
  );
}

// ------------------------------------------------------------------ görüntü ayarları

interface CameraSource {
  id: SourceId;
  kind: string;
  name: string;
  available: boolean;
}

function PicturePlate({ feed }: { feed: FeedId }) {
  const s = useFeeds();
  const sources = useQuery({ queryKey: ["cameras"], queryFn: () => api.get<CameraSource[]>("/api/cameras"), refetchInterval: 8000 });
  const sim = s.source[feed] === "sim";
  const [a, b] = feedOf(feed).range;
  return (
    <Plate title="Görüntü" actions={sim ? <Tag tone="amber">SIMULATION</Tag> : <Tag tone="cyan">GERÇEK KAMERA</Tag>}>
      <div className="space-y-3">
        <Select label="Kaynak" value={s.source[feed]} onChange={(e) => s.set({ source: { ...s.source, [feed]: e.target.value as SourceId } })}>
          <option value="sim">3B sahne (simülasyon)</option>
          <option value="browser">Bu bilgisayarın kamerası</option>
          {sources.data?.map((c) => (
            <option key={c.id} value={c.id} disabled={!c.available}>
              {c.name}
              {c.available ? "" : " (bağlı değil)"}
            </option>
          ))}
        </Select>
        {sim ? (
          <>
            <Select label="Çözünürlük" value={s.height} onChange={(e) => s.set({ height: Number(e.target.value) })}>
              {RESOLUTIONS.map((r) => (
                <option key={r.h} value={r.h}>
                  {r.w} × {r.h}
                </option>
              ))}
            </Select>
            <Slider label="Görüş açısı (yatay)" min={a} max={b} value={s.hfov[feed]} onChange={(v) => s.set({ hfov: { ...s.hfov, [feed]: v } })} display={`${fmt(s.hfov[feed])}°`} />
            <Slider label="Pozlama" min={0.4} max={2.2} step={0.05} value={s.exposure} onChange={(exposure) => s.set({ exposure })} display={`${fmt(s.exposure, 2)}x`} />
            <div>
              <Switch checked={s.lens} onChange={(lens) => s.set({ lens })} label="Mercek etkisi" hint="Geniş açıda fıçı bozulması ve köşe kararması." />
              <Switch checked={s.noise} onChange={(noise) => s.set({ noise })} label="Algılayıcı gürültüsü" hint="Gece belirgin biçimde artar." />
            </div>
            {softwareGL() && <p className="text-[12px] leading-4 text-faint">Bu tarayıcı ekran kartını kullanmıyor. Kare hızı ve çözünürlük (en çok 960 × 540) sınırlandı.</p>}
          </>
        ) : (
          <p className="text-[12.5px] leading-[18px] text-soft">{s.source[feed] === "browser" ? "Görüntü bu tarayıcıda kalır. Yalnızca OpenCV algılama açıkken kareler bu platformun kendi sunucusunda işlenir." : "Görüntü, platform sunucusundan MJPEG akışı olarak gelir."}</p>
        )}
      </div>
    </Plate>
  );
}

// ------------------------------------------------------------------ algılama

interface ClassScore {
  threshold: number;
  precision: number;
  recall: number;
  objects: number;
  near: { recall: number; objects: number };
}
interface RangeError {
  median: number;
  p90: number;
  n: number;
}
interface DetectorInfo {
  classes: Record<"kaya" | "numune", ClassScore>;
  distance_error: { all: RangeError | null; near: RangeError | null };
  train_frames: number;
  test_frames: number;
  train_worlds: number;
  test_worlds: number;
  parameters: number;
  trained_at: string;
  size_kb: number;
}

function DetectorDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const q = useQuery({ queryKey: ["vision-model"], queryFn: () => api.get<DetectorInfo>("/api/vision/model"), enabled: open, staleTime: Infinity });
  const m = q.data;
  return (
    <Dialog open={open} onClose={onClose} title="Algılayıcının başarımı" width={620}>
      {q.isError && <LoadError error={q.error} retry={() => void q.refetch()} />}
      {q.isPending && <Loading />}
      {m && (
        <div className="space-y-4 text-[13.5px] leading-5 text-soft">
          <Note level="warning" title="Gerçek kamerada ölçülmedi">
            Bu küçük sinir ağı yalnızca bu platformun 3B sahnesinden alınan karelerle eğitildi. Gerçek arazi görüntüsünde sonuç farklı olur. Gerçek kareler toplandığında yeniden eğitilmelidir.
          </Note>
          <table className="table w-full">
            <thead>
              <tr>
                <th>Nesne</th>
                <th className="r">Kesinlik</th>
                <th className="r">Duyarlılık</th>
                <th className="r">5 m içinde duyarlılık</th>
                <th className="r">Sınanan nesne</th>
              </tr>
            </thead>
            <tbody>
              {(["kaya", "numune"] as const).map((k) => (
                <tr key={k}>
                  <td>{k === "kaya" ? "Kaya" : "Numune alanı"}</td>
                  <td className="num r">{pct(m.classes[k].precision)}</td>
                  <td className="num r">{pct(m.classes[k].recall)}</td>
                  <td className="num r">{pct(m.classes[k].near.recall)}</td>
                  <td className="num r">{fmt(m.classes[k].objects)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>Kesinlik, bulunan nesnelerin ne kadarının gerçekten var olduğudur. Duyarlılık, var olan nesnelerin ne kadarının bulunduğudur.</p>
          <div>
            <Row label="Eğitim">{`${fmt(m.train_frames)} kare, ${m.train_worlds} arazi`}</Row>
            <Row label="Sınama">{`${fmt(m.test_frames)} kare, eğitimde kullanılmayan ${m.test_worlds} arazi`}</Row>
            {m.distance_error.near && <Row label="Uzaklık hatası, 4 m içinde">{`ortanca ${pct(m.distance_error.near.median)}`}</Row>}
            {m.distance_error.all && <Row label="Uzaklık hatası, bütün ölçümler">{`ortanca ${pct(m.distance_error.all.median)}`}</Row>}
            <Row label="Ağ">{`${fmt(m.parameters)} parametre, ${fmt(m.size_kb)} KB`}</Row>
            <Row label="Eğitim tarihi">{date(m.trained_at)}</Row>
          </div>
        </div>
      )}
    </Dialog>
  );
}

const KINDS: { id: BoxKind; label: string }[] = [
  { id: "kaya", label: "Kaya" },
  { id: "numune", label: "Numune" },
  { id: "tehlike", label: "Tehlike" },
  { id: "istasyon", label: "Üs" },
];

function DetectPlate({ list }: { list: Detection[] }) {
  const s = useFeeds();
  const { result, error, score } = useVision();
  const cv = s.detector === "opencv";
  const [about, setAbout] = useState(false);
  const sorted = [...list].sort((p, q) => Number(!!q.threat) - Number(!!p.threat) || (p.distance ?? 99) - (q.distance ?? 99));
  const found = score && score.hit + score.wrong;
  const real = score && score.hit + score.missed;
  return (
    <Plate title="Algılama" meta={list.length ? `${list.length} nesne` : undefined}>
      <Segmented<Detector>
        label="Algılama yöntemi"
        stretch
        value={s.detector}
        onChange={(detector) => s.set({ detector })}
        options={[
          { value: "off", label: "Kapalı" },
          { value: "sim", label: "Simüle", hint: "Sahnedeki nesnelerin bilinen konumundan" },
          { value: "opencv", label: "OpenCV", hint: "Yalnızca görüntü pikselleriyle" },
        ]}
      />
      <p className="mt-2 text-[12.5px] leading-[18px] text-faint">
        {s.detector === "off" && "Çerçeveler gizli."}
        {s.detector === "sim" && "DEMO: Çerçeveler sahnenin bilinen geometrisinden gelir, görüntü işleme yapılmaz. Güven değeri boyut, uzaklık ve ışığa göre modellenir."}
        {cv && "Kareler sunucudaki OpenCV algılayıcısında, yalnızca görüntü pikselleriyle işlenir. Uzaklık yalnızca güvenilir olduğu yakın bölgede verilir. "}
        {cv && (
          <button type="button" onClick={() => setAbout(true)} className="text-cyan underline decoration-cyan/40 underline-offset-2 hover:decoration-cyan">
            Algılayıcının başarımı
          </button>
        )}
      </p>
      <DetectorDialog open={about} onClose={() => setAbout(false)} />
      {cv && error && <p className="mt-2 text-[12.5px] leading-[18px] text-alert">{error}</p>}
      {cv && result && (
        <div className="num mt-2 grid grid-cols-3 gap-2 text-[12.5px]">
          <Metric label="Kesinlik" value={score && found ? `%${fmt((score.hit / found) * 100)}` : "—"} hint="Bulunan nesnelerin ne kadarı gerçekten var" />
          <Metric label="Duyarlılık" value={score && real ? `%${fmt((score.hit / real) * 100)}` : "—"} hint="Var olan nesnelerin ne kadarı bulundu" />
          <Metric label="İşlem" value={`${fmt(result.ms)} ms`} hint="Sunucuda kare başına süre" />
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-1">
        {KINDS.map((k) => {
          const on = !s.hidden.includes(k.id);
          return (
            <button key={k.id} type="button" aria-pressed={on} onClick={() => s.set({ hidden: on ? [...s.hidden, k.id] : s.hidden.filter((h) => h !== k.id) })} className={cx("h-6 rounded-[3px] border px-2 text-[12px] transition-colors", on ? "border-line-strong bg-white/[0.05] text-ink" : "border-line text-faint")}>
              {k.label}
            </button>
          );
        })}
      </div>
      <ul className="mt-2 max-h-[220px] overflow-y-auto">
        {sorted.map((d) => (
          <li key={d.id} className="flex items-center gap-2 border-t border-line/70 py-1.5 text-[13px] leading-5">
            <span className={cx("min-w-0 flex-1 truncate", d.threat ? "font-medium text-alert" : "text-ink")}>{d.threat ? `Engel: ${d.label}` : d.label}</span>
            <span className="num w-14 text-right text-soft">{d.distance === null ? "—" : `${fmt(d.distance, 1)} m`}</span>
            <span className="flex w-[74px] items-center gap-1.5" title="Güven">
              <span className="h-1 flex-1 overflow-hidden rounded-[1px] bg-line">
                <span className="block h-full bg-s1" style={{ width: `${d.conf * 100}%` }} />
              </span>
              <span className="num w-8 text-right text-[12px] text-soft">%{fmt(d.conf * 100)}</span>
            </span>
          </li>
        ))}
        {!sorted.length && s.detector !== "off" && (
          <li className="flex items-center gap-2 border-t border-line/70 py-2 text-[13px] text-faint">
            <ScanSearch className="size-4" />
            Kadrajda nesne yok.
          </li>
        )}
      </ul>
    </Plate>
  );
}

const Metric = ({ label, value, hint }: { label: string; value: string; hint: string }) => (
  <div title={hint}>
    <div className="text-[11.5px] text-faint">{label}</div>
    <div className="text-[14px] font-medium text-ink">{value}</div>
  </div>
);
