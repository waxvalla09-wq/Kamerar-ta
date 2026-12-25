import { Crosshair, Eraser, LocateFixed, Maximize2, Minus, Move, Navigation, Plus, X } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { ROVER_HFOV, useFeeds } from "@/cameras/feeds";
import { clamp, cx, fmt } from "@/lib/format";
import { gridBounds, gridCanvas } from "@/lib/gridmap";
import { LOOK_TONE, useOrigin } from "@/lib/origin";
import { G, WHEEL_R, WHEEL_W, WHEELS } from "@/lib/spec";
import { poseAt, trackLog } from "@/lib/trail";
import type { UltrasonicId } from "@/lib/types";
import type { WorldModel } from "@/lib/world";
import { relief } from "@/merak/relief";
import { useTelemetry } from "@/stores/telemetry";
import { LiveCanvas } from "@/three/live/LiveCanvas";
import { GroundPicker, Pulse } from "@/three/world/overlays";
import { WorldCanvas } from "@/three/world/WorldCanvas";
import { Button, IconButton, Segmented } from "@/ui/controls";
import { Tag } from "@/ui/surface";
import { useMovement } from "./permission";

type P2 = [number, number];
export type Tool = "gez" | "hedef" | "nokta";
export interface MapTarget {
  id: string;
  name: string;
  x: number;
  y: number;
  status: "open" | "sampled" | "failed";
}

const RAD = Math.PI / 180;
const STEPS = [0.5, 1, 2, 5, 10, 20, 50];
const SCALES = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50];
const ULTRASONIC = Object.entries(G.ultrasonic) as [UltrasonicId, number[]][];
/** JSN-SR04T'nin algılama konisinin yarısı (derece) */
const CONE = 15;
/** Görev bu uzaklığa girince üsse dönmüş sayılır (robot/mission.py HOME_RADIUS) */
const HOME = 0.5;
const tint = (r: number, a: number, b: number) => (r < a ? "#ff6b61" : r < b ? "#f5b84b" : "#3fe0cf");

/**
 * Üstten operasyon haritası: rover'ın kendi haritası (demoda arazi), LiDAR taraması, ultrasonik ölçümler, iz ve rota.
 * Tuval saniyede yaklaşık 20 kez çizilir, React yalnız düğmeleri ve hedef etiketlerini yönetir.
 */
