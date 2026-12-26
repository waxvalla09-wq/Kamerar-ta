import { ShieldCheck, ShieldOff } from "lucide-react";
import { useState } from "react";
import { useShallow } from "zustand/shallow";
import { api } from "@/lib/api";
import { useOrigin } from "@/lib/origin";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Check, Field } from "@/ui/controls";
import { Dialog, Note, useAction } from "@/ui/surface";

const CHECKS = ["Rover'ın çevresinde en az 2 metre boş alan var.", "Rover'ın üstündeki acil durdurma düğmesine ulaşabiliyorum.", "Tekerleklerin ve kolun yakınında kimse yok."];

/** Canlı kipte rover'a hareket komutu gönderme izni. Açmak için operatörün yazılı onayı gerekir. */
export function Arming() {
  const s = useTelemetry(useShallow((s) => ({ live: s.mode === "live", armed: s.armed, allowed: s.hardwareCommands, connected: s.link?.connected ?? false })));
  const origin = useOrigin();
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState<boolean[]>([]);
  const [word, setWord] = useState("");
  const [send, busy] = useAction((armed: boolean) => api.post("/api/ops/arm-hardware", { armed, confirm: word }));
  const virtual = origin.look === "sim";
  const ready = word.trim().toLocaleUpperCase("tr") === "ONAY" && (virtual || CHECKS.every((_, i) => done[i]));
  const close = () => {
    setOpen(false);
    setDone([]);
    setWord("");
  };

  if (!s.live) return null;
  if (s.armed)
    return (
      <Button size="sm" variant="danger" busy={busy} icon={<ShieldOff className="size-4" />} onClick={() => void send(false)} title="Rover durur ve hareket komutu almaz.">
        Hareket iznini kapat
      </Button>
    );
  return (
    <>
      <Button size="sm" variant={s.allowed ? "amber" : "line"} disabled={s.allowed && !s.connected} icon={<ShieldCheck className="size-4" />} onClick={() => setOpen(true)} title={s.allowed && !s.connected ? "Önce rover'a bağlanılmalı." : undefined}>
        {s.allowed ? "Hareket izni ver" : "Donanım komutları kapalı"}
      </Button>
      {s.allowed ? (
        <Dialog
          open={open}
          onClose={close}
          title="Rover'a hareket izni"
          footer={
            <>
              <Button variant="quiet" onClick={close}>
                Vazgeç
              </Button>
              <Button variant="amber" busy={busy} disabled={!ready} onClick={() => void send(true).then((ok) => ok && close())}>
                İzni aç
              </Button>
            </>
          }
        >
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (ready) void send(true).then((ok) => ok && close());
            }}
          >
            {virtual ? (
              <Note title={origin.title}>Komutlar gerçek motorlara gitmez, {origin.id === "gazebo" ? "Gazebo'daki rover'ı hareket ettirir" : "bilgisayarda çalışan kart yazılımına gider"}.</Note>
            ) : (
              <>
                <p>İzin açıkken klavye, kumanda kolu, harita hedefi ve görevler gerçek motorları döndürür.</p>
                <div className="space-y-2.5">
                  {CHECKS.map((c, i) => (
                    <Check key={c} checked={!!done[i]} onChange={(v) => setDone((d) => CHECKS.map((_, k) => (k === i ? v : !!d[k])))}>
                      {c}
                    </Check>
                  ))}
                </div>
                <Note level="warning">İlk denemede rover'ı takoza alın, tekerlekler boşta dönsün.</Note>
              </>
            )}
            <Field label="Onaylamak için ONAY yazın" value={word} autoComplete="off" onChange={(e) => setWord(e.target.value)} />
            <p className="text-[12.5px] leading-[18px] text-faint">İzin oturum kapanınca, acil durdurmada, demo kipine dönünce ya da bütün platform ekranları kapanınca kendiliğinden düşer. Bağlantı koparsa rover en geç 5 saniyede durur.</p>
          </form>
        </Dialog>
      ) : (
        <Dialog open={open} onClose={close} title={__WEB__ ? "Web sürümü rover'ı yalnız izler" : "Donanım komutları sunucuda kapalı"} footer={<Button onClick={close}>Tamam</Button>}>
          {__WEB__ ? (
            <p>Gerçek motorlara hareket komutu yalnız bilgisayara kurulan sürümden, hareket izniyle gönderilir. Acil durdurma bu sürümde de çalışır.</p>
          ) : (
            <div className="space-y-3">
              <p>Platform şu an rover'ı yalnız izler. Bu ayar bilerek dosyadan değiştirilir, ekrandan açılamaz.</p>
              <ol className="list-decimal space-y-2 pl-5">
                <li>
                  <code className="font-mono text-[12.5px] text-ink">igdir-explorer-x/.env</code> dosyasında şu satırı değiştirin:
                  <pre className="mt-1.5 overflow-x-auto rounded-[4px] border border-line bg-void/60 px-3 py-2 font-mono text-[12.5px] text-ice">IGDIR_ALLOW_HARDWARE_COMMANDS=true</pre>
                </li>
                <li>Platform sunucusunu yeniden başlatın.</li>
                <li>Bu sayfaya dönün ve hareket izni verin.</li>
              </ol>
              <p>Acil durdurma bu ayardan bağımsızdır, her zaman çalışır.</p>
            </div>
          )}
        </Dialog>
      )}
    </>
  );
}
