import { ChartNoAxesCombined, Table2 } from "lucide-react";
import { type PointerEvent, type ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";
import { clamp, cx, fmt } from "@/lib/format";
import { IconButton } from "@/ui/controls";
import type { BarFigure, ChartFigure, LineFigure, P2, PlanFigure, Series } from "./types";

const NEUTRAL = "#8fa3b5";
export const colorOf = (s: Series, i: number) => {
  const c = s.color ?? (i % 6) + 1;
  return c === 0 ? NEUTRAL : `var(--color-s${c})`;
};

/** Eksen için yuvarlak adım ve sınırlar */
export function ticks(lo: number, hi: number, count: number): { step: number; values: number[]; digits: number } {
  const span = hi - lo || Math.abs(hi) || 1;
  const raw = span / Math.max(count, 1);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * mag).find((s) => s >= raw * 0.999)!;
  const values: number[] = [];
  for (let v = Math.ceil(lo / step - 1e-6) * step; v <= hi + step * 1e-6; v += step) values.push(Math.abs(v) < step * 1e-6 ? 0 : v);
  return { step, values, digits: clamp(-Math.floor(Math.log10(step) + 1e-9) + (Math.abs(step / mag - 2.5) < 1e-6 ? 1 : 0), 0, 4) };
}

function useWidth(initial = 560) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(initial);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const o = new ResizeObserver(() => el.clientWidth && setWidth(el.clientWidth));
    o.observe(el);
    return () => o.disconnect();
  }, []);
  return [ref, width] as const;
}

function Tip({ x, y, width, children }: { x: number; y: number; width: number; children: ReactNode }) {
  const right = x > width * 0.6;
  return (
    <div className="pointer-events-none absolute z-10 min-w-max rounded-[4px] border border-line-strong bg-raised/95 px-2.5 py-1.5 text-[12px] leading-[18px] text-soft shadow-[0_8px_24px_rgb(0_0_0/0.45)]" style={{ top: y, ...(right ? { right: width - x + 12 } : { left: x + 12 }) }}>
      {children}
    </div>
  );
}

const Key = ({ color, dash }: { color: string; dash?: boolean }) => (
  <svg width="18" height="8" aria-hidden className="shrink-0">
    <line x1="1" x2="17" y1="4" y2="4" stroke={color} strokeWidth="2" strokeLinecap="round" strokeDasharray={dash ? "4 4" : undefined} />
  </svg>
);

function Legend({ items }: { items: { name: string; key: ReactNode }[] }) {
  return (
    <ul className="mb-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[12px] leading-4 text-soft">
      {items.map((s) => (
        <li key={s.name} className="inline-flex items-center gap-1.5">
          {s.key}
          {s.name}
        </li>
      ))}
    </ul>
  );
}

const near = (pts: P2[], x: number) => {
  let [a, b] = [0, pts.length - 1];
  while (b - a > 1) {
    const m = (a + b) >> 1;
    if (pts[m][0] < x) a = m;
    else b = m;
  }
  return Math.abs(pts[a][0] - x) <= Math.abs(pts[b][0] - x) ? pts[a] : pts[b];
};
const d = (pts: P2[], sx: (v: number) => number, sy: (v: number) => number) => pts.map(([x, y], i) => `${i ? "L" : "M"}${sx(x).toFixed(1)} ${sy(y).toFixed(1)}`).join("");

