import { Square } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useShallow } from "zustand/shallow";
import { useBoxes } from "@/cameras/boxes";
import { type FeedId, useFeeds, useSources } from "@/cameras/feeds";
import { FeedRenderer } from "@/cameras/FeedRenderer";
import { MainFeed } from "@/cameras/MainFeed";
import { RealFeed } from "@/cameras/RealFeed";
import { api } from "@/lib/api";
import { compass, cx, deg, fmt } from "@/lib/format";
import { SPEC } from "@/lib/spec";
import type { UltrasonicId } from "@/lib/types";
import { useDrive } from "@/sim/drive";
import { Attitude, Joystick, LidarScope } from "@/sim/Instruments";
import { Motors } from "@/sim/Motors";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Segmented, Slider } from "@/ui/controls";
import { Meter, Row } from "@/ui/readouts";
import { Plate, useAction } from "@/ui/surface";
import { Headlight } from "./Headlight";
import { useMovement } from "./permission";

/** Seçili kameranın görüntüsü. Canlı kipte yalnız izlenen kameranın yayını istenir, ağ boşuna dolmaz. */
export function CameraPlate({ className }: { className?: string }) {
  const { main, set } = useFeeds();
  const source = useSources()[main];
  const [error, setError] = useState<string | null>(null);
  const boxes = useBoxes();
  return (
    <Plate
      title="Kamera"
      flush
      className={cx("overflow-hidden", className)}
      body="p-1.5"
      actions={
        <Segmented<FeedId>
          label="Kamera"
          value={main}
          onChange={(v) => {
            setError(null);
            set({ main: v });
          }}
          options={[
            { value: "front", label: "Ön" },
            { value: "mast", label: "Direk" },
            { value: "arm", label: "Kol" },
          ]}
        />
      }
    >
      {source === "sim" ? <FeedRenderer single /> : <RealFeed key={main + source} feed={main} source={source} onState={setError} />}
      <div className="flex aspect-video w-full flex-col">
        <MainFeed compact boxes={boxes} error={source === "sim" ? null : error} />
      </div>
    </Plate>
  );
}

/** Kumanda kolu, hız sınırı ve dur düğmesi */
export function DrivePlate({ className }: { className?: string }) {
  const { live, estop, limit } = useTelemetry(useShallow((s) => ({ live: s.mode === "live", estop: s.rover?.estop ?? false, limit: s.rover?.velocity?.limit ?? null })));
  const { ok, why } = useMovement();
  const cap = useDrive((s) => s.cap);
  const [draft, setDraft] = useState<number | null>(null);
  const [stop] = useAction(() => api.post("/api/rover/stop"));
  const [env] = useAction((v: number) => api.post("/api/rover/env", { speed_limit: v }));
  const off = estop ? "Acil durdurma etkin" : why;
  const speed = live ? cap : (draft ?? limit ?? SPEC.limits.max_speed);
  return (
    <Plate title="Sürüş" meta={off ? <span className="text-amber">{off}</span> : "W A S D ya da kumanda kolu"} className={className}>
      <div className="flex items-center gap-5">
        <Joystick size={130} disabled={!ok || estop} />
        <div className="min-w-0 flex-1 space-y-2.5">
          <Slider
            label="En yüksek hız"
            min={0.05}
            max={SPEC.limits.max_speed}
            step={0.05}
            value={speed}
            onChange={(v) => (live ? useDrive.setState({ cap: v }) : setDraft(v))}
            onCommit={(v) => {
              if (live) return;
              void env(v);
              window.setTimeout(() => setDraft(null), 400);
            }}
            display={`${fmt(speed, 2)} m/s`}
          />
          {live && <Headlight quiet />}
          <Button className="w-full" onClick={() => void stop()} icon={<Square className="size-3" fill="currentColor" />} title="Boşluk tuşu. Otonom sürüşü de keser.">
            Dur
          </Button>
        </div>
      </div>
    </Plate>
  );
}

/** Yankı gelmeyen ölçüm */
const FAR = SPEC.sensors.ultrasonic.range;
const SIDES: [UltrasonicId, string][] = [
  ["on_sol", "Ön sol"],
  ["on_sag", "Ön sağ"],
  ["arka_sol", "Arka sol"],
  ["arka_sag", "Arka sağ"],
];

