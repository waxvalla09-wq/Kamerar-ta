/**
 * Web sürümünde sunucu sayfanın içindedir. Buradaki sınıf testlere asıl sürümdeki sunucuyla aynı yüzü verir:
 * `api` istekleri sayfadaki sunucuya iletir, `state` onun telemetrisini dinler. Böylece aynı testler iki sürümde de çalışır.
 */
import type { Browser, BrowserContext, Page } from "playwright/test";
import type { RoverState } from "../src/lib/types";
import { hosting } from "../web/hosting.mjs";
import { serve } from "../web/serve.mjs";
import { FakeGoogle } from "./google";

const OUT = `${import.meta.dirname}/../dist-web`;
/** Yayındaki gibi güvenli bir adres. İstekleri buradaki deneme sunucusu yanıtlar, ağa çıkılmaz */
const SITE = "https://igdir-deneme.web.app";

/** Sayfada, uygulamadan önce çalışır: sunucunun işçisini yakalar */
function spy() {
  const Real = window.Worker;
  const calls = new Map<number, { status: number; headers: [string, string][]; parts: Uint8Array[]; done: (r: unknown) => void }>();
  let last = 1e9;
  let server: Worker | null = null;
  window.Worker = class extends Real {
    constructor(url: string | URL, options?: WorkerOptions) {
      super(url, options);
      server = this;
      this.addEventListener("message", ({ data: m }) => {
        if (m.t === "acildi") this.postMessage({ t: "soket", id: -1e9, url: "/ws/telemetry" });
        if (m.t === "ileti" && m.id === -1e9 && m.text.startsWith('{"type":"state"')) void (window as never as { e2eHeard: (t: string) => void }).e2eHeard(m.text);
        const c = calls.get(m.id);
        if (!c) return;
        if (m.t === "bas") Object.assign(c, { status: m.status, headers: m.headers });
        if (m.t === "parca") c.parts.push(m.data);
        if (m.t === "son") {
          calls.delete(m.id);
          let raw = "";
          for (const p of c.parts) for (let i = 0; i < p.length; i += 32_768) raw += String.fromCharCode(...p.subarray(i, i + 32_768));
          c.done({ status: c.status, headers: Object.fromEntries(c.headers), body: btoa(raw) });
        }
      });
    }
  };
  Object.assign(window, {
    e2eSay: (m: unknown) => server!.dispatchEvent(new MessageEvent("message", { data: m })),
    e2eTell: (m: unknown) => server!.postMessage(m),
    e2eCall: (method: string, url: string, body: string | null) =>
      new Promise((done) => {
        const id = ++last;
        calls.set(id, { status: 0, headers: [], parts: [], done });
        const headers = [["x-requested-with", "igdir"], ...(body === null ? [] : [["content-type", "application/json"]])];
        server!.postMessage({ t: "istek", id, method, url, headers, body: body === null ? null : new TextEncoder().encode(body).buffer });
      }),
  });
}

/** Playwright'ın APIResponse'unun testlerde kullanılan bölümü */
class Answer {
  constructor(private readonly r: { status: number; headers: Record<string, string>; body: string }) {}
  status = () => this.r.status;
  ok = () => this.r.status >= 200 && this.r.status < 300;
  headers = () => this.r.headers;
  body = async () => Buffer.from(this.r.body, "base64");
  text = async () => (await this.body()).toString("utf8");
  json = async () => JSON.parse(await this.text());
}

export class Tab {
  page!: Page;
  context!: BrowserContext;
  readonly google = new FakeGoogle(process.env.IGDIR_E2E_KEY!);
  last: RoverState | null = null;
  url = "";
  private stop = () => {};

  static async open(browser: Browser, { secure = false, ...options }: Parameters<Browser["newContext"]>[0] & { secure?: boolean } = {}): Promise<Tab> {
    const tab = new Tab();
    const server = await serve(hosting(OUT));
    const local = `http://127.0.0.1:${(server.address() as { port: number }).port}`;
    tab.url = secure ? SITE : local;
    tab.stop = () => void server.close();
    tab.context = await browser.newContext({ baseURL: tab.url, locale: "tr-TR", ...options });
    if (secure)
      await tab.context.route(`${SITE}/**`, async (r) => {
        const res = await fetch(local + new URL(r.request().url()).pathname);
        await r.fulfill({ status: res.status, headers: Object.fromEntries(res.headers), body: Buffer.from(await res.arrayBuffer()) });
      });
    await tab.google.listen(tab.context);
    await tab.context.exposeFunction("e2eHeard", (text: string) => void (tab.last = JSON.parse(text).data));
    await tab.context.addInitScript(spy);
    tab.page = await tab.context.newPage();
    return tab;
  }

  async close() {
    await this.context.close();
    this.stop();
  }

  async login(password = this.google.password) {
    await this.page.goto(this.url);
    await this.page.getByLabel("Parola", { exact: true }).fill(password);
    await this.page.keyboard.press("Enter");
    await this.ready();
  }

  ready = (page = this.page) => page.getByRole("navigation", { name: "Bölümler" }).waitFor({ timeout: 60_000 });

  /** Sayfayı yenilemeden gider. Yenilenirse sunucu da baştan açılır, simülasyonun durumu silinir */
  async go(path: string) {
    const to = (p: string) =>
      this.page.evaluate((at) => {
        history.pushState(null, "", at);
        dispatchEvent(new PopStateEvent("popstate", { state: null }));
      }, p);
    await to(path.startsWith("/belgeler") ? "/sistem" : "/belgeler");
    await this.page.evaluate(() => new Promise(requestAnimationFrame));
    await to(path);
  }

  private call = async (method: string, path: string, body?: unknown) =>
    new Answer(await this.page.evaluate(([m, p, b]) => (window as never as { e2eCall: (...a: unknown[]) => Promise<never> }).e2eCall(m, p, b), [method, path, body === undefined ? null : JSON.stringify(body)] as const));
  api = {
    get: (p: string) => this.call("GET", p),
    delete: (p: string) => this.call("DELETE", p),
    post: (p: string, o: { data?: unknown } = {}) => this.call("POST", p, o.data),
    put: (p: string, o: { data?: unknown } = {}) => this.call("PUT", p, o.data),
  };
}
