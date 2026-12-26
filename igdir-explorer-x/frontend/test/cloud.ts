/**
 * Google'ın yönetim sunucularının denemelerde kullanılan taklidi. Yanıtların biçimi Google'ın yayımladığı
 * arayüz tanımlarına uyar (cloudresourcemanager, firebase, firebasehosting, identitytoolkit, serviceusage).
 */
import { createServer, type IncomingMessage, type Server } from "node:http";
import { gunzipSync } from "node:zlib";

interface Account {
  localId: string;
  email: string;
  password: string;
  customAttributes?: string;
  validSince?: string;
}
interface Site {
  appId?: string;
  versions: Map<string, { files: Record<string, string>; config: { headers?: unknown[]; rewrites?: unknown[] } | null }>;
  live: string | null;
}
export interface Project {
  labels: Record<string, string>;
  state: "ACTIVE" | "DELETE_REQUESTED";
  name: string;
  firebase: boolean;
  apps: { appId: string; displayName: string }[];
  sites: Map<string, Site>;
  signIn: boolean;
  permissions: Record<string, boolean>;
  accounts: Account[];
}
export const project = (o: Partial<Project> = {}): Project => ({ labels: {}, state: "ACTIVE", name: "", firebase: true, apps: [], sites: new Map(), signIn: false, permissions: {}, accounts: [], ...o });

/** İsteğin gövdesi: her adreste başka biçimdedir */
type Body = Record<string, any>;
type Handler = (method: string, id: string, p: Project, rest: string, body: Body, url: URL) => unknown;

class Refusal extends Error {
  constructor(readonly status: number, message: string, readonly reason = "") {
    super(message);
  }
}

export class FakeCloud {
  /** Hesabın projeleri. Burada olmayan ama `taken` içindeki adlar başkasınındır */
  readonly projects = new Map<string, Project>();
  readonly taken = new Set<string>();
  /** Yazan her istek: hizmet, yöntem, adres */
  readonly writes: string[] = [];
  readonly headers: Record<string, string | string[] | undefined>[] = [];
  /** Yüklenen dosyaların içeriği, özetiyle */
  readonly blobs = new Map<string, Buffer>();
  /** Sitenin ziyaretçiye açık adresi */
  address = (site: string) => `https://${site}.web.app`;
  /** Yeni projede bu kadar istek 403 alır */
  slow = 0;
  /** Yeni proje listede görünmez */
  stale = false;
  /** Kapalı hizmetler */
  closed = new Set<string>();
  /** Yeni proje açılırken verilecek hata */
  refuse: { status: number; message: string } | null = null;
  url = "";
  private server!: Server;
  private last = 0;
  private readonly pending = new Map<string, () => unknown>();

  async start() {
    this.server = createServer((req, res) => {
      void this.read(req).then((body) => {
        const [service, ...rest] = req.url!.slice(1).split("/");
        try {
          const out = this.answer(service, req.method!, new URL(`http://x/${rest.join("/")}`), body, req.headers);
          res.writeHead(200, { "Content-Type": "application/json" }).end(JSON.stringify(out ?? {}));
        } catch (e) {
          if (!(e instanceof Refusal)) throw e;
          res.writeHead(e.status, { "Content-Type": "application/json" }).end(JSON.stringify({ error: { code: e.status, message: e.message, status: "X", details: e.reason ? [{ "@type": "type.googleapis.com/google.rpc.ErrorInfo", reason: e.reason }] : [] } }));
        }
      });
    });
    await new Promise<void>((ok) => this.server.listen(0, "127.0.0.1", ok));
    this.url = `http://127.0.0.1:${(this.server.address() as { port: number }).port}`;
    return this;
  }
  stop = () => this.server.close();
  origins = () => Object.fromEntries(["firebase", "firebasehosting", "identitytoolkit", "cloudresourcemanager", "serviceusage"].map((s) => [s, `${this.url}/${s}`]));

  private async read(req: IncomingMessage) {
    const parts: Buffer[] = [];
    for await (const p of req) parts.push(p as Buffer);
    return Buffer.concat(parts);
  }

  /** Uzun süren işlem: ilk soruda bitmemiş görünür */
  private operation(work: () => unknown) {
    const name = `operations/is.${++this.last}`;
    this.pending.set(name, work);
    return { name };
  }

