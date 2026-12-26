import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useTelemetry } from "@/stores/telemetry";
import { Select } from "@/ui/controls";
import { type FeedId, type SourceId, useFeeds, useSources } from "./feeds";

interface CameraSource {
  id: SourceId;
  kind: "usb" | "ros2";
  name: string;
  available: boolean;
}

/** Kamera görüntüsünün kaynağı: simülasyon, rover, sunucuya bağlı USB kamera ya da bu bilgisayarın kamerası */
export function SourceSelect({ feed, label, bare }: { feed: FeedId; label: string; bare?: boolean }) {
  const { source, set } = useFeeds();
  const shown = useSources()[feed];
  const live = useTelemetry((s) => s.mode === "live");
  const list = useQuery({ queryKey: ["cameras"], queryFn: () => api.get<CameraSource[]>("/api/cameras"), refetchInterval: 8000 });
  return (
    <Select bare={bare} label={label} value={shown} onChange={(e) => set({ source: { ...source, [feed]: e.target.value as SourceId } })}>
      {!live && <option value="sim">3B sahne (simülasyon)</option>}
      {list.data
        ?.filter((c) => live || c.kind !== "ros2")
        .map((c) => (
          <option key={c.id} value={c.id} disabled={!c.available && c.id !== shown}>
            {c.kind === "ros2" ? `Rover: ${c.name}` : c.name}
            {c.available ? "" : " (bağlı değil)"}
          </option>
        ))}
      {live && !list.data && <option value={shown}>Rover kamerası</option>}
      <option value="browser">{__WEB__ ? "Bu cihazın kamerası" : "Bu bilgisayarın kamerası"}</option>
    </Select>
  );
}