export function OpsMap({ world, targets, home, tool, setTool, onPoint, onGoal, selected, onSelect, busy, className, children }: { world: WorldModel | null; targets: MapTarget[]; home: P2 | null; tool: Tool; setTool: (t: Tool) => void; /** Yeni numune noktası */ onPoint: (x: number, y: number) => void; onGoal: (x: number, y: number) => Promise<boolean>; selected: string | null; onSelect: (id: string | null) => void; busy: boolean; className?: string; children?: ReactNode }) {
  const live = useTelemetry((s) => s.mode === "live");
  const origin = useOrigin();
  const { ok, why } = useMovement();
  const [flat, setFlat] = useState(true);
  const [follow, setFollow] = useState(true);
  const [draft, setDraft] = useState<P2 | null>(null);
  const nav = useTelemetry((s) => s.rover?.nav ?? null);
  const mission = useTelemetry((s) => s.rover?.mission?.status === "active");

  useEffect(() => {
    if (tool !== "hedef") setDraft(null);
  }, [tool]);
  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === "Escape" && !document.querySelector("dialog[open]") && setTool("gez");
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [setTool]);
  // İzin kapanırsa hedef aracı da kapanır
  useEffect(() => {
    if (!ok && tool === "hedef") setTool("gez");
  }, [ok, tool, setTool]);

  const pick = (x: number, y: number) => {
    if (tool === "hedef") setDraft([x, y]);
    if (tool === "nokta") onPoint(x, y);
  };
  const go = async () => {
    if (draft && (await onGoal(...draft))) setTool("gez");
  };

  const marker = draft && (
    <group position={[draft[0], (world && !live ? world.height(...draft) : 0) + 0.02, -draft[1]]}>
      <Pulse color="#f5b84b" radius={0.6} />
    </group>
  );
  return (
    <section aria-label="Operasyon haritası" className={cx("relative overflow-hidden rounded-[6px] border border-line bg-[#070b12]", className)}>
      {flat ? (
        <Flat {...{ world: live ? null : world, targets, home, tool, pick, draft, follow, setFollow, selected, onSelect }} />
      ) : live ? (
        <LiveCanvas mode="orbit" selected={selected} onSelect={onSelect}>
          {(g) => (
            <>
              {tool !== "gez" && <GroundPicker world={g} onPick={pick} />}
              {marker}
            </>
          )}
        </LiveCanvas>
      ) : (
        <WorldCanvas mode="orbit" selected={selected} onSelect={onSelect}>
          {(w) => (
            <>
              {tool !== "gez" && <GroundPicker world={w} onPick={pick} />}
              {marker}
            </>
          )}
        </WorldCanvas>
      )}

      <div className="pointer-events-none absolute left-2.5 right-14 top-2.5 flex flex-wrap items-center gap-2 [&>*]:pointer-events-auto">
        <div role="radiogroup" aria-label="Harita aracı" className="flex rounded-[5px] border border-line bg-void/90 p-0.5">
          {(
            [
              ["gez", "Gezin", Move, null],
              ["hedef", "Hedef ver", Navigation, why ?? (mission ? "Görev sürerken ayrı hedef verilemez" : null)],
              ...(live ? ([["nokta", "Nokta ekle", Crosshair, null]] as const) : []),
            ] as const
          ).map(([id, label, Icon, block]) => (
            <button key={id} type="button" role="radio" aria-checked={tool === id} disabled={!!block} title={block ?? undefined} onClick={() => setTool(id)} className={cx("flex h-7 items-center gap-1.5 rounded-[3px] px-2.5 text-[12.5px] font-medium transition-colors disabled:opacity-40", tool === id ? (id === "gez" ? "bg-white/10 text-ink" : "bg-amber/20 text-amber") : "text-soft hover:text-ink")}>
              <Icon className="size-3.5" />
              {label}
            </button>
          ))}
        </div>
        <Segmented label="Harita görünümü" className="bg-void/90" value={flat ? "2b" : "3b"} onChange={(v) => setFlat(v === "2b")} options={[{ value: "2b", label: "2B" }, { value: "3b", label: "3B" }]} />
      </div>
      <Tag tone={LOOK_TONE[origin.look]} className="pointer-events-none absolute bottom-6 left-8 bg-void/70">
        {origin.stamp}
      </Tag>

      {tool !== "gez" && !draft && <p className="pointer-events-none absolute bottom-3 left-1/2 z-10 w-max max-w-[92%] -translate-x-1/2 rounded-[4px] bg-amber px-3 py-1.5 text-[13px] font-medium text-void">{tool === "hedef" ? "Rover'ın gideceği noktaya tıklayın." : "Numunenin yerine tıklayın. Kameranın gördüğü taş yakındaysa ona oturur."} Vazgeçmek için Escape.</p>}
      {draft && <Confirm at={draft} busy={busy} go={() => void go()} cancel={() => setDraft(null)} />}
      {nav?.goal && !draft && tool === "gez" && (
        <p className="glass num pointer-events-none absolute bottom-3 left-1/2 z-10 w-max -translate-x-1/2 px-3 py-1.5 text-[13px] text-soft">
          Hedefe gidiyor{nav.remaining !== null && <>, <strong className="font-semibold text-ink">{fmt(nav.remaining, 1)} m</strong> kaldı</>}
        </p>
      )}
      {children}
    </section>
  );
}

function Confirm({ at, busy, go, cancel }: { at: P2; busy: boolean; go: () => void; cancel: () => void }) {
  const p = useTelemetry((s) => s.rover?.pose);
  return (
    <div role="dialog" aria-label="Hedefi onayla" className="glass absolute bottom-3 left-1/2 z-10 flex w-max max-w-[94%] -translate-x-1/2 flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2">
      <p className="num text-[13px] leading-5 text-soft">
        <strong className="font-semibold text-ink">
          x {fmt(at[0], 1)}, y {fmt(at[1], 1)} m
        </strong>
        {p && `, rover'a ${fmt(Math.hypot(at[0] - p.x, at[1] - p.y), 1)} m`}
      </p>
      <div className="flex gap-1.5">
        <Button size="sm" variant="amber" busy={busy} icon={<Navigation className="size-3.5" />} onClick={go}>
          Git
        </Button>
        <Button size="sm" variant="quiet" icon={<X className="size-3.5" />} onClick={cancel}>
          Vazgeç
        </Button>
      </div>
    </div>
  );
}

