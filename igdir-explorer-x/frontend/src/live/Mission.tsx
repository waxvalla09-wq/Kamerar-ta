import { Check as Tick, ChevronDown, Crosshair, Plus, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { create } from "zustand";
import { useShallow } from "zustand/shallow";
import { api } from "@/lib/api";
import { clamp, cx, fmt } from "@/lib/format";
import type { LiveTarget } from "@/lib/types";
import { Finished, Running, useProfiles } from "@/sim/MissionPanel";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Field, IconButton, Select, Slider, Switch } from "@/ui/controls";
import { useAction } from "@/ui/surface";
import { useMovement } from "./permission";
import { MAX_TARGETS, nextId, useTargets } from "./targets";

/** Sonucu kapatılan görev. Görev düğümü son görevin özetini kapanana dek yayınlar. */
const useDismissed = create<{ id: string | null }>(() => ({ id: null }));

interface PointProps {
  selected: string | null;
  onSelect: (id: string | null) => void;
  adding: boolean;
  setAdding: (v: boolean) => void;
}

/** Gerçek rover'da görev: hazırlık, izleme ve sonuç */
export function LiveMission(p: PointProps) {
  const m = useTelemetry((s) => s.rover?.mission ?? null);
  const dismissed = useDismissed((s) => s.id);
  if (m && (m.status === "active" || m.status === "paused")) return <Running m={m} />;
  if (m && m.id !== dismissed) return <Finished m={m} onNew={() => useDismissed.setState({ id: m.id })} />;
  return <Prepare {...p} />;
}

function Prepare(p: PointProps) {
  const profiles = useProfiles();
  const { list } = useTargets();
  const { ok } = useMovement();
  const r = useTelemetry(useShallow((s) => ({ connected: s.link?.connected ?? false, frame: s.rover?.pose?.frame ?? null, left: s.rover?.battery?.remaining_wh ?? null, estop: s.rover?.estop ?? null, map: !!s.grid })));
  const [f, setF] = useState({ name: "Saha görevi", strategy: "merak5", profile: "dengeli", energy_budget_wh: 8, time_limit_s: 1200, risk_max: 0.25, reserve: 0.15, drill: false });
  const set = (q: Partial<typeof f>) => setF((s) => ({ ...s, ...q }));
  const [start, busy] = useAction(() => api.post("/api/live/mission", f));
  const checks: [string, boolean, string?][] = [
    ["Numune noktası", list.length > 0, list.length ? `${list.length} nokta` : "haritadan ekleyin"],
    ["Haritada konum", r.frame === "map" && r.map, r.frame === "map" ? (r.map ? undefined : "harita gelmedi") : "navigasyon kapalı"],
    ["Batarya", r.left !== null && r.left >= f.energy_budget_wh, r.left !== null ? `${fmt(r.left)} Wh var` : "ölçüm yok"],
    ["Acil durdurma serbest", r.estop === false, r.estop ? "etkin" : r.estop === null ? "bilinmiyor" : undefined],
    ["Hareket izni", ok, ok ? undefined : r.connected ? "kapalı" : "rover bağlı değil"],
  ];
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        void start();
      }}
    >
      <Points {...p} />
      <Field label="Görev adı" value={f.name} maxLength={80} onChange={(e) => set({ name: e.target.value })} />
      <div className="grid grid-cols-2 gap-2.5">
        <Select label="Karar yöntemi" value={f.strategy} onChange={(e) => set({ strategy: e.target.value })}>
          {profiles.data?.strategies.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <Select label="Öncelik" value={f.profile} disabled={f.strategy !== "merak5"} onChange={(e) => set({ profile: e.target.value })}>
          {profiles.data?.profiles.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
      </div>
      <Slider label="Enerji bütçesi" min={1} max={30} step={0.5} value={f.energy_budget_wh} onChange={(energy_budget_wh) => set({ energy_budget_wh })} display={`${fmt(f.energy_budget_wh, 1)} Wh`} />
      <Slider label="Süre sınırı" min={5} max={60} step={1} value={f.time_limit_s / 60} onChange={(v) => set({ time_limit_s: v * 60 })} display={`${fmt(f.time_limit_s / 60)} dk`} />
      <Slider label="Kabul edilen en yüksek risk" min={0.02} max={0.6} step={0.01} value={f.risk_max} onChange={(risk_max) => set({ risk_max })} display={`%${fmt(f.risk_max * 100)}`} />
      <Switch checked={f.drill} onChange={(drill) => set({ drill })} label="Önce matkapla gevşet" hint="Yere gömülü numune için. Delinen parçayı kamera doğrulayamaz." />
      <ul className="space-y-1 rounded-[5px] border border-line bg-void/40 px-3 py-2.5 text-[12.5px] leading-[18px]" aria-label="Görev öncesi denetim">
        {checks.map(([name, good, note]) => (
          <li key={name} className="flex items-start gap-2">
            {good ? <Tick className="mt-0.5 size-3.5 shrink-0 text-good" aria-label="Tamam" /> : <X className="mt-0.5 size-3.5 shrink-0 text-alert" aria-label="Eksik" />}
            <span className={good ? "text-soft" : "text-ink"}>{name}</span>
            {note && <span className="ml-auto text-right text-faint">{note}</span>}
          </li>
        ))}
      </ul>
      <Button type="submit" variant="primary" className="w-full" busy={busy} disabled={checks.some(([, good]) => !good)}>
        Görevi başlat
      </Button>
    </form>
  );
}

