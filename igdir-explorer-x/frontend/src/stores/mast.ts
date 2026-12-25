import { create } from "zustand";
import { api, errorText } from "@/lib/api";
import { SPEC } from "@/lib/spec";
import { toast } from "@/ui/surface";
import { useTelemetry } from "./telemetry";

export const PAN = [SPEC.mast.pan.min, SPEC.mast.pan.max] as const;
export const TILT = [SPEC.mast.tilt.min, SPEC.mast.tilt.max] as const;

interface Aim {
  pan: number;
  tilt: number;
}

const clamp = (v: number, [a, b]: readonly [number, number]) => Math.min(b, Math.max(a, v));
const wanted = create<{ want: Aim | null }>(() => ({ want: null }));
let next: Aim | null = null;
let sending: Promise<void> | null = null;

/** Komutlar sırayla ve en çok saniyede sekiz kez gider. Arada kalan değerler atlanır, sonuncusu mutlaka gönderilir. */
async function send() {
  while (next) {
    const aim = next;
    next = null;
    await api.post("/api/rover/mast", aim).catch((e) => toast(errorText(e), "critical"));
    await new Promise((r) => window.setTimeout(r, 125));
  }
  sending = null;
  window.setTimeout(() => !sending && wanted.setState({ want: null }), 900);
}

function go(pan: number, tilt: number) {
  next = { pan: clamp(pan, PAN), tilt: clamp(tilt, TILT) };
  wanted.setState({ want: next });
  sending ??= send();
}

/** Otomatik tarama. Yoldaki elle komut önce biter, yoksa ondan sonra ulaşıp taramayı kapatır. */
async function scan() {
  next = null;
  await sending;
  wanted.setState({ want: null });
  await api.post("/api/rover/mast", { auto: true });
}

/** Direğin yönü: elle verilen değer hemen, rover'dan gelen değer telemetriyle görünür. */
export function useMast() {
  const real = useTelemetry((s) => s.rover?.mast);
  const want = wanted((s) => s.want);
  return { pan: want?.pan ?? real?.pan ?? 0, tilt: want?.tilt ?? real?.tilt ?? 0, auto: real?.auto ?? false, go, scan };
}