export function LineChart({ x, y, series, refs = [], floor = null, height = 224 }: Pick<LineFigure, "x" | "y" | "series"> & Partial<Pick<LineFigure, "refs" | "floor">> & { height?: number }) {
  const [box, width] = useWidth();
  const [at, setAt] = useState<number | null>(null);
  const rows = series.filter((s) => s.points.length);
  const all = rows.flatMap((s) => s.points);
  if (!all.length) return <p className="py-6 text-center text-[13px] text-faint">Gösterilecek ölçüm yok.</p>;
  const xs = all.map((p) => p[0]);
  const ys = [...all.map((p) => p[1]), ...refs.map((r) => r[0])];
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  let [lo, hi] = [Math.min(...ys), Math.max(...ys)];
  const pad = (hi - lo || Math.abs(hi) || 1) * 0.08;
  [lo, hi] = [floor !== null && lo >= floor ? floor : lo - pad, hi + pad];
  const ty = ticks(lo, hi, 4);
  const m = { l: Math.max(...ty.values.map((v) => fmt(v, ty.digits).length)) * 6.6 + 12, r: 14, t: 21, b: 36 };
  const w = Math.max(width - m.l - m.r, 40);
  const h = height - m.t - m.b;
  const tx = ticks(x0, x1, Math.max(2, Math.floor(w / 90)));
  const sx = (v: number) => m.l + ((v - x0) / (x1 - x0 || 1)) * w;
  const sy = (v: number) => m.t + h - ((v - lo) / (hi - lo || 1)) * h;
  const move = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setAt(x0 + clamp((e.clientX - r.left - m.l) / w, 0, 1) * (x1 - x0));
  };
  const hit = at === null ? null : near([...rows].sort((a, b) => b.points.length - a.points.length)[0].points, at)[0];
  const digits = Math.min(ty.digits + 1, 4);
  return (
    <div ref={box} className="relative">
      {rows.length > 1 && <Legend items={rows.map((s) => ({ name: s.name, key: <Key color={colorOf(s, series.indexOf(s))} dash={s.dash} /> }))} />}
      <div className="relative">
        <svg width={width} height={height} className="block" onPointerMove={move} onPointerLeave={() => setAt(null)} role="img" aria-label={`${y}, ${x}`}>
          <text x={2} y={11} className="fill-faint text-[11px]">
            {y}
          </text>
          {ty.values.map((v) => (
            <g key={v}>
              <line x1={m.l} x2={m.l + w} y1={sy(v)} y2={sy(v)} stroke="var(--color-line)" />
              <text x={m.l - 8} y={sy(v) + 4} textAnchor="end" className="num fill-faint text-[11px]">
                {fmt(v, ty.digits)}
              </text>
            </g>
          ))}
          {tx.values.map((v) => (
            <text key={v} x={sx(v)} y={m.t + h + 16} textAnchor="middle" className="num fill-faint text-[11px]">
              {fmt(v, tx.digits)}
            </text>
          ))}
          <text x={m.l + w} y={height - 3} textAnchor="end" className="fill-faint text-[11px]">
            {x}
          </text>
          {rows.map((s) => (
            <path key={s.name} d={d(s.points, sx, sy)} fill="none" stroke={colorOf(s, series.indexOf(s))} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" strokeDasharray={s.dash ? "5 5" : undefined} />
          ))}
          {refs.map(([v, text]) => (
            <g key={text}>
              <line x1={m.l} x2={m.l + w} y1={sy(v)} y2={sy(v)} stroke="var(--color-soft)" strokeDasharray="4 4" strokeOpacity=".8" />
              <text x={m.l + w} y={sy(v) - 5} textAnchor="end" className="fill-soft text-[11px]" stroke="var(--color-plate)" strokeWidth="3" paintOrder="stroke">
                {text}
              </text>
            </g>
          ))}
          {hit !== null && (
            <g>
              <line x1={sx(hit)} x2={sx(hit)} y1={m.t} y2={m.t + h} stroke="var(--color-line-strong)" />
              {rows.map((s) => {
                const p = near(s.points, hit);
                return <circle key={s.name} cx={sx(p[0])} cy={sy(p[1])} r="4.5" fill={colorOf(s, series.indexOf(s))} stroke="var(--color-plate)" strokeWidth="2" />;
              })}
            </g>
          )}
        </svg>
        {hit !== null && (
          <Tip x={sx(hit)} y={m.t} width={width}>
            <span className="num text-faint">
              {x}: {fmt(hit, Math.min(tx.digits + 1, 3))}
            </span>
            {rows.map((s) => (
              <span key={s.name} className="flex items-center gap-2">
                <Key color={colorOf(s, series.indexOf(s))} dash={s.dash} />
                <span className="flex-1">{s.name}</span>
                <span className="num pl-3 font-medium text-ink">{fmt(near(s.points, hit)[1], digits)}</span>
              </span>
            ))}
          </Tip>
        )}
      </div>
    </div>
  );
}

