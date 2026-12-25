import { Radio } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { useShallow } from "zustand/shallow";
import { api } from "@/lib/api";
import { cx } from "@/lib/format";
import type { Mode } from "@/lib/types";
import { useWorld } from "@/lib/world";
import { ArmControl, MastControl } from "@/live/ArmControl";
import { ArmView } from "@/live/ArmView";
import { Arming } from "@/live/Arming";
import { Health } from "@/live/Health";
import { LiveMission } from "@/live/Mission";
import { Network } from "@/live/Network";
import { NoLink } from "@/live/NoLink";
import { type MapTarget, OpsMap, type Tool } from "@/live/OpsMap";
import { CameraPlate, DrivePlate, Readouts } from "@/live/Panels";
import { useMovement } from "@/live/permission";
import { MAX_TARGETS, nextId, useShownTargets, useTargets } from "@/live/targets";
import { useKeyboardDrive } from "@/sim/drive";
import { EventLog } from "@/sim/Instruments";
import { MissionPanel } from "@/sim/MissionPanel";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Segmented } from "@/ui/controls";
import { Dialog, Plate, toast, useAction } from "@/ui/surface";
import { Tabs } from "./Simulation";

export default function Live() {
  const [params, setParams] = useSearchParams();
  const net = params.get("bolum") === "ag";
  return (
    <div className={cx("flex min-h-full flex-col gap-3 p-3", !net && "xl:h-full xl:min-h-[790px]")}>
      <header className="flex shrink-0 flex-wrap items-center gap-x-5 gap-y-2 px-1 pt-1">
        <h1 className="text-[20px] font-semibold leading-8 tracking-[-0.01em] text-ink">Canlı operasyon</h1>
        <div role="tablist" className="flex rounded-[5px] border border-line bg-void/60 p-0.5">
          {(
            [
              [false, "Operasyon"],
              [true, "ROS 2 ağı"],
            ] as const
          ).map(([v, label]) => (
            <button key={label} role="tab" type="button" aria-selected={net === v} onClick={() => setParams(v ? { bolum: "ag" } : {}, { replace: true })} className={cx("h-8 rounded-[3px] px-4 text-[13px] font-medium transition-colors", net === v ? "bg-cyan/15 text-cyan" : "text-soft hover:text-ink")}>
              {label}
            </button>
          ))}
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-x-4 gap-y-2">
          <LinkState />
          <Arming />
          <ModeSwitch />
        </div>
      </header>
      {net ? <Network /> : <Operation />}
    </div>
  );
}

