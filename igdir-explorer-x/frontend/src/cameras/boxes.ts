import { useMemo } from "react";
import { useTelemetry } from "@/stores/telemetry";
import { type Detection, useFeedInfo, useFeeds, useSources } from "./feeds";
import { useOpenCv, useVision } from "./vision";

/** Büyük görüntünün üzerindeki çerçeveler. Kaynak: sahnenin bilinen geometrisi, rover'ın algılayıcısı ya da sunucudaki OpenCV. */
export function useBoxes(): Detection[] {
  const { main, detector, hidden } = useFeeds();
  const cv = detector === "opencv";
  useOpenCv(cv, main);
  const source = useSources()[main];
  const found = useVision((s) => s.result);
  const truth = useFeedInfo((s) => s.truth);
  const rover = useTelemetry((s) => s.rover?.detections);
  return useMemo(() => {
    const src: Detection[] = cv ? (found?.detections ?? []) : detector !== "sim" ? [] : source === "sim" ? truth : source === "ros-on" ? (rover?.detections ?? []) : [];
    return src.filter((d) => !hidden.includes(d.kind)).slice(0, 40);
  }, [cv, found, truth, rover, detector, hidden, source]);
}
