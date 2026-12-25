import { type ReactNode, useId, useMemo, useRef, useState } from "react";
import { clamp, cx, fmt } from "@/lib/format";

export function Stat({ label, value, unit, note, size = "md", tone }: { label: ReactNode; value: ReactNode; unit?: string; note?: ReactNode; size?: "sm" | "md" | "lg"; tone?: string }) {
  return (
    <div className="min-w-0">
      <div className="label truncate">{label}</div>
      <div className={cx("flex items-baseline gap-1 font-medium tracking-[-0.01em] text-ink", { sm: "text-[15px] leading-6", md: "text-[20px] leading-7", lg: "text-[30px] leading-9" }[size], tone)}>
        <span className="truncate">{value}</span>
        {unit && <span className="text-[12px] font-normal tracking-normal text-faint">{unit}</span>}
      </div>
      {note && <div className="truncate text-[12px] leading-4 text-faint">{note}</div>}
    </div>
  );
}

export function Row({ label, children, className }: { label: ReactNode; children: ReactNode; className?: string }) {
  return (
    <div className={cx("flex items-baseline justify-between gap-4 border-t border-line/70 py-[5px] text-[13px] leading-5 first:border-t-0", className)}>
      <span className="shrink-0 text-soft">{label}</span>
      <span className="num min-w-0 truncate text-right font-medium text-ink">{children}</span>
    </div>
  );
}

/** Yatay ölçek. warn/crit eşikleri aşılınca renk değişir; değer her zaman yazıyla da gösterilir. */
export function Meter({ label, value, max = 100, display, warn, crit, low, className }: { label: ReactNode; value: number | null | undefined; max?: number; display?: ReactNode; warn?: number; crit?: number; low?: boolean; className?: string }) {
  const known = value !== null && value !== undefined;
  const v = known ? value : 0;
  const past = (limit?: number) => limit !== undefined && known && (low ? v <= limit : v >= limit);
  const color = past(crit) ? "var(--color-alert)" : past(warn) ? "var(--color-amber)" : "var(--color-cyan)";
  const state = past(crit) ? "kritik" : past(warn) ? "dikkat" : null;
  return (
    <div className={className} role="meter" aria-valuemin={0} aria-valuemax={max} aria-valuenow={known ? v : undefined} aria-label={typeof label === "string" ? label : undefined}>
      <div className="flex items-baseline justify-between gap-2 text-[12.5px] leading-5">
        <span className="truncate text-soft">{label}</span>
        <span className="num shrink-0 font-medium text-ink">
          {state && <span className={cx("mr-1.5 text-[11px]", past(crit) ? "text-alert" : "text-amber")}>{state}</span>}
          {display ?? (known ? fmt(v) : "—")}
        </span>
      </div>
      <div className="relative mt-1 h-1.5 overflow-hidden rounded-[2px] bg-line">
        <div className="h-full rounded-[2px] transition-[width] duration-300 ease-out" style={{ width: `${clamp((v / max) * 100, 0, 100)}%`, background: color }} />
      </div>
    </div>
  );
}

/** Küçük, etiketsiz eğilim çizgisi */
export function Spark({ values, color = "var(--color-s1)", height = 28, min, max }: { values: (number | null)[]; color?: string; height?: number; min?: number; max?: number }) {
  const d = useMemo(() => linePath(values, 100, height - 3, min, max), [values, height, min, max]);
  return (
    <svg viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" className="block w-full" style={{ height }} aria-hidden>
      <path d={d} transform="translate(0 1.5)" fill="none" stroke={color} strokeWidth="1.6" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </svg>
  );
}

function linePath(values: (number | null)[], w: number, h: number, lo?: number, hi?: number) {
  const known = values.filter((v): v is number => v !== null);
  if (known.length < 2) return "";
  const a = lo ?? Math.min(...known);
  const b = Math.max(hi ?? Math.max(...known), a + 1e-6);
  let pen = false;
  return values
    .map((v, i) => {
      if (v === null) {
        pen = false;
        return "";
      }
      const c = `${pen ? "L" : "M"}${((i / (values.length - 1)) * w).toFixed(2)} ${(h - (clamp((v - a) / (b - a), 0, 1) * h)).toFixed(2)}`;
      pen = true;
      return c;
    })
    .join("");
}

/** Tek serili canlı eğilim grafiği: imleç çizgisi ve değer kutusuyla */
export function Trend({ title, points, unit, digits = 1, color = "var(--color-s1)", floor = 0, ceil, height = 92 }: { title: string; points: { t: number; v: number | null }[]; unit: string; digits?: number; color?: string; floor?: number; ceil?: number; height?: number }) {
  const box = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<number | null>(null);
  const clip = useId();
  const values = points.map((p) => p.v);
  const known = values.filter((v): v is number => v !== null);
  const hi = Math.max(ceil ?? 0, ...known, floor + 1e-6);
  const top = niceCeil(hi);
  const H = height - 18;
  const d = linePath(values, 1000, H, floor, top);
  const last = known.at(-1);
  const hover = at !== null ? points[at] : null;
  const span = points.length > 1 ? points[points.length - 1].t - points[0].t : 0;

  return (
    <figure className="min-w-0">
      <figcaption className="flex items-baseline justify-between gap-2 text-[12.5px] leading-5">
        <span className="truncate text-soft">{title}</span>
        <span className="num shrink-0 font-medium text-ink">
          {fmt(hover ? hover.v : last, digits)} <span className="font-normal text-faint">{unit}</span>
        </span>
      </figcaption>
      <div
        ref={box}
        className="relative mt-1 cursor-crosshair touch-none"
        style={{ height }}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          setAt(points.length ? clamp(Math.round(((e.clientX - r.left) / r.width) * (points.length - 1)), 0, points.length - 1) : null);
        }}
        onPointerLeave={() => setAt(null)}
      >
        <svg viewBox={`0 0 1000 ${H}`} preserveAspectRatio="none" className="absolute inset-x-0 top-0 w-full" style={{ height: H }} role="img" aria-label={`${title}, son değer ${fmt(last, digits)} ${unit}`}>
          <defs>
            <linearGradient id={clip} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={color} stopOpacity=".2" />
              <stop offset="1" stopColor={color} stopOpacity="0" />
            </linearGradient>
          </defs>
          {[0, 0.5, 1].map((f) => (
            <line key={f} x1="0" x2="1000" y1={H * f} y2={H * f} stroke="var(--color-line)" vectorEffect="non-scaling-stroke" />
          ))}
          {d && <path d={`${d}L1000 ${H}L0 ${H}Z`} fill={`url(#${clip})`} />}
          <path d={d} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeLinecap="round" />
          {at !== null && points.length > 1 && <line x1={(at / (points.length - 1)) * 1000} x2={(at / (points.length - 1)) * 1000} y1="0" y2={H} stroke="var(--color-soft)" vectorEffect="non-scaling-stroke" />}
        </svg>
        <span className="num pointer-events-none absolute right-0 top-0 bg-plate/60 px-0.5 text-[10.5px] leading-3 text-faint">{fmt(top, top < 5 ? 1 : 0)}</span>
        <div className="num absolute inset-x-0 bottom-0 flex justify-between text-[10.5px] leading-3 text-faint">
          <span>{span > 1 ? `${fmt(span)} sn önce` : ""}</span>
          <span>{hover ? `${fmt(points[points.length - 1].t - hover.t)} sn önce` : "şimdi"}</span>
        </div>
      </div>
    </figure>
  );
}

export function niceCeil(v: number): number {
  const e = 10 ** Math.floor(Math.log10(Math.max(v, 1e-9)));
  const m = v / e;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * e;
}
