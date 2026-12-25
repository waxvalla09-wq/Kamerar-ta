import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorText } from "@/lib/api";
import { fmt } from "@/lib/format";
import type { CheckStatus, MaterialsState, TierId } from "@/materials/data";
import { toast } from "@/ui/surface";

export type Vec = [number, number, number];
export interface Mount {
  item: string;
  part: string | null;
  where: string;
  fix: string;
  /** Rover ekseninde (x ileri, y sol, z yukarı), metre */
  at?: Vec;
}
export interface GuideStep {
  id: string;
  no: number;
  group: string;
  title: string;
  short: string;
  goal: string;
  summary: string;
  view: { camera: Vec; target: Vec; focus: string[]; ghost?: string[]; hide?: string[]; arm?: number[]; whole?: boolean };
  cuts: string[];
  plates: boolean;
  mounts: Mount[];
  tools: string[];
  prints: { id: string; name: string; qty: number; material: string; note: string }[];
  actions: { id: string; title: string; text: string }[];
  electrical: string;
  circuits: string[];
  sheets: string[];
  polarity: string[];
  cables: boolean;
  software: { title: string; text: string; code?: string }[];
  softwareNote: string;
  docs: { label: string; url: string }[];
  tests: { id: string; do: string; expect: string }[];
  mistakes: { wrong: string; fix: string }[];
  safety: { level: "info" | "warning" | "critical"; text: string }[];
}
export interface CutSet {
  item: string;
  title: string;
  step: string;
  cuts: { name: string; length_mm: number; count: number }[];
  bars: { name: string; length_mm: number }[][];
}
export interface Guide {
  groups: { id: string; name: string }[];
  tools: Record<string, { name: string; note: string }>;
  steps: GuideStep[];
  cutting: { bar_mm: number; kerf_mm: number; sets: CutSet[]; plates: { name: string; size_mm: [number, number]; thick_mm: number; count: number }[] };
  progress: Record<string, string[]>;
  notes: Record<string, string>;
}

export type End = [device: string, pin: string];
export interface WirePin {
  id: string;
  label: string;
  type: string;
  v: [number, number] | null;
  a: number | null;
}
export interface Device {
  id: string;
  name: string;
  item: string;
  option: string;
  product: string;
  where: string;
  level: string;
  note: string;
  source: { label: string; url: string } | null;
  why: string;
  pins: WirePin[];
}
export interface Wire {
  id: string;
  a: End;
  b: End;
  awg: number | null;
  color: string | null;
  length: number | null;
  kind: string;
  /** Delikli karttaki lehim bağlantısı, ayrı tel değildir */
  kart: boolean;
  cable: string;
  note: string;
  amps: number | null;
  limit: number | null;
}
export interface SheetFlag {
  x: number;
  y: number;
  side: "l" | "r";
  text: string;
  kind: string;
  wire: string;
  from: number;
  w: number;
  sheet: string | null;
}
export interface Sheet {
  id: string;
  name: string;
  lead: string;
  step: string;
  view: [number, number, number, number];
  boxes: { id: string; x: number; y: number; w: number; h: number; ghost: boolean; pins: { id: string; side: "l" | "r"; x: number; y: number }[] }[];
  wires: { id: string; kind: string; kart: boolean; points: [number, number][]; tag: [number, number] | null }[];
  flags: SheetFlag[];
  grounds: { x: number; y: number; side: "l" | "r" }[];
  dots: { x: number; y: number; kind: string }[];
}
export interface Circuit {
  id: string;
  name: string;
  type: "sigorta" | "donusturucu";
  volts: [number, number] | null;
  amps: number;
  limit: number | null;
  awg: number | null;
  loads: string[];
  unknown: string[];
}
export interface WiringCheck {
  id: string;
  title: string;
  status: CheckStatus;
  detail: string;
  devices: string[];
}
export interface Wiring {
  tier: TierId;
  devices: Device[];
  wires: Wire[];
  missing: { name: string; option: string; reason: string }[];
  checks: WiringCheck[];
  summary: Record<CheckStatus, number>;
  cables: { awg: number; color: string; need: number; count: number; have: number | null; item: string }[];
  ports: string[];
  circuits: Circuit[];
  sheets: Sheet[];
  pinmap: { note: string; rows: { gpio: string; sol: string; sag: string }[] };
  levels: Record<string, { name: string; text: string }>;
  kinds: Record<string, { name: string; color: string; print: string }>;
  colors: Record<string, string>;
}

