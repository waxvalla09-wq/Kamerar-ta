import { useState } from "react";
import { cx, dateTime } from "@/lib/format";
import { Button, Segmented } from "@/ui/controls";
import { LoadError, Loading } from "@/ui/surface";
import { type AuditGroup, type AuditRow, useAudit } from "./data";

/** Kaydın adı ve gerekiyorsa rengi. Ayrıntı, kaydın kendi metninden gelir */
const EVENTS: Record<string, { text: string; tone?: string }> = {
  login_ok: { text: "Giriş yapıldı" },
  login_failed: { text: "Hatalı giriş denemesi", tone: "text-amber" },
  logout: { text: "Çıkış yapıldı" },
  password_changed: { text: "Parola değiştirildi" },
  password_reset_cli: { text: "Parola komut satırından sıfırlandı" },
  session_closed: { text: "Oturum kapatıldı" },
  backup: { text: "Yedek indirildi" },
  restore_cli: { text: "Yedek geri yüklendi" },
  mode: { text: "Çalışma kipi değişti" },
  rover_address: { text: "Rover adresi değişti" },
  hardware_armed: { text: "Hareket izni açıldı", tone: "text-amber" },
  hardware_disarmed: { text: "Hareket izni kapandı" },
  estop: { text: "Acil durdurma", tone: "text-alert" },
  estop_release: { text: "Acil durdurma kaldırıldı" },
  live_mission: { text: "Rover'a görev gönderildi" },
  script_run: { text: "Betik çalıştırıldı" },
  draft_test: { text: "Taslak denendi" },
};
const MODES: Record<string, string> = { demo: "Demo kipi", live: "Canlı kip" };
const detail = (r: AuditRow) => (["mode", "estop", "estop_release"].includes(r.event) ? (MODES[r.detail] ?? r.detail) : r.detail);

export function Audit() {
  const [group, setGroup] = useState<AuditGroup>("hepsi");
  const q = useAudit(group);
  const rows = q.data?.pages.flat() ?? [];
  return (
    <>
      <Segmented<AuditGroup>
        label="Kayıt türü"
        value={group}
        onChange={setGroup}
        options={[
          { value: "hepsi", label: "Hepsi" },
          { value: "guvenlik", label: "Güvenlik" },
          { value: "rover", label: "Rover" },
          { value: "yazilim", label: "Yazılım" },
        ]}
      />
      {q.error ? (
        <LoadError error={q.error} retry={() => void q.refetch()} />
      ) : !q.data ? (
        <Loading className="p-6" />
      ) : !rows.length ? (
        <p className="mt-4 text-[13px] leading-5 text-soft">Bu türde kayıt yok.</p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="table min-w-[560px]">
            <thead>
              <tr>
                <th className="w-[150px]">Zaman</th>
                <th className="w-[230px]">Olay</th>
                <th>Ayrıntı</th>
                <th className="w-[130px]">Adres</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const e = EVENTS[r.event] ?? { text: r.event };
                return (
                  <tr key={r.id}>
                    <td className="num whitespace-nowrap text-soft">{dateTime(r.ts)}</td>
                    <td className={cx("font-medium", e.tone ?? "text-ink")}>{e.text}</td>
                    <td className="text-soft [overflow-wrap:anywhere]">{detail(r)}</td>
                    <td className="num text-faint">{r.ip}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {q.hasNextPage && (
        <Button size="sm" variant="quiet" className="-ml-2.5 mt-3" busy={q.isFetchingNextPage} onClick={() => void q.fetchNextPage()}>
          Daha eski kayıtlar
        </Button>
      )}
    </>
  );
}
