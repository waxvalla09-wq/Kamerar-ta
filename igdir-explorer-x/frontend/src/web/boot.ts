/** Sayfanın sunucu işçisiyle konuşan yüzü: işçiyi açar, istekleri ve telemetri soketini ona iletir. */
import { create } from "zustand";
import type { Socket } from "@/lib/net";
import type { Admission, FileList, FromServer, Identity, Need, Phase, ToServer } from "./protocol";

/** Açılışın aşamaları, sırayla */
export type Stage = "bekliyor" | Phase | "hazir" | "olmadi";

interface BootState {
  stage: Stage;
  /** İnen ve inecek bayt */
  done: number;
  total: number;
  failure: { text: string; detail: string } | null;
  /** Yardımcı işçiye paket yükleniyor */
  helper: { needs: Need[]; done: number; total: number } | null;
  /** Kayıt depoya yazılamadı */
  unsaved: string | null;
}

export const useBoot = create<BootState>(() => ({ stage: "bekliyor", done: 0, total: 0, failure: null, helper: null, unsaved: null }));

let worker: Worker | null = null;
let ids = 0;
let lost: () => void = () => undefined;
let started: { done: () => void; fail: (e: Error) => void } | null = null;
const waits = new Map<number, () => void>();

interface Call {
  answer: (r: Response) => void;
  fail: (e: Error) => void;
  body?: ReadableStreamDefaultController<Uint8Array>;
}
const calls = new Map<number, Call>();
const sockets = new Map<number, Line>();
const post = (m: ToServer, move: Transferable[] = []) => worker?.postMessage(m, move);

/** Sekmenin veritabanındaki kimliği */
const OWNER = crypto.randomUUID();

function hear(m: FromServer) {
  switch (m.t) {
    case "ilerleme":
      if (m.who === "sunucu") useBoot.setState({ done: m.done, total: m.total });
      else useBoot.setState((s) => (s.helper ? { helper: { ...s.helper, done: m.done, total: m.total } } : {}));
      return;
    case "asama":
      useBoot.setState((s) => (s.stage === "hazir" ? {} : { stage: m.phase }));
      return;
    case "acildi":
      useBoot.setState({ stage: "hazir" });
      started?.done();
      return;
    case "olmadi":
      useBoot.setState({ stage: "olmadi", failure: { text: m.text, detail: m.detail } });
      started?.fail(new Error(m.text));
      return;
    case "tamam":
      waits.get(m.id)?.();
      waits.delete(m.id);
      return;
    case "bas": {
      const line = sockets.get(m.id);
      if (line) return line.opened();
      const call = calls.get(m.id);
      if (!call) return;
      const empty = m.status === 204 || m.status === 304;
      const body = empty ? null : new ReadableStream<Uint8Array>({ start: (c) => void (call.body = c), cancel: () => void (post({ t: "birak", id: m.id }), calls.delete(m.id)) });
      call.answer(new Response(body, { status: m.status, headers: m.headers }));
      return;
    }
    case "parca":
      calls.get(m.id)?.body?.enqueue(m.data);
      return;
    case "son":
      calls.get(m.id)?.body?.close();
      calls.delete(m.id);
      return;
    case "ileti":
      sockets.get(m.id)?.heard(m.text);
      return;
    case "koptu":
      sockets.get(m.id)?.ended(m.code);
      return;
    case "yardimci":
      useBoot.setState({ helper: m.state === "yukleniyor" ? { needs: m.needs, done: 0, total: 0 } : null });
      return;
    case "yazilamadi":
      useBoot.setState({ unsaved: m.text });
      return;
    case "devredildi":
      lost();
  }
}

/** Python'u ve paketleri yüklemeye başlar. Giriş ekranı açıkken çağrılır, parola yazılırken iş ilerler. */
export function prepare() {
  if (worker) return;
  useBoot.setState({ stage: "bekliyor", done: 0, total: 0, failure: null, helper: null, unsaved: null });
  const w = new Worker(new URL("./worker.ts", import.meta.url), { type: "module", name: "sunucu" });
  worker = w;
  w.onmessage = (e: MessageEvent<FromServer>) => worker === w && hear(e.data);
  w.onerror = (e) => worker === w && hear({ t: "olmadi", text: "Sunucunun işçisi açılamadı.", detail: e.message ?? "" });
  fetch("/py/liste.json")
    .then((r) => (r.ok ? (r.json() as Promise<FileList>) : Promise.reject(new Error(String(r.status)))))
    .then((list) => w.postMessage({ t: "hazirla", list } satisfies ToServer))
    .catch((e) => worker === w && hear({ t: "olmadi", text: "Dosya listesi alınamadı. İnternet bağlantısını denetleyin.", detail: String(e) }));
}