export function BarChart({ names, values, unit, digits, limit, errors }: Pick<BarFigure, "names" | "values" | "unit" | "digits"> & Partial<Pick<BarFigure, "limit" | "errors">>) {
  const [box, width] = useWidth();
  const [hit, setHit] = useState<number | null>(null);
  const longest = Math.max(...names.map((n) => n.length));
  const left = clamp(longest * 6.7 + 14, 60, width * 0.46);
  const row = 28;
  const top = limit ? 20 : 4;
  const height = top + names.length * row + 4;
  const max = Math.max(...values.map((v, i) => v + (errors?.[i] ?? 0)), limit?.[0] ?? 0) || 1;
  const w = Math.max(width - left - (fmt(max, digits).length + unit.length) * 7 - 24, 40);
  const sx = (v: number) => left + (Math.max(v, 0) / max) * w;
  return (
    <div ref={box} className="relative">
      <svg width={width} height={height} className="block" role="img" aria-label={names.map((n, i) => `${n}: ${fmt(values[i], digits)} ${unit}`).join(", ")}>
        <line x1={left} x2={left} y1={top} y2={height - 4} stroke="var(--color-line-strong)" />
        {names.map((name, i) => {
          const y = top + i * row + 6;
          const x = sx(values[i]);
          const r = Math.min(4, (x - left) / 2);
          const fits = Math.floor((left - 14) / 6.5);
          return (
            <g key={name} onPointerEnter={() => setHit(i)} onPointerLeave={() => setHit(null)}>
              <rect x={0} y={y - 6} width={width} height={row} fill={hit === i ? "rgb(255 255 255 / 0.03)" : "transparent"} />
              <text x={left - 10} y={y + 12} textAnchor="end" className="fill-soft text-[12px]">
                {name.length > fits ? `${name.slice(0, fits - 1)}…` : name}
              </text>
              <path d={`M${left} ${y}H${x - r}q${r} 0 ${r} ${r}V${y + 16 - r}q0 ${r} ${-r} ${r}H${left}Z`} fill="var(--color-s1)" fillOpacity={hit === null || hit === i ? 1 : 0.65} />
              {errors && errors[i] > 0 && <path d={`M${sx(values[i] - errors[i])} ${y + 8}H${sx(values[i] + errors[i])}M${sx(values[i] - errors[i])} ${y + 4}v8M${sx(values[i] + errors[i])} ${y + 4}v8`} stroke="var(--color-ink)" strokeWidth="1.2" fill="none" />}
              <text x={sx(values[i] + (errors?.[i] ?? 0)) + 8} y={y + 12} className="num fill-ink text-[12px] font-medium">
                {fmt(values[i], digits)}
                <tspan className="fill-faint font-normal"> {unit}</tspan>
              </text>
            </g>
          );
        })}
        {limit && (
          <g>
            <line x1={sx(limit[0])} x2={sx(limit[0])} y1={top - 4} y2={height - 4} stroke="var(--color-soft)" strokeDasharray="4 4" />
            <text x={sx(limit[0])} y={10} textAnchor={sx(limit[0]) > width * 0.7 ? "end" : "middle"} className="fill-soft text-[11px]">
              {limit[1]}
            </text>
          </g>
        )}
      </svg>
      {hit !== null && (names[hit].length > Math.floor((left - 14) / 6.5) || errors) && (
        <Tip x={Math.min(sx(values[hit]), width * 0.55)} y={top + hit * row + 28} width={width}>
          <span className="text-ink">{names[hit]}</span>
          <br />
          <span className="num">
            {fmt(values[hit], digits)} {unit}
            {errors ? ` ± ${fmt(errors[hit], digits)}` : ""}
          </span>
        </Tip>
      )}
    </div>
  );
}