function Points({ selected, onSelect, adding, setAdding }: PointProps) {
  const { list, kinds, ready, save } = useTargets();
  const seen = useTelemetry((s) => (s.rover?.pose?.frame === "map" ? (s.rover.stones ?? null) : null));
  const fresh = seen?.frame === "map" ? seen.stones.filter((q) => list.every((t) => Math.hypot(t.x - q.x, t.y - q.y) > 0.25)) : [];
  const full = list.length >= MAX_TARGETS;
  const addSeen = () => {
    const next = [...list];
    for (const q of fresh.slice(0, MAX_TARGETS - next.length)) next.push({ id: nextId(next), kind: kinds[0].id, x: q.x, y: q.y, expected: kinds[0].base });
    void save(next);
  };
  return (
    <fieldset>
      <legend className="mb-1.5 flex w-full items-center justify-between text-[12.5px] text-soft">
        Numune noktaları
        <span className="num text-faint">
          {list.length} / {MAX_TARGETS}
        </span>
      </legend>
      <ul className="divide-y divide-line rounded-[5px] border border-line bg-void/40">
        {list.map((t) => (
          <Point key={t.id} t={t} open={t.id === selected} kinds={kinds} toggle={() => onSelect(t.id === selected ? null : t.id)} change={(q) => void save(list.map((o) => (o.id === t.id ? { ...o, ...q } : o)))} remove={() => (onSelect(null), void save(list.filter((o) => o.id !== t.id)))} />
        ))}
        {ready && !list.length && <li className="px-3 py-3 text-[12.5px] leading-[18px] text-faint">Rover'ın gideceği noktaları haritaya tıklayarak ekleyin. Türü ve beklenen değeri siz verirsiniz, rover mineral türünü ölçemez.</li>}
      </ul>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button size="sm" variant={adding ? "amber" : "line"} disabled={full || !ready} icon={<Crosshair className="size-3.5" />} onClick={() => setAdding(!adding)}>
          {adding ? "Haritaya tıklayın" : "Haritadan ekle"}
        </Button>
        {fresh.length > 0 && !full && (
          <Button size="sm" disabled={!ready} icon={<Plus className="size-3.5" />} onClick={addSeen} title="Kameranın yerde gördüğü taşlar listeye eklenir">
            Görülen {fresh.length} taş
          </Button>
        )}
      </div>
    </fieldset>
  );
}

function Point({ t, open, kinds, toggle, change, remove }: { t: LiveTarget; open: boolean; kinds: { id: string; name: string; base: number }[]; toggle: () => void; change: (q: Partial<LiveTarget>) => void; remove: () => void }) {
  const row = useRef<HTMLLIElement>(null);
  const [value, setValue] = useState<number | null>(null);
  useEffect(() => {
    if (open) row.current?.scrollIntoView({ block: "nearest" });
  }, [open]);
  const base = (k: string) => kinds.find((q) => q.id === k)?.base ?? 0.5;
  return (
    <li ref={row} className={cx(open && "bg-white/[0.03]")}>
      <button type="button" aria-expanded={open} onClick={toggle} className="flex w-full items-center gap-2 px-2.5 py-2 text-left text-[13px] leading-5">
        <span className="grid size-[22px] shrink-0 place-items-center rounded-full border border-ice/70 text-[12px] font-semibold text-ice">{t.id}</span>
        <span className="min-w-0 flex-1 truncate text-ink">{kinds.find((k) => k.id === t.kind)?.name ?? t.kind}</span>
        <span className="num shrink-0 text-[12.5px] text-soft">
          {fmt(t.x, 1)}, {fmt(t.y, 1)}
        </span>
        <ChevronDown className={cx("size-3.5 shrink-0 text-faint transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="space-y-2.5 px-2.5 pb-3 pt-0.5">
          <Select label="Beklenen tür" value={t.kind} onChange={(e) => change({ kind: e.target.value, ...(Math.abs(t.expected - base(t.kind)) < 0.005 ? { expected: base(e.target.value) } : {}) })}>
            {kinds.map((k) => (
              <option key={k.id} value={k.id}>
                {k.name}
              </option>
            ))}
          </Select>
          <div className="grid grid-cols-[1fr_1fr_32px] items-end gap-2">
            <Metre label="x" value={t.x} set={(x) => change({ x })} />
            <Metre label="y" value={t.y} set={(y) => change({ y })} />
            <IconButton label={`${t.id} noktasını sil`} onClick={remove} className="h-9 hover:text-alert">
              <Trash2 className="size-4" />
            </IconButton>
          </div>
          <Slider label="Beklenen bilimsel değer" min={0} max={1} step={0.05} value={value ?? t.expected} onChange={setValue} onCommit={(expected) => (change({ expected }), setValue(null))} display={fmt(value ?? t.expected, 2)} />
        </div>
      )}
    </li>
  );
}

/** Metre girişi: virgül de nokta da kabul edilir, alandan çıkınca kaydedilir */
function Metre({ label, value, set }: { label: string; value: number; set: (v: number) => void }) {
  const [text, setText] = useState<string | null>(null);
  const done = () => {
    const v = Number((text ?? "").replace(",", "."));
    if (text?.trim() && Number.isFinite(v)) set(clamp(Math.round(v * 100) / 100, -500, 500));
    setText(null);
  };
  return <Field label={label} unit="m" inputMode="decimal" value={text ?? fmt(value, 2)} onFocus={(e) => e.target.select()} onChange={(e) => setText(e.target.value)} onBlur={done} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), e.currentTarget.blur())} />;
}
