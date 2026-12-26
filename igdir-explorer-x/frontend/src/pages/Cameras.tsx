import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Crosshair, Download, ScanSearch } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useBoxes } from "@/cameras/boxes";
import { type BoxKind, type Detection, type Detector, FEEDS, type FeedId, feedOf, RESOLUTIONS, useFeeds, useSources, useStamp } from "@/cameras/feeds";
import { FeedRenderer, shared } from "@/cameras/FeedRenderer";
import { MainFeed, useSink } from "@/cameras/MainFeed";
import { capturePanorama } from "@/cameras/panorama";
import { RealFeed } from "@/cameras/RealFeed";
import { SourceSelect } from "@/cameras/SourceSelect";
import { useVision } from "@/cameras/vision";
import { api } from "@/lib/api";
import { cx, date, fmt, pct } from "@/lib/format";
import { G } from "@/lib/spec";
import { usePoses } from "@/live/ArmControl";
import { Headlight } from "@/live/Headlight";
import { Locked, useMovement } from "@/live/permission";
import { LightControls } from "@/sim/ViewMenu";
import { PAN, TILT, useMast } from "@/stores/mast";
import { useTelemetry } from "@/stores/telemetry";
import { useView } from "@/stores/view";
import { softwareGL } from "@/lib/gl";
import { Button, IconButton, Segmented, Select, Slider, Switch } from "@/ui/controls";
import { Row } from "@/ui/readouts";
import { Dialog, LoadError, Loading, Note, Plate, Tag, toast, useAction } from "@/ui/surface";

// Algılayıcı eğitim verisi üreten betik (ml/dataset.mjs) sayfadaki sahneyi bu kapıdan kullanır
if (import.meta.env.DEV) void import("@/cameras/sample").then((m) => Object.assign(window, { __cams: { ...m, shared, useView } }));

export default function Cameras() {
  const s = useFeeds();
  const [error, setError] = useState<Partial<Record<FeedId, string | null>>>({});
  const live = useTelemetry((q) => q.mode === "live");
  const sources = useSources();
  const list = useBoxes();

  return (
    <div className="flex min-h-full flex-col gap-3 p-3 lg:grid lg:h-full lg:grid-cols-[minmax(0,1fr)_328px] 2xl:grid-cols-[minmax(0,1fr)_360px]">
      {!live && <FeedRenderer />}
      {FEEDS.map((f) => sources[f.id] !== "sim" && <RealFeed key={f.id + sources[f.id]} feed={f.id} source={sources[f.id]} onState={(e) => setError((q) => ({ ...q, [f.id]: e }))} />)}

      <div className="flex min-h-0 min-w-0 flex-col gap-3">
        <MainFeed boxes={list} error={sources[s.main] !== "sim" ? error[s.main] : null} />
        <div className="grid shrink-0 grid-cols-3 gap-3">
          {FEEDS.map((f) => (
            <Thumb key={f.id} id={f.id} error={sources[f.id] !== "sim" ? error[f.id] : null} />
          ))}
        </div>
      </div>

      <div className="flex min-h-0 flex-col gap-3 lg:overflow-y-auto [&>*]:shrink-0">
        <AimPlate feed={s.main} />
        <PicturePlate feed={s.main} />
        <DetectPlate list={list} />
        {live ? (
          <Plate title="Far">
            <Headlight />
          </Plate>
        ) : (
          <Plate title="Işık ve hava" meta={sources[s.main] !== "sim" ? "yalnızca simülasyon" : undefined}>
            <LightControls />
          </Plate>
        )}
      </div>
    </div>
  );
}

function Thumb({ id, error }: { id: FeedId; error?: string | null }) {
  const { main, set } = useFeeds();
  const source = useSources()[id];
  const stamp = useStamp(source);
  const ref = useSink(id, false);
  const on = main === id;
  const f = feedOf(id);
  return (
    <button type="button" aria-pressed={on} onClick={() => set({ main: id })} className={cx("group relative overflow-hidden rounded-[6px] border text-left transition-colors", on ? "border-cyan" : "border-line hover:border-line-strong")}>
      <canvas ref={ref} className="block aspect-video w-full bg-plate lg:max-h-[180px] lg:object-cover lg:object-top" aria-hidden />
      {error && <span className="absolute inset-0 grid place-items-center bg-void/80 px-3 text-center text-[12px] text-amber">Görüntü yok</span>}
      <span className="absolute inset-x-0 bottom-0 flex items-end justify-between gap-2 bg-gradient-to-t from-void/90 to-transparent px-2.5 pb-1.5 pt-6">
        <span className={cx("text-[13px] font-medium", on ? "text-cyan" : "text-ink")}>{f.name}</span>
        {source !== "sim" && <Tag tone={stamp.tone}>{stamp.sim ? "Simülasyon" : stamp.tone === "cyan" ? "Gerçek" : "Canlı"}</Tag>}
      </span>
    </button>
  );
}

