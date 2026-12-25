import { Crosshair, Navigation, RotateCcw, ShieldCheck, ShieldOff, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useShallow } from "zustand/shallow";
import { api } from "@/lib/api";
import { cx, fmt } from "@/lib/format";
import { SPEC } from "@/lib/spec";
import { useWorld } from "@/lib/world";
import { useKeyboardDrive } from "@/sim/drive";
import { HistoryPanel, useMission } from "@/sim/HistoryPanel";
import { Attitude, EventLog, HeadingTape, Joystick, LidarScope } from "@/sim/Instruments";
import { MissionPanel } from "@/sim/MissionPanel";
import { ViewMenu } from "@/sim/ViewMenu";
import { WorldPanel } from "@/sim/WorldPanel";
import { useTelemetry } from "@/stores/telemetry";
import { type CameraMode, useView } from "@/stores/view";
import { GroundPicker, Ribbon } from "@/three/world/overlays";
import { WorldCanvas } from "@/three/world/WorldCanvas";
import { Button, IconButton, Segmented, Slider } from "@/ui/controls";
import { Row, Stat } from "@/ui/readouts";
import { Empty, Plate, toast, useAction } from "@/ui/surface";

type Tab = "mission" | "world" | "history";
const TERRAIN = ["Regolit", "Kum", "Ana kaya", "Krater tabanı"];

export default function Simulation() {
  const live = useTelemetry((s) => s.mode === "live");
  return live ? <Away /> : <Twin />;
}

/** Canlı kipte simülasyon durur: gerçek rover'ın verisi demo arazisinin üstünde gösterilmez */
function Away() {
  const [demo, busy] = useAction(() => api.post("/api/ops/mode", { mode: "demo" }));
  return (
    <div className="grid min-h-full place-items-center p-6">
      <Empty
        title="Platform canlı kipte"
        actions={
          <>
            <Link to="/canli" className="inline-flex h-9 items-center rounded-[4px] bg-cyan px-3.5 text-[13px] font-medium text-void transition-colors hover:bg-[#7cf2e5]">
              Canlı operasyona git
            </Link>
            <Button busy={busy} onClick={() => void demo()}>
              Demo kipine dön
            </Button>
          </>
        }
      >
        Simülasyon demo kipinde çalışır. Demo kipine dönünce hareket izni kapanır ve rover'a komut gitmez.
      </Empty>
    </div>
  );
}

function Twin() {
  const world = useWorld();
  const view = useView();
  const [tab, setTab] = useState<Tab>("mission");
  const [picking, setPicking] = useState(false);
  const [past, setPast] = useState<string | null>(null);
  const [route, setRoute] = useState<{ length: number; energy_wh: number; time_s: number; risk: number } | null>(null);
  useKeyboardDrive();

  const [go] = useAction(async (x: number, y: number) => {
    const r = await api.post<{ route: typeof route }>("/api/rover/goal", { x, y });
    setRoute(r.route);
    setPicking(false);
  });
  const goal = useTelemetry((s) => s.rover?.nav?.goal ?? null);
  useEffect(() => {
    if (!goal) setRoute(null);
  }, [goal]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input,textarea,select,dialog[open]") || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.code === "Space") {
        e.preventDefault();
        void api.post("/api/rover/stop").catch(() => toast("Durdurma komutu iletilemedi.", "critical"));
      }
      if (e.code === "Escape") setPicking(false);
      const cam: Record<string, CameraMode> = { Digit1: "chase", Digit2: "orbit", Digit3: "map", Digit4: "front", Digit5: "mast" };
      if (cam[e.code]) useView.setState({ camera: cam[e.code] });
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const history = useMission(tab === "history" ? past : null).data;

  return (
    <div className="relative flex h-full flex-col max-lg:h-auto">
      <div className={cx("relative h-[58dvh] shrink-0 overflow-hidden lg:absolute lg:inset-0 lg:h-auto", picking && "cursor-crosshair")}>
        <WorldCanvas mode={view.camera} rise={0.12}>
          {(w) => (
            <>
              {picking && <GroundPicker world={w} onPick={(x, y) => void go(x, y)} />}
              {history && "seed" in history.world && history.world.seed === w.data.params.seed && <Ribbon world={w} points={history.detail.track} color="#f5b84b" width={0.05} />}
            </>
          )}
        </WorldCanvas>
        <div className="pointer-events-none absolute inset-x-0 top-0 flex justify-center bg-gradient-to-b from-void/70 to-transparent px-3 pb-6 pt-2.5 lg:px-[340px]">
          <HeadingTape world={world} />
        </div>
        {picking && <p className="pointer-events-none absolute bottom-4 left-1/2 z-10 w-max max-w-[92%] -translate-x-1/2 rounded-[4px] bg-amber lg:bottom-[152px] px-3 py-1.5 text-[13px] font-medium text-void">Rover'ın gideceği noktaya tıklayın. Vazgeçmek için Escape.</p>}
        <div className="absolute bottom-3 right-3 lg:hidden">
          <Joystick />
        </div>
      </div>

      <div className="pointer-events-none z-10 grid gap-3 p-3 lg:absolute lg:inset-0 lg:grid-cols-[312px_minmax(0,1fr)_288px] lg:grid-rows-[minmax(0,1fr)_auto]">
        <Plate flush className="pointer-events-auto overflow-hidden lg:row-span-2 lg:max-h-full lg:self-start" body="flex min-h-0 flex-col">
          <Tabs value={tab} onChange={setTab} items={[["mission", "Görev"], ["world", "Arazi"], ["history", "Geçmiş"]]} />
          <div className="min-h-0 flex-1 overflow-y-auto p-3.5">
            {tab === "mission" && <MissionPanel world={world} />}
            {tab === "world" && <WorldPanel world={world} />}
            {tab === "history" && <HistoryPanel selected={past} onSelect={setPast} />}
          </div>
        </Plate>

        <Telemetry route={route} className="pointer-events-auto lg:col-start-3 lg:row-span-2 lg:row-start-1" />

        <ViewTools className="pointer-events-auto lg:col-start-2 lg:row-start-1 lg:self-start lg:justify-self-end" />
        <DriveDock className="pointer-events-auto lg:col-start-2 lg:row-start-2 lg:justify-self-center" picking={picking} setPicking={setPicking} go={go} />
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, string][] }) {
  return (
    <div role="tablist" className="flex shrink-0 border-b border-line px-1.5 pt-1.5">
      {items.map(([id, label]) => (
        <button key={id} role="tab" type="button" aria-selected={value === id} onClick={() => onChange(id)} className={cx("relative h-9 flex-1 text-[13px] font-medium transition-colors", value === id ? "text-ink" : "text-faint hover:text-soft")}>
          {label}
          <span className={cx("absolute inset-x-3 bottom-[-1px] h-0.5 bg-cyan transition-opacity", value === id ? "opacity-100" : "opacity-0")} />
        </button>
      ))}
    </div>
  );
}

