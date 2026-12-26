/** İşçinin indirdiği dosyalar: paket ağından, olmazsa sitedeki kopyadan. Her dosyanın içeriği denetlenir. */
import type { FileList } from "./protocol";

const network = self.fetch.bind(self);
/** Bu süre hiç bayt gelmezse öteki adres denenir */
const STALL_MS = 12_000;
const hex = (b: ArrayBuffer) => Array.from(new Uint8Array(b), (v) => v.toString(16).padStart(2, "0")).join("");
const b64 = (sha: string) => btoa(String.fromCharCode(...sha.match(/../g)!.map((h) => parseInt(h, 16))));

export class Files {
  private readonly bytes = new Map<string, Promise<Uint8Array<ArrayBuffer>>>();
  private readonly got = new Map<string, number>();
  private readonly wanted = new Set<string>();
  private said = 0;
  /** Paket ağından en son bayt gelen an */
  private heard = 0;

  constructor(
    private readonly list: FileList,
    private readonly report: (done: number, total: number) => void,
  ) {
    // Pyodide kendi dosyalarını `fetch` ile ister, istekler buradan geçer
    self.fetch = (input, init) => this.answer(String(input instanceof Request ? input.url : input), input, init);
  }

  private info = (name: string) => this.list.files[name] ?? Object.values(this.list.full).find((f) => f.file === name);

  /** Dosyaları birlikte indirmeye başlar. Python açılırken ağ boş durmasın diye önceden çağrılır. */
  begin(names: string[]) {
    for (const n of names) this.wanted.add(n);
    for (const n of names) if (!n.endsWith(".wasm")) void this.get(n).catch(() => undefined);
  }

  get(name: string): Promise<Uint8Array<ArrayBuffer>> {
    let p = this.bytes.get(name);
    if (!p) {
      p = this.download(name);
      this.bytes.set(name, p);
      p.catch(() => this.bytes.delete(name));
    }
    return p;
  }

  /** Kullanılan dosyanın bellekteki kopyasını bırakır. */
  drop = (name: string) => this.bytes.delete(name);

  private async answer(url: string, input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
    const name = url.split("/").pop()!;
    const info = this.info(name);
    if (!info) return network(input, init);
    // Çekirdek inerken derlenir. Tarayıcı derlenmiş hâlini de saklar, bunun için yanıt olduğu gibi verilmelidir
    if (name.endsWith(".wasm")) return this.wasm(name, info.sha256);
    const data = await this.get(name);
    this.drop(name);
    return new Response(data);
  }

  private async wasm(name: string, sha256: string) {
    const init = { integrity: `sha256-${b64(sha256)}` };
    // Bütünlük denetimi yanıtı dosya bitene kadar bekletir. Ağın durup durmadığı öteki dosyalardan anlaşılır
    const began = performance.now();
    const stop = new AbortController();
    const watch = setInterval(() => performance.now() - Math.max(began, this.heard) > STALL_MS && stop.abort(), 500);
    const res = await network(this.list.cdn + name, { ...init, signal: stop.signal }).catch(() => null);
    clearInterval(watch);
    const out = res?.ok ? res : await network(this.list.dir + name, init);
    if (!out.ok) throw new Error(`${name} indirilemedi (${out.status}).`);
    this.count(name, this.info(name)!.size);
    return out;
  }

  private async download(name: string): Promise<Uint8Array<ArrayBuffer>> {
    const info = this.info(name)!;
    const home = this.list.files[name] ? [this.list.dir + name] : [];
    let last: unknown;
    for (const url of ("remote" in info ? info.remote : true) ? [this.list.cdn + name, ...home] : home) {
      try {
        const data = await this.read(url, name, info.size);
        if (hex(await crypto.subtle.digest("SHA-256", data)) !== info.sha256) throw new Error(`${name} beklenen dosya değil.`);
        return data;
      } catch (e) {
        last = e;
        this.count(name, 0);
      }
    }
    throw last;
  }

  private async read(url: string, name: string, size: number): Promise<Uint8Array<ArrayBuffer>> {
    const stop = new AbortController();
    let timer = setTimeout(() => stop.abort(), STALL_MS);
    try {
      const res = await network(url, { signal: stop.signal });
      if (!res.ok) throw new Error(`${name} indirilemedi (${res.status}).`);
      const out = new Uint8Array(size);
      let n = 0;
      for await (const part of chunks(res.body!)) {
        clearTimeout(timer);
        timer = setTimeout(() => stop.abort(), STALL_MS);
        if (url.startsWith(this.list.cdn)) this.heard = performance.now();
        if (n + part.length > size) throw new Error(`${name} beklenenden büyük.`);
        out.set(part, n);
        this.count(name, (n += part.length));
      }
      return out.subarray(0, n);
    } finally {
      clearTimeout(timer);
    }
  }

  private count(name: string, n: number) {
    this.got.set(name, n);
    const now = performance.now();
    let done = 0;
    let total = 0;
    for (const f of this.wanted) {
      const info = this.info(f)!;
      total += info.transfer;
      done += info.transfer * Math.min(1, (this.got.get(f) ?? 0) / info.size);
    }
    if (now - this.said > 120 || done >= total) {
      this.said = now;
      this.report(Math.round(done), total);
    }
  }
}

/** Safari akışları `for await` ile okutmaz. */
async function* chunks(body: ReadableStream<Uint8Array>) {
  const reader = body.getReader();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    yield value;
  }
}

/** Şifreli paketi indirir ve açar. Anahtar yanlışsa hata verir. */
export async function unseal(url: string, name: string, key: string): Promise<Uint8Array<ArrayBuffer>> {
  const res = await network(url);
  if (!res.ok) throw new Error(`Sunucu paketi indirilemedi (${res.status}).`);
  const data = new Uint8Array(await res.arrayBuffer());
  const raw = Uint8Array.from(atob(key), (c) => c.charCodeAt(0));
  const k = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["decrypt"]);
  try {
    return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv: data.subarray(0, 12), additionalData: new TextEncoder().encode(name) }, k, data.subarray(12)));
  } catch {
    throw new Error("Hesabın anahtarı bu sitenin paketine uymuyor. Yayın betiğini yeniden çalıştırın.");
  }
}
