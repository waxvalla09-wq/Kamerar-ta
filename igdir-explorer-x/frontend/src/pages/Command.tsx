import { ArrowRight, Pause, Play, Tags } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { useShallow } from "zustand/shallow";
import { clock, compass, cx, duration, fmt } from "@/lib/format";
import { useOrigin } from "@/lib/origin";
import { useWorld } from "@/lib/world";
import { useShownTargets } from "@/live/targets";
import { Attitude, EventLog, HeadingTape, LidarScope } from "@/sim/Instruments";
import { MISSION_STATUS, PhaseTrack, SuccessBar, useMissionAct } from "@/sim/MissionPanel";
import { Motors } from "@/sim/Motors";
import { ViewMenu } from "@/sim/ViewMenu";
import { usePrefs } from "@/stores/prefs";
import { useTelemetry } from "@/stores/telemetry";
import type { CameraMode } from "@/stores/view";
import { LiveCanvas } from "@/three/live/LiveCanvas";
import { RoverCallouts } from "@/three/world/callouts";
import { WorldCanvas } from "@/three/world/WorldCanvas";
import { Button, IconButton, Segmented } from "@/ui/controls";
import { Meter, Row, Stat, Trend } from "@/ui/readouts";
import { LevelIcon, Plate, Tag } from "@/ui/surface";

const MODE_TEXT: Record<string, string> = { idle: "Beklemede", manual: "Elle sürülüyor", goal: "Hedefe gidiyor", mission: "Otonom görevde", estop: "Acil durdurma etkin", stuck: "Kurtarma manevrası" };
const CARDINAL = ["Kuzey", "Kuzeydoğu", "Doğu", "Güneydoğu", "Güney", "Güneybatı", "Batı", "Kuzeybatı"];

export default function Command() {
  const live = useTelemetry((s) => s.mode === "live");
  const world = useWorld();
  const targets = useShownTargets();
  const [camera, setCamera] = useState<CameraMode>("orbit");
  const { callouts, setCallouts } = usePrefs();
  const labels = callouts && camera !== "map" && camera !== "front" && camera !== "mast";
  return (
    <div className="relative flex min-h-full flex-col lg:h-full">
      <div className="relative h-[54dvh] shrink-0 overflow-hidden lg:absolute lg:inset-0 lg:h-auto">
        {live ? (
          <LiveCanvas mode={camera} distance={3.5} rise={0.16}>
            {(_, stage) => labels && <RoverCallouts stage={stage} />}
          </LiveCanvas>
        ) : (
          <WorldCanvas mode={camera} distance={3.5} rise={0.16}>
            {(_, stage) => labels && <RoverCallouts stage={stage} />}
          </WorldCanvas>
        )}
        <div className="pointer-events-none absolute inset-x-0 top-0 flex justify-center bg-gradient-to-b from-void/75 to-transparent px-3 pb-8 pt-2.5 lg:px-[320px]">
          <HeadingTape world={live ? null : world} marks={live ? targets : undefined} />
        </div>
      </div>

      <div className="pointer-events-none z-10 grid gap-3 p-3 max-lg:sm:grid-cols-2 lg:absolute lg:inset-0 lg:grid-cols-[292px_minmax(0,1fr)_292px] lg:grid-rows-[minmax(0,1fr)_auto] 2xl:grid-cols-[320px_minmax(0,1fr)_320px]">
        <div className="pointer-events-auto flex min-h-0 flex-col gap-3 overflow-y-auto lg:row-span-2 [&>*]:shrink-0">
          <StatusPlate />
          <MissionPlate />
          <PowerPlate />
          <ComputerPlate />
        </div>

        <div className="pointer-events-auto mt-12 flex items-center gap-1 self-start justify-self-center max-lg:order-first max-lg:col-span-full max-lg:mt-0 lg:col-start-2 lg:row-start-1">
          <div className="glass flex items-center gap-1 p-1">
            <Segmented<CameraMode>
              label="Kamera"
              className="border-0 bg-transparent p-0"
              value={camera}
              onChange={setCamera}
              options={[
                { value: "orbit", label: "Rover" },
                { value: "chase", label: "Takip" },
                { value: "map", label: "Harita" },
                { value: "mast", label: "Direk bakışı", hint: "3B sahne, direk kamerasının baktığı yönden" },
              ]}
            />
            <IconButton label="Rover üzerindeki etiketler" active={callouts} onClick={() => setCallouts(!callouts)}>
              <Tags className="size-4" />
            </IconButton>
            <ViewMenu side="bottom" />
          </div>
        </div>

        <div className="pointer-events-auto flex min-h-0 flex-col gap-3 overflow-y-auto lg:col-start-3 lg:row-span-2 lg:row-start-1 [&>*]:shrink-0">
          <Plate title="Engel algılama" meta="LiDAR">
            <LidarScope className="mx-auto max-w-[200px]" />
          </Plate>
          <Plate title="Motorlar">
            <Motors />
          </Plate>
          <LinksPlate />
        </div>

        <BottomPlate className="pointer-events-auto max-lg:col-span-full lg:col-start-2 lg:row-start-2" />
      </div>
    </div>
  );
}

