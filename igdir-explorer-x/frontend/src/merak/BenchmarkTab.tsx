import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { cx, date, fmt } from "@/lib/format";
import { useProfiles } from "@/sim/MissionPanel";
import { Button, Select, Slider } from "@/ui/controls";
import { Loading, LoadError, Note, Plate, useAction } from "@/ui/surface";

interface Strategy {
  strategy: string;
  name: string;
  runs: number;
  value: number;
  value_ci: number;
  samples: number;
  energy_wh: number;
  value_per_wh: number;
  distance_m: number;
  incidents: number;
  return_rate: number;
  gain?: number;
  gain_ci?: number;
  gain_pct?: number;
  wins?: number;
  losses?: number;
  significant?: boolean;
}
interface Run {
  seed: number;
  strategy: string;
  value: number;
  returned: boolean;
  samples: number;
  energy_wh: number;
}
export interface Benchmark {
  status: { running: boolean; done: number; total: number; error: string | null };
  last: { created_at: number | null; params: { seeds: number; first_seed: number; energy_budget_wh: number; time_limit_s: number; profile: string }; result: { strategies: Strategy[]; runs: Run[] }; reference?: boolean } | null;
}
export const useBenchmark = () => useQuery({ queryKey: ["merak5", "benchmark"], queryFn: () => api.get<Benchmark>("/api/merak5/benchmark"), refetchInterval: (q) => (q.state.data?.status.running ? 900 : false) });

