import { Link, useLocation } from "react-router";
import { useShallow } from "zustand/shallow";
import { useTelemetry } from "@/stores/telemetry";

/** Rover'ı hareket ettiren düğmeler etkin mi? Demo kipinde hep etkindir, canlı kipte operatörün izni gerekir. */
export function useMovement(): { ok: boolean; why: string | null } {
  const s = useTelemetry(useShallow((s) => ({ live: s.mode === "live", open: s.socket === "open", allowed: s.hardwareCommands, armed: s.armed, connected: s.link?.connected ?? false })));
  const why = !s.live ? null : !s.open ? "Sunucu bağlantısı yok." : !s.connected ? "Rover bağlı değil." : !s.allowed ? __WEB__ ? "Web sürümü rover'a hareket komutu göndermez." : "Donanım komutları sunucuda kapalı." : !s.armed ? "Hareket izni kapalı." : null;
  return { ok: why === null, why };
}

/** Canlı kipte izin yoksa kumandanın neden kapalı olduğunu söyler */
export function Locked({ why }: { why: string }) {
  const { pathname } = useLocation();
  return (
    <p className="text-[12.5px] leading-[18px] text-amber">
      {why}{" "}
      {pathname !== "/canli" && (
        <Link to="/canli" className="text-cyan hover:underline">
          Canlı operasyonu aç
        </Link>
      )}
    </p>
  );
}