function StatusPlate() {
  const r = useTelemetry((s) => s.rover);
  const socket = useTelemetry((s) => s.socket);
  const v = r?.velocity?.v ?? null;
  const h = r?.pose ? compass(r.pose.yaw) : null;
  return (
    <Plate>
      <p className="text-[17px] font-semibold leading-6 text-ink">{r ? (MODE_TEXT[r.estop ? "estop" : r.mode] ?? r.mode) : socket === "open" ? "Rover verisi yok" : "Bağlanıyor"}</p>
      <div className="mt-1.5 flex items-end justify-between">
        <div className="num flex items-baseline gap-1.5">
          <span className="text-[42px] font-semibold leading-[44px] tracking-[-0.03em] text-ink">{fmt(v === null ? null : Math.abs(v), 2)}</span>
          <span className="text-[14px] text-faint">m/s</span>
        </div>
        <Attitude size={62} />
      </div>
      <div className="mt-2">
        <Row label="Konum (x, y)">{r?.pose ? `${fmt(r.pose.x, 1)}, ${fmt(r.pose.y, 1)} m` : "—"}</Row>
        <Row label="GNSS">{r?.gnss?.lat != null ? `${fmt(r.gnss.lat, 5)}, ${fmt(r.gnss.lon, 5)}` : "—"}</Row>
        <Row label="Yön">{h === null ? "—" : `${CARDINAL[Math.round(h / 45) % 8]}, ${fmt(h)}°`}</Row>
      </div>
    </Plate>
  );
}

function MissionPlate() {
  const m = useTelemetry((s) => s.rover?.mission ?? null);
  const mode = useTelemetry((s) => s.mode);
  const prepare = mode === "live" ? "/canli" : "/simulasyon";
  const [act, busy] = useMissionAct();
  const running = m && (m.status === "active" || m.status === "paused");
  return (
    <Plate title={m ? m.name : "Görev"} actions={m && <Tag tone={MISSION_STATUS[m.status].tone}>{MISSION_STATUS[m.status].text}</Tag>}>
      {!m ? (
        <div className="space-y-3">
          <p className="text-[13px] leading-5 text-soft">{mode === "live" ? "Rover bir görev bildirmiyor." : "Rover üste, yeni görev bekliyor."}</p>
          <Link to={prepare} className="flex h-9 items-center justify-center gap-2 rounded-[4px] bg-cyan text-[13px] font-medium text-void transition-colors hover:bg-[#7cf2e5]">
            Görev hazırla
            <ArrowRight className="size-4" />
          </Link>
        </div>
      ) : (
        <div className="space-y-3">
          {running && <PhaseTrack phase={m.phase} status={m.status} />}
          <div>
            <Row label="Görev süresi">
              <span className="font-mono text-[13px] text-ice">{clock(m.elapsed)}</span>
            </Row>
            {running ? <Row label="Etkin hedef">{m.target ?? (m.phase === "return" ? "Üs" : "Seçiliyor")}</Row> : <Row label="Yol">{fmt(m.distance, 1)} m</Row>}
            <Row label="Numune">{m.samples.length ? m.samples.map((s) => s.id).join(", ") : "Henüz yok"}</Row>
          </div>
          <SuccessBar s={m.success} compact />
          <div className="flex items-center justify-between gap-2">
            {running ? (
              <Button size="sm" busy={busy} icon={m.status === "active" ? <Pause className="size-3.5" /> : <Play className="size-3.5" />} onClick={() => void act(m.status === "active" ? "pause" : "resume")}>
                {m.status === "active" ? "Duraklat" : "Sürdür"}
              </Button>
            ) : (
              <span />
            )}
            <Link to={running ? "/merak5" : prepare} className="text-[13px] text-cyan hover:underline">
              {running ? "Kararları izle" : "Yeni görev hazırla"}
            </Link>
          </div>
        </div>
      )}
    </Plate>
  );
}