  private answer(service: string, method: string, url: URL, raw: Buffer, headers: IncomingMessage["headers"]): unknown {
    const path = url.pathname;
    if (service === "yukle") {
      this.blobs.set(path.slice(1), gunzipSync(raw));
      return {};
    }
    const body = raw.length ? JSON.parse(raw.toString("utf8")) : {};
    if (service === "identitytoolkit" && path === "/v1/accounts:signInWithPassword") return this.signIn(url.searchParams.get("key")!, body);
    if (headers.authorization !== "Bearer belirtec") throw new Refusal(401, "Request had invalid authentication credentials.");
    this.headers.push(headers);
    if (method !== "GET") this.writes.push(`${service} ${method} ${path}`);

    const op = /\/(operations\/.+)$/.exec(path)?.[1];
    if (op) {
      const work = this.pending.get(op)!;
      this.pending.delete(op);
      try {
        return { name: op, done: true, response: work() };
      } catch (e) {
        if (!(e instanceof Refusal)) throw e;
        return { name: op, done: true, error: { code: e.status === 409 ? 6 : 8, message: e.message } };
      }
    }
    if (service === "cloudresourcemanager" && path === "/v1/projects") return method === "GET" ? this.list(url.searchParams.get("filter")) : this.create(body);
    if (service === "firebase" && path === "/v1alpha/firebase:provisionFirebaseApp") {
      const p = this.own(body.parent.slice("projects/".length));
      return this.operation(() => void (p.signIn = body.firebaseAuthInput.emailAuthProviderMode === "PROVIDER_ENABLED"));
    }

    const [, id, rest] = /\/projects\/([^/:?]+)([/:].*)?$/.exec(path) ?? [];
    if (!id) throw new Refusal(404, `Bilinmeyen adres: ${service} ${method} ${path}`);
    const p = this.own(id);
    if (this.slow > 0) {
      this.slow--;
      throw new Refusal(403, "The caller does not have permission");
    }
    if (service === "serviceusage") {
      const name = /services\/([^:]+)/.exec(rest)![1];
      if (method === "GET") return { state: this.closed.has(name) ? "DISABLED" : "ENABLED" };
      this.closed.delete(name);
      return { name: "operations/noop.DONE_OPERATION", done: true, response: {} };
    }
    if (this.closed.has(`${service}.googleapis.com`)) throw new Refusal(403, `${service} has not been used in project ${id} before or it is disabled.`, "SERVICE_DISABLED");
    const handlers: Record<string, Handler> = { cloudresourcemanager: this.manager, firebase: this.firebase, firebasehosting: this.hosting, identitytoolkit: this.identity };
    return handlers[service](method, id, p, rest ?? "", body, url);
  }

  private own(id: string) {
    const p = this.projects.get(id);
    if (!p) throw new Refusal(403, "The caller does not have permission");
    return p;
  }

  private show = ([projectId, p]: [string, Project]) => ({ projectId, name: p.name, labels: p.labels, lifecycleState: p.state });

  /** Google'ın belgelediği gibi: birden çok koşul verilirse herhangi birine uyan döner */
  private list(filter: string | null) {
    if (this.stale) return {};
    const rules = filter?.split(/\s+/) ?? [];
    const fits = (p: Project) => !rules.length || rules.some((r) => (r.startsWith("labels.") ? p.labels[r.slice(7).split(":")[0]] === r.split(":")[1] : r === `lifecycleState:${p.state}`));
    const projects = [...this.projects].filter(([, p]) => fits(p)).map(this.show);
    return projects.length ? { projects } : {};
  }

