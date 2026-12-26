import type { QueryClient, QueryKey } from "@tanstack/react-query";

const queues = new Map<string, { tail: Promise<unknown>; waiting: number }>();

/** Aynı addaki istekleri birer birer, çağrıldıkları sırayla gönderir. Biri başarısız olsa da sonraki gider. */
export function inOrder<T>(name: string, send: () => Promise<T>): Promise<T> {
  const queue = queues.get(name) ?? { tail: Promise.resolve(), waiting: 0 };
  queues.set(name, queue);
  queue.waiting++;
  const mine = queue.tail.then(send).finally(() => queue.waiting--);
  queue.tail = mine.catch(() => undefined);
  return mine;
}

/**
 * Güncel durumun tamamını döndüren bir değişikliği gönderir ve yanıtı ekrana yansıtır.
 *
 * Aynı durumu değiştiren istekler sırayla gider ve yalnız sonuncunun yanıtı yazılır. Hepsi birden gönderilseydi
 * art arda yapılan iki değişiklikte geç gelen eski yanıt yenisinin yerine geçebilirdi.
 */
export async function change<T>(client: QueryClient, key: QueryKey, send: () => Promise<T>): Promise<void> {
  const name = JSON.stringify(key);
  const more = () => queues.get(name)!.waiting > 0;
  const query = { queryKey: key, exact: true };
  try {
    const next = await inOrder(name, send);
    if (more()) return;
    // Değişiklikten önce başlamış bir okuma da eski durumu geri getirebilir
    await client.cancelQueries(query);
    client.setQueryData(key, next);
  } catch (e) {
    // Öncekilerin yanıtı yazılmamış olabilir, durum sunucudan yeniden okunur
    if (!more()) void client.invalidateQueries(query);
    throw e;
  }
}
