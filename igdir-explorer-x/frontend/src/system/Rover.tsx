import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { Link } from "react-router";
import { api } from "@/lib/api";
import { change } from "@/lib/change";
import { fmt } from "@/lib/format";
import type { LiveSource } from "@/lib/types";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Field } from "@/ui/controls";
import { LevelIcon, LoadError, Loading, useAction } from "@/ui/surface";
import { type Probe, type RoverLink, useRover } from "./data";

const WHO: Record<LiveSource, string> = { donanim: "Rover yazılımı gerçek donanımla çalışıyor.", sanal: "Rover yazılımı sanal kartlarla çalışıyor.", gazebo: "Rover yazılımı Gazebo'da çalışıyor." };

export function RoverAddress() {
  const q = useRover();
  if (q.error) return <LoadError error={q.error} retry={() => void q.refetch()} />;
  if (!q.data) return <Loading className="p-4" />;
  return <Form link={q.data} />;
}

function Form({ link }: { link: RoverLink }) {
  const live = useTelemetry((s) => s.mode === "live");
  const client = useQueryClient();
  const [url, setUrl] = useState(link.url);
  const [probe, setProbe] = useState<Probe | null>(null);
  useEffect(() => setUrl(link.url), [link.url]);
  const [save, saving] = useAction(async (to: string) => {
    await change(client, ["system", "rover"], () => api.put<RoverLink>("/api/system/rover", { url: to }));
    await client.invalidateQueries({ queryKey: ["system", "audit"] });
  }, "Rover adresi kaydedildi.");
  const [test, testing] = useAction(async () => {
    setProbe(null);
    setProbe(await api.post<Probe>("/api/system/rover/test", { url }));
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void save(url);
  };
  return (
    <div className="max-w-[720px]">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
        <Field
          label="Köprünün adresi"
          value={url}
          maxLength={200}
          spellCheck={false}
          autoCapitalize="none"
          onChange={(e) => {
            setUrl(e.target.value);
            setProbe(null);
          }}
          className="min-w-[240px] flex-1"
        />
        <Button busy={testing} disabled={!url.trim()} onClick={() => void test()}>
          Bağlantıyı dene
        </Button>
        <Button type="submit" variant="primary" busy={saving} disabled={!url.trim() || url.trim() === link.url}>
          Kaydet
        </Button>
      </form>
      <p className="mt-1.5 text-[12.5px] leading-[18px] text-faint">
        {__WEB__
          ? "Web sürümü iki yere bağlanabilir: wss:// ile başlayan şifreli bir adrese ya da bu cihazda çalışan köprüye (127.0.0.1). Tarayıcı, evdeki ağda duran rover'ın ws:// adresine izin vermez. Onun için bilgisayara kurulan sürümü kullanın."
          : "Rover'ın IP adresini yazmak yeter, örneğin 192.168.1.50. Kapı yazılmazsa 9090 kullanılır."}
      </p>
      <div aria-live="polite" className="mt-3 space-y-1.5 text-[13px] leading-5">
        {probe && (
          <Line level={probe.ok ? (probe.source ? "success" : "warning") : "critical"}>
            {probe.ok ? (
              <>
                <span className="font-mono text-[12.5px]">{probe.url}</span> {fmt(probe.ms)} ms içinde yanıt verdi. {probe.source ? WHO[probe.source] : "Köprü açık ama rover düğümleri yayın yapmıyor."}
              </>
            ) : (
              <>
                <span className="font-mono text-[12.5px]">{probe.url}</span> açılamadı. {probe.error}
              </>
            )}
          </Line>
        )}
        {live ? (
          <Line level={link.connected ? "success" : "warning"}>{link.connected ? `Canlı kip açık, rover'a bağlı. ${link.source ? WHO[link.source] : ""}` : `Canlı kip açık, rover aranıyor. ${link.error ?? ""}`}</Line>
        ) : (
          <Line level="info">
            Demo kipi açık, bu adrese henüz bağlanılmıyor. Bağlantı{" "}
            <Link to="/canli" className="text-cyan hover:underline">
              Canlı operasyon
            </Link>{" "}
            sayfasında kip değiştirilince kurulur.
          </Line>
        )}
      </div>
      {link.custom && (
        <Button size="sm" variant="quiet" className="-ml-2.5 mt-2" disabled={saving} onClick={() => void save("")}>
          {__WEB__ ? "İlk adrese" : "Dosyadaki adrese"} dön ({link.default})
        </Button>
      )}
    </div>
  );
}

const Line = ({ level, children }: { level: "info" | "success" | "warning" | "critical"; children: ReactNode }) => (
  <p className="flex gap-2.5 text-soft">
    <LevelIcon level={level} className="mt-0.5" />
    <span className="min-w-0 [overflow-wrap:anywhere]">{children}</span>
  </p>
);