  private create(body: { projectId: string; name: string; labels: Record<string, string> }) {
    if (!/^[a-z][a-z0-9-]{4,28}[a-z0-9]$/.test(body.projectId) || !/^[A-Za-z0-9 '"!-]{4,30}$/.test(body.name)) throw new Refusal(400, "field [display_name] has issue");
    if (this.projects.has(body.projectId) || this.taken.has(body.projectId)) throw new Refusal(409, "Requested entity already exists");
    return this.operation(() => {
      if (this.refuse) throw new Refusal(this.refuse.status, this.refuse.message);
      this.projects.set(body.projectId, project({ name: body.name, labels: body.labels, firebase: false }));
      return { projectId: body.projectId };
    });
  }

  private manager: Handler = (_method, id, p, rest, body) => (rest === ":testIamPermissions" ? { permissions: body.permissions } : this.show([id, p]));

  private firebase: Handler = (method, id, p, rest, body) => {
    if (rest === ":addFirebase") return this.operation(() => void (p.firebase = true));
    if (!p.firebase) throw new Refusal(404, "Requested entity was not found.");
    if (rest === "") return { projectId: id, projectNumber: "1234", displayName: p.name, resources: {} };
    if (rest === "/webApps" && method === "GET") return p.apps.length ? { apps: p.apps } : {};
    if (rest === "/webApps") return this.operation(() => (p.apps.push({ appId: `1:1234:web:${p.apps.length + 1}`, displayName: body.displayName }), p.apps.at(-1)));
    if (/^\/webApps\/[^/]+\/config$/.test(rest)) return { projectId: id, apiKey: `anahtar-${id}` };
    throw new Refusal(404, `Bilinmeyen adres: ${rest}`);
  };

  private hosting: Handler = (method, id, p, rest, body, url) => {
    // Projenin ilk sitesi varsayılan sitedir, resmi araç yayından önce onu arar
    const type = (name: string) => ([...p.sites.keys()][0] === name ? "DEFAULT_SITE" : "USER_SITE");
    const show = (name: string) => ({ name: `projects/${id}/sites/${name}`, defaultUrl: this.address(name), appId: p.sites.get(name)!.appId, type: type(name) });
    if (rest === "/sites" && method === "GET") return p.sites.size ? { sites: [...p.sites.keys()].map(show) } : {};
    if (rest === "/sites") {
      const name = url.searchParams.get("siteId")!;
      const used = this.taken.has(`${name}.web.app`) || [...this.projects.values()].some((o) => o.sites.has(name));
      if (used) throw new Refusal(400, `Invalid name: \`${name}\` is reserved by another project; try something like \`${name}-a1b2c\` instead`);
      p.sites.set(name, { appId: body.appId, versions: new Map(), live: null });
      return show(name);
    }
    const [, name, tail = ""] = /^\/sites\/([^/]+)(\/.*)?$/.exec(rest) ?? [];
    const site = p.sites.get(name);
    if (!site) throw new Refusal(404, "Requested entity was not found.");
    if (!tail) return show(name);
    const base = `projects/${id}/sites/${name}`;
    if (tail === "/versions") {
      const v = `v${++this.last}`;
      site.versions.set(v, { files: {}, config: null });
      return { name: `${base}/versions/${v}`, status: "CREATED" };
    }
    if (tail === "/channels/live/releases") {
      site.live = url.searchParams.get("versionName")!.split("/").pop()!;
      return { name: `${base}/channels/live/releases/1` };
    }
    const [, v, act] = /^\/versions\/([^:]+)(:populateFiles)?$/.exec(tail) ?? [];
    const version = site.versions.get(v);
    if (!version) throw new Refusal(404, `Bilinmeyen adres: ${rest}`);
    if (act) {
      Object.assign(version.files, body.files);
      return { uploadRequiredHashes: Object.values(body.files as Record<string, string>).filter((h) => !this.blobs.has(h)), uploadUrl: `${this.url}/yukle` };
    }
    version.config = body.config;
    return { name: `${base}/versions/${v}`, status: "FINALIZED" };
  };

  private identity: Handler = (method, id, p, rest, body) => {
    if (rest === "/config") {
      if (!p.signIn) throw new Refusal(404, "CONFIGURATION_NOT_FOUND");
      if (method === "PATCH") Object.assign(p.permissions, body.client.permissions);
      return { name: `projects/${id}/config`, signIn: { email: { enabled: true, passwordRequired: true } }, client: { permissions: p.permissions } };
    }
    if (rest === "/accounts:lookup") {
      const users = p.accounts.filter((a) => body.email.includes(a.email)).map(({ password: _, ...a }) => a);
      return users.length ? { kind: "x", users } : { kind: "x" };
    }
    if (rest === "/accounts") {
      if (!p.signIn) throw new Refusal(400, "OPERATION_NOT_ALLOWED");
      p.accounts.push({ localId: `u${p.accounts.length + 1}`, email: body.email, password: body.password });
      return { localId: p.accounts.at(-1)!.localId };
    }
    if (rest === "/accounts:update") {
      const { localId, ...change } = body;
      Object.assign(p.accounts.find((a) => a.localId === localId)!, change);
      return { localId };
    }
    throw new Refusal(404, `Bilinmeyen adres: ${rest}`);
  };

  private signIn(key: string, body: { email: string; password: string }) {
    const p = this.projects.get(key.replace("anahtar-", ""));
    const a = p?.accounts.find((o) => o.email === body.email && o.password === body.password);
    if (!a) throw new Refusal(400, "INVALID_LOGIN_CREDENTIALS");
    const part = (o: object) => Buffer.from(JSON.stringify(o)).toString("base64url");
    return { idToken: `${part({ alg: "RS256" })}.${part({ sub: a.localId, ...JSON.parse(a.customAttributes ?? "{}") })}.imza`, refreshToken: "yenile", expiresIn: "3600" };
  }

  /** Sitenin yayındaki dosyası */
  file(id: string, site: string, path: string) {
    const s = this.projects.get(id)!.sites.get(site)!;
    const hash = s.versions.get(s.live!)!.files[path];
    return hash ? this.blobs.get(hash) : undefined;
  }
}
