import { useMemo, useRef, useLayoutEffect } from "react";
import { LineChart } from "@/doc/Chart";
import type { P2 } from "@/doc/types";
import { cx, fmt } from "@/lib/format";
import type { WorldModel } from "@/lib/world";
import { DecisionMap } from "@/merak/DecisionMap";
import { mmss } from "@/sim/Instruments";
import { LEVEL_TEXT, Plate, Tag } from "@/ui/surface";
import { type Line, useRun } from "./run";

const STEP = 4;

/** Betiğin rover'ı: izi, planladığı yol, işaretler ve aldığı numuneler */
export function RunMap({ world, className }: { world: WorldModel | null; className?: string }) {
  const { track, pose, route, marks, samples, time, status } = useRun();
  const home = useMemo<P2 | undefined>(() => (world ? [world.data.base.x, world.data.base.y] : undefined), [world]);
  // Görünüm rover ilerledikçe adım adım büyür, her karede kaymaz
  const box = useMemo(() => {
    const pts: P2[] = [...track, ...(home ? [home] : []), ...marks.map((m): P2 => [m.x, m.y]), ...(route ?? [])];
    if (!pts.length) return null;
    const lo = (i: 0 | 1) => Math.floor((Math.min(...pts.map((p) => p[i])) - 2) / STEP) * STEP;
    const hi = (i: 0 | 1) => Math.ceil((Math.max(...pts.map((p) => p[i])) + 2) / STEP) * STEP;
    return [lo(0), lo(1), hi(0), hi(1)].join();
  }, [track, home, marks, route]);
  const frame = useMemo<P2[] | undefined>(() => {
    if (!box) return undefined;
    const [a, b, c, d] = box.split(",").map(Number);
    return [[a, b], [c, d]];
  }, [box]);
  const targets = useMemo(() => world?.data.samples.map((s) => ({ id: s.id, name: s.name, x: s.x, y: s.y })) ?? [], [world]);
  return (
    <Plate flush className={cx("overflow-hidden", className)} body="relative">
      <DecisionMap className="absolute inset-0" world={world} decision={null} name="Betiğin haritası" {...{ track, home, route, marks, targets, frame }} sampled={samples} pose={pose ?? (home && { x: home[0], y: home[1], yaw: 0 })}>
        <div className="pointer-events-none absolute left-2 top-2 flex items-center gap-2">
          <Tag tone="amber" className="bg-void/80">
            SIMULATION
          </Tag>
          {status !== "idle" && (
            <span className="num rounded-[3px] bg-void/80 px-1.5 py-0.5 text-[12px] leading-4 text-ink">
              {mmss(time)}
              {pose && <span className="pl-2 text-soft">{fmt(Math.abs(pose.v), 2)} m/s</span>}
            </span>
          )}
        </div>
      </DecisionMap>
    </Plate>
  );
}

const TONE: Record<Line["kind"], string> = { print: "text-ink", log: "text-ice", event: "text-soft", sample: "text-good", error: "text-alert" };

export function Console({ onLine, className }: { onLine: (line: number) => void; className?: string }) {
  const { lines, status, stats } = useRun();
  const box = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  useLayoutEffect(() => {
    if (lines.length < 2) stick.current = true;
    if (box.current && stick.current) box.current.scrollTop = box.current.scrollHeight;
  }, [lines, status, stats]);
  return (
    <div
      ref={box}
      role="log"
      aria-label="Betiğin çıktısı"
      tabIndex={0}
      onScroll={(e) => {
        const el = e.currentTarget;
        stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24;
      }}
      className={cx("overflow-auto px-3 py-2.5 font-mono text-[12px] leading-[19px]", className)}
    >
      {!lines.length && <p className="font-sans text-[13px] text-faint">{status === "idle" ? "Betiğin yazdıkları burada görünür. Rover ayrı bir simülasyonda sürülür, ekrandaki göreve karışmaz." : status === "running" ? "Betik çalışıyor." : "Betik bir şey yazmadı."}</p>}
      {lines.map((l) => (
        <div key={l.id} className="flex gap-3">
          <span className="num w-10 shrink-0 select-none text-right text-faint">{l.at === null ? "" : mmss(l.at)}</span>
          <span className={cx("min-w-0 flex-1 whitespace-pre-wrap [overflow-wrap:anywhere]", l.level ? LEVEL_TEXT[l.level] : TONE[l.kind], l.kind === "event" && l.level === "info" && "!text-soft")}>
            {l.kind === "event" && <span className="text-faint">{l.source}: </span>}
            {l.text}
            {l.line && (
              <button type="button" onClick={() => onLine(l.line!)} className="ml-2 underline decoration-alert/50 underline-offset-2 hover:decoration-alert">
                {l.line}. satır
              </button>
            )}
          </span>
        </div>
      ))}
      {status === "stopped" && <p className="pl-[52px] text-amber">Betik durduruldu.</p>}
      {stats && (
        <p className="num mt-2 border-t border-line pt-2 font-sans text-[12.5px] leading-5 text-soft">
          {status === "done" ? "Bitti" : "Hata verdi"}: {mmss(stats.time_s)} sürdü, {fmt(stats.distance_m, 1)} m yol, {fmt(stats.energy_wh, 2)} Wh, {stats.samples.length ? `${stats.samples.length} numune` : "numune yok"}, başlangıçtan {fmt(stats.from_home_m, 1)} m uzakta.
        </p>
      )}
    </div>
  );
}

export function Plots() {
  const plots = useRun((s) => s.plots);
  return (
    <div className="flex flex-col gap-3">
      {plots.map((p, i) => (
        <LineChart key={p.name} height={150} x="Süre (s)" y={p.name} series={[{ name: p.name, points: p.points, dash: false, color: (i % 6) + 1 }]} />
      ))}
    </div>
  );
}
