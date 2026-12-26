import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FlaskConical, Radio } from "lucide-react";
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "@/lib/api";
import { clock, cx, dateTime, fmt } from "@/lib/format";
import { LOOK_TONE, recordOrigin, useOrigin } from "@/lib/origin";
import { showIn } from "@/lib/scroll";
import type { CriterionId, Decision } from "@/lib/types";
import { useWorld } from "@/lib/world";
import { BenchmarkTab } from "@/merak/BenchmarkTab";
import { CRITERIA, Candidates } from "@/merak/Candidates";
import { DecisionMap, MapLegend } from "@/merak/DecisionMap";
import { MemoryTab } from "@/merak/MemoryTab";
import { type Trial, WhatIf } from "@/merak/WhatIf";
import { useMission, useMissions } from "@/sim/HistoryPanel";
import { useProfiles } from "@/sim/MissionPanel";
import { useTelemetry } from "@/stores/telemetry";
import { Select, Spinner } from "@/ui/controls";
import { Empty, LoadError, Plate, Tag } from "@/ui/surface";

type Tab = "karar" | "hafiza" | "kiyas";
const TABS: [Tab, string][] = [
  ["karar", "Karar"],
  ["hafiza", "Hafıza"],
  ["kiyas", "Kıyaslama"],
];

export default function Merak5() {
  const [params, setParams] = useSearchParams();
  const tab = (TABS.find(([t]) => t === params.get("bolum"))?.[0] ?? "karar") as Tab;
  const origin = useOrigin();
  return (
    <div className={cx("flex min-h-full flex-col gap-3 p-3", tab === "karar" && "lg:h-full")}>
      <header className="flex shrink-0 flex-wrap items-center gap-x-6 gap-y-2 px-1 pt-1">
        <div className="min-w-0">
          <h1 className="text-[20px] font-semibold leading-6 tracking-[-0.01em] text-ink">MERAK-5</h1>
          <p className="text-[12.5px] leading-5 text-faint">Görev Değerlendirme, Risk Analizi ve Bilgi Motoru</p>
        </div>
        <div role="tablist" className="flex rounded-[5px] border border-line bg-void/60 p-0.5">
          {TABS.map(([id, label]) => (
            <button key={id} role="tab" type="button" aria-selected={tab === id} onClick={() => setParams(id === "karar" ? {} : { bolum: id }, { replace: true })} className={cx("h-8 rounded-[3px] px-4 text-[13px] font-medium transition-colors", tab === id ? "bg-cyan/15 text-cyan" : "text-soft hover:text-ink")}>
              {label}
            </button>
          ))}
        </div>
        <p className="ml-auto max-w-[56ch] text-right text-[12px] leading-4 text-faint max-lg:hidden">
          Puanlar algoritmanın gerçek çıktısıdır.{" "}
          {origin.id === "demo" ? "Arazi, gözlem ve enerji verileri simülasyondan gelir." : origin.look === "sim" ? "Kararı rover yazılımı verir. Harita, konum ve enerji simülasyondan gelir." : "Kararı rover'daki düğüm verir. Bilimsel değer sizin girdiğiniz tahmindir, rover ölçmez."}
        </p>
      </header>
      {tab === "karar" && <DecisionTab />}
      {tab === "hafiza" && <MemoryTab />}
      {tab === "kiyas" && <BenchmarkTab />}
    </div>
  );
}

const trialOf = (d: Decision): Trial => ({ profile: d.profile, weights: { ...d.weights }, horizon_weight: d.horizon_weight, energy_wh: Math.max(d.constraints.energy_wh, 0.5), time_s: Math.max(d.constraints.time_s, 60), risk_max: d.constraints.risk_max, reserve: d.constraints.reserve });

