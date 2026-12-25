import { Maximize, Minus, Plus } from "lucide-react";
import { memo, type PointerEvent as RPointerEvent, useCallback, useEffect, useMemo, useRef } from "react";
import { cx } from "@/lib/format";
import { IconButton } from "@/ui/controls";
import type { Device, Sheet, Wiring } from "./data";

type Box = [number, number, number, number];
const line = (pts: [number, number][]) => `M${pts.map((p) => p.join(",")).join("L")}`;
const ground = (g: Sheet["grounds"][number]) => {
  const x = g.x + (g.side === "r" ? 1 : -1);
  return `M${g.x},${g.y}H${x}V${g.y + 0.5}M${x - 0.6},${g.y + 0.5}h1.2M${x - 0.38},${g.y + 0.8}h.76M${x - 0.16},${g.y + 1.1}h.32`;
};

/** Şema çizimi. Yerleşim sunucuda hesaplanır, PDF çıktısı da aynı koordinatları kullanır. */
export const SheetArt = memo(function SheetArt({ sheet, wiring, plain }: { sheet: Sheet; wiring: Wiring; plain?: boolean }) {
  const K = wiring.kinds;
  const dev = useMemo(() => new Map(wiring.devices.map((d) => [d.id, d])), [wiring]);
  return (
    <g fontFamily="var(--font-sans)">
      <g fill="none" strokeLinejoin="round">
        {sheet.wires.map((w) => (
          <path key={w.id} d={line(w.points)} stroke={K[w.kind].color} strokeWidth={plain ? 0.32 : 0.18} strokeDasharray={w.kart ? ".5 .35" : undefined} />
        ))}
        {sheet.flags.map((f, i) => (
          <path key={i} d={`M${f.from},${f.y}H${f.x}`} stroke={K[f.kind].color} strokeWidth={plain ? 0.32 : 0.18} />
        ))}
        {sheet.grounds.map((g, i) => (
          <path key={i} d={ground(g)} stroke={K.gnd.color} strokeWidth={0.16} />
        ))}
      </g>
      {sheet.dots.map((d, i) => (
        <circle key={i} cx={d.x} cy={d.y} r={0.32} fill={K[d.kind].color} />
      ))}
      {!plain && (
        <g fill="#9fb3c4" fontSize={0.8} textAnchor="middle">
          {sheet.wires.map((w) => w.tag && <text key={w.id} x={w.tag[0]} y={w.tag[1] - 0.28}>{w.id}</text>)}
        </g>
      )}
      {sheet.boxes.map((b) => {
        const d = dev.get(b.id)!;
        const label = new Map(d.pins.map((p) => [p.id, p.label]));
        return (
          <g key={b.id} data-device={b.id} className={plain ? undefined : "cursor-pointer"}>
            <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={0.5} fill="#111b26" stroke="#4a677e" strokeWidth={plain ? 0.2 : 0.1} strokeDasharray={b.ghost ? ".6 .4" : undefined} />
            <text x={b.x + 0.8} y={b.y + 1.9} fontSize={1.2} fontWeight={600} fill="#e8f1f7">{d.name}</text>
            {!plain && <text x={b.x + 0.8} y={b.y + 3.4} fontSize={0.92} fill="#8fa3b5">{d.where}</text>}
            {b.pins.map((p) => (
              <g key={p.id}>
                <circle cx={p.x} cy={p.y} r={0.22} fill="#c9d8e4" />
                {!plain && <text x={p.x + (p.side === "l" ? 0.8 : -0.8)} y={p.y + 0.37} fontSize={1.05} fill="#c9d8e4" textAnchor={p.side === "l" ? "start" : "end"}>{label.get(p.id)}</text>}
              </g>
            ))}
          </g>
        );
      })}
      {!plain &&
        sheet.flags.map((f, i) => (
          <text key={i} data-wire={f.wire} data-sheet={f.sheet ?? undefined} className={f.sheet ? "cursor-pointer" : undefined} x={f.x + (f.side === "r" ? 0.4 : -0.4)} y={f.y + 0.33} fontSize={0.95} fill={f.sheet ? "#8fd3e0" : "#9fb3c4"} textAnchor={f.side === "r" ? "start" : "end"}>
            {f.text}
          </text>
        ))}
      {!plain && (
        <g fill="none" stroke="transparent" strokeWidth={1.1} pointerEvents="stroke">
          {sheet.wires.map((w) => (
            <path key={w.id} data-wire={w.id} d={line(w.points)} />
          ))}
          {sheet.flags.map((f, i) => (
            <path key={i} data-wire={f.wire} d={`M${f.from},${f.y}H${f.x}`} />
          ))}
        </g>
      )}
    </g>
  );
});

