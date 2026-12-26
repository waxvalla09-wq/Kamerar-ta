/**
 * Web sürümünün işçisi. Aynı dosya dört görevde çalışır:
 *
 *   sunucu     FastAPI uygulaması, canlı döngü ve veritabanı (`server.ts`)
 *   yardimci   ağır istekler: görüntü algılama, belgeler, baskı dosyaları
 *   is         tek tek hesaplar: MERAK-5 kararı, karşılaştırma görevleri
 *   surec      betikler ve modül denemeleri, iş bitince kapatılır
 *
 * İlk ileti görevi belirler. Son üçünü sunucunun işçisi açar (`child.ts`).
 */
import { child } from "./child";
import { server } from "./server";
import type { ToChild, ToServer } from "./protocol";

let handle: ((m: never) => void) | null = null;

self.onmessage = (e: MessageEvent<ToServer | ToChild>) => {
  handle ??= (e.data.t === "basla" ? child() : server()) as (m: never) => void;
  handle(e.data as never);
};
