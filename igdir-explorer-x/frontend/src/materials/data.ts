import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";
import { api } from "@/lib/api";
import { fmt } from "@/lib/format";
import { toast, type Tone, useAction } from "@/ui/surface";

export type TierId = "ekonomik" | "orta" | "gelismis";
export type Source = "dogrulandi" | "manuel" | "arama" | "kur" | "uretim";
export type Stock = "var" | "yok" | "celiskili" | "bilinmiyor" | "uretim";
export type CheckStatus = "ok" | "warn" | "fail" | "unknown";

export interface Offer {
  id: string;
  seller: string;
  url: string;
  price: number | null;
  usd?: number;
  stock: Stock;
  note?: string;
}
export interface Product {
  id: string;
  name: string;
  brand: string;
  model: string;
  specs: [string, string][];
  units?: number;
  source?: { label: string; url: string };
  note?: string;
  caution?: string;
  /** Satın alınmaz, projede üretilir */
  make?: string;
  offers: Offer[];
}
export interface Item {
  id: string;
  category: string;
  name: string;
  where: string;
  why: string;
  unit: string;
  step: string;
  parts: string[];
  critical: boolean;
  options: Product[];
}
export interface Catalog {
  checked_at: string;
  method: string;
  sellers: Record<string, { name: string; home: string }>;
  categories: { id: string; name: string; summary: string }[];
  tiers: Record<TierId, { name: string; summary: string; picks: Record<string, { option: string; qty: number } | null> }>;
  items: Item[];
}
export interface Line {
  item: string;
  included: boolean;
  option: string;
  offer: string;
  qty: number;
  auto_qty: number;
  changed: boolean;
  made: boolean;
  unit_price: number | null;
  source: Source | null;
  at: number | null;
  stock: Stock;
  stock_checked: boolean;
  total: number | null;
}
export interface PriceInfo {
  value: number | null;
  source: Source | null;
  at: number | null;
  stock: Stock;
  stock_checked: boolean;
  checked_at?: number;
  error?: string | null;
  page_title?: string | null;
}
export interface Check {
  id: string;
  title: string;
  status: CheckStatus;
  detail: string;
  items: string[];
  need: string;
  have: string;
}
export interface Purchase {
  status: "bekliyor" | "siparis" | "geldi";
  note: string;
  paid: number | null;
  updated_at: number;
}
export interface MaterialsState {
  tier: TierId;
  prefs: { tier: TierId; budget: number | null; usd_rate: number | null };
  lines: Line[];
  totals: { total: number; by_source: Record<string, number>; by_category: Record<string, number>; count: number; missing: string[]; out_of_stock: string[] };
  tiers: Record<TierId, { total: number; count: number; missing: string[]; out_of_stock: string[]; by_source: Record<string, number>; changed: number; checks: Record<CheckStatus, number> }>;
  checks: Check[];
  check_counts: Record<CheckStatus, number>;
  prices: Record<string, PriceInfo>;
  purchases: Record<string, Purchase>;
  spent: number;
  photos: Record<string, { seller: string; at: number }>;
  snapshot_at: string;
  last_check_at: number | null;
  last_verified_at: number | null;
}
export interface CheckJob {
  running: boolean;
  total: number;
  done: number;
  ok: number;
  failed: number;
  finished_at: number | null;
  errors: Record<string, string>;
  enabled: boolean;
}

export const useCatalog = () => useQuery({ queryKey: ["catalog"], queryFn: ({ signal }) => api.get<Catalog>("/api/materials/catalog", signal), staleTime: Infinity });
export const useMaterials = () => useQuery({ queryKey: ["materials"], queryFn: ({ signal }) => api.get<MaterialsState>("/api/materials", signal), placeholderData: keepPreviousData });

