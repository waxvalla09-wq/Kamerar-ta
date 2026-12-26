import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import { change } from "@/lib/change";
import { download } from "@/lib/download";
import { fmt } from "@/lib/format";
import type { TierId } from "@/materials/data";
import { type Tone, useAction } from "@/ui/surface";

/** kaynak: belgede bulundu · olc: doğrulanmadı · ayar: yazıcıya bağlı · elle: operatör girdi */
export type DimStatus = "kaynak" | "olc" | "ayar" | "elle";
export interface Dim {
  id: string;
  name: string;
  value: number;
  start: number;
  min: number;
  max: number;
  status: DimStatus;
  source: { label: string; url: string | null } | null;
  note: string;
}
export interface DimGroup {
  id: string;
  name: string;
  item: string | null;
  option: string | null;
  product: string | null;
  note: string;
  misfit: string | null;
  unknown: boolean;
  dims: Dim[];
}
export interface PrintPiece {
  id: string;
  name: string;
  note: string;
  qty: number;
  size: [number, number, number];
  walls: number;
  infill: number;
  needed: boolean;
  reason: string | null;
  problem: string | null;
  grams: number;
  minutes: number;
  estimated: boolean;
}
export interface PrintEntry {
  id: string;
  name: string;
  step: string;
  step_no: number;
  step_title: string;
  material: string;
  brim: number;
  note: string;
  dims: string[];
  pieces: PrintPiece[];
  screws: { size: string; qty: number; nut: boolean; use: string }[];
  grams: number;
  minutes: number;
}
export interface Cut {
  name: string;
  x: number;
  y: number;
  w: number;
  h: number;
  r: number;
}
export interface CutPlate {
  id: string;
  name: string;
  qty: number;
  thick_mm: number;
  grams: number;
  note: string;
  outline: Cut;
  holes: Cut[];
}
export interface PrintsState {
  tier: TierId;
  revision: string;
  checked_at: string;
  slicer: string;
  nozzle_mm: number;
  layer_mm: number;
  bed_mm: number;
  groups: DimGroup[];
  changed: number;
  entries: PrintEntry[];
  plates: CutPlate[];
  screws: { size: string; qty: number; nuts: number; item: string }[];
  totals: { files: number; copies: number; minutes: number; grams: Record<string, number> };
}
export interface CheckResult {
  poses: string[];
  hits: { a: string; b: string; volume: number; at: [number, number, number]; poses: string[] }[];
  seconds: number;
}

export const STATUS: Record<DimStatus, { tone: Tone; label: string }> = {
  kaynak: { tone: "good", label: "Kaynakta var" },
  olc: { tone: "amber", label: "Ölçün" },
  ayar: { tone: "ice", label: "Yazıcı ayarı" },
  elle: { tone: "cyan", label: "Elle girildi" },
};

const KEY = ["prints"];

/** Liste malzeme seçimine bağlıdır, sayfa her açıldığında yenilenir */
export const usePrints = () => useQuery({ queryKey: KEY, queryFn: ({ signal }) => api.get<PrintsState>("/api/prints", signal), staleTime: 0 });

export function useDims() {
  const client = useQueryClient();
  return useAction((values: Record<string, number | null>) => change(client, KEY, () => api.put<PrintsState>("/api/prints/dims", { values })));
}

export function useAssemblyCheck(revision: string) {
  const [last, setLast] = useState<{ revision: string; result: CheckResult } | null>(null);
  const [run, busy] = useAction(async () => setLast({ revision, result: await api.post<CheckResult>("/api/prints/check") }));
  // Ölçü değişince eski sonuç geçersizdir
  return { run, busy, result: last?.revision === revision ? last.result : null };
}

/** Sunucunun verdiği adla kaydeder */
export async function save(path: string) {
  const { blob, name } = await api.file(path);
  download(blob, name);
}

export const hours = (minutes: number) => (minutes < 60 ? `${fmt(minutes)} dk` : minutes < 6000 ? `${Math.floor(minutes / 60)} sa ${fmt(minutes % 60)} dk` : `${fmt(minutes / 60)} sa`);
export const mass = (grams: number) => (grams < 1000 ? `${fmt(grams, grams < 20 ? 1 : 0)} g` : `${fmt(grams / 1000, 2)} kg`);
export const mm = (v: number) => fmt(v, Number.isInteger(v) ? 0 : Number.isInteger(v * 10) ? 1 : 2);
export const sizeText = (s: number[]) => `${s.map((v) => fmt(v, 0)).join(" x ")} mm`;
