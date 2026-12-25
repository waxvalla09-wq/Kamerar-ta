import { create } from "zustand";
import type { SensorId } from "@/three/rover/sensors";

export type ViewId = "persp" | "front" | "side" | "back" | "top";

interface LabState {
  source: "bench" | "twin";
  selected: string | null;
  hovered: string | null;
  hidden: Set<string>;
  shell: boolean;
  focusOnly: boolean;
  explode: number;
  dims: boolean;
  sensors: Set<SensorId>;
  /** Tezgâh kipindeki hedef eklem değerleri */
  arm: number[];
  gripper: number;
  pan: number;
  tilt: number;
  wheelSpeed: number;
  suspension: number;
  drilling: boolean;
  samples: number;
  set: (p: Partial<LabState>) => void;
  toggleHidden: (ids: string[], hide?: boolean) => void;
  toggleSensor: (id: SensorId) => void;
  reset: () => void;
}

const INITIAL = {
  selected: null, hovered: null, hidden: new Set<string>(), shell: false, focusOnly: false, explode: 0, dims: false, sensors: new Set<SensorId>(),
  arm: [0, 140, -140, -45, 0], gripper: 24, pan: 0, tilt: 0, wheelSpeed: 0, suspension: 0, drilling: false, samples: 2,
};

export const useLab = create<LabState>((set) => ({
  source: "bench",
  ...INITIAL,
  set,
  toggleHidden: (ids, hide) =>
    set((s) => {
      const hidden = new Set(s.hidden);
      const h = hide ?? !ids.every((i) => hidden.has(i));
      ids.forEach((i) => (h ? hidden.add(i) : hidden.delete(i)));
      return { hidden };
    }),
  toggleSensor: (id) =>
    set((s) => {
      const sensors = new Set(s.sensors);
      if (!sensors.delete(id)) sensors.add(id);
      return { sensors };
    }),
  reset: () => set({ ...INITIAL, hidden: new Set(), sensors: new Set() }),
}));
