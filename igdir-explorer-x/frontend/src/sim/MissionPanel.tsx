import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleStop, Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { api } from "@/lib/api";
import { clock, cx, duration, fmt } from "@/lib/format";
import type { MissionSummary } from "@/lib/types";
import type { WorldModel } from "@/lib/world";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Field, Select, Slider } from "@/ui/controls";
import { Meter, Row } from "@/ui/readouts";
import { Tag, type Tone, useAction } from "@/ui/surface";

export interface Profiles {
  criteria: { id: string; name: string }[];
  profiles: { id: string; name: string; weights: Record<string, number> }[];
  strategies: { id: string; name: string }[];
  horizon_weight: number;
}
export const useProfiles = () => useQuery({ queryKey: ["merak5", "profiles"], queryFn: () => api.get<Profiles>("/api/merak5/profiles"), staleTime: Infinity });

export const MISSION_STATUS: Record<MissionSummary["status"], { text: string; tone: Tone }> = {
  active: { text: "Sürüyor", tone: "cyan" },
  paused: { text: "Duraklatıldı", tone: "amber" },
  completed: { text: "Tamamlandı", tone: "good" },
  aborted: { text: "Sonlandırıldı", tone: "mute" },
  failed: { text: "Başarısız", tone: "alert" },
};

/** Süren görevi duraklatır, sürdürür ya da bitirir. Canlı kipte komut rover'daki düğüme gider. */
export function useMissionAct() {
  const live = useTelemetry((s) => s.mode === "live");
  return useAction((a: "pause" | "resume" | "abort") => api.post(live ? `/api/live/mission/${a}` : `/api/missions/current/${a}`));
}

const PHASES = ["evaluate", "navigate", "align", "sample", "return"] as const;
const PHASE_SHORT = { evaluate: "Karar", navigate: "İlerleme", align: "Hiza", sample: "Numune", return: "Dönüş" };

/** Görev evreleri. Etkin olan vurgulanır. */
export function PhaseTrack({ phase, status }: { phase: MissionSummary["phase"]; status: MissionSummary["status"] }) {
  const live = status === "active";
  return (
    <ol className="flex gap-1" aria-label="Görev evresi">
      {PHASES.map((p) => {
        const on = p === phase && (live || status === "paused");
        return (
          <li key={p} aria-current={on ? "step" : undefined} className="min-w-0 flex-1">
            <span className={cx("block h-1 rounded-[1px]", on ? (live ? "bg-cyan" : "bg-amber") : "bg-line-strong")} />
            <span className={cx("mt-1 block truncate text-[11.5px] leading-4", on ? "font-medium text-ink" : "text-faint")}>{PHASE_SHORT[p]}</span>
          </li>
        );
      })}
    </ol>
  );
}