/** Sunucuyu açar. `gone`: başka bir sekme veritabanını devralınca çağrılır. */
export function open(files: Identity["files"], key: string, admission: Admission, device: Record<string, unknown>, gone: () => void): Promise<void> {
  lost = gone;
  prepare();
  return new Promise((done, fail) => {
    const { failure } = useBoot.getState();
    if (failure) return fail(new Error(failure.text));
    started = { done, fail };
    post({ t: "ac", files, key, admission, device, owner: OWNER });
  });
}

const ask = (make: (id: number) => ToServer) =>
  new Promise<void>((done) => {
    const id = ++ids;
    waits.set(id, done);
    post(make(id));
  });

/** Süresi dolan oturumdan sonra yeniden giriş: sunucu zaten açıktır. */
export const admit = (admission: Admission) => ask((id) => ({ t: "oturum", id, admission }));
export const passwordChanged = () => post({ t: "parola" });
export const observe = (device: Record<string, unknown>) => post({ t: "gozlem", device });
export const running = () => useBoot.getState().stage === "hazir";

/** Kayıtların yazılmasını bekler ve sunucuyu bellekten siler. */
export async function close() {
  if (running()) await Promise.race([ask((id) => ({ t: "kapat", id })), new Promise((r) => setTimeout(r, 3000))]);
  worker?.terminate();
  worker = null;
  for (const c of calls.values()) c.fail(new Error("Sunucu kapandı."));
  calls.clear();
  for (const s of [...sockets.values()]) s.ended(1006);
  useBoot.setState({ stage: "bekliyor" });
}

/** `fetch` ile aynı biçimde çalışır, istek işçideki sunucuya gider. */
export async function request(path: string, init: RequestInit): Promise<Response> {
  if (!running()) throw new TypeError("Sunucu açık değil.");
  const { signal } = init;
  const body = init.body == null ? null : await new Response(init.body).arrayBuffer();
  signal?.throwIfAborted();
  const id = ++ids;
  return new Promise((answer, fail) => {
    const stop = () => {
      const call = calls.get(id);
      if (!call) return;
      const why = new DOMException("İstek iptal edildi.", "AbortError");
      call.body?.error(why);
      calls.delete(id);
      post({ t: "birak", id });
      fail(why);
    };
    signal?.addEventListener("abort", stop, { once: true });
    calls.set(id, { answer, fail });
    post({ t: "istek", id, method: init.method ?? "GET", url: path, headers: [...new Headers(init.headers).entries()], body }, body ? [body] : []);
  });
}

/** Telemetri soketinin işçideki karşılığı. Kimlikleri eksidir, isteklerle karışmaz. */
class Line implements Socket {
  readyState = 0;
  onopen: Socket["onopen"] = null;
  onmessage: Socket["onmessage"] = null;
  onclose: Socket["onclose"] = null;
  private readonly id = -++ids;

  constructor(path: string) {
    if (!running()) {
      setTimeout(() => this.ended(1006), 0);
      return;
    }
    sockets.set(this.id, this);
    post({ t: "soket", id: this.id, url: path });
  }

  opened() {
    this.readyState = 1;
    this.onopen?.();
  }
  heard(data: string) {
    this.onmessage?.({ data });
  }
  ended(code: number) {
    if (this.readyState === 3) return;
    this.readyState = 3;
    sockets.delete(this.id);
    this.onclose?.({ code });
  }
  send(text: string) {
    if (this.readyState === 1) post({ t: "yaz", id: this.id, text });
  }
  close() {
    post({ t: "birak", id: this.id });
    this.ended(1000);
  }
}

export const socket = (path: string): Socket => new Line(path);
