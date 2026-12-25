import { TriangleAlert } from "lucide-react";
import { clamp, cx, fmt } from "@/lib/format";
import { useTelemetry } from "@/stores/telemetry";

// Sıcaklık tek renkli bir ölçekle gösterilir: koyudan açığa turuncu
const RAMP = ["#2a1c14", "#4a2b17", "#74401d", "#a55923", "#d9752d", "#ff9d57"];
const heat = (t: number | null) => (t === null ? "none" : RAMP[clamp(Math.floor(((t - 20) / 60) * RAMP.length), 0, RAMP.length - 1)]);
const Y = [34, 100, 166];

/** Üstten görünüşte altı motorun sıcaklığı ve akımı. Ön taraf yukarıdadır. */
export function Motors() {
  const w = useTelemetry((s) => s.rover?.wheels ?? null);
  const temp = (i: number) => w?.temp[i] ?? null;
  const amp = (i: number) => w?.current[i] ?? null;
  const live = useTelemetry((s) => s.mode === "live");
  return (
    <>
      <div className="grid grid-cols-[1fr_96px_1fr] items-stretch">
        <Column temps={[0, 1, 2].map(temp)} amps={[0, 1, 2].map(amp)} names={["Sol ön", "Sol orta", "Sol arka"]} right />
        <svg viewBox="0 0 100 200" className="h-[176px] w-full" role="img" aria-label={live ? "Rover'ın üstten görünüşü" : "Rover'ın üstten görünüşü, tekerler sıcaklığa göre renkli"}>
          <g fill="none" stroke="var(--color-line-strong)" strokeWidth="3" strokeLinecap="round">
            <path d="M20 34 L26 84 L22 128 M22 100 L22 166 M80 34 L74 84 L78 128 M78 100 L78 166" />
          </g>
          <rect x="31" y="46" width="38" height="104" rx="5" fill="var(--color-raised)" stroke="var(--color-line-strong)" strokeWidth="1.5" />
          <path d="M44 58h12M50 52l6 6-6-6-6 6" stroke="var(--color-soft)" strokeWidth="1.6" fill="none" strokeLinecap="round" />
          <circle cx="50" cy="112" r="8" fill="none" stroke="var(--color-line-strong)" strokeWidth="1.5" />
          {[0, 1, 2, 3, 4, 5].map((i) => {
            const x = i < 3 ? 9 : 75;
            const y = Y[i % 3] - 20;
            return <rect key={i} x={x} y={y} width="16" height="40" rx="4" fill={heat(temp(i))} stroke="var(--color-soft)" strokeOpacity=".7" strokeWidth="1.3" className="transition-[fill] duration-500" />;
          })}
        </svg>
        <Column temps={[3, 4, 5].map(temp)} amps={[3, 4, 5].map(amp)} names={["Sağ ön", "Sağ orta", "Sağ arka"]} />
      </div>
      {live && <p className="mt-1 text-center text-[12px] leading-4 text-faint">Motorlarda sıcaklık sensörü yok.</p>}
    </>
  );
}

function Column({ temps, amps, names, right }: { temps: (number | null)[]; amps: (number | null)[]; names: string[]; right?: boolean }) {
  return (
    <dl className={cx("flex flex-col justify-between py-1", right && "text-right")}>
      {names.map((n, i) => {
        const t = temps[i];
        const a = amps[i];
        const hot = t !== null && t > 62;
        return (
          <div key={n} className="leading-none">
            <dt className="text-[11.5px] leading-4 text-faint">{n}</dt>
            {t !== null && (
              <dd className={cx("num text-[15px] font-semibold leading-5", !hot ? "text-ink" : t > 75 ? "text-alert" : "text-amber")}>
                {hot && <TriangleAlert className="mr-1 inline size-3.5 align-[-2px]" aria-label="Sıcak" />}
                {fmt(t)} °C
              </dd>
            )}
            {/* Sıcaklık ölçülmüyorsa akım ana değer olur */}
            <dd className={cx("num", t === null ? "text-[15px] font-semibold leading-5 text-ink" : "text-[12px] leading-4 text-soft")}>{a === null ? "—" : `${fmt(a, 2)} A`}</dd>
          </div>
        );
      })}
    </dl>
  );
}