function LinkState() {
  const { live, link } = useTelemetry(useShallow((s) => ({ live: s.mode === "live", link: s.link })));
  if (!live) return null;
  return (
    <span className="flex min-w-0 items-center gap-2 text-[12.5px] text-soft" title={link?.error ?? undefined}>
      <Radio className={cx("size-4 shrink-0", link?.connected ? "text-good" : "text-alert")} />
      <span className="truncate font-mono text-[12px]">{link?.url.replace(/^ws:\/\//, "")}</span>
      {link?.connected ? "bağlı" : "aranıyor"}
    </span>
  );
}

/** Demo ve canlı kip arasında geçiş. Rover'da görev sürerken demo kipine geçmek onay ister. */
function ModeSwitch() {
  const mode = useTelemetry((s) => s.mode);
  const running = useTelemetry((s) => s.rover?.mission?.status === "active");
  const [ask, setAsk] = useState(false);
  const [set, busy] = useAction((m: Mode) => api.post("/api/ops/mode", { mode: m }));
  return (
    <>
      <Segmented<Mode>
        label="Çalışma kipi"
        value={mode}
        onChange={(m) => {
          if (busy || m === mode) return;
          if (m === "demo" && running) setAsk(true);
          else void set(m);
        }}
        options={[
          { value: "demo", label: "Demo", hint: "Platformun kendi simülasyonu" },
          { value: "live", label: "Canlı", hint: "Rover'a ROS 2 köprüsüyle bağlanır" },
        ]}
      />
      <Dialog
        open={ask}
        onClose={() => setAsk(false)}
        title="Rover'da görev sürüyor"
        width={460}
        footer={
          <>
            <Button variant="quiet" onClick={() => setAsk(false)}>
              Canlı kipte kal
            </Button>
            <Button variant="amber" busy={busy} onClick={() => void set("demo").then(() => setAsk(false))}>
              Demo kipine geç
            </Button>
          </>
        }
      >
        Demo kipine geçince hareket izni kapanır, rover durur ve görev duraklar. Sürdürmek için canlı kipe dönüp yeniden izin vermeniz gerekir.
      </Dialog>
    </>
  );
}

type Tab = "gorev" | "kol" | "tani";

function Operation() {
  const { live, open, connected, estop, home } = useTelemetry(useShallow((s) => ({ live: s.mode === "live", open: s.socket === "open", connected: s.link?.connected ?? false, estop: s.rover?.estop ?? false, home: s.rover?.mission?.home ?? null })));
  const world = useWorld();
  const { ok } = useMovement();
  const running = useTelemetry((s) => s.rover?.mission?.status === "active" || s.rover?.mission?.status === "paused");
  const [tab, setTab] = useState<Tab>("gorev");
  const [tool, setTool] = useState<Tool>("gez");
  const [selected, setSelected] = useState<string | null>(null);
  useKeyboardDrive(ok && !estop);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code !== "Space" || e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).closest("input:not([type=range]),textarea,select,button,[role=button],dialog[open]")) return;
      e.preventDefault();
      void api.post("/api/rover/stop").catch(() => toast("Durdurma komutu iletilemedi.", "critical"));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // ---------------------------------------------------------------- hedefler
  const shown = useShownTargets();
  const { list, kinds, save } = useTargets();
  const known = useTelemetry((s) => s.map?.targets);
  const targets = useMemo<MapTarget[]>(() => (live ? shown : (world?.data.samples ?? []).map((s) => ({ id: s.id, name: s.name, x: s.x, y: s.y, status: (known?.[s.id]?.status ?? "open") as MapTarget["status"] }))), [live, shown, world, known]);
  const [go, going] = useAction((x: number, y: number) => api.post("/api/rover/goal", { x, y }));
  const pick = useCallback((id: string | null) => {
    setSelected(id);
    if (id) setTab("gorev");
  }, []);
  const addPoint = (x: number, y: number) => {
    if (list.length >= MAX_TARGETS) return toast(`En çok ${MAX_TARGETS} nokta eklenebilir.`, "warning");
    if (!kinds.length) return;
    // Kameranın gördüğü taşın yanına tıklanırsa nokta taşın tam yerine konur
    const r = useTelemetry.getState().rover;
    const near = r?.stones?.frame === "map" ? r.stones.stones.map((q) => ({ ...q, d: Math.hypot(q.x - x, q.y - y) })).sort((a, b) => a.d - b.d)[0] : undefined;
    const at = near && near.d < 0.25 ? near : { x, y };
    const id = nextId(list);
    void save([...list, { id, kind: kinds[0].id, x: Math.round(at.x * 100) / 100, y: Math.round(at.y * 100) / 100, expected: kinds[0].base }]);
    setTool("gez");
    pick(id);
  };

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)] gap-3 lg:grid-cols-[372px_minmax(0,1fr)] xl:grid-cols-[384px_minmax(0,1fr)_316px] xl:grid-rows-[minmax(0,1fr)_auto]">
      <div className="flex min-h-0 flex-col gap-3 max-lg:order-2">
        <CameraPlate className="shrink-0 [&_[role=radiogroup]_button]:h-6" />
        <DrivePlate className="flex-1" />
      </div>
      <OpsMap
        className="min-h-[440px] max-lg:order-1 lg:min-h-0"
        {...{ world, targets, home, tool, setTool, selected }}
        onSelect={pick}
        onPoint={addPoint}
        onGoal={go}
        busy={going}
      >
        {live && open && !connected && <NoLink />}
      </OpsMap>
      <div className="flex min-h-0 flex-col gap-3 max-xl:order-4 max-xl:col-span-full max-xl:grid max-xl:md:grid-cols-2 xl:col-start-3 xl:row-span-2 xl:row-start-1">
        <Plate flush className="min-h-0 flex-1 overflow-hidden" body="flex min-h-0 flex-col">
          <Tabs<Tab>
            value={tab}
            onChange={setTab}
            items={[
              ["gorev", "Görev"],
              ["kol", "Kol"],
              ["tani", "Tanılama"],
            ]}
          />
          {/* Görev başlayıp bitince panel baştan görünür */}
          <div key={`${tab}${running}`} className="min-h-0 flex-1 overflow-y-auto p-3.5">
            {tab === "gorev" && (live ? <LiveMission selected={selected} onSelect={setSelected} adding={tool === "nokta"} setAdding={(v) => setTool(v ? "nokta" : "gez")} /> : <MissionPanel world={world} />)}
            {tab === "kol" && (
              <div className="space-y-4">
                <ArmView />
                <ArmControl />
                <section className="border-t border-line pt-3">
                  <h3 className="mb-2 text-[13px] font-semibold text-ink">Kamera direği</h3>
                  <MastControl />
                </section>
              </div>
            )}
            {tab === "tani" && <Health />}
          </div>
        </Plate>
        <Plate title="Olay kaydı" className="shrink-0 xl:h-[196px]" body="overflow-y-auto max-xl:max-h-[320px]">
          <EventLog limit={60} />
        </Plate>
      </div>
      <Readouts className="max-xl:order-3 max-xl:col-span-full xl:col-span-2" />
    </div>
  );
}
