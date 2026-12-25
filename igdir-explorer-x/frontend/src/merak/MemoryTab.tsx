import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { fmt } from "@/lib/format";
import { useTelemetry } from "@/stores/telemetry";
import { Button } from "@/ui/controls";
import { Dialog, Empty, Loading, LoadError, Note, Plate, Tag, useAction } from "@/ui/surface";

interface MemoryData {
  visits: { target: string; kind: string; x: number; y: number; value: number; outcome: string; t: number }[];
  kinds: { kind: string; name: string; note: string; base: number; count: number; learned: number; sigma: number }[];
  explored: number;
}
export const useMemory = () => useQuery({ queryKey: ["merak5", "memory"], queryFn: () => api.get<MemoryData>("/api/merak5/memory"), refetchInterval: 5000 });

const W = 1000;

export function MemoryTab() {
  const q = useMemory();
  const client = useQueryClient();
  const live = useTelemetry((s) => s.mode === "live");
  const [ask, setAsk] = useState(false);
  const [clear, busy] = useAction(async () => {
    await api.del("/api/merak5/memory");
    setAsk(false);
    await client.invalidateQueries({ queryKey: ["merak5"] });
  }, "Keşif hafızası silindi.");
  if (q.isLoading) return <Loading />;
  if (q.error) return <LoadError error={q.error} retry={() => void q.refetch()} />;
  const m = q.data!;
  const name = (k: string) => m.kinds.find((s) => s.kind === k)?.name ?? k;
  return (
    <div className="grid gap-3 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
      {live && (
        <Note level="info" title="Bu, demo arazisinin hafızasıdır" className="lg:col-span-2">
          Rover kendi hafızasını kendi bilgisayarında, MERAK-5 düğümü çalıştığı sürece tutar. Oradaki kayıtlar bu tabloya karışmaz.
        </Note>
      )}
      <Plate title="Öğrenilen bilimsel değer" meta="tür başına beklenti">
        <p className="mb-4 max-w-[68ch] text-[13px] leading-5 text-soft">Her numune, aynı türden öteki hedeflerin beklentisini de değiştirir. Boş halka başlangıç beklentisini, dolu nokta güncel beklentiyi, çizgi belirsizliği (±1 standart sapma) gösterir.</p>
        <Chart m={m} />
      </Plate>
      <Plate
        title="Geçmiş keşifler"
        meta={`${m.visits.length} kayıt, arazinin %${fmt(m.explored * 100)} kadarı görüldü`}
        actions={
          m.visits.length > 0 && !live ? (
            <Button size="sm" icon={<Trash2 className="size-3.5" />} onClick={() => setAsk(true)}>
              Hafızayı sil
            </Button>
          ) : undefined
        }
      >
        {m.visits.length ? (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Hedef</th>
                  <th>Tür</th>
                  <th>Sonuç</th>
                  <th className="r">Ölçülen değer</th>
                  <th className="r">Konum (m)</th>
                </tr>
              </thead>
              <tbody>
                {[...m.visits].reverse().map((v, i) => (
                  <tr key={i}>
                    <td className="font-semibold text-ink">{v.target}</td>
                    <td className="text-soft">{name(v.kind)}</td>
                    <td>{v.outcome === "sampled" ? <Tag tone="good">Numune alındı</Tag> : <Tag tone="alert">Alınamadı</Tag>}</td>
                    <td className="r text-ink">{v.outcome === "sampled" ? fmt(v.value, 2) : "—"}</td>
                    <td className="r text-soft">
                      {fmt(v.x, 1)}, {fmt(v.y, 1)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="Hafıza boş">İlk numune alındığında kayıtlar burada birikir ve sonraki kararları etkiler.</Empty>
        )}
      </Plate>
      <Dialog
        open={ask}
        onClose={() => setAsk(false)}
        title="Keşif hafızası silinsin mi?"
        footer={
          <>
            <Button onClick={() => setAsk(false)}>Vazgeç</Button>
            <Button variant="danger" busy={busy} onClick={() => void clear()}>
              {m.visits.length} kaydı sil
            </Button>
          </>
        }
      >
        Geçmiş keşifler ve öğrenilen beklentiler sıfırlanır. Kayıtlı görevler ve raporları silinmez. Bu işlem geri alınamaz.
      </Dialog>
    </div>
  );
}

function Chart({ m }: { m: MemoryData }) {
  const x = (v: number) => v * W;
  return (
    <div>
      <div className="grid grid-cols-[150px_minmax(0,1fr)_74px] items-center gap-x-4 text-[13px]">
        {m.kinds.map((k) => {
          const dots = m.visits.filter((v) => v.kind === k.kind && v.outcome === "sampled");
          const [a, b] = [Math.max(k.learned - k.sigma, 0), Math.min(k.learned + k.sigma, 1)];
          const text = `${k.name}: başlangıç ${fmt(k.base, 2)}, güncel ${fmt(k.learned, 2)} ± ${fmt(k.sigma, 2)}, ${k.count} numune`;
          return (
            <div key={k.kind} className="contents" title={text}>
              <div className="min-w-0 border-t border-line/70 py-2.5">
                <p className="truncate font-medium leading-5 text-ink">{k.name}</p>
                <p className="text-[12px] leading-4 text-faint">{k.count ? `${k.count} numune` : "numune yok"}</p>
              </div>
              <svg viewBox={`0 0 ${W} 60`} preserveAspectRatio="none" className="h-full w-full border-t border-line/70" role="img" aria-label={text}>
                {[0, 0.25, 0.5, 0.75, 1].map((g) => (
                  <line key={g} x1={x(g)} x2={x(g)} y1="0" y2="60" stroke="var(--color-line)" vectorEffect="non-scaling-stroke" />
                ))}
                <line x1={x(a)} x2={x(b)} y1="30" y2="30" stroke="var(--color-s1)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
                {/* Sıfır uzunluklu yuvarlak çizgiler, eğik ölçekte de daire kalan noktalardır */}
                {dots.map((d, i) => (
                  <line key={i} x1={x(d.value)} x2={x(d.value)} y1="46" y2="46" stroke="var(--color-faint)" strokeWidth="5" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
                ))}
                <line x1={x(k.base)} x2={x(k.base)} y1="30" y2="30" stroke="var(--color-ink)" strokeWidth="11" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
                <line x1={x(k.base)} x2={x(k.base)} y1="30" y2="30" stroke="#0b1119" strokeWidth="8" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
                <line x1={x(k.learned)} x2={x(k.learned)} y1="30" y2="30" stroke="var(--color-s1)" strokeWidth="9" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
              </svg>
              <div className="num h-full content-center border-t border-line/70 text-right font-medium text-ink">
                {fmt(k.learned, 2)}
                {k.count > 0 && <span className="block text-[12px] font-normal leading-4 text-soft">{k.learned >= k.base ? "+" : "−"}{fmt(Math.abs(k.learned - k.base), 2)}</span>}
              </div>
            </div>
          );
        })}
        <span />
        <div className="num flex justify-between pt-1 text-[11px] text-faint">
          {["0", "0,25", "0,5", "0,75", "1"].map((t) => (
            <span key={t}>{t}</span>
          ))}
        </div>
        <span />
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-soft">
        <Key mark={<circle cx="7" cy="6" r="4" fill="none" stroke="var(--color-ink)" strokeWidth="1.5" />}>Başlangıç</Key>
        <Key mark={<><line x1="0" x2="14" y1="6" y2="6" stroke="var(--color-s1)" strokeWidth="2" /><circle cx="7" cy="6" r="4" fill="var(--color-s1)" /></>}>Güncel ± belirsizlik</Key>
        <Key mark={<circle cx="7" cy="6" r="2.5" fill="var(--color-faint)" />}>Ölçülen numune</Key>
      </div>
    </div>
  );
}

const Key = ({ mark, children }: { mark: React.ReactNode; children: React.ReactNode }) => (
  <span className="inline-flex items-center gap-1.5">
    <svg width="14" height="12" aria-hidden>
      {mark}
    </svg>
    {children}
  </span>
);
