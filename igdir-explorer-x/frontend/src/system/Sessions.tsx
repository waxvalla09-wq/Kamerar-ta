import { useQueryClient } from "@tanstack/react-query";
import { Monitor, Smartphone } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { dateTime } from "@/lib/format";
import { Button } from "@/ui/controls";
import { LoadError, Loading, Tag, useAction } from "@/ui/surface";
import { type OpenSession, useSessions } from "./data";

/** Tarayıcı kimliğinden okunur ad. Sıra önemli: Edge ve Opera, Chrome adını da taşır */
export function device(agent: string): string {
  const browser = ([["Edg", "Edge"], ["OPR/", "Opera"], ["Firefox/", "Firefox"], ["Chrome/", "Chrome"], ["CriOS/", "Chrome"], ["Safari/", "Safari"]] as const).find(([k]) => agent.includes(k))?.[1];
  const system = ([["Android", "Android"], ["iPhone", "iPhone"], ["iPad", "iPad"], ["Windows", "Windows"], ["Mac OS X", "macOS"], ["CrOS", "ChromeOS"], ["Linux", "Linux"]] as const).find(([k]) => agent.includes(k))?.[1];
  return [browser, system].filter(Boolean).join(", ") || agent.split(" ")[0].slice(0, 40) || "Bilinmeyen istemci";
}

const ago = (t: number) => {
  const s = Date.now() / 1000 - t;
  return s < 60 ? "az önce" : s < 3600 ? `${Math.floor(s / 60)} dk önce` : `${Math.floor(s / 3600)} sa önce`;
};

const FEW = 6;

export function Sessions() {
  const q = useSessions();
  const [all, setAll] = useState(false);
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ["system"] });
  const [close, busy] = useAction(async (s: OpenSession) => {
    await api.del(`/api/auth/sessions/${s.id}`);
    await refresh();
  }, "Oturum kapatıldı.");
  const [closeAll, busyAll] = useAction(async () => {
    await api.del("/api/auth/sessions");
    await refresh();
  }, "Öteki oturumlar kapatıldı.");
  if (q.error) return <LoadError error={q.error} retry={() => void q.refetch()} />;
  if (!q.data) return <Loading className="p-4" />;
  return (
    <>
      <ul>
        {q.data.slice(0, all ? undefined : FEW).map((s) => {
          const Icon = /Android|iPhone|iPad/.test(s.agent) ? Smartphone : Monitor;
          return (
            <li key={s.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line py-3 first:pt-0">
              <Icon className="size-5 shrink-0 text-soft" strokeWidth={1.6} aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 text-[14px] font-medium leading-6 text-ink">
                  {device(s.agent)}
                  {s.current && <Tag tone="cyan">Bu oturum</Tag>}
                </p>
                <p className="num text-[12.5px] leading-[18px] text-faint">
                  {s.ip}, giriş {dateTime(s.created_at)}, son işlem {ago(s.last_seen)}
                </p>
              </div>
              {!s.current && (
                <Button size="sm" disabled={busy || busyAll} onClick={() => void close(s)}>
                  Kapat
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      {q.data.length > 1 && (
        <div className="mt-4 flex flex-wrap gap-2">
          <Button busy={busyAll} disabled={busy} onClick={() => void closeAll()}>
            Bu oturum dışındakileri kapat
          </Button>
          {q.data.length > FEW && (
            <Button variant="quiet" onClick={() => setAll(!all)}>
              {all ? "Yalnız son kullanılanlar" : `${q.data.length - FEW} oturum daha`}
            </Button>
          )}
        </div>
      )}
    </>
  );
}
