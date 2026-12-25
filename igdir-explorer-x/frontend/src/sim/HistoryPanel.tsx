import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { Link } from "react-router";
import { api } from "@/lib/api";
import { cx, dateTime, duration, fmt } from "@/lib/format";
import { recordOrigin } from "@/lib/origin";
import type { MissionDetail, MissionRecord } from "@/lib/types";
import { IconButton } from "@/ui/controls";
import { Row } from "@/ui/readouts";
import { Loading, LoadError, Tag, useAction } from "@/ui/surface";
import { MISSION_STATUS, Samples, SuccessBar } from "./MissionPanel";

export const useMissions = () => useQuery({ queryKey: ["missions"], queryFn: () => api.get<MissionRecord[]>("/api/missions"), refetchInterval: 30_000 });
export const useMission = (id: string | null) => useQuery({ queryKey: ["missions", id], queryFn: () => api.get<MissionDetail>(`/api/missions/${id}`), enabled: !!id });

export function HistoryPanel({ selected, onSelect }: { selected: string | null; onSelect: (id: string | null) => void }) {
  const q = useMissions();
  const detail = useMission(selected);
  const client = useQueryClient();
  const [remove] = useAction(async (id: string) => {
    await api.del(`/api/missions/${id}`);
    if (selected === id) onSelect(null);
    await client.invalidateQueries({ queryKey: ["missions"] });
  }, "Görev kaydı silindi.");
  if (q.isLoading) return <Loading className="p-6" />;
  if (q.error) return <LoadError error={q.error} retry={() => void q.refetch()} />;
  if (!q.data?.length) return <p className="text-[13px] leading-5 text-soft">Henüz tamamlanmış görev yok. Görev bittiğinde rota, kararlar ve sonuç burada saklanır.</p>;
  const d = detail.data;
  return (
    <div className="space-y-1">
      {q.data.map((m) => {
        const on = m.id === selected;
        return (
          <div key={m.id} className={cx("rounded-[4px] border transition-colors", on ? "border-cyan/50 bg-cyan/[0.06]" : "border-transparent hover:bg-white/[0.04]")}>
            <button type="button" aria-expanded={on} onClick={() => onSelect(on ? null : m.id)} className="flex w-full items-center gap-2.5 px-2 py-1.5 text-left">
              <span className="num w-10 shrink-0 text-[15px] font-semibold text-ink">%{fmt(m.summary.success.total)}</span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-medium text-ink">{m.name}</span>
                <span className="block truncate text-[11.5px] text-faint">
                  {dateTime(m.created_at)}, {m.summary.strategy_name}
                </span>
              </span>
              {m.mode === "live" && <Tag tone={recordOrigin(m).id === "real" ? "cyan" : "amber"}>{recordOrigin(m).id === "real" ? "Canlı" : recordOrigin(m).id === "gazebo" ? "Gazebo" : "Sanal"}</Tag>}
              <Tag tone={MISSION_STATUS[m.status].tone}>{MISSION_STATUS[m.status].text}</Tag>
            </button>
            {on && (
              <div className="space-y-3 border-t border-line px-2 pb-2 pt-2.5">
                {!d ? (
                  <Loading className="p-3" />
                ) : (
                  <>
                    <p className="text-[12.5px] leading-[18px] text-soft">{d.summary.end_reason}</p>
                    <SuccessBar s={d.summary.success} />
                    <div>
                      <Row label="Süre">{duration(d.summary.elapsed)}</Row>
                      <Row label="Yol">{fmt(d.summary.distance, 1)} m</Row>
                      <Row label="Enerji">{fmt(d.summary.energy_used, 2)} Wh</Row>
                      <Row label="Karar">{d.detail.decisions.length}</Row>
                      {"seed" in d.world ? <Row label="Arazi tohumu">{d.world.seed}</Row> : <Row label="Kaynak">{recordOrigin(d).title}</Row>}
                    </div>
                    {d.summary.samples.length > 0 && <Samples list={d.summary.samples} />}
                    <p className="text-[12px] text-faint">{"seed" in d.world ? "Rota haritada sarı çizgiyle gösteriliyor." : "Canlı görev: rota bu araziye ait değil."}</p>
                    <div className="flex items-center justify-between">
                      <Link to={`/belgeler?gorev=${m.id}`} className="text-[13px] text-cyan hover:underline">
                        Görev raporunu aç
                      </Link>
                      <IconButton label="Kaydı sil" onClick={() => void remove(m.id)}>
                        <Trash2 className="size-4" />
                      </IconButton>
                    </div>
                  </>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