function DecisionTab() {
  const world = useWorld();
  const profiles = useProfiles();
  const mission = useTelemetry((s) => s.rover?.mission ?? null);
  const latest = useTelemetry((s) => s.decision);
  const pose = useTelemetry((s) => s.rover?.pose ?? null);
  const live = useTelemetry((s) => s.mode === "live");
  const grid = useTelemetry((s) => s.grid);
  const origin = useOrigin();
  const missions = useMissions();
  /** null: süren ya da son görev */
  const [past, setPast] = useState<string | null>(null);
  const [step, setStep] = useState<number | null>(null);
  const [trial, setTrial] = useState<Trial | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const id = past ?? mission?.id ?? null;
  const record = useMission(id);
  const refetch = record.refetch;
  const seq = latest?.seq;
  useEffect(() => {
    // Yeni karar geldiğinde görev kaydı yenilenir
    if (!past && id) void refetch();
  }, [seq, past, id, refetch]);

  const list = record.data?.detail.decisions ?? [];
  const shown = step !== null ? (list.find((d) => d.seq === step) ?? null) : past ? (list.at(-1) ?? null) : (latest ?? list.at(-1) ?? null);
  const none = !shown && !record.isLoading;

  // Hiç karar yoksa sayfa boş kalmasın: rover'ın bulunduğu yerden deneme değerlendirmesi yapılır
  const first = profiles.data?.profiles[0];
  const hw = profiles.data?.horizon_weight ?? 0.5;
  const start = useMemo<Trial | null>(() => (first ? { profile: first.id, weights: { ...(first.weights as Record<CriterionId, number>) }, horizon_weight: hw, energy_wh: 8, time_s: 1200, risk_max: 0.25, reserve: 0.15 } : null), [first, hw]);
  const asked = trial ?? (none && !live ? start : null);
  const deferred = useDeferredValue(asked);
  const test = useQuery({
    queryKey: ["merak5", "evaluate", deferred, world?.data.rev],
    queryFn: () => api.post<Decision>("/api/merak5/evaluate", deferred),
    enabled: !!deferred,
    placeholderData: keepPreviousData,
    staleTime: 20_000,
    retry: false,
  });
  const d = asked ? (test.data ?? null) : shown;
  // Canlı görevin arkasında rover'ın haritası, demo görevin arkasında kendi arazisi durur. İkisi hiç karışmaz
  const old = past && !asked ? (record.data ?? null) : null;
  const terrain = world && (old ? JSON.stringify(old.world) === JSON.stringify(world.data.params) : !live) ? world : null;
  const map = live && !old ? grid : undefined;
  const from = old ? recordOrigin(old) : origin;
  const track = old?.detail.track;
  const samples = (old ? old.summary : mission)?.samples ?? [];
  const sampled = useMemo(() => samples.map((s) => ({ ...s, ...terrain?.data.samples.find((q) => q.id === s.id) })), [samples, terrain]);
  const start0 = old ? old.detail.home : live ? mission?.home : undefined;
  const home = useMemo<[number, number] | undefined>(() => (terrain ? [terrain.data.base.x, terrain.data.base.y] : start0 && [start0[0], start0[1]]), [terrain, start0?.[0], start0?.[1]]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(400px,0.86fr)] xl:grid-cols-[minmax(0,1fr)_minmax(420px,0.86fr)_264px]">
      <div className="flex min-h-0 flex-col gap-3">
        <Plate flush className="min-h-[380px] flex-1 overflow-hidden" body="relative">
          <DecisionMap className="absolute inset-0" world={terrain} grid={map} decision={d} track={track} sampled={sampled} pose={old ? null : pose} home={home} selected={picked} onSelect={setPicked}>
            <div className="pointer-events-none absolute left-2 top-2 flex items-center gap-2">
              <Tag tone={LOOK_TONE[from.look]} className="bg-void/80">
                {from.stamp}
              </Tag>
              {old && !terrain && <Tag className="bg-void/80">{old.mode === "live" ? "Bu görevin haritası kayıtta yok" : "Bu görevin arazisi yüklü değil"}</Tag>}
              {live && !old && !grid && <Tag className="bg-void/80">Rover'dan harita gelmiyor</Tag>}
              {test.isFetching && asked && <Spinner className="text-cyan" />}
            </div>
            <div className="absolute bottom-6 left-2 rounded-[4px] bg-void/75 px-2.5 py-1.5">
              <MapLegend d={d} />
            </div>
          </DecisionMap>
        </Plate>
        <Timeline
          list={list}
          empty={live ? "Rover'da görev başladığında her karar burada sıralanır." : "Görev başladığında her karar burada sıralanır. Şimdilik deneme değerlendirmesi gösteriliyor."}
          current={asked ? null : (shown?.seq ?? null)}
          follow={!asked && step === null}
          title={
            <Select
              bare
              label="Görev"
              value={past ?? ""}
              onChange={(e) => {
                setPast(e.target.value || null);
                setStep(null);
                setTrial(null);
                setPicked(null);
              }}
            >
              <option value="">{mission ? `${mission.name} (${mission.status === "active" ? "sürüyor" : "son görev"})` : "Etkin görev yok"}</option>
              {missions.data?.filter((m) => m.id !== mission?.id).map((m) => (
                <option key={m.id} value={m.id}>
                  {dateTime(m.created_at)}, {m.name}
                </option>
              ))}
            </Select>
          }
          onPick={(n) => {
            setTrial(null);
            setStep(n);
            setPicked(null);
          }}
        />
      </div>

      <div className="min-h-0 space-y-3 lg:overflow-y-auto">
        {test.error && asked ? <LoadError error={test.error} retry={() => void test.refetch()} /> : null}
        {d ? (
          <>
            <Why d={d} trial={!!asked} />
            <Candidates d={d} selected={picked} onSelect={setPicked} />
          </>
        ) : live && !id ? (
          <Plate>
            <Empty
              title="Rover'da görev yok"
              actions={
                <Link to="/canli" className="text-[13px] text-cyan hover:underline">
                  Canlı operasyonda görev hazırla
                </Link>
              }
            >
              Görev başlayınca MERAK-5'in kararı ve gerekçesi burada görünür. Eski görevlerin kararlarını listeden açabilirsiniz.
            </Empty>
          </Plate>
        ) : (
          !test.error && (
            <Plate>
              <p className="flex items-center gap-2 text-[13px] text-soft">
                <Spinner /> Karar bekleniyor
              </p>
            </Plate>
          )
        )}
      </div>

      <Plate title="Ya şöyle olsaydı?" className="min-h-0 lg:max-xl:col-span-2" body="xl:overflow-y-auto" actions={trial ? <Tag tone="ice">Deneme</Tag> : undefined}>
        {live ? (
          <p className="text-[13px] leading-5 text-soft">Deneme değerlendirmesi yalnızca demo kipinde yapılır.</p>
        ) : (asked ?? (shown && trialOf(shown))) ? (
          <>
            <p className="mb-3 text-[12.5px] leading-[18px] text-soft">Ağırlıkları ve kısıtları değiştirin, karar rover'ın şu anki konumundan yeniden hesaplanır. Rover etkilenmez.</p>
            <WhatIf value={asked ?? trialOf(shown!)} base={shown ? trialOf(shown) : start} onChange={(t) => setTrial(t)} onReset={trial ? () => setTrial(null) : undefined} />
          </>
        ) : null}
      </Plate>
    </div>
  );
}

