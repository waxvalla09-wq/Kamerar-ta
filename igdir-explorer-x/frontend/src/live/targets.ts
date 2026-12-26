import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useMemo } from "react";
import { api, errorText } from "@/lib/api";
import { inOrder } from "@/lib/change";
import type { LiveTarget } from "@/lib/types";
import { useTelemetry } from "@/stores/telemetry";
import { toast } from "@/ui/surface";

interface Targets {
  targets: LiveTarget[];
  kinds: { id: string; name: string; base: number }[];
}
const KEY = ["live", "targets"];

/** Operatörün gerçek arazi için girdiği numune noktaları. Sunucuda saklanır. */
export function useTargets() {
  const client = useQueryClient();
  const live = useTelemetry((s) => s.mode === "live");
  const q = useQuery({ queryKey: KEY, queryFn: () => api.get<Targets>("/api/live/targets"), staleTime: Infinity, enabled: live });
  const save = useCallback(
    async (targets: LiveTarget[]) => {
      const old = client.getQueryData<Targets>(KEY);
      client.setQueryData<Targets>(KEY, (d) => d && { ...d, targets });
      try {
        await inOrder("live-targets", () => api.put("/api/live/targets", { targets }));
      } catch (e) {
        client.setQueryData(KEY, old);
        toast(errorText(e), "critical");
      }
    },
    [client],
  );
  return { list: q.data?.targets ?? [], kinds: q.data?.kinds ?? [], ready: !!q.data, save };
}

export const MAX_TARGETS = 12;

/** Kullanılmayan ilk harf: A, B, C … */
export const nextId = (list: LiveTarget[]) => {
  const used = new Set(list.map((t) => t.id));
  for (let i = 0; i < 26; i++) {
    const c = String.fromCharCode(65 + i);
    if (!used.has(c)) return c;
  }
  return `N${list.length + 1}`;
};

/** Haritada gösterilecek noktalar: süren görev varsa onun hedefleri ve durumları, yoksa hazırlanan liste */
export function useShownTargets() {
  const { list, kinds } = useTargets();
  const mission = useTelemetry((s) => s.rover?.mission?.targets);
  const status = useTelemetry((s) => s.rover?.mission?.status);
  const running = status === "active" || status === "paused";
  return useMemo(() => {
    const name = (k: string) => kinds.find((q) => q.id === k)?.name ?? k;
    const rows = running && mission ? mission : list.map((t) => ({ ...t, status: "open" as const }));
    return rows.map((t) => ({ id: t.id, kind: t.kind, name: name(t.kind), x: t.x, y: t.y, status: t.status }));
  }, [list, kinds, running, mission && JSON.stringify(mission)]); // eslint-disable-line react-hooks/exhaustive-deps
}