/** Seçim değişiklikleri: her uç güncel durumun tamamını döndürür */
export function useEdit(tier: TierId) {
  const client = useQueryClient();
  const put = (s: MaterialsState) => client.setQueryData(["materials"], s);
  const [run, busy] = useAction(async (work: () => Promise<MaterialsState>) => put(await work()));
  return useMemo(
    () => ({
      busy,
      line: (item: string, change: { included?: boolean; option?: string; offer?: string | null; qty?: number | null }) => run(() => api.put<MaterialsState>(`/api/materials/lines/${item}`, { tier, ...change })),
      reset: (item?: string) => run(() => api.del<MaterialsState>(`/api/materials/lines?tier=${tier}${item ? `&item=${item}` : ""}`)),
      prefs: (change: Partial<MaterialsState["prefs"]>) => run(() => api.put<MaterialsState>("/api/materials/prefs", change)),
      price: (key: string, price: number | null) => run(() => api.put<MaterialsState>(`/api/materials/prices/${encodeURIComponent(key)}`, { price })),
      purchase: (item: string, p: Pick<Purchase, "status" | "note" | "paid">) => run(() => api.put<MaterialsState>(`/api/materials/purchases/${item}`, p)),
    }),
    [busy, run, tier],
  );
}
export type Edit = ReturnType<typeof useEdit>;
export const TIERS: TierId[] = ["ekonomik", "orta", "gelismis"];

/** Fiyat doğrulama işi. Sürerken saniyede bir izlenir, bitince liste yenilenir. */
export function useCheckJob() {
  const client = useQueryClient();
  const q = useQuery({ queryKey: ["price-check"], queryFn: ({ signal }) => api.get<CheckJob>("/api/materials/check", signal), refetchInterval: (s) => (s.state.data?.running ? 1000 : false) });
  const running = q.data?.running;
  const done = q.data?.done;
  useEffect(() => {
    if (done) void client.invalidateQueries({ queryKey: ["materials"] });
  }, [running, done, client]);
  const [start, busy] = useAction(async (body: { scope: "liste" | "saticilar" | "kalem"; tier?: TierId; item?: string }) => {
    const job = await api.post<CheckJob>("/api/materials/check", body);
    client.setQueryData(["price-check"], job);
    if (!job.total) toast("Doğrulanacak satıcı bağlantısı yok.", "info");
  });
  return { job: q.data, start, busy };
}

export const lira = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${fmt(v, v % 1 && v < 10000 ? 2 : 0)} TL`);

export const SOURCE: Record<Source, { label: string; short: string; tone: Tone }> = {
  dogrulandi: { label: "Satıcı sayfasında doğrulandı", short: "doğrulandı", tone: "good" },
  manuel: { label: "Elle girildi", short: "elle girildi", tone: "ice" },
  arama: { label: "Fiyatı doğrulanamadı", short: "fiyatı doğrulanamadı", tone: "amber" },
  kur: { label: "Fiyatı doğrulanamadı, kurla çevrildi", short: "kurla çevrildi, doğrulanamadı", tone: "amber" },
  uretim: { label: "Kendi üretiminiz", short: "kendi üretiminiz", tone: "mute" },
};
export const STOCK: Record<Stock, { label: string; tone: Tone }> = {
  var: { label: "Stokta", tone: "good" },
  yok: { label: "Tükendi", tone: "alert" },
  celiskili: { label: "Stok bilgisi çelişkili", tone: "amber" },
  bilinmiyor: { label: "Stok bilinmiyor", tone: "mute" },
  uretim: { label: "Kendi üretiminiz", tone: "mute" },
};
/** Doğrulanmamış "stokta" bilgisi hiçbir zaman kesin gösterilmez */
export const stockText = (stock: Stock, checked: boolean) => (stock === "var" && !checked ? { label: "Arama kaydında stokta", tone: "mute" as Tone } : STOCK[stock]);

export const CHECK: Record<CheckStatus, { label: string; text: string; order: number }> = {
  fail: { label: "Uygun değil", text: "text-alert", order: 0 },
  unknown: { label: "Belge yok", text: "text-ice", order: 1 },
  warn: { label: "Dikkat", text: "text-amber", order: 2 },
  ok: { label: "Uygun", text: "text-good", order: 3 },
};
