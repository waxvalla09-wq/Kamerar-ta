import { create } from "zustand";
import { persist } from "zustand/middleware";

export type CameraMode = "chase" | "orbit" | "map" | "front" | "mast";

interface ViewState {
  /** Güneş yüksekliği ve yönü (derece) */
  elevation: number;
  azimuth: number;
  haze: number;
  camera: CameraMode;
  route: boolean;
  targets: boolean;
  hazards: boolean;
  scan: boolean;
  explored: boolean;
  tracks: boolean;
  set: (p: Partial<ViewState>) => void;
}

/** Sahne görünümü: yalnızca bu tarayıcıyı etkiler, simülasyon fiziğini değiştirmez */
export const useView = create<ViewState>()(
  persist(
    (set) => ({
      elevation: 34,
      azimuth: 128,
      haze: 0.18,
      camera: "chase",
      route: true,
      targets: true,
      hazards: true,
      scan: true,
      explored: false,
      tracks: true,
      set,
    }),
    { name: "igdir-gorunum" },
  ),
);
