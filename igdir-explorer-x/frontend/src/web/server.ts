/** Sunucunun işçisi: FastAPI uygulamasını açar, istekleri ona ya da yardımcıya iletir, öteki işçileri yönetir. */
import type { PyBuffer, PyCallable, PyProxy } from "pyodide/ffi";
import { Disk } from "./disk";
import { unseal } from "./files";
import type { Ask, FileList, FromChild, FromServer, Identity, Need, Role, ToChild, ToServer } from "./protocol";
import { bytesOf, Python } from "./python";

const say = (m: FromServer, move: Transferable[] = []) => (self as unknown as Worker).postMessage(m, move);
const text = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Ağır istekler ve gerektirdikleri paketler. Öteki istekleri sunucu kendisi yanıtlar */
const HEAVY: [RegExp, Need[]][] = [
  [/^\/api\/vision\//, ["goruntu", "ek"]],
  [/^\/api\/prints(\/|$|\?)/, ["geometri"]],
  [/^\/api\/documents\/(?!identity)/, ["pdf", "geometri", "ek"]],
  [/^\/api\/missions\/[^/]+\/report/, ["pdf", "geometri", "ek"]],
];
/** Modül denemelerinin gerektirdiği ek paketler */
const CHECKS: Record<string, Need[]> = { opencv: ["goruntu", "ek"], kamera: ["goruntu", "ek"], sensor: ["goruntu", "ek"] };
/** Sunucunun kullandığı kitaplıklar. Parola yazılırken yüklenir, girişten sonraki bekleyişi kısaltır */
const LIBRARIES = "import numpy, scipy.ndimage, scipy.sparse.csgraph, sqlite3, fastapi, fastapi.staticfiles, starlette.middleware.gzip";
const IDLE_HELPER_MS = 5 * 60_000;
const IDLE_JOB_MS = 90_000;

export function server() {
  let list: FileList;
  let python: Promise<Python>;
  let files: Identity["files"];
  let key = "";
  let code: Uint8Array<ArrayBuffer>;
  let app: PyProxy;
  let disk: Disk;
  let mobile = false;
  const cores = navigator.hardwareConcurrency || 2;
  const memory = (navigator as { deviceMemory?: number }).deviceMemory ?? 4;

  let extra: Promise<Uint8Array<ArrayBuffer>> | null = null;
  const extraFor = async (needs: Need[]) => {
    if (!needs.includes("ek")) return null;
    extra ??= unseal(files.ek.url, "ek", key);
    extra.catch(() => (extra = null));
    return (await extra).slice();
  };

  // ---------------------------------------------------------------- öteki işçiler

  class Child {
    readonly worker: Worker;
    readonly ready: Promise<void>;
    have = new Set<Need>();
    private wait!: { done: () => void; fail: (e: Error) => void };

    constructor(
      readonly role: Role,
      needs: Need[],
      private readonly hear: (m: FromChild) => void,
      private readonly died: (why: string) => void,
      progress?: (done: number, total: number) => void,
    ) {
      this.worker = new Worker(self.location.href, { type: "module", name: role });
      this.worker.onmessage = (e: MessageEvent<FromChild>) => {
        const m = e.data;
        if (m.t === "hazir") {
          this.have = new Set(m.needs);
          this.wait.done();
        } else if (m.t === "olmadi") {
          console.debug(role, m.detail);
          this.wait.fail(new Error(m.text));
        } else if (m.t === "ilerleme") progress?.(m.done, m.total);
        else this.hear(m);
      };
      this.worker.onerror = (e) => {
        e.preventDefault();
        this.wait.fail(new Error(e.message || "İşçi kapandı."));
        this.died(e.message || "İşçi kapandı.");
      };
      this.ready = this.turn(async () => this.post({ t: "basla", role, list, code: code.slice(), needs, extra: await extraFor(needs) }));
      this.ready.catch(() => undefined);
    }

    post = (m: ToChild, move: Transferable[] = []) => this.worker.postMessage(m, move);

    private turn(begin: () => Promise<void>): Promise<void> {
      return new Promise((done, fail) => {
        this.wait = { done, fail };
        begin().catch(fail);
      });
    }

    /** Eksik paketleri yükletir. */
    need(needs: Need[]): Promise<void> {
      const missing = needs.filter((n) => !this.have.has(n));
      return missing.length ? this.turn(async () => this.post({ t: "gerek", needs: missing, extra: await extraFor(missing) })) : Promise.resolve();
    }

    stop = () => this.worker.terminate();
  }

  const helper = {
    child: null as Child | null,
    /** Paket yükleme sırası */
    turn: Promise.resolve() as Promise<void>,
    sent: -1,
    open: new Set<number>(),
    timer: 0 as unknown as ReturnType<typeof setTimeout>,

    async ask(m: Ask, needs: Need[]) {
      clearTimeout(this.timer);
      this.open.add(m.id);
      try {
        await (this.turn = this.turn.catch(() => undefined).then(() => this.prepare(needs)));
        if (!this.open.has(m.id)) return; // beklerken vazgeçildi
        const mission = /^\/api\/missions\/([^/]+)\/report/.exec(m.url)?.[1];
        const db = app.db as PyProxy;
        const version = db.version as number;
        const image = version === this.sent ? null : bytesOf(db.image() as PyBuffer);
        this.sent = version;
        this.child!.post({ ...m, image, mission: mission ? (app.running(decodeURIComponent(mission)) as string) : "" }, [...(m.body ? [m.body] : []), ...(image ? [image.buffer] : [])]);
      } catch (e) {
        this.close();
        refuse(m.id, 503, `Bu bölümün hesaplayıcısı açılamadı. ${text(e)}`);
        this.done(m.id);
      }
    },

    async prepare(needs: Need[]) {
      const missing = needs.filter((n) => !this.child?.have.has(n));
      if (this.child && !missing.length) return;
      say({ t: "yardimci", state: "yukleniyor", needs: missing });
      try {
        if (this.child) await this.child.need(needs);
        else {
          this.sent = -1;
          this.child = new Child("yardimci", needs, (r) => this.hear(r), () => this.fail(), (done, total) => say({ t: "ilerleme", who: "yardimci", done, total }));
          await this.child.ready;
        }
      } finally {
        say({ t: "yardimci", state: "hazir", needs: [] });
      }
    },

    hear(m: FromChild) {
      if (m.t === "yazdi") {
        app.replay(m.writes);
        return;
      }
      if (m.t !== "bas" && m.t !== "parca" && m.t !== "son") return;
      if (this.open.has(m.id)) say(m, m.t === "parca" ? [m.data.buffer] : []);
      if (m.t === "son") this.done(m.id);
    },

    abort(id: number) {
      this.child?.post({ t: "birak", id });
      this.done(id);
    },

    done(id: number) {
      this.open.delete(id);
      clearTimeout(this.timer);
      if (!this.open.size) this.timer = setTimeout(() => this.close(), IDLE_HELPER_MS);
    },

    fail() {
      for (const id of this.open) refuse(id, 503, "Bu bölümün hesaplayıcısı kapandı. Cihazın belleği yetmemiş olabilir, yeniden deneyin.");
      this.open.clear();
      this.close();
    },

    close() {
      this.child?.stop();
      this.child = null;
    },
  };

  /** Hesap işçileri: kendisi boş olan ilk işçiye verilir. */
  const jobs = {
    workers: [] as { child: Child; ready: boolean; busy: number | null; timer?: ReturnType<typeof setTimeout> }[],
    queue: [] as { id: number; call: Uint8Array<ArrayBuffer> }[],
    broken: false,
    most: () => (memory < 4 ? 1 : mobile ? 2 : Math.max(1, Math.min(4, cores - 2))),

    /** Karar bekletilemez: boş işçi yoksa sunucu kendisi hesaplar, sonraki karar için işçi açılır. */
    free(kind: string) {
      if (this.broken) return false;
      if (kind === "sira") return true;
      if (memory < 4) return false;
      if (!this.workers.length) this.grow();
      return !this.queue.length && this.workers.some((w) => w.ready && w.busy === null);
    },

    send(id: number, call: Uint8Array<ArrayBuffer>) {
      this.queue.push({ id, call });
      const idle = this.workers.filter((w) => w.busy === null).length;
      if (idle < this.queue.length && this.workers.length < this.most()) this.grow();
      this.pump();
    },

    grow() {
      const w: (typeof this.workers)[number] = {
        ready: false,
        busy: null,
        child: new Child(
          "is",
          [],
          (m) => {
            if (m.t !== "sonuc") return;
            w.busy = null;
            app.jobs.done(m.id, m.answer);
            this.pump();
          },
          () => this.drop(w),
        ),
      };
      this.workers.push(w);
      w.child.ready.then(
        () => {
          w.ready = true;
          this.pump();
        },
        () => {
          this.broken = !this.workers.some((o) => o.ready);
          this.drop(w);
        },
      );
    },

    pump() {
      for (const w of this.workers) {
        if (!w.ready || w.busy !== null) continue;
        clearTimeout(w.timer);
        const next = this.queue.shift();
        if (next) {
          w.busy = next.id;
          w.child.post({ t: "is", id: next.id, call: next.call }, [next.call.buffer]);
        } else w.timer = setTimeout(() => this.drop(w), IDLE_JOB_MS);
      }
    },

    /** İşçi kapandı. Yarım kalan ve sırada bekleyen işleri kimse alamıyorsa sunucu yapar. */
    drop(w: (typeof this.workers)[number]) {
      if (!this.workers.includes(w)) return;
      w.child.stop();
      this.workers.splice(this.workers.indexOf(w), 1);
      // Python'da undefined None olur, null olmaz
      if (w.busy !== null) app.jobs.done(w.busy, undefined);
      if (!this.workers.length) for (const q of this.queue.splice(0)) app.jobs.done(q.id, undefined);
    },
  };

  /** Alt süreç: iş bitince ya da durdurulunca işçi kapatılır. */
  function spawn(job: string, onLine: PyCallable, onExit: PyCallable) {
    const { args, stdin } = JSON.parse(job) as { args: string[]; stdin: string };
    const script = args[0] === "-m" ? "" : (JSON.parse(stdin).code as string);
    const needs: Need[] = args[0] === "-m" ? (CHECKS[args[2]] ?? []) : [...(/\bcv2\b/.test(script) ? (["goruntu"] as const) : []), ...(/\bscipy\b/.test(script) ? (["scipy"] as const) : [])];
    const line = onLine.copy() as PyCallable;
    const exit = onExit.copy() as PyCallable;
    let over = false;
    const finish = (code: number, trouble: string, tell = true) => {
      if (over) return;
      over = true;
      child.stop();
      if (tell) exit(code, trouble);
      line.destroy();
      exit.destroy();
    };
    const child = new Child(
      "surec",
      needs,
      (m) => {
        if (over) return;
        if (m.t === "satir") line(m.text);
        else if (m.t === "cikis") finish(m.code, m.trouble);
      },
      (why) => finish(1, why),
    );
    child.ready.then(
      () => child.post({ t: "calistir", job }),
      (e) => finish(1, text(e)),
    );
    return { kill: () => finish(-9, "", false) };
  }

  // ---------------------------------------------------------------- Python'un çağırdıkları

  const link = {
    head: (id: number, status: number, headers: string) => say({ t: "bas", id, status, headers: JSON.parse(headers) }),
    chunk: (id: number, data: PyBuffer) => {
      const out = bytesOf(data);
      say({ t: "parca", id, data: out }, [out.buffer]);
    },
    end: (id: number) => say({ t: "son", id }),
    text: (id: number, t: string) => say({ t: "ileti", id, text: t }),
    closed: (id: number, code: number) => say({ t: "koptu", id, code }),
    keep: (row: string) => disk.append(row),
    store: (data: PyBuffer) => disk.replace(bytesOf(data)),
    flush: () => disk.flush(),
    free: (kind: string) => jobs.free(kind),
    send: (id: number, _kind: string, call: PyBuffer) => jobs.send(id, bytesOf(call)),
    spawn,
  };

  function refuse(id: number, status: number, message: string) {
    say({ t: "bas", id, status, headers: [["content-type", "application/json"]] });
    say({ t: "parca", id, data: new TextEncoder().encode(JSON.stringify({ detail: { code: "helper", message } })) });
    say({ t: "son", id });
  }

  // ---------------------------------------------------------------- açılış

  async function open(m: Extract<ToServer, { t: "ac" }>) {
    files = m.files;
    key = m.key;
    mobile = !!m.device.mobile;
    const [main, p] = await Promise.all([
      unseal(files.sunucu.url, "sunucu", key),
      python.then((p) => {
        say({ t: "asama", phase: "kod" });
        return p;
      }),
    ]);
    code = main;
    p.unpack(code);
    const Server = p.py.runPython("from igdir.web import app; app.prepare(); app.Server");
    say({ t: "asama", phase: "baslat" });
    disk = new Disk(
      m.owner,
      () => say({ t: "devredildi" }),
      (e) => {
        say({ t: "yazilamadi", text: e === null ? "" : text(e) });
        if (e !== null) (app?.db as PyProxy | undefined)?.retry();
      },
    );
    const { copy, log } = await disk.claim();
    app = Server(link);
    await app.start(copy ?? undefined, `[${log.join(",")}]`, JSON.stringify(m.admission), JSON.stringify(m.device));
    say({ t: "acildi" });
  }

  return (m: ToServer) => {
    switch (m.t) {
      case "hazirla":
        list = m.list;
        python = Python.start("sunucu", list, (done, total) => say({ t: "ilerleme", who: "sunucu", done, total })).then((p) => {
          p.fatal((e) => say({ t: "olmadi", text: "Platformun sunucusu durdu.", detail: text(e) }));
          p.py.runPython(LIBRARIES);
          return p;
        });
        python.then(
          () => say({ t: "asama", phase: "paket" }),
          (e) => say({ t: "olmadi", text: "Python yüklenemedi.", detail: text(e) }),
        );
        return;
      case "ac":
        void open(m).catch((e) => say({ t: "olmadi", text: "Sunucu açılamadı.", detail: text(e) }));
        return;
      case "oturum":
        app.admit(JSON.stringify(m.admission));
        say({ t: "tamam", id: m.id });
        return;
      case "parola":
        void app.password_changed();
        return;
      case "gozlem":
        app?.observe(JSON.stringify(m.device));
        return;
      case "kapat":
        void disk.flush().then(() => say({ t: "tamam", id: m.id }));
        return;
      case "istek": {
        const needs = HEAVY.find(([path]) => path.test(m.url))?.[1];
        // Oturumu geçersiz isteği sunucu kendisi reddeder
        if (needs && app.allowed(m.method !== "GET")) void helper.ask(m, needs);
        else app.host.request(m.id, m.method, m.url, JSON.stringify(m.headers), m.body ? new Uint8Array(m.body) : undefined);
        return;
      }
      case "birak":
        if (helper.open.has(m.id)) helper.abort(m.id);
        else app.host.abort(m.id);
        return;
      case "soket":
        app.host.connect(m.id, m.url);
        return;
      case "yaz":
        app.host.write(m.id, m.text);
    }
  };
}
