import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useRef } from "react";
import { api } from "@/lib/api";
import type { Level, LiveSource } from "@/lib/types";

/** Web sürümünde tarayıcının bildirmediği ölçümler null'dır */
export interface SystemState {
  version: string;
  python: string;
  os: string;
  uptime_s: number;
  cpu: number | null;
  cpu_count: number | null;
  ram: number | null;
  ram_total_gb: number | null;
  process_mb: number | null;
  disk_free_gb: number | null;
  disk_total_gb: number | null;
  data_dir: string;
  db_mb: number;
  records: { missions: number; scripts: number; purchases: number; guide_notes: number };
  mode: "demo" | "live";
  clients: number;
  /** Simülasyon döngüsünün bir adımda kullandığı süre, adım aralığının yüzdesi */
  loop: number;
}
export interface Finding {
  id: string;
  level: Level;
  title: string;
  text: string;
  fix: string | null;
}
export interface Security {
  checks: Finding[];
  options: { name: string; value: string; text: string }[];
  /** Parola ortam değişkeninden yönetiliyor, buradan değiştirilemez */
  password_locked: boolean;
}
export interface OpenSession {
  id: string;
  created_at: number;
  last_seen: number;
  ip: string;
  agent: string;
  current: boolean;
}
export interface RoverLink {
  url: string;
  /** `.env` dosyasındaki adres */
  default: string;
  custom: boolean;
  connected: boolean;
  source: LiveSource | null;
  error: string | null;
}
export interface Probe {
  url: string;
  ok: boolean;
  ms: number | null;
  source: LiveSource | null;
  error: string | null;
}
export type AuditGroup = "hepsi" | "guvenlik" | "rover" | "yazilim";
export interface AuditRow {
  id: number;
  ts: number;
  event: string;
  detail: string;
  ip: string | null;
}

type Point = { t: number; cpu: number | null; ram: number | null; loop: number };
const KEEP = 91;

/** Sunucu ölçümleri ve son üç dakikanın eğilimi */
export function useSystem() {
  const trail = useRef<Point[]>([]);
  const q = useQuery({
    queryKey: ["system"],
    queryFn: async () => {
      const s = await api.get<SystemState>("/api/system");
      trail.current = [...trail.current, { t: performance.now() / 1000, cpu: s.cpu, ram: s.ram, loop: s.loop }].slice(-KEEP);
      return { ...s, trail: trail.current };
    },
    refetchInterval: 2000,
    staleTime: 0,
  });
  return q;
}

export const useSecurity = () => useQuery({ queryKey: ["system", "security"], queryFn: () => api.get<Security>("/api/system/security"), staleTime: 0 });
export const useSessions = () => useQuery({ queryKey: ["system", "sessions"], queryFn: () => api.get<OpenSession[]>("/api/auth/sessions"), refetchInterval: 15_000, staleTime: 0 });
export const useRover = () => useQuery({ queryKey: ["system", "rover"], queryFn: () => api.get<RoverLink>("/api/system/rover"), refetchInterval: 3000, staleTime: 0 });

const PAGE = 25;
export const useAudit = (group: AuditGroup) =>
  useInfiniteQuery({
    queryKey: ["system", "audit", group],
    initialPageParam: null as number | null,
    queryFn: ({ pageParam }) => api.get<AuditRow[]>(`/api/auth/audit?limit=${PAGE}${group === "hepsi" ? "" : `&group=${group}`}${pageParam ? `&before=${pageParam}` : ""}`),
    getNextPageParam: (last) => (last.length < PAGE ? null : last[last.length - 1].id),
    refetchInterval: 15_000,
    staleTime: 0,
  });
