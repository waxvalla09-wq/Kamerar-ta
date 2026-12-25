import { useShallow } from "zustand/shallow";
import { type SocketStatus, useTelemetry } from "@/stores/telemetry";
import type { LiveSource, Mode } from "./types";

/** Ekrandaki rover verisinin nereden geldiği. Yalnız `real` olan gerçek donanımdır. */
export type OriginId = "demo" | "real" | "virtual" | "gazebo" | "unknown" | "nolink" | "lost" | "opening";

export interface Origin {
  id: OriginId;
  /** Üst bantta ve görüntülerin üzerindeki damgada yazar */
  title: string;
  stamp: string;
  text: string;
  /** Simülasyondan gelen her şey amber taramayla işaretlenir */
  look: "sim" | "real" | "mute" | "alert";
}

/** Etiketlerin rengi */
export const LOOK_TONE = { sim: "amber", real: "cyan", mute: "mute", alert: "alert" } as const;

const LIVE: Record<LiveSource, Origin> = {
  donanim: { id: "real", title: "CANLI DONANIM", stamp: "CANLI", text: "Değerler gerçek rover'dan geliyor.", look: "real" },
  sanal: { id: "virtual", title: "SANAL KART", stamp: "SİMÜLASYON (SANAL KART)", text: "Rover yazılımı çalışıyor, motorlar ve sensörler sanal. Gerçek donanım yok.", look: "sim" },
  gazebo: { id: "gazebo", title: "GAZEBO SİMÜLASYONU", stamp: "SİMÜLASYON (GAZEBO)", text: "Rover yazılımı Gazebo'daki rover'ı sürüyor. Gerçek donanım yok.", look: "sim" },
};

const OTHER: Record<"demo" | "unknown" | "nolink" | "lost" | "opening", Origin> = {
  demo: { id: "demo", title: "DEMO / SIMULATION", stamp: "SIMULATION", text: "Gerçek donanım bağlı değil. Bütün rover değerleri dijital ikizden gelir.", look: "sim" },
  unknown: { id: "unknown", title: "CANLI KİP, KAYNAK BİLİNMİYOR", stamp: "KAYNAK BİLİNMİYOR", text: "Köprü bağlı ama rover donanım mı simülasyon mu olduğunu bildirmedi.", look: "mute" },
  nolink: { id: "nolink", title: "CANLI KİP, BAĞLANTI YOK", stamp: "BAĞLANTI YOK", text: "Rover verisi alınamıyor. Boş alanlar simülasyonla doldurulmaz.", look: "alert" },
  lost: { id: "lost", title: "SUNUCU BAĞLANTISI YOK", stamp: "BAĞLANTI YOK", text: "Platform sunucusuna yeniden bağlanılıyor.", look: "alert" },
  opening: { id: "opening", title: "BAĞLANIYOR", stamp: "BAĞLANIYOR", text: "Platform sunucusuna bağlanılıyor.", look: "mute" },
};

interface Shown {
  ready: boolean;
  socket: SocketStatus;
  mode: Mode;
  /** Rover köprüsüne bağlı mı */
  connected: boolean;
  source: LiveSource | null;
}

export function originOf(s: Shown): Origin {
  if (!s.ready) return s.socket === "lost" ? OTHER.lost : OTHER.opening;
  if (s.socket !== "open") return OTHER.lost;
  if (s.mode === "demo") return OTHER.demo;
  if (!s.connected) return OTHER.nolink;
  return (s.source && LIVE[s.source]) || OTHER.unknown;
}

export const useOrigin = (): Origin => originOf(useTelemetry(useShallow((s) => ({ ready: s.ready, socket: s.socket, mode: s.mode, connected: s.link?.connected ?? false, source: s.rover?.source ?? null }))));

/** Kayıtlı görevin kaynağı */
export const recordOrigin = (r: { mode: string; world: object }): Origin => (r.mode === "demo" ? OTHER.demo : (LIVE[(r.world as { source?: LiveSource }).source!] ?? OTHER.unknown));
