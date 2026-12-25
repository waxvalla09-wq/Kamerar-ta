import { useShallow } from "zustand/shallow";
import { cx, fmt } from "@/lib/format";
import { useOrigin } from "@/lib/origin";
import { useTelemetry } from "@/stores/telemetry";

/** Sensör ve aygıt bağlantıları. Yeşil "bağlı" yalnız gerçek donanımda yanar, Gazebo ve sanal kart da simülasyondur. */
export function Devices() {
  const { devices, sats } = useTelemetry(useShallow((s) => ({ devices: s.rover?.devices, sats: s.rover?.gnss?.sats ?? null })));
  const sim = useOrigin().look !== "real";
  const row = (id: keyof NonNullable<typeof devices>, label: string, extra?: string) => {
    const ok = devices?.[id] === "ok";
    return (
      <li key={id} className="flex items-center gap-2 border-t border-line/70 py-[5px] text-[13px] leading-5 first:border-t-0">
        <span className={cx("size-1.5 rounded-full", ok ? (sim ? "bg-amber" : "bg-good") : "bg-line-strong")} />
        <span className="flex-1 text-soft">{label}</span>
        <span className={cx("num", ok ? "font-medium text-ink" : "text-faint")}>{!devices ? "—" : ok ? (extra ?? (sim ? "Simüle" : "Bağlı")) : devices[id] === "idle" ? "İzlenmiyor" : "Yok"}</span>
      </li>
    );
  };
  return (
    <ul>
      {row("camera", "Kameralar")}
      {row("lidar", "LiDAR")}
      {row("imu", "Ataletsel ölçüm")}
      {row("gnss", "GNSS", sats !== null ? `${fmt(sats)} uydu` : undefined)}
      {row("arm", "Robot kol")}
    </ul>
  );
}
