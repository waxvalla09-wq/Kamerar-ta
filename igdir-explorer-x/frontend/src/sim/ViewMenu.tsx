import { SlidersHorizontal } from "lucide-react";
import { api } from "@/lib/api";
import { fmt } from "@/lib/format";
import { type Quality, usePrefs } from "@/stores/prefs";
import { useTelemetry } from "@/stores/telemetry";
import { useView } from "@/stores/view";
import { Button, Segmented, Slider, Switch } from "@/ui/controls";
import { Popover } from "@/ui/popover";
import { useAction } from "@/ui/surface";

export function LightControls() {
  const v = useView();
  const night = useTelemetry((s) => s.rover?.night ?? false);
  const demo = useTelemetry((s) => s.mode === "demo");
  const [env] = useAction((b: object) => api.post("/api/rover/env", b));
  return (
    <div className="space-y-2.5">
      <Switch checked={night} disabled={!demo} onChange={(n) => void env({ night: n })} label="Gece" hint="Farlar açılır, enerji tüketimi artar." />
      <Slider label="Güneş yüksekliği" min={1} max={75} value={v.elevation} onChange={(elevation) => v.set({ elevation })} display={`${fmt(v.elevation)}°`} disabled={night} />
      <Slider label="Güneş yönü" min={0} max={359} value={v.azimuth} onChange={(azimuth) => v.set({ azimuth })} display={`${fmt((450 - v.azimuth) % 360)}°`} disabled={night} />
      <Slider label="Toz ve sis" min={0} max={1} step={0.01} value={v.haze} onChange={(haze) => v.set({ haze })} display={`%${fmt(v.haze * 100)}`} />
    </div>
  );
}

export function ViewMenu({ side = "top", overlays = true }: { side?: "top" | "bottom"; overlays?: boolean }) {
  const v = useView();
  const { quality, setQuality } = usePrefs();
  return (
    <Popover
      side={side}
      trigger={({ open, toggle }) => (
        <Button size="sm" variant="quiet" aria-expanded={open} onClick={toggle} icon={<SlidersHorizontal className="size-3.5" />}>
          <span className="max-sm:sr-only">Görünüm</span>
        </Button>
      )}
    >
      <div className="space-y-4">
        <section>
          <h3 className="mb-1.5 text-[13px] font-semibold text-ink">Işık ve hava</h3>
          <LightControls />
        </section>
        {overlays && (
          <section>
            <h3 className="mb-1 text-[13px] font-semibold text-ink">Katmanlar</h3>
            <Switch checked={v.explored} onChange={(explored) => v.set({ explored })} label="Keşif haritası" hint="Taranmamış alan mavi görünür, eş yükselti eğrileri çizilir." />
            <Switch checked={v.route} onChange={(route) => v.set({ route })} label="Rota" />
            <Switch checked={v.targets} onChange={(targets) => v.set({ targets })} label="Numune noktaları" />
            <Switch checked={v.hazards} onChange={(hazards) => v.set({ hazards })} label="Tehlikeli bölgeler" />
            <Switch checked={v.scan} onChange={(scan) => v.set({ scan })} label="LiDAR noktaları" />
            <Switch checked={v.tracks} onChange={(tracks) => v.set({ tracks })} label="Teker izleri" />
          </section>
        )}
        <section>
          <h3 className="mb-1.5 text-[13px] font-semibold text-ink">Çizim kalitesi</h3>
          <Segmented<Quality> label="Çizim kalitesi" stretch value={quality} onChange={setQuality} options={[{ value: "low", label: "Hızlı" }, { value: "medium", label: "Dengeli" }, { value: "high", label: "Yüksek" }]} />
        </section>
      </div>
    </Popover>
  );
}