export function PlanChart({ series, rects, dots, dots_name, marks, circles, extent }: Omit<PlanFigure, "type" | "kind" | "title" | "caption">) {
  const [box, width] = useWidth();
  const [at, setAt] = useState<[number, number] | null>(null);
  const clip = useId();
  const e = useMemo(() => {
    if (extent) return extent;
    const pts = [...series.flatMap((s) => s.points), ...dots, ...marks.map((q): P2 => [q[0], q[1]]), ...rects.flatMap((r): P2[] => [[r[0], r[1]], [r[0] + r[2], r[1] + r[3]]])];
    const [a, b] = [pts.map((q) => q[0]), pts.map((q) => q[1])];
    return [Math.min(...a) - 0.5, Math.max(...a) + 0.5, Math.min(...b) - 0.5, Math.max(...b) + 0.5] as [number, number, number, number];
  }, [extent, series, dots, marks, rects]);
  const ty = ticks(e[2], e[3], 4);
  const left = Math.max(...ty.values.map((v) => fmt(v, ty.digits).length)) * 6.6 + 12;
  const bottom = 24;
  // İki eksen aynı ölçektedir: geniş sütunda çizim yükseklikle, darda genişlikle sınırlanır
  const k = Math.min((width - left - 12) / (e[1] - e[0]), 400 / (e[3] - e[2]));
  const [w, h] = [(e[1] - e[0]) * k, (e[3] - e[2]) * k];
  const height = h + bottom + 8;
  const sx = (v: number) => left + (v - e[0]) * k;
  const sy = (v: number) => 6 + h - (v - e[2]) * k;
  const tx = ticks(e[0], e[1], Math.max(2, Math.floor(w / 80)));
  const named = series.filter((s) => s.points.length);
  const hit = at && [e[0] + (at[0] - left) / k, e[2] + (6 + h - at[1]) / k];
  const close = useMemo(() => {
    if (!hit) return null;
    let best: { name: string; p: P2; r: number } | null = null;
    for (const s of named) for (const p of s.points) {
      const r = Math.hypot(p[0] - hit[0], p[1] - hit[1]) * k;
      if (r < 14 && (!best || r < best.r)) best = { name: s.name, p, r };
    }
    return best;
  }, [at]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div ref={box} className="relative">
      {(named.length > 1 || dots.length > 0) && (
        <Legend
          items={[
            ...named.map((s) => ({ name: s.name, key: <Key color={colorOf(s, series.indexOf(s))} dash={s.dash} /> })),
            ...(dots.length && dots_name ? [{ name: dots_name, key: <svg width="18" height="8" aria-hidden><rect x="4" y="1" width="3" height="3" fill="var(--color-ice)" /><rect x="10" y="4" width="3" height="3" fill="var(--color-ice)" /></svg> }] : []),
          ]}
        />
      )}
      <div className="relative">
        <svg
          width={Math.min(left + w + 12, width)}
          height={height}
          className="block"
          role="img"
          aria-label="Kuş bakışı çizim, ölçü metre"
          onPointerMove={(ev) => {
            const r = ev.currentTarget.getBoundingClientRect();
            const p: [number, number] = [ev.clientX - r.left, ev.clientY - r.top];
            setAt(p[0] >= left && p[0] <= left + w && p[1] >= 6 && p[1] <= 6 + h ? p : null);
          }}
          onPointerLeave={() => setAt(null)}
        >
          <clipPath id={clip}>
            <rect x={left} y={6} width={w} height={h} />
          </clipPath>
          {ty.values.map((v) => (
            <g key={v}>
              <line x1={left} x2={left + w} y1={sy(v)} y2={sy(v)} stroke="var(--color-line)" />
              <text x={left - 8} y={sy(v) + 4} textAnchor="end" className="num fill-faint text-[11px]">
                {fmt(v, ty.digits)}
              </text>
            </g>
          ))}
          {tx.values.map((v, i) => (
            <g key={v}>
              <line x1={sx(v)} x2={sx(v)} y1={6} y2={6 + h} stroke="var(--color-line)" />
              <text x={sx(v)} y={h + 22} textAnchor="middle" className="num fill-faint text-[11px]">
                {fmt(v, tx.digits)}
                {i === tx.values.length - 1 ? " m" : ""}
              </text>
            </g>
          ))}
          <g clipPath={`url(#${clip})`}>
            {rects.map((r, i) => (
              <rect key={i} x={sx(r[0])} y={sy(r[1] + r[3])} width={r[2] * k} height={r[3] * k} fill="#8fa3b5" fillOpacity=".22" stroke="#8fa3b5" strokeOpacity=".65" />
            ))}
            {circles.map((c, i) => (
              <circle key={i} cx={sx(c[0])} cy={sy(c[1])} r={c[2] * k} fill="none" stroke="#8fa3b5" strokeOpacity=".7" />
            ))}
            <path d={dots.map((q) => `M${(sx(q[0]) - 1).toFixed(1)} ${(sy(q[1]) - 1).toFixed(1)}h2v2h-2z`).join("")} fill="var(--color-ice)" fillOpacity=".75" />
            {named.map((s) => (
              <path key={s.name} d={d(s.points, sx, sy)} fill="none" stroke={colorOf(s, series.indexOf(s))} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" strokeDasharray={s.dash ? "5 5" : undefined} />
            ))}
          </g>
          {marks.map(([mx, my, text]) => (
            <g key={text}>
              <circle cx={sx(mx)} cy={sy(my)} r="4" fill="var(--color-ink)" stroke="var(--color-plate)" strokeWidth="2" />
              <text x={sx(mx) + 8} y={sy(my) - 7} className="fill-ink text-[12px] font-medium" stroke="var(--color-plate)" strokeWidth="3" paintOrder="stroke">
                {text}
              </text>
            </g>
          ))}
          {close && <circle cx={sx(close.p[0])} cy={sy(close.p[1])} r="4.5" fill="none" stroke="var(--color-ink)" strokeWidth="1.5" />}
        </svg>
        {hit && at && (
          <Tip x={at[0]} y={at[1] + 10} width={width}>
            {close && <span className="block text-ink">{close.name}</span>}
            <span className="num">
              x {fmt(close?.p[0] ?? hit[0], 2)} m, y {fmt(close?.p[1] ?? hit[1], 2)} m
            </span>
          </Tip>
        )}
      </div>
    </div>
  );
}

