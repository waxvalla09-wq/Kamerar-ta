import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Block } from "@/doc/types";
import { api } from "@/lib/api";

export interface SoftModule {
  id: string;
  name: string;
  layer: string;
  purpose: string;
  how: string[];
  inputs: { topic: string; text: string }[];
  outputs: { topic: string; text: string }[];
  /** Canlı kipte gelip gelmediğine bakılan konular */
  topics: string[];
  files: { path: string; text: string; editable: boolean; missing: boolean }[];
  deps: { name: string; need: string; where: string; dist: string; wanted?: string; version?: string | null }[];
  install: { title: string; where: string; code: string }[];
  docs: { title: string; url: string }[];
  measured: { text: string; value: string; where: string; date: string }[];
  test: { text: string; limits: string; seconds: number };
}
export interface Software {
  layers: { id: string; name: string }[];
  modules: SoftModule[];
  order: string[];
  runner: boolean;
  machine: { python: string; system: string };
}
export interface CheckRow {
  name: string;
  value: string;
  unit: string;
  limit: string;
  state: "ok" | "fail" | "info" | "skip";
  note: string;
}
export interface TestResult {
  ok: boolean;
  summary: string;
  passed: number;
  total: number;
  took_s: number;
  checks: CheckRow[];
  blocks: Block[];
  used: string[];
}
export interface ResultHead {
  ts: number;
  ok: boolean;
  summary: string;
  passed: number;
  total: number;
  took_s: number;
  stale: boolean;
}
export interface SoftState {
  running: { module: string; draft: boolean; step: string; elapsed: number } | null;
  queue: string[];
  results: Record<string, ResultHead>;
}

export const useSoftware = () => useQuery({ queryKey: ["software"], queryFn: () => api.get<Software>("/api/software"), staleTime: Infinity });

export const useSoftState = () =>
  useQuery({
    queryKey: ["software", "state"],
    queryFn: () => api.get<SoftState>("/api/software/state"),
    staleTime: 0,
    refetchInterval: (q) => (q.state.data?.running || q.state.data?.queue.length ? 600 : 10_000),
  });

/** Son sonucun tamamı. Yeni deneme bitince (ts değişince) yeniden alınır */
export const useResult = (id: string, ts: number | undefined) =>
  useQuery({ queryKey: ["software", "result", id, ts], queryFn: () => api.get<TestResult & { ts: number }>(`/api/software/${id}/result`), enabled: ts !== undefined, staleTime: Infinity, placeholderData: (old, q) => (q?.queryKey[2] === id ? old : undefined) });

export interface SourceFile {
  path: string;
  code: string;
  lines: number;
  editable: boolean;
  changed: number;
}
export const useSource = (path: string) => useQuery({ queryKey: ["software", "source", path], queryFn: () => api.get<SourceFile>(`/api/software/source?path=${encodeURIComponent(path)}`), staleTime: 5000 });

export type Status = "running" | "queued" | "ok" | "fail" | "stale" | "none";

export function statusOf(id: string, s: SoftState | undefined): Status {
  if (s?.running?.module === id && !s.running.draft) return "running";
  if (s?.queue.includes(id)) return "queued";
  const r = s?.results[id];
  return !r ? "none" : !r.ok ? "fail" : r.stale ? "stale" : "ok";
}

// ------------------------------------------------------------------ taslaklar

interface Draft {
  code: string;
  /** Taslak başlarken dosyanın değişme zamanı: dosya sonradan değişirse uyarılır */
  base: number;
}
interface Drafts {
  files: Record<string, Draft>;
  put: (path: string, draft: Draft | null) => void;
}
/** Kaynak dosyada yapılan denemelik değişiklikler. Yalnız bu tarayıcıda durur, projeye yazılmaz. */
export const useDrafts = create<Drafts>()(
  persist(
    (set) => ({
      files: {},
      put: (path, draft) =>
        set((s) => {
          const files = { ...s.files };
          if (draft) files[path] = draft;
          else delete files[path];
          return { files };
        }),
    }),
    { name: "igdir-taslaklar" },
  ),
);

export type DraftEvent = { t: "step"; text: string } | { t: "result"; module: string; result: TestResult };

/** Sekme kapanırken süren işi durdurur */
export function useAbortOnLeave(stop: () => void) {
  useEffect(() => stop, []); // eslint-disable-line react-hooks/exhaustive-deps
}
