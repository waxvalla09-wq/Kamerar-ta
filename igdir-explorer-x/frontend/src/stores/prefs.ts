import { create } from "zustand";
import { persist } from "zustand/middleware";

export type Quality = "low" | "medium" | "high";

interface Prefs {
  quality: Quality;
  callouts: boolean;
  setQuality: (q: Quality) => void;
  setCallouts: (v: boolean) => void;
}

export const usePrefs = create<Prefs>()(
  persist(
    (set) => ({
      quality: "medium",
      callouts: true,
      setQuality: (quality) => set({ quality }),
      setCallouts: (callouts) => set({ callouts }),
    }),
    { name: "igdir-tercihler" },
  ),
);
