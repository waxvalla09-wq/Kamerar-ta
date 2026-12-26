/** Yardımcı, hesap ve süreç işçilerinin içi. */
import type { PyBuffer, PyProxy } from "pyodide/ffi";
import type { FromChild, ToChild } from "./protocol";
import { bytesOf, Python } from "./python";

const say = (m: FromChild, move: Transferable[] = []) => (self as unknown as Worker).postMessage(m, move);
const text = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Kullanıcının yazdığı kodun ulaşmaması gerekenler: ağ, sitenin deposu, öteki sekmeler, yeni işçiler */
const CLOSED = ["fetch", "XMLHttpRequest", "WebSocket", "WebSocketStream", "WebTransport", "EventSource", "RTCPeerConnection", "importScripts", "indexedDB", "caches", "cookieStore", "BroadcastChannel", "Worker", "SharedWorker"];
const CLOSED_NAVIGATOR = ["storage", "locks", "serviceWorker", "sendBeacon"];

/** Betikler başlamadan önce bir kez çağrılır, geri alınamaz. İşçi iş bitince kapatılır. */
function seal() {
  const drop = (from: object, names: string[]) => {
    for (let at: object | null = from; at; at = Object.getPrototypeOf(at)) for (const n of names) if (Object.hasOwn(at, n)) Reflect.deleteProperty(at, n);
  };
  drop(self, CLOSED);
  drop(navigator, CLOSED_NAVIGATOR);
}

export function child() {
  let python: Python;
  let ready: Promise<void> = Promise.resolve();
  let helper: PyProxy | null = null;

  /** Yanıtı doğrudan gönderir. Yapılan kayıtlar yanıttan önce gider, sayfa yeni durumu hemen sorabilir. */
  const link = {
    head: (id: number, status: number, headers: string) => {
      const writes = helper!.take() as string;
      if (writes !== "[]") say({ t: "yazdi", writes });
      say({ t: "bas", id, status, headers: JSON.parse(headers) });
    },
    chunk: (id: number, data: PyBuffer) => {
      const out = bytesOf(data);
      say({ t: "parca", id, data: out }, [out.buffer]);
    },
    end: (id: number) => say({ t: "son", id }),
  };

  const start = {
    yardimci: () => {
      helper = python.py.runPython("from igdir.web import app; app.prepare(); app.Helper")(link);
      helper!.start();
    },
    is: () => void python.py.runPython("import igdir.web.jobs"),
    surec: () => {
      Object.assign(self, { igdirPause: (ms: number) => new Promise((r) => setTimeout(r, ms)) });
      python.py.runPython("from igdir.web import app, process; app.prepare(); process.ready()");
    },
    sunucu: () => undefined,
  };

  return (m: ToChild) => {
    // Paket yüklenirken gelen iş sırasını bekler
    ready = ready.then(async () => {
      switch (m.t) {
        case "basla":
          try {
            python = await Python.start(m.role, m.list, (done, total) => say({ t: "ilerleme", done, total }), m.needs);
            python.unpack(m.code);
            await python.need(m.needs, m.extra);
            start[m.role]();
            say({ t: "hazir", needs: [...python.have] });
          } catch (e) {
            say({ t: "olmadi", text: "Hesaplayıcı açılamadı.", detail: text(e) });
          }
          return;
        case "gerek":
          try {
            await python.need(m.needs, m.extra);
            say({ t: "hazir", needs: [...python.have] });
          } catch (e) {
            say({ t: "olmadi", text: "Gerekli paket yüklenemedi.", detail: text(e) });
          }
          return;
        case "istek":
          helper!.load(m.image ?? undefined, m.mission);
          helper!.host.request(m.id, m.method, m.url, JSON.stringify(m.headers), m.body ? new Uint8Array(m.body) : undefined);
          return;
        case "birak":
          helper?.host.abort(m.id);
          return;
        case "is": {
          const answer = bytesOf(python.py.pyimport("igdir.web.jobs").perform(m.call) as PyBuffer);
          say({ t: "sonuc", id: m.id, answer }, [answer.buffer]);
          return;
        }
        case "calistir":
          seal();
          try {
            const code = await python.py.pyimport("igdir.web.process").run.callPromising(m.job, (line: string) => say({ t: "satir", text: line }));
            say({ t: "cikis", code: Number(code), trouble: "" });
          } catch (e) {
            say({ t: "cikis", code: 1, trouble: text(e) });
          }
      }
    });
  };
}
