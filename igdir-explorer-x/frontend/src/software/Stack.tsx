import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { cx } from "@/lib/format";
import { type Software, type SoftModule, type SoftState, statusOf } from "./data";
import { StatusMark } from "./status";

export interface Flow {
  from: string;
  to: string;
  topics: string[];
}
/** Bir modülün yayınladığı konuyu başka bir modül dinliyorsa aralarında veri akar */
export function flowsOf(modules: SoftModule[]): Flow[] {
  const out: Flow[] = [];
  for (const a of modules)
    for (const b of modules) {
      if (a === b) continue;
      const topics = a.outputs.map((o) => o.topic).filter((t) => t.startsWith("/") && b.inputs.some((i) => i.topic === t));
      if (topics.length) out.push({ from: a.id, to: b.id, topics });
    }
  return out;
}

interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
  row: number;
}

/** Yazılımın katmanları, üstte operatör altta donanım. Seçilen modülün aldığı ve verdiği veri çizgilerle gösterilir. */
export function Stack({ software, state, selected, onSelect }: { software: Software; state: SoftState | undefined; selected: string; onSelect: (id: string) => void }) {
  const root = useRef<HTMLDivElement>(null);
  const tiles = useRef(new Map<string, HTMLButtonElement>());
  const [boxes, setBoxes] = useState<Map<string, Box>>(new Map());
  const [over, setOver] = useState<string | null>(null);
  const flows = useMemo(() => flowsOf(software.modules), [software]);
  const row = useMemo(() => new Map(software.modules.map((m) => [m.id, software.layers.findIndex((l) => l.id === m.layer)])), [software]);

  useLayoutEffect(() => {
    const el = root.current;
    if (!el) return;
    const measure = () => {
      const o = el.getBoundingClientRect();
      setBoxes(
        new Map(
          [...tiles.current].map(([id, t]) => {
            const r = t.getBoundingClientRect();
            return [id, { x: r.left - o.left, y: r.top - o.top, w: r.width, h: r.height, row: row.get(id)! }];
          }),
        ),
      );
    };
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, [row]);

  const focus = over ?? selected;
  const paths = useMemo(() => {
    if (!boxes.size) return [];
    // Aynı kenara bağlanan çizgiler karşı uçlarının sırasıyla dağıtılır, böylece birbirini az keser
    type End = { key: string; at: number };
    const sides = new Map<string, End[]>();
    const side = (id: string, other: string) => `${id}:${boxes.get(other)!.row <= boxes.get(id)!.row && !(boxes.get(other)!.row === boxes.get(id)!.row) ? "t" : "b"}`;
    const key = (f: Flow) => `${f.from}>${f.to}`;
    for (const f of flows)
      for (const [id, other] of [
        [f.from, f.to],
        [f.to, f.from],
      ]) {
        const s = side(id, other);
        sides.set(s, [...(sides.get(s) ?? []), { key: key(f), at: boxes.get(other)!.x + boxes.get(other)!.w / 2 + (id === f.from ? 0 : 0.1) }]);
      }
    for (const l of sides.values()) l.sort((a, b) => a.at - b.at);
    const point = (id: string, other: string, f: Flow): [number, number] => {
      const b = boxes.get(id)!;
      const s = side(id, other);
      const l = sides.get(s)!;
      const i = l.findIndex((e) => e.key === key(f));
      return [b.x + b.w * (0.5 + ((i + 0.5) / l.length - 0.5) * Math.min(0.8, l.length * 0.2)), s.endsWith("t") ? b.y : b.y + b.h];
    };
    return flows.map((f) => {
      const [x0, y0] = point(f.from, f.to, f);
      const [x1, y1] = point(f.to, f.from, f);
      const level = boxes.get(f.from)!.row === boxes.get(f.to)!.row;
      const k = level ? 26 : (y1 - y0) * 0.5;
      return { f, d: `M${x0} ${y0}C${x0} ${y0 + k} ${x1} ${y1 + (level ? 26 : -k)} ${x1} ${y1}`, x1, y1, down: level ? false : y1 > y0 };
    });
  }, [boxes, flows]);

  return (
    <div ref={root} className="relative" onPointerLeave={() => setOver(null)}>
      <svg className="pointer-events-none absolute inset-0 size-full overflow-visible" aria-hidden>
        {[...paths].sort((a, b) => Number(a.f.from === focus || a.f.to === focus) - Number(b.f.from === focus || b.f.to === focus)).map(({ f, d, x1, y1, down }) => {
          const out = f.from === focus;
          const on = out || f.to === focus;
          const color = out ? "var(--color-cyan)" : on ? "var(--color-ice)" : "var(--color-line-strong)";
          return (
            <g key={`${f.from}>${f.to}`} style={{ color }} className="transition-opacity duration-200" opacity={on ? 1 : 0.8}>
              <path d={d} fill="none" stroke="currentColor" strokeWidth={on ? 1.6 : 1} strokeDasharray={on ? "5 4" : undefined} className={on ? "flow" : undefined} />
              <path d={down ? `M${x1 - 3.5} ${y1 - 6}h7l-3.5 6z` : `M${x1 - 3.5} ${y1 + 6}h7l-3.5 -6z`} fill="currentColor" />
            </g>
          );
        })}
      </svg>
      <ol className="flex flex-col gap-9">
        {software.layers.map((l) => (
          <li key={l.id} className="grid grid-cols-[62px_minmax(0,1fr)] items-center gap-2">
            <span className="text-[12px] leading-4 text-faint">{l.name}</span>
            <div className="flex gap-3">
              {software.modules
                .filter((m) => m.layer === l.id)
                .map((m) => {
                  const status = statusOf(m.id, state);
                  const r = state?.results[m.id];
                  const run = status === "running" ? state!.running! : null;
                  return (
                    <button
                      key={m.id}
                      ref={(el) => {
                        if (el) tiles.current.set(m.id, el);
                        else tiles.current.delete(m.id);
                      }}
                      type="button"
                      aria-pressed={selected === m.id}
                      onClick={() => onSelect(m.id)}
                      onPointerEnter={() => setOver(m.id)}
                      className={cx(
                        "relative h-[58px] min-w-0 flex-1 overflow-hidden rounded-[5px] border px-3 py-2 text-left transition-colors duration-150",
                        selected === m.id ? "border-cyan bg-[#0d2028]" : "border-line-strong bg-plate hover:border-soft/70 hover:bg-raised",
                      )}
                    >
                      <span className={cx("block truncate text-[13px] font-semibold leading-[18px]", selected === m.id ? "text-cyan" : "text-ink")}>{m.name}</span>
                      <StatusMark status={status} text={status === "ok" && r ? <><span className="max-sm:hidden">Geçti </span>{r.passed}/{r.total}</> : undefined} className="mt-0.5 max-w-full text-[12px] leading-4 text-soft" />
                      {run && <span className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-cyan transition-transform duration-500 ease-linear" style={{ transform: `scaleX(${Math.min(run.elapsed / m.test.seconds, 0.96)})` }} />}
                    </button>
                  );
                })}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
