import { RotateCcw } from "lucide-react";
import { cx, fmt } from "@/lib/format";
import type { CriterionId } from "@/lib/types";
import { useProfiles } from "@/sim/MissionPanel";
import { Button, Slider } from "@/ui/controls";
import { CRITERIA } from "./Candidates";

export interface Trial {
  profile: string;
  weights: Record<CriterionId, number>;
  horizon_weight: number;
  energy_wh: number;
  time_s: number;
  risk_max: number;
  reserve: number;
}

/** Ağırlık ve kısıt denemesi. Hiçbir değişiklik rover'a uygulanmaz, yalnızca karar yeniden hesaplanır. */
export function WhatIf({ value, base, onChange, onReset }: { value: Trial; base: Trial | null; onChange: (t: Trial) => void; onReset?: () => void }) {
  const profiles = useProfiles();
  const total = CRITERIA.reduce((a, c) => a + value.weights[c.id], 0) || 1;
  const set = (p: Partial<Trial>) => onChange({ ...value, ...p });
  return (
    <div className="space-y-4">
      <div>
        <p className="label mb-1.5">Hazır profil</p>
        <div className="grid grid-cols-2 gap-1.5">
          {profiles.data?.profiles.map((p) => {
            const on = CRITERIA.every((c) => Math.abs(p.weights[c.id] - value.weights[c.id] / total) < 0.005);
            return (
              <button key={p.id} type="button" aria-pressed={on} onClick={() => set({ profile: p.id, weights: { ...(p.weights as Trial["weights"]) } })} className={cx("rounded-[4px] border px-2 py-1.5 text-left text-[12.5px] leading-4 transition-colors", on ? "border-cyan/60 bg-cyan/10 text-ink" : "border-line text-soft hover:border-line-strong hover:text-ink")}>
                {p.name}
              </button>
            );
          })}
        </div>
      </div>
      <div className="space-y-1.5">
        <p className="label">Ölçüt ağırlıkları</p>
        {CRITERIA.map((c) => (
          <Slider key={c.id} label={c.name} min={0} max={0.7} step={0.01} value={value.weights[c.id]} onChange={(v) => set({ weights: { ...value.weights, [c.id]: v } })} display={`%${fmt((value.weights[c.id] / total) * 100)}`} />
        ))}
        <Slider label="Görev ufku" min={0} max={0.6} step={0.01} value={value.horizon_weight} onChange={(horizon_weight) => set({ horizon_weight })} display={`%${fmt(value.horizon_weight * 100)}`} hint="Tek hedefe değil, kalan bütçeyle toplanabilecek toplam değere verilen önem." />
      </div>
      <div className="space-y-1.5">
        <p className="label">Kısıtlar</p>
        <Slider label="Kalan enerji" min={0.5} max={20} step={0.1} value={value.energy_wh} onChange={(energy_wh) => set({ energy_wh })} display={`${fmt(value.energy_wh, 1)} Wh`} />
        <Slider label="Kalan süre" min={60} max={3600} step={30} value={value.time_s} onChange={(time_s) => set({ time_s })} display={`${fmt(value.time_s / 60, 1)} dk`} />
        <Slider label="En yüksek rota riski" min={0.02} max={0.6} step={0.01} value={value.risk_max} onChange={(risk_max) => set({ risk_max })} display={`%${fmt(value.risk_max * 100)}`} />
      </div>
      {onReset && base && (
        <Button size="sm" className="w-full" icon={<RotateCcw className="size-3.5" />} onClick={onReset}>
          Başlangıç değerlerine dön
        </Button>
      )}
    </div>
  );
}