/** Başarı yüzdesi ve üç bileşeni */
export function SuccessBar({ s, compact }: { s: MissionSummary["success"]; compact?: boolean }) {
  const parts = [
    { k: "Bilimsel kazanım", v: s.science, max: 60, c: "var(--color-s1)" },
    { k: "Üsse dönüş", v: s.home, max: 20, c: "var(--color-s2)" },
    { k: "Güvenlik", v: s.safety, max: 20, c: "var(--color-s3)" },
  ];
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-[12.5px] text-soft">Görev başarısı</span>
        <span className="num text-[20px] font-semibold text-ink">%{fmt(s.total)}</span>
      </div>
      <div className="mt-1 flex h-2 gap-[2px]">
        {parts.map((p) => (
          <span key={p.k} className="overflow-hidden rounded-[2px] bg-line" style={{ flex: p.max }} title={`${p.k}: ${fmt(p.v, 1)} / ${p.max}`}>
            <span className="block h-full transition-[width] duration-500" style={{ width: `${(p.v / p.max) * 100}%`, background: p.c }} />
          </span>
        ))}
      </div>
      {!compact && (
        <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[11.5px] text-faint">
          {parts.map((p) => (
            <span key={p.k} className="inline-flex items-center gap-1.5">
              <span className="size-2 rounded-[2px]" style={{ background: p.c }} />
              {p.k} <span className="num text-soft">{fmt(p.v)}/{p.max}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export function MissionPanel({ world }: { world: WorldModel | null }) {
  const m = useTelemetry((s) => s.rover?.mission ?? null);
  const running = m && (m.status === "active" || m.status === "paused");
  const [again, setAgain] = useState(false);
  const client = useQueryClient();
  const status = m?.status;
  const prev = useRef(status);
  useEffect(() => {
    // Görev bitince geçmiş listesi yenilenir
    if (prev.current !== status && status && status !== "active") window.setTimeout(() => void client.invalidateQueries({ queryKey: ["missions"] }), 900);
    if (status === "active") setAgain(false);
    prev.current = status;
  }, [status, client]);

  if (running) return <Running m={m} />;
  if (m && !again) return <Finished m={m} onNew={() => setAgain(true)} />;
  return <StartForm world={world} />;
}

export function Running({ m }: { m: MissionSummary }) {
  const [act, busy] = useMissionAct();
  return (
    <div className="space-y-4">
      <div>
        <div className="flex items-start justify-between gap-2">
          <h3 className="text-[15px] font-semibold leading-5 text-ink">{m.name}</h3>
          <Tag tone={MISSION_STATUS[m.status].tone}>{MISSION_STATUS[m.status].text}</Tag>
        </div>
        <p className="mt-0.5 text-[12.5px] text-faint">{m.strategy_name}</p>
      </div>
      <PhaseTrack phase={m.phase} status={m.status} />
      <div>
        <Row label="Etkin hedef">{m.target ?? (m.phase === "return" ? "Üs" : "Seçiliyor")}</Row>
        <Row label="Görev süresi">{clock(m.elapsed)}</Row>
        <Row label="Alınan numune">{m.samples.length}</Row>
        <Row label="Kat edilen yol">{fmt(m.distance, 1)} m</Row>
      </div>
      <Meter label="Enerji bütçesi" value={m.energy_used} max={m.energy_budget} display={`${fmt(m.energy_used, 2)} / ${fmt(m.energy_budget, 1)} Wh`} warn={m.energy_budget * 0.75} crit={m.energy_budget * 0.92} />
      <Meter label="Süre sınırı" value={m.elapsed} max={m.time_limit} display={`${fmt(m.elapsed / 60)} / ${fmt(m.time_limit / 60)} dk`} warn={m.time_limit * 0.8} crit={m.time_limit * 0.95} />
      <SuccessBar s={m.success} />
      {m.samples.length > 0 && <Samples list={m.samples} />}
      <div className="flex gap-2">
        {m.status === "active" ? (
          <Button className="flex-1" busy={busy} icon={<Pause className="size-4" />} onClick={() => void act("pause")}>
            Duraklat
          </Button>
        ) : (
          <Button className="flex-1" variant="primary" busy={busy} icon={<Play className="size-4" />} onClick={() => void act("resume")}>
            Sürdür
          </Button>
        )}
        <Button className="flex-1" disabled={busy} icon={<CircleStop className="size-4" />} onClick={() => void act("abort")}>
          Görevi bitir
        </Button>
      </div>
      <Link to="/merak5" className="block text-[13px] text-cyan hover:underline">
        Karar sürecini MERAK-5 sayfasında izle
      </Link>
    </div>
  );
}

export const Samples = ({ list }: { list: MissionSummary["samples"] }) => (
  <ul className="divide-y divide-line/70 text-[13px]">
    {list.map((s) => (
      <li key={s.id} className="flex items-baseline justify-between gap-2 py-1.5">
        <span className="min-w-0 truncate">
          <span className="mr-1.5 font-semibold text-good">{s.id}</span>
          <span className="text-soft">{s.name}</span>
        </span>
        {s.value !== null ? (
          <span className="num shrink-0 text-ink" title="Ölçülen bilimsel değer (simülasyon)">
            {fmt(s.value, 2)}
          </span>
        ) : (
          <span className={cx("shrink-0 text-[12px]", s.confirmed ? "text-good" : "text-amber")} title={s.confirmed ? "Rover geri çekilip baktı, taş yerinde yok." : "Kamera taşın alındığını doğrulayamadı. Tüpe bakın."}>
            {s.tube !== undefined && `Tüp ${s.tube}, `}
            {s.confirmed ? "alındı" : "doğrulanmadı"}
          </span>
        )}
      </li>
    ))}
  </ul>
);

export function Finished({ m, onNew }: { m: MissionSummary; onNew: () => void }) {
  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="text-[15px] font-semibold leading-5 text-ink">{m.name}</h3>
          <p className="mt-1 text-[12.5px] leading-[18px] text-soft">{m.end_reason}</p>
        </div>
        <Tag tone={MISSION_STATUS[m.status].tone}>{MISSION_STATUS[m.status].text}</Tag>
      </div>
      <SuccessBar s={m.success} />
      <div>
        <Row label="Süre">{duration(m.elapsed)}</Row>
        <Row label="Yol">{fmt(m.distance, 1)} m</Row>
        <Row label="Enerji">{fmt(m.energy_used, 2)} Wh</Row>
        <Row label="Karar sayısı">{m.decision_count}</Row>
        <Row label="Arazi olayı">{m.incidents.length}</Row>
      </div>
      {m.samples.length > 0 && <Samples list={m.samples} />}
      <Button variant="primary" className="w-full" onClick={onNew}>
        Yeni görev hazırla
      </Button>
      <Link to={`/belgeler?gorev=${m.id}`} className="block text-[13px] text-cyan hover:underline">
        Görev raporunu aç
      </Link>
    </div>
  );
}

function StartForm({ world }: { world: WorldModel | null }) {
  const profiles = useProfiles();
  const soc = useTelemetry((s) => s.rover?.battery?.remaining_wh ?? null);
  const estop = useTelemetry((s) => s.rover?.estop);
  const targets = useTelemetry((s) => s.map?.targets);
  const [f, setF] = useState({ name: "Keşif görevi", strategy: "merak5", profile: "dengeli", energy_budget_wh: 8, time_limit_s: 1200, risk_max: 0.25, reserve: 0.15 });
  const [off, setOff] = useState<Set<string>>(new Set());
  const set = (p: Partial<typeof f>) => setF((s) => ({ ...s, ...p }));
  const open = world?.data.samples.filter((s) => targets?.[s.id]?.status !== "sampled") ?? [];
  const picked = open.filter((s) => !off.has(s.id));
  const [start, busy] = useAction(() => api.post("/api/missions", { ...f, targets: off.size ? picked.map((s) => s.id) : null }));
  const [reset, resetting] = useAction(async () => {
    await api.del("/api/merak5/memory");
    await api.post("/api/rover/reset");
  }, "Rover üsse alındı, numune noktaları yeniden açıldı.");

  if (world && !open.length)
    return (
      <div className="space-y-3 text-[13px] leading-5 text-soft">
        <p>Bu arazideki bütün numuneler alınmış. Yeni bir arazi üretin ya da aynı araziyi baştan başlatın.</p>
        <Button busy={resetting} onClick={() => void reset()}>
          Araziyi baştan başlat
        </Button>
      </div>
    );
  return (
    <form
      className="space-y-3.5"
      onSubmit={(e) => {
        e.preventDefault();
        void start();
      }}
    >
      <Field label="Görev adı" value={f.name} maxLength={80} onChange={(e) => set({ name: e.target.value })} />
      <div className="grid grid-cols-2 gap-2.5">
        <Select label="Karar yöntemi" value={f.strategy} onChange={(e) => set({ strategy: e.target.value })}>
          {profiles.data?.strategies.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
        <Select label="Öncelik" value={f.profile} onChange={(e) => set({ profile: e.target.value })} disabled={f.strategy !== "merak5"}>
          {profiles.data?.profiles.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
      </div>
      <Slider label="Enerji bütçesi" min={1} max={30} step={0.5} value={f.energy_budget_wh} onChange={(energy_budget_wh) => set({ energy_budget_wh })} display={`${fmt(f.energy_budget_wh, 1)} Wh`} hint={soc !== null ? `Bataryada ${fmt(soc)} Wh var.` : undefined} />
      <Slider label="Süre sınırı" min={5} max={60} step={1} value={f.time_limit_s / 60} onChange={(v) => set({ time_limit_s: v * 60 })} display={`${fmt(f.time_limit_s / 60)} dk`} />
      <Slider label="Kabul edilen en yüksek risk" min={0.02} max={0.6} step={0.01} value={f.risk_max} onChange={(risk_max) => set({ risk_max })} display={`%${fmt(f.risk_max * 100)}`} />
      <div>
        <div className="mb-1.5 text-[12.5px] text-soft">Görevdeki numune noktaları</div>
        <div className="flex flex-wrap gap-1">
          {open.map((s) => {
            const on = !off.has(s.id);
            return (
              <button
                key={s.id}
                type="button"
                aria-pressed={on}
                title={s.name}
                onClick={() =>
                  setOff((o) => {
                    const n = new Set(o);
                    if (!n.delete(s.id)) n.add(s.id);
                    return n;
                  })
                }
                className={cx("h-7 min-w-8 rounded-[3px] border px-2 text-[12.5px] font-semibold transition-colors", on ? "border-cyan/60 bg-cyan/15 text-cyan" : "border-line text-faint hover:text-soft")}
              >
                {s.id}
              </button>
            );
          })}
        </div>
      </div>
      <Button type="submit" variant="primary" className="w-full" busy={busy} disabled={!picked.length || !!estop} icon={<Play className="size-4" />}>
        Görevi başlat
      </Button>
      {estop && <p className="text-[12.5px] text-alert">Acil durdurma etkin. Görev için önce serbest bırakın.</p>}
    </form>
  );
}
