import { useEffect, useMemo, useRef } from "react";
import { clamp, compass, cx, deg, fmt } from "@/lib/format";
import { LIDAR_RANGE } from "@/lib/spec";
import type { LogEvent } from "@/lib/types";
import type { WorldModel } from "@/lib/world";
import { useTelemetry } from "@/stores/telemetry";
import { LevelIcon } from "@/ui/surface";
import { setStick, useDrive } from "./drive";

/** Kuş bakışı LiDAR görünümü: rover merkezde, ileri yön yukarıda */
export function LidarScope({ className }: { className?: string }) {
  const scan = useTelemetry((s) => s.scan);
  const obstacle = useTelemetry((s) => s.rover?.obstacle);
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const size = el.clientWidth;
    const dpr = Math.min(devicePixelRatio, 2);
    if (el.width !== size * dpr) el.width = el.height = size * dpr;
    const c = el.getContext("2d")!;
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, size, size);
    const m = size / 2;
    const R = m - 6;
    // Yakın çevre daha ayrıntılı görünsün diye uzaklık karekök ölçeklidir
    const map = (r: number) => Math.sqrt(r / LIDAR_RANGE) * R;
    c.lineWidth = 1;
    c.font = '10.5px "Inter Variable"';
    c.textAlign = "left";
    for (const r of [1, 3, 6, 12]) {
      c.strokeStyle = r === 12 ? "rgba(120,160,190,.38)" : "rgba(120,160,190,.17)";
      c.beginPath();
      c.arc(m, m, map(r), 0, Math.PI * 2);
      c.stroke();
      if (scan && r < 12) {
        c.fillStyle = "rgba(150,172,190,.75)";
        c.fillText(`${r} m`, m + map(r) * 0.72 + 3, m + map(r) * 0.72);
      }
    }
    c.strokeStyle = "rgba(120,160,190,.13)";
    for (let a = 0; a < 6; a++) {
      const t = (a * Math.PI) / 6;
      c.beginPath();
      c.moveTo(m - Math.cos(t) * R, m - Math.sin(t) * R);
      c.lineTo(m + Math.cos(t) * R, m + Math.sin(t) * R);
      c.stroke();
    }
    if (scan) {
      const n = scan.length;
      const at = (i: number) => {
        const r = scan[i] < 0 ? LIDAR_RANGE : scan[i] / 100;
        const a = -Math.PI + (i / n) * Math.PI * 2; // 0 = ileri, artı = sol
        const k = map(r);
        return [m - Math.sin(a) * k, m - Math.cos(a) * k, r] as const;
      };
      c.beginPath();
      for (let i = 0; i < n; i++) {
        const [x, y] = at(i);
        if (i) c.lineTo(x, y);
        else c.moveTo(x, y);
      }
      c.closePath();
      const g = c.createRadialGradient(m, m, 0, m, m, R);
      g.addColorStop(0, "rgba(63,224,207,.20)");
      g.addColorStop(1, "rgba(63,224,207,.04)");
      c.fillStyle = g;
      c.fill();
      for (let i = 0; i < n; i++) {
        if (scan[i] < 0) continue;
        const [x, y, r] = at(i);
        c.fillStyle = r < 0.8 ? "#ff6b61" : r < 1.8 ? "#f5b84b" : "#3fe0cf";
        c.beginPath();
        c.arc(x, y, 1.9, 0, 7);
        c.fill();
      }
    } else {
      c.fillStyle = "rgba(150,172,190,.8)";
      c.textAlign = "center";
      c.fillText("Tarama verisi yok", m, m + 34);
    }
    // Rover simgesi
    c.fillStyle = "#e8f1f7";
    c.strokeStyle = "#04070c";
    c.beginPath();
    c.moveTo(m, m - 9);
    c.lineTo(m + 6, m + 7);
    c.lineTo(m, m + 3.5);
    c.lineTo(m - 6, m + 7);
    c.closePath();
    c.fill();
  }, [scan]);
  const near = scan?.reduce((a, r) => (r >= 0 && r < a ? r : a), 1e9) ?? 1e9;
  return (
    <figure className={className}>
      <canvas ref={ref} className="aspect-square w-full" role="img" aria-label="LiDAR taraması, kuş bakışı" />
      <figcaption className="mt-1 flex flex-wrap justify-between gap-x-2 text-[12px] leading-[18px] text-faint">
        <span>
          En yakın <span className="num font-medium text-ink">{near < 1e9 ? `${fmt(near / 100, 2)} m` : "yok"}</span>
        </span>
        <span className={cx(obstacle?.level === "stop" ? "text-alert" : obstacle?.level === "slow" ? "text-amber" : "text-soft")}>
          {obstacle ? (obstacle.level === "stop" ? "Yol kapalı" : obstacle.level === "slow" ? "Yavaşlıyor" : "Yol açık") : "—"}
        </span>
      </figcaption>
    </figure>
  );
}

