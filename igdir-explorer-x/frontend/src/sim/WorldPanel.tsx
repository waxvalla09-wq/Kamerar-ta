import { Dices, Mountain } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { fmt } from "@/lib/format";
import type { WorldParams } from "@/lib/types";
import type { WorldModel } from "@/lib/world";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Field, Segmented, Slider } from "@/ui/controls";
import { useAction } from "@/ui/surface";

const PRESETS: { name: string; p: Partial<WorldParams> }[] = [
  { name: "Krater ovası", p: { relief: 0.45, craters: 10, rock_density: 0.35, sand: 0.3, hazards: 3 } },
  { name: "Kayalık", p: { relief: 0.55, craters: 3, rock_density: 0.9, sand: 0.1, hazards: 4 } },
  { name: "Kum denizi", p: { relief: 0.35, craters: 2, rock_density: 0.12, sand: 0.95, hazards: 6 } },
  { name: "Engebeli yamaç", p: { relief: 1, craters: 4, rock_density: 0.4, sand: 0.3, hazards: 5 } },
];

/** Arazi üretici. Aynı tohum ve ayarlar her zaman aynı araziyi verir. */
export function WorldPanel({ world }: { world: WorldModel | null }) {
  const [p, setP] = useState<WorldParams | null>(world?.data.params ?? null);
  const edited = useRef(false); // yeni arazi gelince, henüz üretilmemiş ayarlar silinmez
  useEffect(() => {
    if (world && !edited.current) setP(world.data.params);
  }, [world]);
  const busyMission = useTelemetry((s) => s.rover?.mission?.status === "active" || s.rover?.mission?.status === "paused");
  const demo = useTelemetry((s) => s.mode === "demo");
  const [make, busy] = useAction((b: WorldParams) => api.post("/api/world", b), "Yeni arazi hazır.");
  if (!p) return null;
  const set = (x: Partial<WorldParams>) => {
    edited.current = true;
    setP({ ...p, ...x });
  };
  const generate = (next: WorldParams) => {
    edited.current = false;
    setP(next);
    void make(next);
  };
  const pct = (v: number) => `%${fmt(v * 100)}`;
  return (
    <form
      className="space-y-3.5"
      onSubmit={(e) => {
        e.preventDefault();
        generate(p);
      }}
    >
      <div>
        <div className="mb-1.5 text-[12.5px] text-soft">Hazır arazi türleri</div>
        <div className="flex flex-wrap gap-1.5">
          {PRESETS.map((q) => (
            <Button key={q.name} size="sm" disabled={busy || busyMission || !demo} onClick={() => generate({ ...p, ...q.p, seed: Math.floor(Math.random() * 1e6) })}>
              {q.name}
            </Button>
          ))}
        </div>
      </div>
      <div className="flex items-end gap-2">
        <Field className="flex-1" label="Tohum numarası" type="number" min={0} max={999999} value={p.seed} onChange={(e) => set({ seed: Math.min(999999, Math.max(0, Number(e.target.value) || 0)) })} />
        <Button aria-label="Rastgele tohum" title="Rastgele tohum" icon={<Dices className="size-4" />} onClick={() => set({ seed: Math.floor(Math.random() * 1e6) })} />
      </div>
      <div>
        <div className="mb-1 text-[12.5px] text-soft">Kenar uzunluğu</div>
        <Segmented label="Kenar uzunluğu" stretch value={p.size} onChange={(size) => set({ size })} options={[64, 96, 128].map((v) => ({ value: v, label: `${v} m` }))} />
      </div>
      <Slider label="Engebe" min={0} max={1} step={0.05} value={p.relief} onChange={(relief) => set({ relief })} display={pct(p.relief)} />
      <Slider label="Krater" min={0} max={14} value={p.craters} onChange={(craters) => set({ craters })} display={p.craters} />
      <Slider label="Kaya yoğunluğu" min={0} max={1} step={0.05} value={p.rock_density} onChange={(rock_density) => set({ rock_density })} display={pct(p.rock_density)} />
      <Slider label="Kum oranı" min={0} max={1} step={0.05} value={p.sand} onChange={(sand) => set({ sand })} display={pct(p.sand)} />
      <Slider label="Numune noktası" min={1} max={12} value={p.samples} onChange={(samples) => set({ samples })} display={p.samples} />
      <Slider label="Tehlikeli bölge" min={0} max={10} value={p.hazards} onChange={(hazards) => set({ hazards })} display={p.hazards} />
      <div>
        <div className="mb-1 text-[12.5px] text-soft">Yer çekimi</div>
        <Segmented label="Yer çekimi" stretch value={p.gravity} onChange={(gravity) => set({ gravity })} options={[{ value: "earth", label: "Dünya 9,81" }, { value: "mars", label: "Mars 3,71" }]} />
      </div>
      <Button type="submit" variant="primary" className="w-full" busy={busy} disabled={busyMission || !demo} icon={<Mountain className="size-4" />}>
        Araziyi üret
      </Button>
      {busyMission && <p className="text-[12.5px] leading-[18px] text-amber">Görev sürerken arazi değiştirilemez.</p>}
    </form>
  );
}