// ------------------------------------------------------------------ kamera yönü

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
  const live = useTelemetry((s) => s.mode === "live");
  const { ok, why } = useMovement();
  const [auto] = useAction(m.scan, "Direk kendiliğinden tarıyor.");
  const [pano, setPano] = useState<{ p: number; url?: string } | null>(null);
  const job = useRef<AbortController | null>(null);
  useEffect(() => () => job.current?.abort(), []);
  const capture = async () => {
    const { signal } = (job.current = new AbortController());
    setPano({ p: 0 });
    try {
      const c = await capturePanorama((p) => signal.aborted || setPano({ p }), { signal, ...(softwareGL() && { height: 360, slices: 48 }) });
      const blob = await new Promise<Blob | null>((r) => c.toBlob(r, "image/jpeg", 0.92));
      if (!blob) throw new Error("Panorama üretilemedi.");
      if (!signal.aborted) setPano({ p: 1, url: URL.createObjectURL(blob) });
    } catch (e) {
      if (signal.aborted) return;
      setPano(null);
      toast(e instanceof Error ? e.message : "Panorama üretilemedi.", "critical");
    }
  };
  const close = () => {
    job.current?.abort();
    if (pano?.url) URL.revokeObjectURL(pano.url);
    setPano(null);
  };
  return (
    <div className="space-y-2.5">
      <div className="flex items-center gap-4">
        <div className="grid shrink-0 grid-cols-3 gap-0.5 rounded-[5px] border border-line bg-void/50 p-1">
          <span />
          <IconButton label="Yukarı bak" disabled={!ok} onClick={() => m.go(m.pan, m.tilt + 5)}>
            <ChevronUp className="size-4" />
          </IconButton>
          <span />
          <IconButton label="Sola bak" disabled={!ok} onClick={() => m.go(m.pan + 10, m.tilt)}>
            <ChevronLeft className="size-4" />
          </IconButton>
          <IconButton label="Öne bak" disabled={!ok} onClick={() => m.go(0, -8)}>
            <Crosshair className="size-4" />
          </IconButton>
          <IconButton label="Sağa bak" disabled={!ok} onClick={() => m.go(m.pan - 10, m.tilt)}>
            <ChevronRight className="size-4" />
          </IconButton>
          <span />
          <IconButton label="Aşağı bak" disabled={!ok} onClick={() => m.go(m.pan, m.tilt - 5)}>
            <ChevronDown className="size-4" />
          </IconButton>
          <span />
        </div>
        <div className="min-w-0 flex-1 space-y-2">
          <Slider label="Yatay" disabled={!ok} min={PAN[0]} max={PAN[1]} value={Math.round(m.pan)} onChange={(v) => m.go(v, m.tilt)} display={`${fmt(m.pan)}°`} />
          <Slider label="Dikey" disabled={!ok} min={TILT[0]} max={TILT[1]} value={Math.round(m.tilt)} onChange={(v) => m.go(m.pan, v)} display={`${fmt(m.tilt)}°`} />
        </div>
      </div>
      {why && <Locked why={why} />}
      {!live && (
        <div className="grid grid-cols-2 gap-2">
          <Button size="sm" variant={m.auto ? "amber" : "line"} onClick={() => void auto()}>
            {m.auto ? "Otomatik tarıyor" : "Otomatik tara"}
          </Button>
          <Button size="sm" busy={!!pano && !pano.url} onClick={() => void capture()}>
            360° panorama
          </Button>
        </div>
      )}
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
            <p>{pano?.p ? "Çevre dilim dilim çiziliyor" : "3B sahne hazırlanıyor"}</p>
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
  const live = useTelemetry((s) => s.mode === "live");
  if (live) return <p className="text-[12.5px] leading-[18px] text-faint">Tasarımdaki montaj açısı {fmt(G.front_camera.tilt_deg)}°. Kamera gövdeye sabittir, uzaktan döndürülemez.</p>;
  return (
    <div className="space-y-2">
      <Slider label="Montaj açısı" min={-35} max={15} value={mount} onChange={(v) => set({ mount: v })} display={`${fmt(mount)}°`} hint={mount === G.front_camera.tilt_deg ? "Tasarımdaki açı." : `Tasarımda ${fmt(G.front_camera.tilt_deg)}°. Bu ayar yalnızca simülasyon görüntüsünü değiştirir.`} />
      <Switch checked={guides} onChange={(v) => set({ guides: v })} label="Uzaklık çizgileri" hint="Zeminde 1, 2 ve 4 metre; kesik çizgiler teker koridoru." />
    </div>
  );
}

