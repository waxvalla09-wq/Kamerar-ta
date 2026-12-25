import { Check, LocateFixed, Minus, Plus } from "lucide-react";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { clamp, cx, fmt } from "@/lib/format";
import { gridBounds, gridCanvas } from "@/lib/gridmap";
import type { Decision, GridMap } from "@/lib/types";
import type { WorldModel } from "@/lib/world";
import { IconButton } from "@/ui/controls";
import { relief } from "./relief";

type P2 = [number, number];
interface View {
  x: number;
  y: number;
  span: number;
}

const path = (pts: P2[]) => pts.map(([x, y], i) => `${i ? "L" : "M"}${x} ${-y}`).join("");

interface Props {
  world: WorldModel | null;
  /** Canlı kipte arazi yerine rover'ın haritası çizilir */
  grid?: GridMap | null;
  decision: Decision | null;
  track?: P2[];
  sampled?: { id: string; name: string; x: number; y: number }[];
  pose?: { x: number; y: number; yaw: number } | null;
  home?: P2;
  selected?: string | null;
  onSelect?: (id: string) => void;
  /** Kararsız kullanımda (betikler) rota, hedefler ve işaretler ayrı verilir */
  route?: P2[] | null;
  targets?: { id: string; name: string; x: number; y: number }[];
  marks?: { x: number; y: number; text: string }[];
  /** Verilirse görünüm yalnız bu noktalara göre ayarlanır */
  frame?: P2[];
  name?: string;
  className?: string;
  children?: ReactNode;
}