function PowerPlate() {
  const b = useTelemetry((s) => s.rover?.battery ?? null);
  const soc = b?.soc ?? null;
  const left = b?.power && b.remaining_wh ? (b.remaining_wh / b.power) * 3600 : null;
  const cells = 24;
  const lit = Math.round((soc ?? 0) * cells);
  const color = soc !== null && soc < 0.2 ? "var(--color-alert)" : soc !== null && soc < 0.35 ? "var(--color-amber)" : "var(--color-cyan)";
  return (
    <Plate title="Batarya" meta="3S Li-Po, 10 Ah">
      <div className="flex items-end justify-between">
        <span className="num text-[30px] font-semibold leading-8 tracking-[-0.02em] text-ink">{soc === null ? "—" : `%${fmt(soc * 100)}`}</span>
        <span className="num text-[12.5px] text-soft">{left ? `Bu tüketimle ${duration(left)}` : ""}</span>
      </div>
      <div className="mt-2 flex h-4 gap-[2px]" role="meter" aria-label="Doluluk" aria-valuemin={0} aria-valuemax={100} aria-valuenow={soc === null ? undefined : Math.round(soc * 100)}>
        {Array.from({ length: cells }, (_, i) => (
          <span key={i} className="flex-1 rounded-[1px]" style={{ background: i < lit ? color : "var(--color-line)" }} />
        ))}
      </div>
      <div className="mt-2.5 grid grid-cols-4 gap-2">
        <Stat size="sm" label="Gerilim" value={fmt(b?.voltage, 1)} unit="V" />
        <Stat size="sm" label="Akım" value={fmt(b?.current, 1)} unit="A" />
        <Stat size="sm" label="Güç" value={fmt(b?.power)} unit="W" />
        <Stat size="sm" label="Sıcaklık" value={fmt(b?.temp)} unit="°C" />
      </div>
    </Plate>
  );
}

function ComputerPlate() {
  const c = useTelemetry((s) => s.rover?.computer ?? null);
  return (
    <Plate title="Araç bilgisayarı">
      <div className="grid grid-cols-3 gap-3">
        <Meter label="Sıcaklık" value={c?.temp} max={90} warn={75} crit={82} display={c?.temp != null ? `${fmt(c.temp)} °C` : undefined} />
        <Meter label="CPU" value={c?.cpu} warn={85} crit={95} display={c?.cpu != null ? `%${fmt(c.cpu)}` : undefined} />
        <Meter label="RAM" value={c?.ram} warn={85} crit={95} display={c?.ram != null ? `%${fmt(c.ram)}` : undefined} />
      </div>
    </Plate>
  );
}