export function BenchmarkTab() {
  const q = useBenchmark();
  const client = useQueryClient();
  const profiles = useProfiles();
  const [cfg, setCfg] = useState({ seeds: 12, first_seed: 100, energy_budget_wh: 8, time_limit_s: 1200, profile: "dengeli" });
  const [start, busy] = useAction(async () => {
    await api.post("/api/merak5/benchmark", cfg);
    await client.invalidateQueries({ queryKey: ["merak5", "benchmark"] });
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <LoadError error={q.error} retry={() => void q.refetch()} />;
  const { status, last } = q.data!;
  return (
    <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_300px]">
      <div className="space-y-3">{last ? <Results last={last} /> : <Note title="Henüz kıyaslama yapılmadı">Sağdaki ayarlarla ilk kıyaslamayı başlatın.</Note>}</div>
      <Plate title="Yeni kıyaslama" className="self-start">
        <p className="mb-3 text-[13px] leading-5 text-soft">Dört strateji aynı arazilerde, aynı bütçe ve aynı güvenlik katmanıyla baştan sona simüle edilir. Fark yalnızca hedef seçimindedir.</p>
        <div className="space-y-2.5">
          <Slider label="Arazi sayısı" min={4} max={40} value={cfg.seeds} onChange={(seeds) => setCfg({ ...cfg, seeds })} display={fmt(cfg.seeds)} />
          <Slider label="Enerji bütçesi" min={2} max={20} step={0.5} value={cfg.energy_budget_wh} onChange={(energy_budget_wh) => setCfg({ ...cfg, energy_budget_wh })} display={`${fmt(cfg.energy_budget_wh, 1)} Wh`} />
          <Slider label="Süre sınırı" min={300} max={3600} step={60} value={cfg.time_limit_s} onChange={(time_limit_s) => setCfg({ ...cfg, time_limit_s })} display={`${fmt(cfg.time_limit_s / 60)} dk`} />
          <Select label="MERAK-5 profili" value={cfg.profile} onChange={(e) => setCfg({ ...cfg, profile: e.target.value })}>
            {profiles.data?.profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </Select>
          {status.running ? (
            <div role="status">
              <div className="flex justify-between text-[12.5px] text-soft">
                <span>Simüle ediliyor</span>
                <span className="num">
                  {status.done} / {status.total} görev
                </span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-[2px] bg-line">
                <div className="h-full bg-cyan transition-[width] duration-500" style={{ width: `${(status.done / Math.max(status.total, 1)) * 100}%` }} />
              </div>
            </div>
          ) : (
            <Button variant="primary" className="w-full" busy={busy} icon={<Play className="size-4" />} onClick={() => void start()}>
              {cfg.seeds * 4} görevi simüle et
            </Button>
          )}
          {status.error && <Note level="critical">{status.error}</Note>}
        </div>
      </Plate>
    </div>
  );
}

function Results({ last }: { last: NonNullable<Benchmark["last"]> }) {
  const { strategies, runs } = last.result;
  const rivals = strategies.filter((s) => s.gain !== undefined);
  const best = strategies.find((s) => s.strategy === "merak5");
  const ahead = rivals.filter((r) => r.significant && r.gain! > 0);
  const behind = rivals.filter((r) => r.significant && r.gain! < 0);
  const even = rivals.filter((r) => !r.significant);
  const p = last.params;
  return (
    <>
      <Plate title="Toplanan bilimsel değer" meta={`${p.seeds} arazi, ${fmt(p.energy_budget_wh, 1)} Wh, ${fmt(p.time_limit_s / 60)} dk`}>
        <p className="mb-4 max-w-[72ch] text-[14px] leading-[22px] text-ink">
          {best && ahead.length > 0 && (
            <>
              MERAK-5 görev başına ortalama <b className="num">{fmt(best.value, 2)}</b> değer topladı.{" "}
              {ahead.map((r, i) => (
                <span key={r.strategy}>
                  {i > 0 && (i === ahead.length - 1 ? " ve " : ", ")}
                  {r.name} stratejisinden <b className="num">%{fmt(r.gain_pct)}</b>
                </span>
              ))}{" "}
              daha fazla.
            </>
          )}
          {best && !ahead.length && "Bu koşularda MERAK-5'in üstünlüğü istatistiksel olarak ayırt edilemedi. Daha çok araziyle yeniden deneyin."}
          {ahead.length > 0 && even.length > 0 && ` ${even.map((r) => r.name).join(" ve ")} stratejisiyle arasındaki fark istatistiksel olarak ayırt edilemedi.`}
          {behind.length > 0 && ` ${behind.map((r) => r.name).join(", ")} bu koşularda daha iyi sonuç verdi.`}
        </p>
        <Dots strategies={strategies} runs={runs} />
        <p className="mt-3 text-[12px] leading-4 text-faint">
          Her küçük nokta bir görevdir. Büyük nokta ortalamayı, çizgi %95 güven aralığını gösterir. {last.created_at ? `Çalıştırma: ${date(last.created_at)}.` : "Projeyle gelen kayıtlı çalıştırma."} Bütün sonuçlar simülasyondur.
        </p>
      </Plate>
      <Plate title="Ayrıntılı karşılaştırma">
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th>Strateji</th>
                <th className="r">Değer</th>
                <th className="r">MERAK-5 farkı</th>
                <th className="r">Kazandı / kaybetti</th>
                <th className="r">Numune</th>
                <th className="r">Enerji</th>
                <th className="r">Değer / Wh</th>
                <th className="r">Olay</th>
                <th className="r">Üsse dönüş</th>
              </tr>
            </thead>
            <tbody>
              {strategies.map((s) => (
                <tr key={s.strategy} className="whitespace-nowrap">
                  <td className={cx(s.strategy === "merak5" ? "font-semibold text-ink" : "text-soft")}>{s.name}</td>
                  <td className="r text-ink">
                    {fmt(s.value, 2)} <span className="text-faint">± {fmt(s.value_ci, 2)}</span>
                  </td>
                  <td className="r">
                    {s.gain === undefined ? (
                      <span className="text-faint">—</span>
                    ) : (
                      <span title={s.significant ? "%95 güvenle sıfırdan farklı" : "Fark istatistiksel olarak ayırt edilemiyor"} className={s.significant ? "text-ink" : "text-faint"}>
                        {s.gain > 0 ? "+" : "−"}
                        {fmt(Math.abs(s.gain), 2)} ± {fmt(s.gain_ci, 2)}
                      </span>
                    )}
                  </td>
                  <td className="r text-soft">{s.wins === undefined ? "—" : `${s.wins} / ${s.losses}`}</td>
                  <td className="r text-soft">{fmt(s.samples, 1)}</td>
                  <td className="r text-soft">{fmt(s.energy_wh, 2)} Wh</td>
                  <td className="r text-soft">{fmt(s.value_per_wh, 3)}</td>
                  <td className="r text-soft">{fmt(s.incidents, 2)}</td>
                  <td className="r text-soft">%{fmt(s.return_rate * 100)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Plate>
    </>
  );
}

/** Strateji başına görev dağılımı, ortalama ve güven aralığı */
function Dots({ strategies, runs }: { strategies: Strategy[]; runs: Run[] }) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(700);
  const [tip, setTip] = useState<{ x: number; y: number; r: Run } | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const o = new ResizeObserver(() => setW(el.clientWidth));
    o.observe(el);
    return () => o.disconnect();
  }, []);
  const L = 150;
  const R = 56;
  const H = 54;
  const top = Math.max(1, Math.ceil(Math.max(...runs.map((r) => r.value)) + 0.2));
  const x = (v: number) => L + (v / top) * (w - L - R);
  const height = strategies.length * H + 22;
  return (
    <div ref={box} className="relative" onPointerLeave={() => setTip(null)}>
      <svg width={w} height={height} role="img" aria-label="Stratejilere göre toplanan bilimsel değer">
        {Array.from({ length: top + 1 }, (_, i) => (
          <g key={i}>
            <line x1={x(i)} x2={x(i)} y1="0" y2={height - 20} stroke="var(--color-line)" />
            <text x={x(i)} y={height - 5} textAnchor="middle" fontSize="11" fill="var(--color-faint)">
              {i}
            </text>
          </g>
        ))}
        {strategies.map((s, i) => {
          const y = i * H + H / 2;
          const on = s.strategy === "merak5";
          const c = on ? "var(--color-s1)" : "#8fa3b5";
          const mine = runs.filter((r) => r.strategy === s.strategy);
          return (
            <g key={s.strategy}>
              <text x="0" y={y + 4} fontSize="13" fontWeight={on ? 600 : 400} fill={on ? "var(--color-ink)" : "var(--color-soft)"}>
                {s.name}
              </text>
              {mine.map((r, n) => (
                <circle key={r.seed} cx={x(r.value)} cy={y + 13 + ((n * 7) % 5) - 2} r="3" fill={c} fillOpacity=".45" onPointerEnter={() => setTip({ x: x(r.value), y: y + 6, r })} />
              ))}
              <line x1={x(s.value - s.value_ci)} x2={x(s.value + s.value_ci)} y1={y - 6} y2={y - 6} stroke={c} strokeWidth="2" />
              <circle cx={x(s.value)} cy={y - 6} r="6" fill={c} stroke="#0b1119" strokeWidth="2" />
              <text x={w - R + 14} y={y - 1} fontSize="14" fontWeight="600" fill="var(--color-ink)" style={{ fontVariantNumeric: "tabular-nums" }}>
                {fmt(s.value, 2)}
              </text>
            </g>
          );
        })}
      </svg>
      {tip && (
        <div className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-[4px] border border-line-strong bg-raised px-2 py-1 text-[12px] leading-4 text-ink shadow-lg" style={{ left: tip.x, top: tip.y }}>
          Arazi {tip.r.seed}: <span className="num font-medium">{fmt(tip.r.value, 2)}</span> değer, {tip.r.samples} numune, {fmt(tip.r.energy_wh, 1)} Wh{tip.r.returned ? "" : ", üsse dönemedi"}
        </div>
      )}
    </div>
  );
}