export const useGuide = () => useQuery({ queryKey: ["guide"], queryFn: ({ signal }) => api.get<Guide>("/api/guide", signal), staleTime: 60_000 });

/** Bağlantı planı malzeme listesindeki ürünlere göre çizilir, liste değişince yeniden istenir */
export function useWiring(state: MaterialsState | undefined) {
  const list = state?.lines.filter((l) => l.included).map((l) => `${l.item}:${l.option}:${l.qty}`).join();
  return useQuery({ queryKey: ["wiring", state?.tier, list], queryFn: ({ signal }) => api.get<Wiring>(`/api/wiring?tier=${state!.tier}`, signal), enabled: !!state, staleTime: Infinity, placeholderData: keepPreviousData });
}

/** 0,012 A yerine 12 mA */
export const amps = (a: number) => (a < 0.0995 ? `${fmt(a * 1000, 0)} mA` : `${fmt(a, a < 1 ? 2 : 1)} A`);

export const marksOf = (s: GuideStep) => [...s.actions.map((a) => `a:${a.id}`), ...s.tests.map((t) => `t:${t.id}`)];
export function progressOf(g: Guide, s: GuideStep) {
  const done = new Set(g.progress[s.id]);
  const all = marksOf(s);
  return { done: all.filter((m) => done.has(m)).length, total: all.length };
}

/** Satırı işaretler: ekran hemen değişir, sunucu kabul etmezse geri alınır */
export function useMark() {
  const client = useQueryClient();
  return useCallback(
    async (step: string, item: string, done: boolean) => {
      const set = (on: boolean) =>
        client.setQueryData<Guide>(["guide"], (g) => {
          if (!g) return g;
          const rest = (g.progress[step] ?? []).filter((x) => x !== item);
          return { ...g, progress: { ...g.progress, [step]: on ? [...rest, item] : rest } };
        });
      set(done);
      try {
        await api.put(`/api/guide/${step}/progress`, { item, done });
      } catch (e) {
        set(!done);
        toast(errorText(e), "critical");
      }
    },
    [client],
  );
}

/** Not alanı: yazma durunca, alandan çıkınca ve adım değişince kaydedilir */
export function useNote(step: string, saved: string) {
  const client = useQueryClient();
  const [text, setText] = useState(saved);
  const [state, setState] = useState<"saved" | "typing" | "saving" | "error">("saved");
  const last = useRef({ step, saved, text: saved });
  last.current.text = text;
  const flush = useCallback(async () => {
    const { step: id, saved: before, text: now } = last.current;
    if (now === before) return;
    last.current.saved = now;
    setState("saving");
    try {
      await api.put(`/api/guide/${id}/note`, { note: now });
      client.setQueryData<Guide>(["guide"], (g) => g && { ...g, notes: { ...g.notes, [id]: now } });
      setState((s) => (s === "saving" ? "saved" : s));
    } catch (e) {
      last.current.saved = before;
      setState("error");
      toast(errorText(e), "critical");
    }
  }, [client]);
  useEffect(() => {
    if (text === last.current.saved) return;
    setState("typing");
    const t = window.setTimeout(() => void flush(), 900);
    return () => window.clearTimeout(t);
  }, [text, flush]);
  useEffect(() => () => void flush(), [flush]);
  return { text, setText, state, flush };
}