/** Üst şeritteki yön göstergesi. Hedeflerin yönü şerit üzerinde harfle işaretlenir. */
export function HeadingTape({ world, marks, width = 420 }: { world?: WorldModel | null; /** Arazi yerine verilen noktalar (canlı kip) */ marks?: { id: string; x: number; y: number; status: string }[]; width?: number }) {
  const pose = useTelemetry((s) => s.rover?.pose);
  const active = useTelemetry((s) => s.rover?.mission?.target);
  const status = useTelemetry((s) => s.map?.targets);
  const h = pose ? compass(pose.yaw) : null;
  const sites = marks ?? world?.data.samples.map((s) => ({ ...s, status: status?.[s.id]?.status ?? "open" }));
  const span = 110;
  const at = (b: number) => (((((b - (h ?? 0) + 180) % 360) + 360) % 360) - 180) / span + 0.5;
  const names: Record<number, string> = { 0: "K", 45: "KD", 90: "D", 135: "GD", 180: "G", 225: "GB", 270: "B", 315: "KB" };
  return (
    <div className="relative h-11 overflow-hidden" style={{ width: `min(${width}px, 100%)`, maskImage: "linear-gradient(90deg,transparent,#000 14%,#000 86%,transparent)" }} role="img" aria-label={h === null ? "Yön verisi yok" : `Yön ${fmt(h)} derece`}>
      {h !== null &&
        Array.from({ length: 72 }, (_, i) => i * 5).map((b) => {
          const x = at(b);
          if (x < 0 || x > 1) return null;
          const major = b % 45 === 0;
          return (
            <span key={b} className="absolute top-0 -translate-x-1/2 text-center" style={{ left: `${x * 100}%` }}>
              <span className={cx("mx-auto block w-px", major ? "h-2.5 bg-ink" : b % 15 === 0 ? "h-2 bg-soft" : "h-1 bg-faint")} />
              {major ? <span className="text-[12px] font-semibold leading-4 text-ink">{names[b]}</span> : b % 15 === 0 ? <span className="num text-[10.5px] leading-4 text-faint">{b}</span> : null}
            </span>
          );
        })}
      {pose &&
        sites?.map((s) => {
          if (s.status === "sampled") return null;
          const x = at(compass(Math.atan2(s.y - pose.y, s.x - pose.x)));
          if (x < 0 || x > 1) return null;
          return (
            <span key={s.id} className={cx("absolute bottom-0 -translate-x-1/2 text-[11px] font-semibold leading-3", active === s.id ? "text-amber" : "text-ice/80")} style={{ left: `${x * 100}%` }}>
              {s.id}
            </span>
          );
        })}
      <span className="absolute left-1/2 top-0 h-3 w-[2px] -translate-x-1/2 bg-cyan" />
    </div>
  );
}

/** Gövde eğimi: ufuk çizgisi ve sınır yayları */
export function Attitude({ size = 84 }: { size?: number }) {
  const pose = useTelemetry((s) => s.rover?.pose);
  const p = deg(pose?.pitch) ?? 0;
  const r = deg(pose?.roll) ?? 0;
  const bad = Math.max(Math.abs(p), Math.abs(r)) > 18;
  return (
    <div className="flex items-center gap-3">
      <svg viewBox="-50 -50 100 100" style={{ width: size, height: size }} className="shrink-0" role="img" aria-label={`Yunuslama ${fmt(p, 1)}, yatış ${fmt(r, 1)} derece`}>
        <clipPath id="ufuk">
          <circle r="42" />
        </clipPath>
        <g clipPath="url(#ufuk)">
          <g transform={`rotate(${-r}) translate(0 ${clamp(p, -40, 40) * 1.2})`} style={{ transition: "transform .15s linear" }}>
            <rect x="-70" y="-110" width="140" height="110" fill="#14344a" />
            <rect x="-70" y="0" width="140" height="110" fill="#4a2f20" />
            <path d="M-70 0H70" stroke="#e8f1f7" strokeWidth="1.4" />
            {[-20, -10, 10, 20].map((d) => (
              <path key={d} d={`M${d % 20 ? -9 : -15} ${-d * 1.2}h${d % 20 ? 18 : 30}`} stroke="#e8f1f7" strokeOpacity=".6" strokeWidth="1" />
            ))}
          </g>
        </g>
        <circle r="42" fill="none" stroke={bad ? "var(--color-alert)" : "var(--color-line-strong)"} strokeWidth="2" />
        <path d="M-20 0h12l4 5 4-5" fill="none" stroke="var(--color-amber)" strokeWidth="2.4" transform="translate(4)" />
        <path d="M8 0h12" stroke="var(--color-amber)" strokeWidth="2.4" />
      </svg>
      <dl className="num grid gap-0.5 text-[12.5px]">
        <div>
          <dt className="text-[11.5px] text-faint">Yunuslama</dt>
          <dd className="font-medium text-ink">{fmt(deg(pose?.pitch), 1)}{pose?.pitch != null && "°"}</dd>
        </div>
        <div>
          <dt className="text-[11.5px] text-faint">Yatış</dt>
          <dd className="font-medium text-ink">{fmt(deg(pose?.roll), 1)}{pose?.roll != null && "°"}</dd>
        </div>
      </dl>
    </div>
  );
}

