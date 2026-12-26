import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { download } from "@/lib/download";
import { useAction } from "@/ui/surface";
import type { Block, DrawingBlock, ImageBlock, TableBlock } from "./types";

export interface Identity {
  team: string;
  school: string;
  advisor: string;
  event: string;
  members: { name: string; role: string }[];
}
export interface Entry {
  id: string;
  title: string;
  lead: string;
  file: string;
}
export interface Library {
  groups: { id: string; title: string; items: Entry[] }[];
  identity: Identity;
  /** Malzeme sayfasında seçili yapılandırma */
  tier: string;
}
export interface SlideData {
  layout: "cover" | "split" | "full";
  title: string;
  text: string;
  points: string[];
  stats: [string, string, string][];
  visual: ImageBlock | DrawingBlock | TableBlock | null;
  note: string;
}
export interface Doc {
  id: string;
  title: string;
  lead: string;
  stamp: string;
  facts: [string, string][];
  blocks: Block[];
  slides?: SlideData[];
}

export const useLibrary = () => useQuery({ queryKey: ["documents"], queryFn: () => api.get<Library>("/api/documents") });

/** `path`: belge ya da görev raporu ucu. Proje değişmiş olabilir, her açılışta yeniden istenir */
export const useDoc = (path: string) => useQuery({ queryKey: ["documents", path], queryFn: () => api.get<Doc>(path), staleTime: 0 });

/** Belge resminin adresi. Web sürümünde resimler sitenin kendisindedir */
export const figure = (src: string) => (__WEB__ ? src.replace("/api/documents/figures/", "/belge/") : src);

export const docPath = (id: string) => `/api/documents/${id}`;
export const reportPath = (mission: string) => `/api/missions/${mission}/report`;

/** PDF'i hazırlatır ve indirir */
export function usePdf() {
  return useAction(async (path: string, name: string) => download(await api.blob(`${path}.pdf`), name));
}

export function useIdentity() {
  const client = useQueryClient();
  return useAction(async (q: Identity) => {
    await api.put("/api/documents/identity", q);
    await client.invalidateQueries({ queryKey: ["documents"] });
  }, "Kapak bilgileri kaydedildi.");
}