/** Alt şerit: hareket, çevre, motorlar ve güç */
export function Readouts({ className }: { className?: string }) {
  const r = useTelemetry((s) => s.rover);
  const live = useTelemetry((s) => s.mode === "live");
  const v = r?.velocity?.v ?? null;
  const b = r?.battery ?? null;
  const pc = r?.computer ?? null;
  return (
    <div className={cx("grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-[1.05fr_1fr_1.05fr_1fr]", className)}>
      <Plate title="Hareket">
        <div className="flex items-center justify-between gap-2">
          <p className="num flex items-baseline gap-1.5">
            <span className="text-[28px] font-semibold leading-9 tracking-[-0.03em] text-ink">{fmt(v === null ? null : Math.abs(v), 2)}</span>
            <span className="text-[13px] text-faint">m/s</span>
          </p>
          <Attitude size={56} />
        </div>
        <div className="mt-2">
          <Row label="Konum (x, y)">{r?.pose ? `${fmt(r.pose.x, 2)}, ${fmt(r.pose.y, 2)} m` : "—"}</Row>
          <Row label={live ? "Yön (haritada)" : "Yön"}>{r?.pose ? `${fmt(live ? deg(r.pose.yaw) : compass(r.pose.yaw))}°` : "—"}</Row>
          <Row label="Dönüş hızı">{r?.velocity?.w != null ? `${fmt(deg(r.velocity.w))} °/sn` : "—"}</Row>
          <Row label="Gidilen yol">{r?.odometer != null ? `${fmt(r.odometer, 1)} m` : "—"}</Row>
        </div>
      </Plate>
      <Plate title="Çevre" meta="LiDAR ve ultrasonik">
        <div className="flex gap-3">
          <LidarScope className="w-[150px] shrink-0" />
          <dl className="grid min-w-0 flex-1 content-between py-0.5">
            {SIDES.map(([id, name]) => {
              const d = r?.ranges?.[id] ?? null;
              return (
                <div key={id}>
                  <dt className="truncate text-[11.5px] leading-4 text-faint">{name}</dt>
                  <dd className={cx("num text-[14px] font-semibold leading-5", d === null ? "text-faint" : d < 0.45 ? "text-alert" : d < 0.9 ? "text-amber" : "text-ink")}>{d === null ? "—" : d >= FAR ? `> ${fmt(FAR)} m` : `${fmt(d, 2)} m`}</dd>
                </div>
              );
            })}
          </dl>
        </div>
      </Plate>
      <Plate title="Motorlar">
        <Motors />
      </Plate>
      <Plate title="Güç ve bilgisayar">
        <div className="space-y-2">
          <Meter label="Batarya" value={b?.soc != null ? b.soc * 100 : null} low warn={35} crit={20} display={b?.soc != null ? `%${fmt(b.soc * 100)}` : undefined} />
          <div className="grid grid-cols-3 gap-2">
            <Small label="Gerilim" value={b?.voltage} digits={2} unit="V" />
            <Small label="Akım" value={b?.current} digits={1} unit="A" />
            <Small label="Güç" value={b?.power} digits={0} unit="W" />
          </div>
          <Row label="Harcanan enerji">{b?.used_wh != null ? `${fmt(b.used_wh, 2)} Wh` : "—"}</Row>
          <Meter label="İşlemci" value={pc?.cpu} warn={80} crit={95} display={pc?.cpu != null ? `%${fmt(pc.cpu)}` : undefined} />
          <Row label="Bellek, sıcaklık" className="border-t-0">
            {pc?.ram != null ? `%${fmt(pc.ram)}` : "—"}, {pc?.temp != null ? `${fmt(pc.temp)} °C` : "—"}
          </Row>
        </div>
      </Plate>
    </div>
  );
}

const Small = ({ label, value, digits, unit }: { label: ReactNode; value: number | null | undefined; digits: number; unit: string }) => (
  <div>
    <div className="text-[11.5px] leading-4 text-faint">{label}</div>
    <div className="num text-[14px] font-semibold leading-5 text-ink">
      {fmt(value, digits)} <span className="text-[11.5px] font-normal text-faint">{unit}</span>
    </div>
  </div>
);
