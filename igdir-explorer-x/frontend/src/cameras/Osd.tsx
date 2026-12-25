import { TriangleAlert } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { cx, fmt } from "@/lib/format";
import { useTelemetry } from "@/stores/telemetry";
import { type Detection, type FeedId, ROVER_HFOV, useFeedInfo, useFeeds, useSources } from "./feeds";

const LOOK: Record<Detection["kind"], string> = { kaya: "#a9d8f5", numune: "#3fe0cf", tehlike: "#f5b84b", istasyon: "#e8f1f7" };
const colorOf = (d: Detection) => (d.threat ? "#ff6b61" : LOOK[d.kind]);

/** Algılanan nesnelerin köşe çizgili çerçeveleri */
export function Boxes({ list, dashed }: { list: Detection[]; dashed?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState([1000, 560]);
  useEffect(() => {
    const el = ref.current?.parentElement;
    if (!el) return;
    const o = new ResizeObserver(() => setSize([el.clientWidth, el.clientHeight]));
    o.observe(el);
    return () => o.disconnect();
  }, []);
  // Üst üste binen etiketlerden yalnızca önemli olan yazılır: önce engeller, sonra yakın olanlar
  const labelled = useMemo(() => {
    const taken: [number, number, number, number][] = [];
    const out = new Set<string>();
    for (const d of [...list].sort((a, b) => Number(!!b.threat) - Number(!!a.threat) || Number(a.kind === "kaya") - Number(b.kind === "kaya") || (a.distance ?? 99) - (b.distance ?? 99))) {
      const w = d.label.length * 6.4 + 74;
      const x = d.box[0] * size[0];
      const y = d.box[1] * size[1] - 16;
      if (taken.some(([a, b, c]) => x < a + c && x + w > a && Math.abs(y - b) < 17)) continue;
      taken.push([x, y, w, 16]);
      out.add(d.id);
    }
    return out;
  }, [list, size]);
  return (
    <>
      <div ref={ref} hidden />
      {list.map((d) => {
        const [x, y, w, h] = d.box;
        const c = colorOf(d);
        const low = d.box[1] < 0.07;
        const edge = x * size[0] + d.label.length * 6.4 + 74 > size[0];
        return (
          <div key={d.id} className="absolute" style={{ left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` }}>
            <svg className="absolute inset-0 size-full overflow-visible" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
              <rect width="100" height="100" fill={c} fillOpacity={d.threat ? 0.1 : 0} stroke={c} strokeOpacity={dashed ? 0.9 : 0.35} strokeDasharray={dashed ? "5 4" : undefined} vectorEffect="non-scaling-stroke" />
              {!dashed && <path d="M0 26V0H26M74 0H100V26M100 74V100H74M26 100H0V74" fill="none" stroke={c} strokeWidth="2" vectorEffect="non-scaling-stroke" />}
            </svg>
            {labelled.has(d.id) && (
              <div className={cx("num absolute flex items-center gap-1 whitespace-nowrap bg-void/75 px-1 text-[11px] font-medium leading-4", low ? "top-full" : "bottom-full", edge ? "right-0" : "left-0")} style={{ color: c }}>
                {d.threat && <TriangleAlert className="size-3" />}
                {d.threat ? "Engel" : d.label}
                {d.distance !== null && <span className="text-ink/85">{fmt(d.distance, 1)} m</span>}
                <span className="text-ink/60">%{fmt(d.conf * 100)}</span>
              </div>
            )}
          </div>
        );
      })}
    </>
  );
}

function Guides() {
  const guide = useFeedInfo((s) => s.guide);
  if (!guide) return null;
  return (
    <>
      <svg className="absolute inset-0 size-full" viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden>
        {guide.lines.map((l, i) => (
          <polyline key={i} points={l.pts.map((p) => p.join(",")).join(" ")} fill="none" stroke={l.d === 1 ? "#ff6b61" : l.d === 2 ? "#f5b84b" : "#3fe0cf"} strokeOpacity={l.d === null ? 0.55 : 0.85} strokeWidth={l.d === null ? 1.2 : 2} strokeDasharray={l.d === null ? "7 6" : undefined} vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      {guide.lines.map((l) => {
        const p = l.d === null ? null : l.pts[0];
        if (!p || p[1] > 0.98 || p[0] > 0.96) return null;
        return (
          <span key={l.d} className="num absolute -translate-y-1/2 pl-1.5 text-[12px] font-semibold text-ink [text-shadow:0_1px_3px_#04070c]" style={{ left: `${Math.max(p[0], l.pts[l.pts.length - 1][0]) * 100}%`, top: `${p[1] * 100}%` }}>
            {l.d} m
          </span>
        );
      })}
    </>
  );
}

/** Direk kamerasının kenar cetvelleri: altta yatay açı, sağda dikey açı */
function PanTilt() {
  const mast = useTelemetry((s) => s.rover?.mast);
  const { hfov } = useFeeds();
  const pan = mast?.pan ?? 0;
  const tilt = mast?.tilt ?? 0;
  const live = useTelemetry((s) => s.mode === "live");
  const span = live ? ROVER_HFOV.mast : hfov.mast;
  const marks = useMemo(() => Array.from({ length: 73 }, (_, i) => -180 + i * 5), []);
  return (
    <>
      <div className="absolute inset-x-[18%] bottom-2 h-7 overflow-hidden" style={{ maskImage: "linear-gradient(90deg,transparent,#000 12%,#000 88%,transparent)" }} aria-hidden>
        {marks.map((m) => {
          // Sola dönüş artıdır: solda büyük açı
          const x = 0.5 - (m - pan) / span;
          if (x < 0 || x > 1) return null;
          return (
            <span key={m} className="absolute bottom-0 -translate-x-1/2 text-center" style={{ left: `${x * 100}%` }}>
              {m % 15 === 0 && <span className="num block text-[10.5px] leading-3 text-ink [text-shadow:0_1px_2px_#04070c]">{Math.abs(m)}</span>}
              <span className={cx("mx-auto block w-px bg-ink", m % 15 === 0 ? "h-2.5" : "h-1.5 opacity-60")} />
            </span>
          );
        })}
        <span className="absolute bottom-0 left-1/2 h-3.5 w-0.5 -translate-x-1/2 bg-cyan" />
      </div>
      <div className="absolute right-2 top-1/2 h-32 w-9 -translate-y-1/2" aria-hidden>
        {[-45, -30, -15, 0, 15, 30, 45].map((m) => (
          <span key={m} className="absolute right-0 flex -translate-y-1/2 items-center gap-1" style={{ top: `${50 - (m / 45) * 48}%` }}>
            <span className="num text-[10.5px] leading-3 text-ink/80 [text-shadow:0_1px_2px_#04070c]">{m}</span>
            <span className="h-px w-1.5 bg-ink" />
          </span>
        ))}
        <span className="absolute -right-0.5 h-0.5 w-4 -translate-y-1/2 bg-cyan" style={{ top: `${50 - (tilt / 45) * 48}%` }} />
      </div>
    </>
  );
}

export function Osd({ feed, boxes, compact }: { feed: FeedId; boxes: Detection[]; compact?: boolean }) {
  const guides = useFeeds((s) => s.guides);
  const { fps, size } = useFeedInfo();
  const sim = useSources()[feed] === "sim";
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden">
      {guides && sim && feed === "front" && <Guides />}
      <svg className="absolute left-1/2 top-1/2 size-14 -translate-x-1/2 -translate-y-1/2 text-ink/70" viewBox="0 0 56 56" aria-hidden>
        <path d="M28 4v14M28 38v14M4 28h14M38 28h14" stroke="currentColor" strokeWidth="1" />
        <circle cx="28" cy="28" r="1.4" fill="currentColor" />
      </svg>
      {feed === "mast" && !compact && <PanTilt />}
      <Boxes list={boxes} />
      <p className="num absolute bottom-2 left-3 text-[12px] leading-4 text-ink/90 [text-shadow:0_1px_3px_#04070c]">
        {size[0]} × {size[1]}, {fmt(fps, fps < 10 ? 1 : 0)} kare/sn
      </p>
    </div>
  );
}