const curve = (pts: P2[]) => {
  const p = new Path2D();
  pts.forEach(([x, y], i) => (i ? p.lineTo(x, -y) : p.moveTo(x, -y)));
  return p;
};

interface FlatProps {
  world: WorldModel | null;
  targets: MapTarget[];
  home: P2 | null;
  tool: Tool;
  pick: (x: number, y: number) => void;
  draft: P2 | null;
  follow: boolean;
  setFollow: (v: boolean) => void;
  selected: string | null;
  onSelect: (id: string | null) => void;
}

function Flat(props: FlatProps) {
  const { targets, home, tool, follow, setFollow, selected, onSelect } = props;
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const read = useRef<HTMLSpanElement>(null);
  const pins = useRef(new Map<string, HTMLElement>());
  const view = useRef({ x: 0, y: 0, k: 0 });
  const size = useRef<[number, number]>([600, 400]);
  const latest = useRef(props);
  latest.current = props;
  const active = useTelemetry((s) => (s.rover?.mission?.status === "active" || s.rover?.mission?.status === "paused" ? s.rover.mission.target : null));

  const fit = (all: boolean) => {
    const v = view.current;
    const s = useTelemetry.getState();
    const small = Math.min(...size.current);
    const p = poseAt(performance.now());
    const b = all ? (s.grid ? gridBounds(s.grid) : latest.current.world ? [-latest.current.world.half, -latest.current.world.half, latest.current.world.half, latest.current.world.half] : null) : null;
    if (b) {
      Object.assign(v, { x: (b[0] + b[2]) / 2, y: (b[1] + b[3]) / 2, k: Math.min(size.current[0] / (b[2] - b[0] + 0.6), size.current[1] / (b[3] - b[1] + 0.6)) });
      return;
    }
    v.k = small / (s.mode === "live" ? 8 : 26);
    if (p) Object.assign(v, { x: p.x, y: p.y });
  };
  const zoom = (f: number, px?: number, py?: number) => {
    const v = view.current;
    const [w, h] = size.current;
    const k = clamp(v.k * f, 2, 420);
    // İzlerken rover ortada kalır, gezinirken imlecin altındaki nokta yerinde durur
    if (!latest.current.follow && px !== undefined && py !== undefined) {
      v.x += (px - w / 2) * (1 / v.k - 1 / k);
      v.y -= (py - h / 2) * (1 / v.k - 1 / k);
    }
    v.k = k;
  };

  useEffect(() => {
    const el = box.current!;
    const c = canvas.current!;
    const x = c.getContext("2d")!;
    const watch = new ResizeObserver(() => {
      const dpr = Math.min(devicePixelRatio, 2);
      size.current = [Math.max(el.clientWidth, 50), Math.max(el.clientHeight, 50)];
      c.width = size.current[0] * dpr;
      c.height = size.current[1] * dpr;
    });
    watch.observe(el);
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoom(Math.exp(-clamp(e.deltaY, -160, 160) * 0.0016), e.clientX - r.left, e.clientY - r.top);
    };
    el.addEventListener("wheel", wheel, { passive: false });

    let raf = 0;
    let last = 0;
    let trail = { total: -1, epoch: -1, path: new Path2D() };
    let route: { of: unknown; path: Path2D } = { of: null, path: new Path2D() };
    const paint = (now: number) => {
      const q = latest.current;
      const s = useTelemetry.getState();
      const r = s.rover;
      const p = poseAt(now);
      const [W, H] = size.current;
      const v = view.current;
      if (!v.k && (p || s.mode === "demo" || !s.link?.connected)) fit(false);
      if (!v.k) return;
      if (q.follow && p) {
        const far = Math.hypot(p.x - v.x, p.y - v.y) * v.k > Math.max(W, H);
        v.x += (p.x - v.x) * (far ? 1 : 0.3);
        v.y += (p.y - v.y) * (far ? 1 : 0.3);
      }
      const { k } = v;
      const X = (m: number) => W / 2 + (m - v.x) * k;
      const Y = (m: number) => H / 2 - (m - v.y) * k;
      const dpr = c.width / W;
      const screen = () => x.setTransform(dpr, 0, 0, dpr, 0, 0);
      const metres = () => x.setTransform(dpr * k, 0, 0, dpr * k, dpr * X(0), dpr * Y(0));
      screen();
      x.fillStyle = "#070b12";
      x.fillRect(0, 0, W, H);

      if (q.world) {
        const h = q.world.half;
        x.imageSmoothingEnabled = true;
        x.globalAlpha = 0.86;
        x.drawImage(relief(q.world), X(-h), Y(h), h * 2 * k, h * 2 * k);
        x.globalAlpha = 1;
      } else if (s.grid) {
        const g = s.grid;
        x.imageSmoothingEnabled = false;
        x.drawImage(gridCanvas(g), X(g.x), Y(g.y + g.h * g.res), g.w * g.res * k, g.h * g.res * k);
      }

      const step = STEPS.find((q) => q * k >= 58) ?? 50;
      x.lineWidth = 1;
      x.font = '10.5px "Inter Variable", sans-serif';
      x.textAlign = "left";
      const line = (a: number, vertical: boolean) => {
        x.strokeStyle = a === 0 ? "rgba(63,224,207,.34)" : "rgba(200,228,250,.1)";
        x.beginPath();
        if (vertical) {
          x.moveTo(X(a), 0);
          x.lineTo(X(a), H);
        } else {
          x.moveTo(0, Y(a));
          x.lineTo(W, Y(a));
        }
        x.stroke();
      };
      x.fillStyle = "rgba(200,220,236,.6)";
      const digits = step < 1 ? 1 : 0;
      for (let i = Math.ceil((v.x - W / 2 / k) / step); i * step < v.x + W / 2 / k; i++) {
        line(i * step, true);
        if (X(i * step) > 26) x.fillText(fmt(i * step, digits), X(i * step) + 3, H - 5);
      }
      for (let i = Math.ceil((v.y - H / 2 / k) / step); i * step < v.y + H / 2 / k; i++) {
        line(i * step, false);
        if (Y(i * step) > 60 && Y(i * step) < H - 20) x.fillText(fmt(i * step, digits), 5, Y(i * step) - 3);
      }

      for (const h of q.world?.data.hazards ?? []) {
        x.beginPath();
        x.arc(X(h.x), Y(h.y), h.r * k, 0, 7);
        x.fillStyle = "rgba(245,184,75,.1)";
        x.fill();
        x.strokeStyle = "rgba(245,184,75,.7)";
        x.setLineDash([4, 4]);
        x.stroke();
        x.setLineDash([]);
      }

      if (trackLog.total !== trail.total || trackLog.epoch !== trail.epoch) trail = { total: trackLog.total, epoch: trackLog.epoch, path: curve(trackLog.points()) };
      if (s.route.points !== route.of) route = { of: s.route.points, path: curve(s.route.points ?? []) };
      metres();
      x.lineJoin = x.lineCap = "round";
      x.strokeStyle = "rgba(232,241,247,.5)";
      x.lineWidth = 1.6 / k;
      x.stroke(trail.path);
      if (s.route.points) {
        x.strokeStyle = "rgba(4,7,12,.7)";
        x.lineWidth = 5 / k;
        x.stroke(route.path);
        x.strokeStyle = "#3fe0cf";
        x.lineWidth = 2.4 / k;
        x.stroke(route.path);
      }
      screen();
      if (q.home) {
        x.beginPath();
        x.arc(X(q.home[0]), Y(q.home[1]), HOME * k, 0, 7);
        x.strokeStyle = "rgba(232,241,247,.6)";
        x.lineWidth = 1.2;
        x.setLineDash([3, 4]);
        x.stroke();
        x.setLineDash([]);
      }
      const goal = s.route.goal;
      if (goal) ring(x, X(goal[0]), Y(goal[1]), "#3fe0cf");

      if (p) {
        // Kameranın baktığı yön
        const feed = useFeeds.getState().main;
        const turn = feed === "mast" ? (r?.mast?.pan ?? 0) : feed === "arm" ? (r?.arm?.q[0] ?? 0) : 0;
        const wide = ((s.mode === "live" ? ROVER_HFOV[feed] : useFeeds.getState().hfov[feed]) * RAD) / 2;
        const at = -p.yaw - turn * RAD;
        const far = 1.5 * k;
        const g = x.createRadialGradient(X(p.x), Y(p.y), 0, X(p.x), Y(p.y), far);
        g.addColorStop(0, "rgba(169,216,245,.2)");
        g.addColorStop(1, "rgba(169,216,245,0)");
        x.fillStyle = g;
        x.beginPath();
        x.moveTo(X(p.x), Y(p.y));
        x.arc(X(p.x), Y(p.y), far, at - wide, at + wide);
        x.fill();

        const scan = s.scan;
        if (scan) {
          const n = scan.length;
          const dot = clamp(k * 0.045, 1.5, 3.4);
          for (let i = 0; i < n; i++) {
            if (scan[i] < 0) continue;
            const d = scan[i] / 100;
            const a = p.yaw - Math.PI + (i / n) * Math.PI * 2;
            x.fillStyle = tint(d, 0.8, 1.8);
            x.fillRect(X(p.x + Math.cos(a) * d) - dot / 2, Y(p.y + Math.sin(a) * d) - dot / 2, dot, dot);
          }
        }
        const [cs, sn] = [Math.cos(p.yaw), Math.sin(p.yaw)];
        for (const [id, [sx, sy]] of ULTRASONIC) {
          const d = r?.ranges?.[id];
          if (d == null || d > 2.4) continue;
          const a = -p.yaw + (sx < 0 ? Math.PI : 0);
          x.strokeStyle = tint(d, 0.45, 0.9);
          x.lineWidth = 2;
          x.beginPath();
          x.arc(X(p.x + sx * cs - sy * sn), Y(p.y + sx * sn + sy * cs), d * k, a - CONE * RAD, a + CONE * RAD);
          x.stroke();
        }
        for (const t of r?.stones?.stones ?? []) {
          x.beginPath();
          x.arc(X(t.x), Y(t.y), Math.max((t.size / 2) * k, 3), 0, 7);
          x.fillStyle = t.color;
          x.fill();
          x.strokeStyle = "rgba(255,255,255,.85)";
          x.lineWidth = 1;
          x.stroke();
        }
        x.save();
        x.translate(X(p.x), Y(p.y));
        x.rotate(-p.yaw);
        rover(x, k, r?.estop ?? false);
        x.restore();
      }

      if (q.draft) {
        const [dx, dy] = [X(q.draft[0]), Y(q.draft[1])];
        if (p) {
          x.strokeStyle = "rgba(245,184,75,.75)";
          x.lineWidth = 1.5;
          x.setLineDash([5, 5]);
          x.beginPath();
          x.moveTo(X(p.x), Y(p.y));
          x.lineTo(dx, dy);
          x.stroke();
          x.setLineDash([]);
        }
        ring(x, dx, dy, "#f5b84b");
      }

      for (const [id, el] of pins.current) {
        const t = id === "üs" ? q.home && { x: q.home[0], y: q.home[1] } : q.targets.find((t) => t.id === id);
        // Üs yazısı dönüş alanının üstünde durur, rover'ın üzerini örtmez
        if (t) el.style.transform = `translate3d(${X(t.x)}px, ${Y(t.y) - (id === "üs" ? HOME * k + 11 : 0)}px, 0) translate(-50%, -50%)`;
      }
      if (bar.current) {
        const m = SCALES.find((q) => q * k >= 48) ?? 50;
        bar.current.style.width = `${m * k}px`;
        const text = m < 1 ? `${fmt(m * 100)} cm` : `${fmt(m)} m`;
        if (bar.current.textContent !== text) bar.current.textContent = text;
      }
    };
    const loop = (now: number) => {
      raf = requestAnimationFrame(loop);
      if (now - last < 45) return;
      last = now;
      paint(now);
    };
    raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      watch.disconnect();
      el.removeEventListener("wheel", wheel);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // ---------------------------------------------------------------- fare ve dokunma
  const fingers = useRef(new Map<number, P2>());
  const press = useRef<{ from: P2; moved: number; gap: number } | null>(null);
  const point = (e: React.PointerEvent): P2 => {
    const r = box.current!.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  };
  const metre = ([px, py]: P2): P2 => [view.current.x + (px - size.current[0] / 2) / view.current.k, view.current.y - (py - size.current[1] / 2) / view.current.k];
  const gap = () => {
    const [a, b] = [...fingers.current.values()];
    return b ? Math.hypot(a[0] - b[0], a[1] - b[1]) : 0;
  };
  const release = (e: React.PointerEvent) => {
    fingers.current.delete(e.pointerId);
    if (press.current) press.current.gap = gap();
  };
  return (
    <>
      <div
        ref={box}
        className={cx("absolute inset-0 touch-none select-none overflow-hidden", tool === "gez" ? "cursor-grab active:cursor-grabbing" : "cursor-crosshair")}
        onPointerDown={(e) => {
          if ((e.target as HTMLElement).closest("button")) return;
          e.currentTarget.setPointerCapture(e.pointerId);
          fingers.current.set(e.pointerId, point(e));
          press.current = { from: point(e), moved: fingers.current.size > 1 ? 99 : 0, gap: gap() };
        }}
        onPointerMove={(e) => {
          const at = point(e);
          const v = view.current;
          if (read.current && v.k) {
            const [mx, my] = metre(at);
            read.current.textContent = `x ${fmt(mx, 1)}, y ${fmt(my, 1)} m`;
          }
          const old = fingers.current.get(e.pointerId);
          const p = press.current;
          if (!old || !p) return;
          fingers.current.set(e.pointerId, at);
          p.moved = Math.max(p.moved, Math.hypot(at[0] - p.from[0], at[1] - p.from[1]));
          if (p.moved < 5) return;
          if (fingers.current.size > 1) {
            const g = gap();
            if (p.gap) zoom(g / p.gap, at[0], at[1]);
            p.gap = g;
            return;
          }
          if (latest.current.follow) setFollow(false);
          v.x -= (at[0] - old[0]) / v.k;
          v.y += (at[1] - old[1]) / v.k;
        }}
        onPointerUp={(e) => {
          const p = press.current;
          release(e);
          if (!p || p.moved >= 5 || e.button) return;
          if (tool === "gez") onSelect(null);
          else props.pick(...metre(point(e)));
        }}
        onPointerCancel={release}
        onPointerLeave={() => read.current && (read.current.textContent = "")}
      >
        <canvas ref={canvas} className="absolute inset-0 size-full" role="img" aria-label="Rover'ın çevresinin üstten haritası" />
        {home && (
          <span ref={(el) => void (el ? pins.current.set("üs", el) : pins.current.delete("üs"))} className="pointer-events-none absolute left-0 top-0 rounded-[3px] border border-white/40 bg-void/80 px-1.5 text-[11px] leading-[18px] text-ink">
            Üs
          </span>
        )}
        {targets.map((t) => (
          <button
            key={t.id}
            ref={(el) => void (el ? pins.current.set(t.id, el) : pins.current.delete(t.id))}
            type="button"
            onClick={() => onSelect(t.id === selected ? null : t.id)}
            title={`${t.id}, ${t.name}: ${{ open: "alınacak", sampled: "alındı", failed: "alınamadı" }[t.status]}`}
            className={cx(
              "absolute left-0 top-0 flex h-[22px] min-w-[22px] items-center justify-center rounded-full border px-1.5 text-[12px] font-semibold leading-none",
              t.id === active ? "border-amber bg-amber text-void" : { open: "border-ice/80 bg-void/85 text-ice", sampled: "border-good/70 bg-void/85 text-good", failed: "border-alert/70 bg-void/85 text-alert line-through" }[t.status],
              selected === t.id && "shadow-[0_0_0_3px_rgb(232_241_247/0.4)]",
            )}
          >
            {t.id}
          </button>
        ))}
      </div>

      <div className="absolute right-2.5 top-2.5 flex flex-col gap-0.5 rounded-[5px] border border-line bg-void/90 p-0.5">
        <IconButton label="Yakınlaş" onClick={() => zoom(1.4)}>
          <Plus className="size-4" />
        </IconButton>
        <IconButton label="Uzaklaş" onClick={() => zoom(1 / 1.4)}>
          <Minus className="size-4" />
        </IconButton>
        <IconButton label="Rover'ı izle" active={follow} onClick={() => setFollow(!follow)}>
          <LocateFixed className="size-4" />
        </IconButton>
        <IconButton
          label="Bütün haritayı göster"
          onClick={() => {
            setFollow(false);
            fit(true);
          }}
        >
          <Maximize2 className="size-4" />
        </IconButton>
        <IconButton label="İzi temizle" onClick={() => trackLog.clear()}>
          <Eraser className="size-4" />
        </IconButton>
      </div>
      <div className="pointer-events-none absolute bottom-6 right-3 flex flex-col items-end gap-1.5">
        <span ref={read} className="num text-[11.5px] leading-4 text-soft [text-shadow:0_1px_2px_#04070c]" />
        <div ref={bar} className="num border-b border-l border-r border-ink/70 pb-px text-center text-[11px] leading-[14px] text-ink" />
      </div>
    </>
  );
}

function ring(x: CanvasRenderingContext2D, px: number, py: number, color: string) {
  x.strokeStyle = color;
  x.lineWidth = 2;
  x.beginPath();
  x.arc(px, py, 9, 0, 7);
  x.moveTo(px - 14, py);
  x.lineTo(px - 5, py);
  x.moveTo(px + 5, py);
  x.lineTo(px + 14, py);
  x.moveTo(px, py - 14);
  x.lineTo(px, py - 5);
  x.moveTo(px, py + 5);
  x.lineTo(px, py + 14);
  x.stroke();
}

/** Yakından bakınca ölçekli, uzaktan ok biçiminde. Ön taraf artı x yönündedir. */
function rover(x: CanvasRenderingContext2D, k: number, stopped: boolean) {
  const edge = stopped ? "#ff6b61" : "#3fe0cf";
  if (k < 26) {
    x.beginPath();
    x.moveTo(11, 0);
    x.lineTo(-8, 7.5);
    x.lineTo(-4, 0);
    x.lineTo(-8, -7.5);
    x.closePath();
    x.fillStyle = "#fff";
    x.strokeStyle = stopped ? "#ff6b61" : "#04070c";
    x.lineWidth = 1.5;
    x.fill();
    x.stroke();
    return;
  }
  x.fillStyle = "#39454f";
  x.strokeStyle = "#0a0f15";
  x.lineWidth = 1;
  for (const w of WHEELS) {
    x.beginPath();
    x.roundRect((w.x - WHEEL_R) * k, (-(w.side * G.track) / 2 - WHEEL_W / 2) * k, WHEEL_R * 2 * k, WHEEL_W * k, 0.02 * k);
    x.fill();
    x.stroke();
  }
  const [l, w] = [G.body.length * k, G.body.width * k];
  x.beginPath();
  x.roundRect(-l / 2, -w / 2, l, w, 0.03 * k);
  x.fillStyle = "#dfe6ea";
  x.fill();
  x.strokeStyle = edge;
  x.lineWidth = 1.5;
  x.stroke();
  x.fillStyle = "#101820";
  x.beginPath();
  x.arc(G.lidar.x * k, -G.lidar.y * k, 0.04 * k, 0, 7);
  x.fill();
  x.beginPath();
  x.moveTo(0.24 * k, 0);
  x.lineTo(0.13 * k, 0.07 * k);
  x.lineTo(0.13 * k, -0.07 * k);
  x.closePath();
  x.fillStyle = stopped ? "#ff6b61" : "#0f7f78";
  x.fill();
}
