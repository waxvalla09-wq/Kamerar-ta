import { ChevronDown, CircleSlash } from "lucide-react";
import { useState } from "react";
import { cx } from "@/lib/format";
import type { Level } from "@/lib/types";
import { Devices } from "@/sim/Devices";
import { useTelemetry } from "@/stores/telemetry";
import { Row } from "@/ui/readouts";
import { LevelIcon } from "@/ui/surface";

const LEVEL: Record<number, Level> = { 0: "success", 1: "warning", 2: "critical" };

/** Rover'daki düğümlerin kendi denetimleri (/diagnostics), etkin uyarılar ve aygıtlar */
export function Health() {
  const live = useTelemetry((s) => s.mode === "live");
  const list = useTelemetry((s) => s.rover?.diagnostics) ?? [];
  const alerts = useTelemetry((s) => s.rover?.alerts) ?? [];
  const [open, setOpen] = useState<string | null>(null);
  const bad = list.filter((d) => d.level > 0).length;
  const rows = [...list].sort((a, b) => b.level - a.level || a.name.localeCompare(b.name, "tr"));
  return (
    <div className="space-y-5">
      {alerts.length > 0 && (
        <section>
          <h3 className="mb-1.5 text-[13px] font-semibold text-ink">Etkin uyarılar</h3>
          {alerts.map((a) => (
            <p key={a.code + a.text} className={cx("mb-1 flex items-start gap-2 rounded-[4px] px-2 py-1.5 text-[13px] leading-5 text-ink", a.level === "critical" ? "bg-alert/15" : "bg-amber/10")}>
              <LevelIcon level={a.level} className="mt-0.5" />
              {a.text}
            </p>
          ))}
        </section>
      )}
      <section>
        <h3 className="text-[13px] font-semibold text-ink">Rover denetimleri</h3>
        {!live ? (
          <p className="mt-1 text-[12.5px] leading-[18px] text-faint">Demo kipinde rover'daki ROS 2 düğümleri çalışmaz. Canlı kipte kart bağlantıları, sensörler, gerilim ve yazılım süreleri burada denetlenir.</p>
        ) : !rows.length ? (
          <p className="mt-1 text-[12.5px] leading-[18px] text-faint">Rover denetim bilgisi göndermiyor.</p>
        ) : (
          <>
            <p className={cx("mt-0.5 text-[12.5px] leading-[18px]", bad ? "text-amber" : "text-soft")}>{bad ? `${rows.length} denetimin ${bad} tanesinde sorun var.` : `${rows.length} denetimin hepsi iyi.`}</p>
            <ul className="mt-2 divide-y divide-line rounded-[5px] border border-line bg-void/40">
              {rows.map((d) => (
                <li key={d.name}>
                  <button type="button" aria-expanded={open === d.name} onClick={() => setOpen(open === d.name ? null : d.name)} className="flex w-full items-start gap-2 px-2.5 py-2 text-left text-[13px] leading-5">
                    {LEVEL[d.level] ? <LevelIcon level={LEVEL[d.level]} className="mt-0.5" /> : <CircleSlash className="mt-0.5 size-4 shrink-0 text-faint" aria-label="Ses yok" />}
                    <span className="min-w-0 flex-1">
                      <span className="block text-ink">{d.name}</span>
                      <span className="block text-[12.5px] leading-[18px] text-soft">{d.text || (d.level > 2 ? "ses yok" : "iyi")}</span>
                    </span>
                    {d.values.length > 0 && <ChevronDown className={cx("mt-1 size-3.5 shrink-0 text-faint transition-transform", open === d.name && "rotate-180")} />}
                  </button>
                  {open === d.name && d.values.length > 0 && (
                    <div className="px-2.5 pb-2 pl-[34px]">
                      {d.values.map(([k, v]) => (
                        <Row key={k} label={k}>
                          {v || "—"}
                        </Row>
                      ))}
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
      <section>
        <h3 className="mb-1 text-[13px] font-semibold text-ink">Aygıtlar</h3>
        <Devices />
      </section>
    </div>
  );
}