const nameOf = (k: string) => CRITERIA.find((c) => c.id === k)?.name ?? k;

/** Kararın gerekçesi */
function Why({ d, trial }: { d: Decision; trial: boolean }) {
  const s = d.candidates.find((c) => c.id === d.selected);
  return (
    <Plate>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 text-[12.5px] text-faint">
            {trial ? <FlaskConical className="size-3.5" /> : <Radio className="size-3.5" />}
            {trial ? "Deneme değerlendirmesi" : `Karar ${d.seq ?? ""}: ${d.trigger}`}
          </p>
          <h2 className="mt-0.5 text-[20px] font-semibold leading-7 text-ink">{s ? `Hedef ${s.id}: ${s.name}` : "Üsse dönüş"}</h2>
        </div>
        {s && (
          <div className="shrink-0 text-right">
            <p className="num text-[26px] font-semibold leading-7 text-cyan">{fmt(s.score, 1)}</p>
            <p className="text-[12px] text-faint">puan, güven %{fmt((d.confidence ?? 0) * 100)}</p>
          </div>
        )}
      </div>
      <ul className="mt-2 space-y-1.5 text-[13.5px] leading-[21px] text-soft">
        {d.explanation.map((t, i) => (
          <li key={i} className={cx(i === 0 && "text-ink")}>
            {t}
          </li>
        ))}
      </ul>
      {d.route_summary && (
        <p className="num mt-2.5 border-t border-line/70 pt-2.5 text-[12.5px] leading-5 text-soft">
          Rota {fmt(d.route_summary.length, 1)} m, {fmt(d.route_summary.energy_wh, 2)} Wh, {fmt(d.route_summary.time_s / 60, 1)} dk, risk %{fmt(d.route_summary.risk * 100, 1)}, en dik yer {fmt(d.route_summary.max_slope)}°
          {d.alternatives.length > 1 && `. ${d.alternatives.length - 1} alternatif rota hazır.`}
        </p>
      )}
      {d.counterfactual.length > 0 && (
        <div className="mt-2.5 border-t border-line/70 pt-2.5">
          <p className="text-[12.5px] font-medium text-ink">Kararı ne değiştirirdi?</p>
          <ul className="mt-1 space-y-0.5 text-[12.5px] leading-5 text-soft">
            {d.counterfactual.map((c) => (
              <li key={c.criterion}>
                {nameOf(c.criterion)} ağırlığı <span className="num">%{fmt(c.from * 100)}</span> yerine <span className="num text-ink">%{fmt(c.to * 100)}</span> olsaydı hedef {c.target} seçilirdi.
              </li>
            ))}
          </ul>
        </div>
      )}
    </Plate>
  );
}

function Timeline({ list, empty, current, follow, title, onPick }: { list: Decision[]; empty: string; current: number | null; follow: boolean; title: React.ReactNode; onPick: (seq: number | null) => void }) {
  const row = useRef<HTMLOListElement>(null);
  const n = list.length;
  useEffect(() => {
    if (follow) showIn(row.current, row.current?.lastElementChild);
  }, [n, follow]);
  return (
    <Plate title="Karar geçmişi" className="shrink-0" actions={<div className="w-[min(320px,46vw)]">{title}</div>}>
      {n ? (
        <ol ref={row} className="flex gap-1.5 overflow-x-auto pb-1">
          {list.map((d, i) => {
            const on = d.seq === current;
            return (
              <li key={d.seq ?? i} className="shrink-0">
                <button type="button" aria-pressed={on} onClick={() => onPick(i === n - 1 ? null : (d.seq ?? null))} className={cx("w-[168px] rounded-[4px] border px-2.5 py-1.5 text-left transition-colors", on ? "border-cyan/60 bg-cyan/10" : "border-line hover:border-line-strong")}>
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="text-[13px] font-semibold text-ink">{d.selected ? `Hedef ${d.selected}` : "Üsse dönüş"}</span>
                    <span className="num text-[11.5px] text-faint">{clock(d.t ?? 0)}</span>
                  </span>
                  <span className="block truncate text-[12px] leading-4 text-soft" title={d.trigger}>
                    {d.trigger}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className="text-[13px] leading-5 text-soft">{empty}</p>
      )}
    </Plate>
  );
}