function Telemetry({ route, className }: { route: { length: number; energy_wh: number; time_s: number; risk: number } | null; className?: string }) {
  const r = useTelemetry((s) => s.rover);
  const v = r?.velocity?.v ?? null;
  const p = r?.battery?.power ?? null;
  // Anlık tüketimle kalan menzil: yalnızca rover hareket ederken anlamlıdır
  const range = v && p && r?.battery?.remaining_wh && Math.abs(v) > 0.05 ? ((r.battery.remaining_wh * 3600) / p) * Math.abs(v) : null;
  const terrain = r?.terrain;
  return (
    <Plate className={cx("overflow-hidden", className)} body="flex min-h-0 flex-col gap-3 overflow-y-auto">
      <div className="grid grid-cols-2 gap-x-3 gap-y-2">
        <Stat label="Hız" value={fmt(v === null ? null : Math.abs(v), 2)} unit="m/s" size="lg" />
        <Stat label="Kat edilen yol" value={fmt(r?.odometer, 1)} unit="m" size="lg" />
      </div>
      <LidarScope className="mx-auto w-full max-w-[212px]" />
      <Attitude />
      <div>
        <Row label="Konum (x, y)">
          {r?.pose ? `${fmt(r.pose.x, 1)}; ${fmt(r.pose.y, 1)} m` : "—"}
        </Row>
        <Row label="Zemin ve eğim">{terrain ? `${TERRAIN[terrain.type]}, ${fmt(terrain.slope)}°` : "—"}</Row>
        <Row label="Teker kayması">{r?.wheels ? `%${fmt((r.wheels.slip ?? 0) * 100)}` : "—"}</Row>
        <Row label="Anlık güç">{fmt(p, 1)} W</Row>
        <Row label="Harcanan enerji">{fmt(r?.battery?.used_wh, 2)} Wh</Row>
        <Row label="Kalan menzil (tahmin)">{range ? `${fmt(range / 1000, 1)} km` : "—"}</Row>
        <Row label="Rotada kalan">{r?.nav?.remaining ? `${fmt(r.nav.remaining, 1)} m` : "—"}</Row>
        {route && <Row label="Rota enerjisi (tahmin)">{fmt(route.energy_wh, 2)} Wh</Row>}
        {route && <Row label="Rota riski (tahmin)">%{fmt(route.risk * 100, 1)}</Row>}
        <Row label="Taranan alan">%{fmt((r?.explored ?? 0) * 100, 1)}</Row>
      </div>
      <div className="min-h-[96px] border-t border-line pt-2.5">
        <h3 className="mb-1.5 text-[13px] font-semibold text-ink">Olay kaydı</h3>
        <EventLog limit={30} />
      </div>
    </Plate>
  );
}