/** Seçili tel ve aygıt: çizimin üstüne ayrı katman, çizim yeniden kurulmaz */
function Marks({ sheet, wiring, wire, device }: { sheet: Sheet; wiring: Wiring; wire: string | null; device: string | null }) {
  const w = sheet.wires.find((x) => x.id === wire);
  const f = sheet.flags.find((x) => x.wire === wire);
  const b = sheet.boxes.find((x) => x.id === device);
  const kind = w?.kind ?? f?.kind;
  const d = w ? line(w.points) : f ? `M${f.from},${f.y}H${f.x}` : null;
  return (
    <g fill="none" pointerEvents="none">
      {d && kind && (
        <>
          <path d={d} stroke={wiring.kinds[kind].color} strokeOpacity={0.28} strokeWidth={1.1} strokeLinejoin="round" />
          <path d={d} stroke="#ffffff" strokeWidth={0.26} strokeLinejoin="round" />
        </>
      )}
      {b && <rect x={b.x - 0.35} y={b.y - 0.35} width={b.w + 0.7} height={b.h + 0.7} rx={0.8} stroke="#3fe0cf" strokeWidth={0.22} />}
    </g>
  );
}

const PAD = 1.5;
const fit = (s: Sheet): Box => [s.view[0] - PAD, s.view[1] - PAD, s.view[2] + 2 * PAD, s.view[3] + 2 * PAD];