function ArmAim() {
  const poses = usePoses();
  const arm = useTelemetry((s) => s.rover?.arm);
  const [go, busy] = useAction((pose: string) => api.post("/api/rover/arm", { pose }));
  const { ok, why } = useMovement();
  const near = (q: number[]) => !!arm && q.every((v, i) => Math.abs(v - (arm.q[i] ?? 999)) < 3);
  const home = poses.data?.find((p) => p.id === "home");
  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap gap-1.5">
        {poses.data?.map((p) => (
          <Button key={p.id} size="sm" variant={near(p.q) ? "amber" : "line"} disabled={busy || !ok} onClick={() => void go(p.id)}>
            {p.name}
          </Button>
        ))}
      </div>
      {why && <Locked why={why} />}
      {home && near(home.q) && <p className="text-[12.5px] leading-[18px] text-amber">Kol katlı, kamera zemini görmüyor. Zemini görmek için İnceleme pozunu seçin.</p>}
      {arm?.tip && <p className="num text-[12.5px] text-faint">Kol ucu: önde {fmt(arm.tip[0] * 100)} cm, yerden {fmt(arm.tip[2] * 100)} cm</p>}
    </div>
  );
}

// ------------------------------------------------------------------ görüntü ayarları

function PicturePlate({ feed }: { feed: FeedId }) {
  const s = useFeeds();
  const source = useSources()[feed];
  const stamp = useStamp(source);
  const sim = source === "sim";
  const [a, b] = feedOf(feed).range;
  return (
    <Plate title="Görüntü" actions={<Tag tone={stamp.tone}>{stamp.text}</Tag>}>
      <div className="space-y-3">
        <SourceSelect feed={feed} label="Kaynak" />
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
          <p className="text-[12.5px] leading-[18px] text-soft">{source === "browser" ? __WEB__ ? "Görüntü bu cihazdan çıkmaz. OpenCV algılama da bu tarayıcıda çalışır." : "Görüntü bu tarayıcıda kalır. Yalnızca OpenCV algılama açıkken kareler bu platformun kendi sunucusunda işlenir." : source.startsWith("ros-") ? "Görüntü rover'dan ROS 2 köprüsüyle gelir. Yalnız izlenirken aktarılır, Wi-Fi boşuna dolmaz." : "Görüntü, platform sunucusundan MJPEG akışı olarak gelir."}</p>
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
  const live = useTelemetry((q) => q.mode === "live");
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
          live ? { value: "sim", label: "Rover", hint: "Rover'ın bilgisayarında çalışan algılayıcı" } : { value: "sim", label: "Simüle", hint: "Sahnedeki nesnelerin bilinen konumundan" },
          { value: "opencv", label: live ? "Platform" : "OpenCV", hint: __WEB__ ? "Yalnızca görüntü pikselleriyle, bu tarayıcıda" : "Yalnızca görüntü pikselleriyle, platform sunucusunda" },
        ]}
      />
      <p className="mt-2 text-[12.5px] leading-[18px] text-faint">
        {s.detector === "off" && "Çerçeveler gizli."}
        {s.detector === "sim" && live && (s.main === "front" ? "Çerçeveler rover'ın bilgisayarındaki algılayıcıdan, saniyede iki kez gelir." : "Rover yalnız ön kamerada algılama yapar. Bu görüntü için Platform'u seçin.")}
        {s.detector === "sim" && !live && "DEMO: Çerçeveler sahnenin bilinen geometrisinden gelir, görüntü işleme yapılmaz. Güven değeri boyut, uzaklık ve ışığa göre modellenir."}
        {cv && `Kareler ${__WEB__ ? "bu tarayıcıdaki" : "sunucudaki"} OpenCV algılayıcısında, yalnızca görüntü pikselleriyle işlenir. Uzaklık yalnızca güvenilir olduğu yakın bölgede verilir. `}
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
          <Metric label="İşlem" value={`${fmt(result.ms)} ms`} hint="Kare başına hesap süresi" />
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