const PAD = [
  ["up", "W", "50%", "11%"],
  ["down", "S", "50%", "89%"],
  ["left", "A", "11%", "50%"],
  ["right", "D", "89%", "50%"],
] as const;

/** Fare, dokunma ya da klavyeyle sürüş. Basılan tuşun harfi kolun kenarında yanar. */
export function Joystick({ size = 104, disabled }: { size?: number; disabled?: boolean }) {
  const { v, w, keys } = useDrive();
  const box = useRef<HTMLDivElement>(null);
  const R = size / 2 - 26;
  const move = (e: React.PointerEvent) => {
    const r = box.current!.getBoundingClientRect();
    let x = (e.clientX - r.left - r.width / 2) / R;
    let y = (e.clientY - r.top - r.height / 2) / R;
    const l = Math.hypot(x, y);
    if (l > 1) [x, y] = [x / l, y / l];
    const dead = (q: number) => (Math.abs(q) < 0.12 ? 0 : q);
    setStick([dead(-y), dead(-x)]);
  };
  return (
    <div
      ref={box}
      role="application"
      aria-label="Kumanda kolu: sürükleyin ya da W, A, S, D tuşlarını kullanın"
      title="Sürükleyin ya da W, A, S, D ve ok tuşlarını kullanın"
      onPointerDown={(e) => {
        if (disabled) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        move(e);
      }}
      onPointerMove={(e) => e.currentTarget.hasPointerCapture(e.pointerId) && move(e)}
      onPointerUp={() => setStick(null)}
      onPointerCancel={() => setStick(null)}
      className={cx("relative shrink-0 touch-none select-none rounded-full border border-line-strong bg-void/60", disabled ? "opacity-40" : "cursor-grab active:cursor-grabbing")}
      style={{ width: size, height: size }}
    >
      {PAD.map(([k, letter, left, top]) => (
        <kbd key={k} className={cx("pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 font-sans text-[12px] font-semibold leading-none transition-colors", keys.has(k) ? "text-cyan" : "text-faint")} style={{ left, top }}>
          {letter}
        </kbd>
      ))}
      <span className="pointer-events-none absolute inset-[21%] rounded-full border border-dashed border-line-strong" />
      <span className="absolute left-1/2 top-1/2 size-9 rounded-full border border-cyan/60 bg-raised shadow-[0_4px_14px_rgb(0_0_0/.5)]" style={{ transform: `translate(calc(-50% + ${-w * R}px), calc(-50% + ${-v * R}px))`, transition: "transform .12s" }} />
    </div>
  );
}

const time = new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
/** Simülasyon olayları başlangıçtan beri geçen süreyi, canlı olaylar saati taşır */
export const mmss = (t: number) => t > 1e9 ? time.format(t * 1000) : `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(Math.floor(t % 60)).padStart(2, "0")}`;

export function EventLog({ limit = 40, className, events: given }: { limit?: number; className?: string; events?: LogEvent[] }) {
  const live = useTelemetry((s) => s.events);
  const events = given ?? live;
  const list = useMemo(() => events.slice(-limit).reverse(), [events, limit]);
  if (!list.length) return <p className={cx("text-[13px] text-faint", className)}>Henüz kayıt yok.</p>;
  const wide = list[0].t > 1e9;
  return (
    <ol className={cx("space-y-1.5", className)}>
      {list.map((e, i) => (
        <li key={e.seq ?? `${e.t}-${i}`} className={cx("grid items-start gap-1.5 text-[12.5px] leading-[18px]", wide ? "grid-cols-[54px_16px_1fr]" : "grid-cols-[42px_16px_1fr]")}>
          <time className="num text-faint">{mmss(e.t)}</time>
          <LevelIcon level={e.level} className="mt-px size-3.5" />
          <span className="text-soft">
            <span className="mr-1 text-faint">{e.source}</span>
            {e.text}
          </span>
        </li>
      ))}
    </ol>
  );
}
