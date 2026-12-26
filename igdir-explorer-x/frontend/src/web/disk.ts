/** Tarayıcının deposu (IndexedDB): veritabanının kopyası, ondan sonraki değişiklikler ve oturumun bilgisi. */

const NAME = "igdir";
const COPY = "kopya";
const LOG = "degisiklik";
const DOOR = "giris";

let base: Promise<IDBDatabase> | null = null;

function open(): Promise<IDBDatabase> {
  base ??= new Promise((done, fail) => {
    const ask = indexedDB.open(NAME, 1);
    ask.onupgradeneeded = () => {
      ask.result.createObjectStore(COPY);
      ask.result.createObjectStore(LOG, { autoIncrement: true });
      ask.result.createObjectStore(DOOR);
    };
    ask.onsuccess = () => {
      // Kullanıcı site verisini silerse bağlantı kapanır, sonraki işlem yeniden açar
      ask.result.onclose = () => (base = null);
      done(ask.result);
    };
    ask.onerror = () => {
      base = null;
      fail(ask.error);
    };
  });
  return base;
}

const value = <T>(ask: IDBRequest<T>) => new Promise<T>((done, fail) => ((ask.onsuccess = () => done(ask.result)), (ask.onerror = () => fail(ask.error))));
const end = (tx: IDBTransaction) => new Promise<void>((done, fail) => ((tx.oncomplete = () => done()), (tx.onabort = tx.onerror = () => fail(tx.error ?? new DOMException("İşlem iptal edildi.", "AbortError")))));

/** Girişle ilgili küçük kayıtlar */
export const door = {
  read: async <T>(key: string) => (await value((await open()).transaction(DOOR).objectStore(DOOR).get(key))) as T | undefined,
  write: async (key: string, data: unknown) => {
    const tx = (await open()).transaction(DOOR, "readwrite");
    if (data === undefined) tx.objectStore(DOOR).delete(key);
    else tx.objectStore(DOOR).put(data, key);
    await end(tx);
  },
};

/**
 * Veritabanının kaydı. Aynı anda tek sekme yazabilir: her işlem önce sahibin değişip değişmediğine bakar.
 * Uyuyan bir sekme sonradan uyanırsa yeni sahibin kaydını bozamaz.
 */
export class Disk {
  private work: Promise<void> = Promise.resolve();
  /** Bir yazma başarısız oldu, veritabanının tamamı yazılana dek depo eksiktir */
  private gap = false;

  /** trouble: yazılamayınca hatayla, depo yeniden tamamlanınca null ile çağrılır */
  constructor(
    private readonly owner: string,
    private readonly lost: () => void,
    private readonly trouble: (e: unknown) => void,
  ) {}

  /** Sahipliği alır. Dönen: son kopya ve ondan sonraki değişiklikler */
  async claim(): Promise<{ copy: Uint8Array<ArrayBuffer> | null; log: string[] }> {
    const tx = (await open()).transaction([COPY, LOG], "readwrite");
    tx.objectStore(COPY).put(this.owner, "sahip");
    const [copy, log] = await Promise.all([value(tx.objectStore(COPY).get("db")), value(tx.objectStore(LOG).getAll())]);
    await end(tx);
    return { copy: copy ?? null, log };
  }

  append(row: string) {
    this.write([COPY, LOG], (tx) => tx.objectStore(LOG).add(row), "default");
  }

  replace(copy: Uint8Array<ArrayBuffer>) {
    this.write(
      [COPY, LOG],
      (tx) => {
        tx.objectStore(COPY).put(copy, "db");
        tx.objectStore(LOG).clear();
      },
      "strict",
    );
  }

  /** Başlamış bütün yazmalar bitince döner. true: depoda her şey var */
  flush = async () => (await this.work, !this.gap);

  private write(stores: string[], change: (tx: IDBTransaction) => void, durability: IDBTransactionDurability) {
    this.work = this.work.then(async () => {
      try {
        const tx = (await open()).transaction(stores, "readwrite", { durability });
        const done = end(tx);
        const owner = tx.objectStore(COPY).get("sahip");
        owner.onsuccess = () => {
          if (owner.result !== this.owner) {
            this.lost();
            return tx.abort();
          }
          change(tx);
          tx.commit(); // sekme hemen ardından kapansa da yazılır
        };
        await done;
        if (this.gap && durability === "strict") {
          this.gap = false;
          this.trouble(null);
        }
      } catch (e) {
        if ((e as DOMException)?.name === "AbortError") return;
        this.gap = true;
        this.trouble(e);
      }
    });
  }
}
