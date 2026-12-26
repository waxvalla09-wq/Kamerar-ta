/** Web sürümünde sunucunun durumu. Arayüz buradan okur, `boot.ts` yazar. */
import { create } from "zustand";
import type { Need, Phase } from "./protocol";

/** Açılışın aşamaları, sırayla */
export type Stage = "bekliyor" | Phase | "hazir" | "olmadi";

export interface BootState {
  stage: Stage;
  /** İnen ve inecek bayt */
  done: number;
  total: number;
  /** Parola doğrulandı, sunucunun açılması bekleniyor */
  signed: boolean;
  /** Sunucu açılamadı ya da çalışırken durdu */
  failure: string | null;
  /** Bir bölümün paketleri yükleniyor */
  helper: { needs: Need[]; done: number; total: number } | null;
  /** Kayıtlar tarayıcının deposuna yazılamıyor */
  unsaved: string | null;
}

export const CLOSED: BootState = { stage: "bekliyor", done: 0, total: 0, signed: false, failure: null, helper: null, unsaved: null };
export const useBoot = create<BootState>(() => CLOSED);
