import { useState } from "react";
import { api } from "@/lib/api";
import { fmt } from "@/lib/format";
import { Slider } from "@/ui/controls";
import { useAction } from "@/ui/surface";
import { useMovement } from "./permission";

/** Rover'ın LED farı. Rover farın durumunu geri bildirmez; gösterilen, buradan son verilen değerdir. `quiet`: izin uyarısı başka yerde yazıyor. */
export function Headlight({ quiet }: { quiet?: boolean }) {
  const { ok, why } = useMovement();
  const [level, setLevel] = useState(0);
  const [send] = useAction((v: number) => api.post("/api/live/light", { level: v }));
  return <Slider label={quiet ? "Far" : "Parlaklık"} min={0} max={1} step={0.05} value={level} disabled={!ok} onChange={setLevel} onCommit={(v) => void send(v)} display={level ? `%${fmt(level * 100)}` : "Kapalı"} hint={quiet ? undefined : (why ?? undefined)} />;
}