/** Grafiğin sayıları. Uzun seriler eşit aralıkla seyreltilir */
function DataTable({ f }: { f: ChartFigure }) {
  const [head, rows] = useMemo((): [string[], string[][]] => {
    if (f.kind === "bar") return [["", f.unit || "Değer", ...(f.errors ? ["±"] : [])], f.names.map((n, i) => [n, fmt(f.values[i], f.digits), ...(f.errors ? [fmt(f.errors[i], f.digits)] : [])])];
    const thin = (pts: P2[], n: number) => (pts.length <= n ? pts : Array.from({ length: n }, (_, i) => pts[Math.round((i * (pts.length - 1)) / (n - 1))]));
    if (f.kind === "line") {
      const base = thin([...f.series].sort((a, b) => b.points.length - a.points.length)[0]?.points ?? [], 40);
      return [[f.x, ...f.series.map((s) => s.name)], base.map(([x]) => [fmt(x, 2), ...f.series.map((s) => fmt(s.points.length ? near(s.points, x)[1] : null, 3))])];
    }
    return [["", "x (m)", "y (m)"], [...f.marks.map(([x, y, t]) => [t, fmt(x, 2), fmt(y, 2)]), ...f.series.flatMap((s) => thin(s.points, 12).map(([x, y]) => [s.name, fmt(x, 2), fmt(y, 2)]))]];
  }, [f]);
  return (
    <div className="max-h-[320px] overflow-auto">
      <table className="table">
        <thead>
          <tr>{head.map((t, i) => <th key={i} className={cx(i > 0 && "r")}>{t}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{r.map((c, j) => <td key={j} className={cx("!py-1", j > 0 && "r")}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Chart({ figure: f }: { figure: ChartFigure }) {
  const [table, setTable] = useState(false);
  return (
    <figure className="min-w-0">
      <div className="mb-1 flex items-center justify-between gap-3">
        <figcaption className="min-w-0 text-[13px] font-semibold leading-5 text-ink">{f.title}</figcaption>
        <IconButton small label={table ? "Grafiği göster" : "Sayıları göster"} active={table} onClick={() => setTable(!table)}>
          {table ? <ChartNoAxesCombined className="size-3.5" /> : <Table2 className="size-3.5" />}
        </IconButton>
      </div>
      {table ? <DataTable f={f} /> : f.kind === "line" ? <LineChart {...f} /> : f.kind === "bar" ? <BarChart {...f} /> : <PlanChart {...f} />}
      {f.caption && <p className="mt-1.5 max-w-[78ch] text-[12px] leading-[18px] text-faint">{f.caption}</p>}
    </figure>
  );
}