/** Yakınlaştırılıp kaydırılabilen şema: Ctrl + tekerlek ya da iki parmak yakınlaştırır, sürükleme kaydırır */
export function SheetCanvas({ sheet, wiring, wire, device, onWire, onDevice, onSheet, className }: { sheet: Sheet; wiring: Wiring; wire: string | null; device: string | null; onWire: (id: string | null) => void; onDevice: (id: string | null) => void; onSheet: (id: string, wire: string) => void; className?: string }) {
  const svg = useRef<SVGSVGElement>(null);
  const box = useRef<Box>(fit(sheet));
  const show = useCallback((b: Box) => {
    box.current = b;
    svg.current?.setAttribute("viewBox", b.join(" "));
  }, []);
  useEffect(() => show(fit(sheet)), [sheet, show]);

  const at = (x: number, y: number) => {
    const m = svg.current!.getScreenCTM()!.inverse();
    return [m.a * x + m.e, m.d * y + m.f] as const;
  };
  const zoom = useCallback(
    (k: number, cx?: number, cy?: number) => {
      const [x, y, w, h] = box.current;
      const full = fit(sheet);
      const next = Math.min(Math.max(w * k, 18), full[2] * 1.25);
      const s = next / w;
      const px = cx ?? x + w / 2;
      const py = cy ?? y + h / 2;
      show([px - (px - x) * s, py - (py - y) * s, w * s, h * s]);
    },
    [sheet, show],
  );
  useEffect(() => {
    const el = svg.current!;
    // Yalın tekerlek sayfayı kaydırır. Ctrl + tekerlek ve dokunmatik yüzeyde iki parmak şemayı yakınlaştırır.
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const [x, y] = at(e.clientX, e.clientY);
      zoom(Math.exp(e.deltaY * (e.deltaMode ? 0.05 : 0.004)), x, y);
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [zoom]);

  const touch = useRef(new Map<number, [number, number]>());
  const moved = useRef(0);
  const down = (e: RPointerEvent<SVGSVGElement>) => {
    touch.current.set(e.pointerId, [e.clientX, e.clientY]);
    moved.current = 0;
  };
  const move = (e: RPointerEvent<SVGSVGElement>) => {
    const last = touch.current.get(e.pointerId);
    if (!last) {
      if (e.pointerType === "mouse") onWire((e.target as Element).getAttribute("data-wire"));
      return;
    }
    const m = svg.current!.getScreenCTM()!;
    const [x, y, w, h] = box.current;
    const others = [...touch.current].filter(([id]) => id !== e.pointerId);
    moved.current += Math.hypot(e.clientX - last[0], e.clientY - last[1]);
    if (moved.current > 4 && !svg.current!.hasPointerCapture(e.pointerId)) svg.current!.setPointerCapture(e.pointerId);
    if (others.length) {
      const [, o] = others[0];
      const [px, py] = at((e.clientX + o[0]) / 2, (e.clientY + o[1]) / 2);
      zoom(Math.hypot(last[0] - o[0], last[1] - o[1]) / Math.max(Math.hypot(e.clientX - o[0], e.clientY - o[1]), 1), px, py);
    } else show([x - (e.clientX - last[0]) / m.a, y - (e.clientY - last[1]) / m.d, w, h]);
    touch.current.set(e.pointerId, [e.clientX, e.clientY]);
  };
  const up = (e: RPointerEvent<SVGSVGElement>) => void touch.current.delete(e.pointerId);
  const click = (e: React.MouseEvent) => {
    if (moved.current > 4) return;
    const t = e.target as Element;
    const to = t.getAttribute("data-sheet");
    const id = t.getAttribute("data-wire");
    if (to && id) return onSheet(to, id);
    if (id) return onWire(id);
    onDevice(t.closest("[data-device]")?.getAttribute("data-device") ?? null);
  };

  return (
    <div className={cx("graticule relative overflow-hidden rounded-[6px] border border-line bg-plate", className)}>
      <svg
        ref={svg}
        viewBox={fit(sheet).join(" ")}
        role="img"
        aria-label={`${sheet.name} şeması`}
        className="absolute inset-0 size-full cursor-grab touch-none select-none active:cursor-grabbing"
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        onPointerLeave={(e) => (up(e), e.pointerType === "mouse" && onWire(null))}
        onClick={click}
      >
        <SheetArt sheet={sheet} wiring={wiring} />
        <Marks sheet={sheet} wiring={wiring} wire={wire} device={device} />
      </svg>
      <div className="absolute bottom-2.5 left-2.5 flex rounded-[5px] border border-line bg-void/85 p-0.5">
        <IconButton label="Yakınlaştır" onClick={() => zoom(0.75)}><Plus className="size-4" /></IconButton>
        <IconButton label="Uzaklaştır" onClick={() => zoom(1 / 0.75)}><Minus className="size-4" /></IconButton>
        <IconButton label="Şemayı sığdır" onClick={() => show(fit(sheet))}><Maximize className="size-4" /></IconButton>
        <span className="self-center px-2 text-[12px] text-faint max-sm:hidden">Ctrl + tekerlek yakınlaştırır</span>
      </div>
    </div>
  );
}

/** Adım metnindeki küçük önizleme */
export function SheetThumb({ sheet, wiring, className }: { sheet: Sheet; wiring: Wiring; className?: string }) {
  return (
    <svg viewBox={fit(sheet).join(" ")} className={cx("block w-full", className)} aria-hidden>
      <SheetArt sheet={sheet} wiring={wiring} plain />
    </svg>
  );
}

const PIN: Record<string, string> = { po: "Besleme çıkışı", pi: "Besleme girişi", g: "Toprak", si: "Sinyal girişi", so: "Sinyal çıkışı", ao: "Analog çıkış", io: "Sinyal, iki yönlü", c: "Geçiş", m: "Motor sargısı", fis: "Fiş" };
export const pinType = (t: string) => PIN[t] ?? "Uç";
export const pinName = (d: Device | undefined, pin: string) => d?.pins.find((p) => p.id === pin)?.label ?? pin;