function ViewTools({ className }: { className?: string }) {
  const safety = useTelemetry((s) => s.rover?.safety ?? true);
  const mission = useTelemetry((s) => s.rover?.mission?.status === "active");
  const [env] = useAction((b: object) => api.post("/api/rover/env", b));
  const [reset] = useAction(() => api.post("/api/rover/reset"), "Rover üsse alındı.");
  return (
    <div className={cx("glass flex items-center p-1 lg:mt-14", className)}>
      <ViewMenu side="bottom" />
      <IconButton label={safety ? "Çarpışma önleme açık" : "Çarpışma önleme kapalı"} className={safety ? "text-good" : "text-amber"} onClick={() => void env({ safety: !safety })}>
        {safety ? <ShieldCheck className="size-4" /> : <ShieldOff className="size-4" />}
      </IconButton>
      <IconButton label="Rover'ı üsse al" disabled={mission} onClick={() => void reset()}>
        <RotateCcw className="size-4" />
      </IconButton>
    </div>
  );
}

function DriveDock({ className, picking, setPicking, go }: { className?: string; picking: boolean; setPicking: (v: boolean) => void; go: (x: number, y: number) => Promise<boolean> }) {
  const view = useView();
  const timescale = useTelemetry((s) => s.timescale);
  const { limit, moving, estop } = useTelemetry(useShallow((s) => ({ limit: s.rover?.velocity?.limit ?? 0.4, moving: s.rover?.mode !== "idle", estop: s.rover?.estop ?? false })));
  const mission = useTelemetry((s) => s.rover?.mission?.status === "active");
  const [env] = useAction((b: object) => api.post("/api/rover/env", b));
  const [stop] = useAction(() => api.post("/api/rover/stop"));
  const [draft, setDraft] = useState<number | null>(null);
  const [xy, setXy] = useState({ x: "", y: "" });
  const num = (s: string) => Number(s.replace(",", "."));
  const ready = xy.x.trim() !== "" && xy.y.trim() !== "" && Number.isFinite(num(xy.x)) && Number.isFinite(num(xy.y));
  return (
    <div className={cx("glass flex max-w-full flex-wrap items-center justify-center gap-x-4 gap-y-3 px-3 py-2.5 xl:flex-nowrap", className)}>
      <div className="max-lg:hidden">
        <Joystick size={104} disabled={estop} />
      </div>
      <div className="grid gap-2.5">
        <Segmented<CameraMode>
          label="Kamera"
          stretch
          value={view.camera}
          onChange={(camera) => view.set({ camera })}
          options={[
            { value: "chase", label: "Takip", hint: "Tuş 1" },
            { value: "orbit", label: "Serbest", hint: "Tuş 2" },
            { value: "map", label: "Harita", hint: "Tuş 3" },
            { value: "front", label: "Ön kamera", hint: "Tuş 4" },
            { value: "mast", label: "Direk", hint: "Direk kamerası, tuş 5" },
          ]}
        />
        <form
          className="flex flex-wrap items-center gap-1.5"
          onSubmit={(e) => {
            e.preventDefault();
            if (ready) void go(num(xy.x), num(xy.y));
          }}
        >
          <Button size="sm" variant={picking ? "amber" : "line"} disabled={mission || estop} icon={<Crosshair className="size-3.5" />} onClick={() => setPicking(!picking)}>
            Haritadan seç
          </Button>
          {(["x", "y"] as const).map((k) => (
            <input key={k} inputMode="decimal" aria-label={`Hedef ${k} (metre)`} placeholder={k} value={xy[k]} onChange={(e) => setXy({ ...xy, [k]: e.target.value })} className="num h-8 w-12 rounded-[4px] border border-line-strong bg-void/70 px-2 text-[13px] placeholder:text-faint focus:border-cyan focus:outline-none" />
          ))}
          <Button size="sm" type="submit" disabled={!ready || mission || estop} icon={<Navigation className="size-3.5" />}>
            Git
          </Button>
          <Button size="sm" disabled={!moving} onClick={() => void stop()} icon={<Square className="size-3" fill="currentColor" />} title="Boşluk tuşu">
            Dur
          </Button>
        </form>
      </div>
      <div className="grid w-[156px] shrink-0 gap-2">
        <Slider
          label="Hız sınırı"
          min={0.05}
          max={SPEC.limits.max_speed}
          step={0.05}
          value={draft ?? limit}
          onChange={setDraft}
          onCommit={(v) => {
            void env({ speed_limit: v });
            window.setTimeout(() => setDraft(null), 400);
          }}
          display={`${fmt(draft ?? limit, 2)} m/s`}
        />
        <Segmented label="Simülasyon hızı" stretch value={timescale} onChange={(t) => void env({ timescale: t })} options={[1, 2, 4, 8].map((v) => ({ value: v, label: `${v}x`, hint: "Simülasyon hızı" }))} />
      </div>
    </div>
  );
}