/** Üstten harita: adaylar, seçilen rota, alternatifler ve dönüş yolu. Tekerlekle yakınlaşır, sürükleyerek kayar. */
export function DecisionMap({ world, grid, decision, track, sampled = [], pose, home, selected, onSelect, route, targets = [], marks = [], frame, name = "Karar haritası: adaylar ve rotalar", className, children }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState<[number, number]>([600, 500]);
  const [view, setView] = useState<View | null>(null);
  const drag = useRef<{ x: number; y: number; v: View } | null>(null);
  const half = world?.half ?? 48;

  // Kararla ilgili her şey kadraja sığar
  const fit = useMemo<View>(() => {
    const pts: P2[] = frame ?? [...(decision?.candidates.map((c): P2 => [c.x, c.y]) ?? []), ...(decision ? [decision.position] : []), ...(home ? [home] : []), ...(track ?? []), ...(decision?.route ?? []), ...(decision?.return_route?.points ?? [])];
    const known = grid && gridBounds(grid);
    if (known) pts.push([known[0], known[1]], [known[2], known[3]]);
    if (!pts.length) return { x: 0, y: 0, span: grid === undefined ? half * 2 : 12 };
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    // Kenar payları piksel: üstte kaynak etiketi, sağda düğmeler, altta lejant durur
    const [l, r, t, b] = [44, 64, 46, 74];
    const px = Math.max((x1 - x0) / Math.max(size[0] - l - r, 60), (y1 - y0) / Math.max(size[1] - t - b, 60), (known ? 5 : 14) / size[0]);
    return { x: (x0 + x1) / 2 + ((r - l) / 2) * px, y: (y0 + y1) / 2 - ((b - t) / 2) * px, span: px * size[0] };
  }, [decision, track, home, half, size, grid, frame]);
  const v = view ?? fit;
  const k = size[0] / v.span;
  const at = ([x, y]: P2) => ({ left: size[0] / 2 + (x - v.x) * k, top: size[1] / 2 - (y - v.y) * k });

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const o = new ResizeObserver(() => setSize([Math.max(el.clientWidth, 50), Math.max(el.clientHeight, 50)]));
    o.observe(el);
    // React tekerlek olayı pasif dinlenir, sayfa kaymasın diye elle bağlanır
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      zoom(e.deltaY > 0 ? 1.18 : 1 / 1.18, e.offsetX, e.offsetY);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => {
      o.disconnect();
      el.removeEventListener("wheel", wheel);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const latest = useRef({ v, size, k });
  latest.current = { v, size, k };
  const zoom = (f: number, px?: number, py?: number) => {
    const { v, size, k } = latest.current;
    const span = clamp(v.span * f, 5, half * 4);
    const ox = ((px ?? size[0] / 2) - size[0] / 2) / k;
    const oy = -((py ?? size[1] / 2) - size[1] / 2) / k;
    const s = 1 - span / v.span;
    setView({ x: v.x + ox * s, y: v.y + oy * s, span });
  };

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const dpr = Math.min(window.devicePixelRatio, 2);
    c.width = size[0] * dpr;
    c.height = size[1] * dpr;
    const x = c.getContext("2d")!;
    x.scale(dpr, dpr);
    x.fillStyle = "#070b12";
    x.fillRect(0, 0, size[0], size[1]);
    if (world) {
      const p = at([-half, half]);
      x.imageSmoothingQuality = "high";
      x.globalAlpha = 0.86;
      x.drawImage(relief(world), p.left, p.top, half * 2 * k, half * 2 * k);
      x.globalAlpha = 1;
    }
    if (grid) {
      const p = at([grid.x, grid.y + grid.h * grid.res]);
      x.imageSmoothingEnabled = false;
      x.drawImage(gridCanvas(grid), p.left, p.top, grid.w * grid.res * k, grid.h * grid.res * k);
      x.imageSmoothingEnabled = true;
    }
    const step = v.span > 70 ? 20 : v.span > 28 ? 10 : v.span > 12 ? 5 : 1;
    x.strokeStyle = "rgba(220,240,255,.11)";
    x.fillStyle = "rgba(232,241,247,.62)";
    x.font = '10.5px "Inter Variable", sans-serif';
    x.lineWidth = 1;
    const h = size[1] / k / 2;
    for (let g = Math.ceil((v.x - v.span / 2) / step) * step; g < v.x + v.span / 2; g += step) {
      const { left } = at([g, 0]);
      x.beginPath();
      x.moveTo(left, 0);
      x.lineTo(left, size[1]);
      x.stroke();
      x.fillText(`${g}`, left + 3, size[1] - 5);
    }
    for (let g = Math.ceil((v.y - h) / step) * step; g < v.y + h; g += step) {
      const { top } = at([0, g]);
      x.beginPath();
      x.moveTo(0, top);
      x.lineTo(size[0], top);
      x.stroke();
      if (top < size[1] - 18) x.fillText(`${g}`, 4, top - 3);
    }
  }); // her çizimde güncel görünüm

  const d = decision;
  const chosen = route ?? d?.route;
  const cur = pose ?? (d ? { x: d.position[0], y: d.position[1], yaw: 0 } : null);
  return (
    <div
      ref={box}
      className={cx("cursor-grab touch-none select-none overflow-hidden active:cursor-grabbing", className)}
      onPointerDown={(e) => {
        if ((e.target as HTMLElement).closest("button")) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { x: e.clientX, y: e.clientY, v };
      }}
      onPointerMove={(e) => {
        const q = drag.current;
        if (q) setView({ ...q.v, x: q.v.x - (e.clientX - q.x) / k, y: q.v.y + (e.clientY - q.y) / k });
      }}
      onPointerUp={() => (drag.current = null)}
      onPointerCancel={() => (drag.current = null)}
    >
      <canvas ref={canvas} className="absolute inset-0 size-full" aria-hidden />
      <svg className="pointer-events-none absolute inset-0 size-full" viewBox={`${v.x - v.span / 2} ${-v.y - size[1] / k / 2} ${v.span} ${size[1] / k}`} preserveAspectRatio="none" role="img" aria-label={name}>
        {world?.data.hazards.map((h) => (
          <circle key={h.id} cx={h.x} cy={-h.y} r={h.r} fill="#f5b84b" fillOpacity=".12" stroke="#f5b84b" strokeOpacity=".7" strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />
        ))}
        {track && track.length > 1 && (
          <>
            {!d && <path d={path(track)} fill="none" stroke="#04070c" strokeOpacity=".6" strokeWidth="4.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />}
            <path d={path(track)} fill="none" stroke="#e8f1f7" strokeOpacity={d ? 0.55 : 0.95} strokeWidth={d ? 1.5 : 2} strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
          </>
        )}
        {d?.return_route && <path d={path(d.return_route.points)} fill="none" stroke="#f5b84b" strokeOpacity=".85" strokeWidth="1.5" strokeDasharray="2 5" strokeLinecap="round" vectorEffect="non-scaling-stroke" />}
        {d?.candidates.map((c) => c.route && c.id !== d.selected && (selected === c.id) && <path key={c.id} d={path(c.route.points)} fill="none" stroke="#a9d8f5" strokeWidth="2" strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />)}
        {d?.alternatives.map((a) => !a.chosen && <path key={a.name} d={path(a.points)} fill="none" stroke="#a9d8f5" strokeOpacity=".75" strokeWidth="1.5" strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />)}
        {chosen && (
          <>
            <path d={path(chosen)} fill="none" stroke="#04070c" strokeOpacity=".7" strokeWidth="5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
            <path d={path(chosen)} fill="none" stroke="#3fe0cf" strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
          </>
        )}
      </svg>
      {home && (
        <span className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded-[3px] border border-white/40 bg-void/80 px-1.5 py-0.5 text-[11px] leading-4 text-ink" style={at(home)}>
          Üs
        </span>
      )}
      {sampled
        .filter((s) => !d?.candidates.some((c) => c.id === s.id))
        .map((s) => (
          <span key={s.id} title={`${s.name}: numune alındı`} className="absolute flex -translate-x-1/2 -translate-y-1/2 items-center gap-1 rounded-full border border-good/60 bg-void/80 px-1.5 py-0.5 text-[11px] leading-4 text-good" style={at([s.x, s.y])}>
            <Check className="size-3" /> {s.id}
          </span>
        ))}
      {d?.candidates.map((c) => {
        const on = c.id === d.selected;
        const out = c.status === "rejected";
        return (
          <button
            key={c.id}
            type="button"
            onClick={() => onSelect?.(c.id)}
            title={`${c.name}: ${out ? c.rejected : `${fmt(c.score, 1)} puan`}`}
            className={cx(
              "absolute flex h-6 -translate-x-1/2 -translate-y-1/2 items-center gap-1 rounded-full border px-2 text-[12px] font-semibold leading-none transition-shadow",
              on ? "z-10 border-cyan bg-cyan text-void" : out ? "border-line-strong bg-void/85 text-faint line-through" : "border-ice/70 bg-void/85 text-ink",
              selected === c.id && "shadow-[0_0_0_3px_rgb(232_241_247/0.45)]",
            )}
            style={at([c.x, c.y])}
          >
            {c.id}
            {!out && <span className={cx("num font-medium", on ? "text-void/80" : "text-soft")}>{fmt(c.score)}</span>}
          </button>
        );
      })}
      {targets
        .filter((t) => !sampled.some((s) => s.id === t.id))
        .map((t) => (
          <span key={t.id} title={t.name} className="absolute grid size-6 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border border-ice/70 bg-void/85 text-[12px] font-semibold leading-none text-ink" style={at([t.x, t.y])}>
            {t.id}
          </span>
        ))}
      {marks.map((m, i) => (
        <span key={i} className="pointer-events-none absolute flex -translate-y-1/2 items-center gap-1 text-[11.5px] leading-4 text-amber" style={{ ...at([m.x, m.y]), marginLeft: -5 }}>
          <svg width="10" height="10" aria-hidden>
            <path d="M5 .8L9.2 5 5 9.2.8 5z" fill="#f5b84b" stroke="#04070c" />
          </svg>
          {m.text && <span className="rounded-[3px] bg-void/75 px-1">{m.text}</span>}
        </span>
      ))}
      {cur && (
        <svg className="pointer-events-none absolute size-6 -translate-x-1/2 -translate-y-1/2" style={at([cur.x, cur.y])} viewBox="-12 -12 24 24" aria-label="Rover">
          <path d="M9 0L-6 6.5L-3 0L-6 -6.5Z" fill="#fff" stroke="#04070c" strokeWidth="1.5" transform={`rotate(${(-cur.yaw * 180) / Math.PI})`} />
        </svg>
      )}
      <div className="absolute right-2 top-2 flex flex-col gap-0.5 rounded-[5px] bg-void/70 p-0.5">
        <IconButton label="Yakınlaş" onClick={() => zoom(1 / 1.4)}>
          <Plus className="size-4" />
        </IconButton>
        <IconButton label="Uzaklaş" onClick={() => zoom(1.4)}>
          <Minus className="size-4" />
        </IconButton>
        <IconButton label={d ? "Kararı ortala" : "Hepsini göster"} onClick={() => setView(null)}>
          <LocateFixed className="size-4" />
        </IconButton>
      </div>
      {children}
    </div>
  );
}

export function MapLegend({ d }: { d: Decision | null }) {
  const items: [string, string, ReactNode][] = [
    ["Seçilen rota", "#3fe0cf", <line key="a" x1="0" x2="22" y1="5" y2="5" stroke="#3fe0cf" strokeWidth="2.5" />],
    ...(d && d.alternatives.length > 1 ? [["Alternatif rota", "#a9d8f5", <line key="b" x1="0" x2="22" y1="5" y2="5" stroke="#a9d8f5" strokeWidth="1.5" strokeDasharray="6 4" />] as [string, string, ReactNode]] : []),
    ["Dönüş rotası", "#f5b84b", <line key="c" x1="1" x2="22" y1="5" y2="5" stroke="#f5b84b" strokeWidth="1.5" strokeDasharray="2 5" strokeLinecap="round" />],
  ];
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-soft">
      {items.map(([t, , l]) => (
        <span key={t} className="inline-flex items-center gap-1.5">
          <svg width="22" height="10" aria-hidden>
            {l}
          </svg>
          {t}
        </span>
      ))}
    </div>
  );
}