function LinksPlate() {
  const { devices, comms, gnss, demo, latency } = useTelemetry(useShallow((s) => ({ devices: s.rover?.devices, comms: s.rover?.comms, gnss: s.rover?.gnss, demo: s.mode === "demo", latency: s.latency })));
  // Gazebo ve sanal kart da simülasyondur, yeşil "bağlı" yalnız gerçek donanımda yanar
  const sim = useOrigin().look !== "real";
  const row = (id: keyof NonNullable<typeof devices>, label: string, extra?: string) => {
    const ok = devices?.[id] === "ok";
    return (
      <li key={id} className="flex items-center gap-2 border-t border-line/70 py-[5px] text-[13px] leading-5 first:border-t-0">
        <span className={cx("size-1.5 rounded-full", ok ? (sim ? "bg-amber" : "bg-good") : "bg-line-strong")} />
        <span className="flex-1 text-soft">{label}</span>
        <span className={cx("num", ok ? "font-medium text-ink" : "text-faint")}>{!devices ? "—" : ok ? (extra ?? (sim ? "Simüle" : "Bağlı")) : "Yok"}</span>
      </li>
    );
  };
  return (
    <Plate title="Bağlantılar" meta={sim && devices ? "simülasyon" : undefined}>
      <ul>
        {row("camera", "Kameralar")}
        {row("lidar", "LiDAR")}
        {row("imu", "Ataletsel ölçüm")}
        {row("gnss", "GNSS", gnss?.sats != null ? `${fmt(gnss.sats)} uydu` : undefined)}
        {row("arm", "Robot kol")}
      </ul>
      <div className="mt-2 border-t border-line pt-2">
        <Meter label="Telsiz bağlantısı" value={comms ? comms.quality * 100 : null} low warn={40} crit={20} display={comms ? `${fmt(comms.rssi)} dBm` : undefined} />
        <p className="mt-1.5 text-[12px] leading-4 text-faint">
          {!demo ? "Rover telsiz gücünü ölçmez" : comms ? `Üsse ${fmt(comms.range_m)} m, gecikme ${fmt(comms.latency_ms)} ms${comms.los ? "" : ", görüş hattı kapalı"}` : "Telsiz verisi yok"}
          {latency !== null && `, sunucu ${fmt(latency)} ms`}
        </p>
      </div>
    </Plate>
  );
}

function BottomPlate({ className }: { className?: string }) {
  const history = useTelemetry((s) => s.history);
  const live = useTelemetry((s) => s.mode === "live");
  const alerts = useTelemetry((s) => s.rover?.alerts);
  return (
    <div className={cx("glass grid gap-x-5 gap-y-4 p-3.5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]", className)}>
      <section className="flex h-[148px] min-w-0 flex-col">
        <h2 className="text-[13px] font-semibold leading-5 text-ink">{alerts?.length ? `Uyarılar (${alerts.length})` : "Olay kaydı"}</h2>
        <div className="mt-1.5 min-h-0 flex-1 overflow-y-auto pr-1">
          {alerts?.map((a) => (
            <p key={a.code + a.text} className={cx("mb-1 flex items-start gap-2 rounded-[3px] px-2 py-1 text-[13px] leading-5", a.level === "critical" ? "bg-alert/15 text-ink" : "bg-amber/10 text-ink")}>
              <LevelIcon level={a.level} className="mt-0.5" />
              {a.text}
            </p>
          ))}
          <EventLog limit={24} />
        </div>
      </section>
      <section className="grid min-w-0 grid-cols-3 gap-4">
        <Trend title="Hız" unit="m/s" digits={2} color="var(--color-s1)" ceil={0.5} height={126} points={history.map((h) => ({ t: h.t, v: h.speed === null ? null : Math.abs(h.speed) }))} />
        <Trend title="Güç" unit="W" color="var(--color-s2)" ceil={50} height={126} points={history.map((h) => ({ t: h.t, v: h.power }))} />
        {live ? (
          <Trend title="Batarya" unit="V" color="var(--color-s3)" floor={9} ceil={13} height={126} points={history.map((h) => ({ t: h.t, v: h.voltage }))} />
        ) : (
          <Trend title="Motor" unit="°C" color="var(--color-s3)" ceil={50} height={126} points={history.map((h) => ({ t: h.t, v: h.motor }))} />
        )}
      </section>
    </div>
  );
}
