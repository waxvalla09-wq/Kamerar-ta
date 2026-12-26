/**
 * Web sürümünün girişi. Parolayı Google doğrular, doğruysa verdiği belirteç şifreli sunucu paketinin anahtarını taşır.
 * Parola olmadan paket açılmaz. Parola bu sitede ve bu tarayıcıda saklanmaz.
 */
import { browserName } from "@/lib/agent";
import { ApiError } from "@/lib/api";
import { type Door, type SessionInfo, useSession } from "@/stores/session";
import * as boot from "./boot";
import { door as shelf } from "./disk";
import { identity, keyIn, type Pass, renew, setPassword, signIn, untouched } from "./google";
import type { Admission } from "./protocol";

const TRIES = 5;
const WINDOW_S = 15 * 60;
/** Sunucunun oturum süreleriyle aynıdır (`server/config.py`) */
const IDLE_MS = 30 * 60_000;
const MOST_MS = 12 * 3600_000;
const LOOK_MS = 5 * 60_000;

/** Sayfa yenilenince parola sorulmaması için saklanan bilgi */
interface Kept {
  refresh: string;
  created: number;
  seen: number;
}
let kept: Kept | null = null;

const now = () => Date.now();
const keep = (k: Kept | null) => {
  kept = k;
  return shelf.write("oturum", k ?? undefined).catch(() => undefined);
};
const alive = (k: Kept) => now() - k.seen < IDLE_MS && now() - k.created < MOST_MS;

// ---------------------------------------------------------------- hatalı denemeler

const slips = async () => ((await shelf.read<number[]>("denemeler").catch(() => undefined)) ?? []).filter((t) => now() / 1000 - t < 86_400);
const lately = (list: number[]) => list.filter((t) => now() / 1000 - t < WINDOW_S);

/** Beş hatalı denemeden sonra bekleme her hatada ikiye katlanır, sunucudaki kuralla aynı. */
function waitFor(list: number[]): number {
  const near = lately(list);
  if (near.length < TRIES) return 0;
  return Math.max(0, Math.ceil(near.at(-1)! + Math.min(30 * 2 ** (near.length - TRIES), WINDOW_S) - now() / 1000));
}

// ---------------------------------------------------------------- tek sekme

const LOCK = "igdir-sunucu";
let release: (() => void) | null = null;
const channel = "BroadcastChannel" in self ? new BroadcastChannel("igdir") : null;

function hold(options: LockOptions): Promise<boolean> {
  return new Promise((done) => {
    navigator.locks
      .request(LOCK, options, (lock) => {
        done(lock !== null);
        return lock && new Promise<void>((r) => (release = r));
      })
      .catch(() => {
        // Beklerken süre doldu ya da kilit başka sekmeye geçti
        done(false);
        if (release) void handOver();
      });
  });
}

const lock = async () => release !== null || (await hold({ ifAvailable: true }));
const letGo = () => {
  release?.();
  release = null;
};

/** Veritabanını isteyen sekmeye bırakır. */
async function handOver() {
  if (!release) return;
  await boot.close();
  letGo();
  useSession.setState({ status: "elsewhere", endsAt: 0 });
}
if (channel) channel.onmessage = (e) => e.data === "devret" && void handOver();

/** Platformu bu sekmede açar: öteki sekmeden devralır, yanıt vermezse kilidi alır. */
async function takeOver() {
  useSession.setState({ status: "loading" });
  channel?.postMessage("devret");
  if (!(await hold({ signal: AbortSignal.timeout(4000) }))) await hold({ steal: true });
  await useSession.getState().check();
}

// ---------------------------------------------------------------- açılış

const session = async () => {
  const r = await boot.request("/api/auth/session", {});
  return ((await r.json()) as { session: SessionInfo | null }).session;
};

async function device(): Promise<Record<string, unknown>> {
  const room = await navigator.storage?.estimate?.().catch(() => null);
  return {
    browser: browserName(navigator.userAgent),
    cores: navigator.hardwareConcurrency,
    mobile: matchMedia("(pointer: coarse)").matches,
    persisted: (await navigator.storage?.persisted?.().catch(() => false)) ?? false,
    ...(room?.quota ? { quota: room.quota, usage: room.usage ?? 0 } : {}),
  };
}

/** Sunucuyu açar ya da açık olana yeni oturumu bildirir. */
async function enter(pass: Pass, again: Kept | null): Promise<SessionInfo> {
  const key = keyIn(pass.id);
  const [{ files }, initial, failures] = await Promise.all([identity(), untouched(pass.id).catch(() => false), slips()]);
  const admission: Admission = { agent: navigator.userAgent, initial, origin: location.origin, failures: again ? [] : failures, ...(again ? { created: again.created / 1000, seen: again.seen / 1000 } : {}) };
  if (boot.running()) await boot.admit(admission);
  else {
    if (!(await lock())) throw new Elsewhere();
    try {
      await boot.open(files, key, admission, await device(), () => void handOver());
    } catch (e) {
      letGo();
      throw new ApiError(503, "boot", e instanceof Error ? e.message : String(e));
    }
  }
  await keep({ refresh: pass.refresh, created: again?.created ?? now(), seen: again?.seen ?? now() });
  if (!again) void shelf.write("denemeler", undefined).catch(() => undefined);
  const s = await session();
  if (!s) throw new ApiError(500, "no_session", "Oturum açılamadı.");
  return s;
}

class Elsewhere extends Error {}

/** Tarayıcı, sorulmadan silmemesi için depoyu kalıcı sayabilir. Kararı o verir. */
async function settle() {
  await navigator.storage?.persist?.().catch(() => false);
  boot.observe(await device());
}

let looked = now();
/** Oturum hâlâ geçerli mi? Parola başka cihazda değiştiyse Google yenileme belirtecini kabul etmez. */
async function look() {
  if (!kept || document.hidden || useSession.getState().status !== "active" || now() - looked < LOOK_MS - 1000) return;
  looked = now();
  try {
    const pass = await renew(kept.refresh);
    await keep({ ...kept, refresh: pass.refresh });
  } catch (e) {
    if (!(e instanceof ApiError) || !["revoked", "disabled"].includes(e.code)) return; // ağ yoksa oturum sürer
    await leave();
    useSession.setState({ status: "anonymous", endsAt: 0, note: "Parola değiştirildiği için oturum kapandı. Yeni parolayla giriş yapın." });
  }
}
setInterval(() => void look(), LOOK_MS);
document.addEventListener("visibilitychange", () => void look());

/** Paketler giriş ekranında, parola yazılırken iner. Az veri kullanımı seçiliyse girişten sonraya kalır. */
const warmUp = () => (navigator as { connection?: { saveData?: boolean } }).connection?.saveData || boot.prepare();

async function leave() {
  await keep(null);
  await boot.close();
  letGo();
  setTimeout(warmUp, 800);
}

let marked = 0;
/** Kullanıcının son işleminin anı. Sayfa yenilenince boşta kalma süresi buradan sürer. */
export function touch() {
  if (!kept || now() - marked < 10_000) return;
  marked = now();
  void keep({ ...kept, seen: now() });
}

export const gate: Door = {
  async check() {
    if (boot.running()) {
      const s = await session();
      return { authenticated: s !== null, configured: true, session: s };
    }
    const no = { authenticated: false, configured: true, session: null };
    // Her seferinde depodan okunur: öteki sekmede çıkış yapılmış olabilir
    kept = (await shelf.read<Kept>("oturum").catch(() => undefined)) ?? null;
    if (!kept || !alive(kept)) {
      if (kept) {
        await keep(null);
        useSession.setState({ expired: true });
      }
      warmUp();
      return no;
    }
    if (!(await lock())) return "elsewhere";
    boot.prepare();
    try {
      return { authenticated: true, configured: true, session: await enter(await renew(kept.refresh), kept) };
    } catch (e) {
      letGo();
      const code = e instanceof ApiError ? e.status : 500;
      if (code === 0) throw e; // ağ yok: giriş ekranı bekler, bağlantı gelince yeniden dener
      if (code === 401) await keep(null);
      else useSession.setState({ note: e instanceof Error ? e.message : String(e) });
      return no;
    }
  },

  async login(password) {
    const before = await slips();
    const wait = waitFor(before);
    if (wait) throw new ApiError(429, "locked", `Çok fazla hatalı deneme. ${wait} saniye sonra yeniden deneyin.`, { retry_after: wait });
    let pass: Pass;
    try {
      pass = await signIn(password);
    } catch (e) {
      if (!(e instanceof ApiError) || e.code !== "bad_password") throw e;
      const list = [...before, now() / 1000];
      await shelf.write("denemeler", list).catch(() => undefined);
      const lock = waitFor(list);
      if (lock) throw new ApiError(429, "locked", `Parola hatalı. Giriş ${lock} saniye kilitlendi.`, { retry_after: lock });
      const left = TRIES - lately(list).length;
      throw new ApiError(401, "bad_password", `Parola hatalı. Kilitlenmeden önce ${left} deneme hakkı kaldı.`, { attempts_left: left });
    }
    try {
      const s = await enter(pass, null);
      void settle();
      return s;
    } catch (e) {
      if (!(e instanceof Elsewhere)) throw e;
      await keep({ refresh: pass.refresh, created: now(), seen: now() });
      return "elsewhere";
    }
  },

  async logout() {
    await boot.request("/api/auth/logout", { method: "POST", headers: { "X-Requested-With": "igdir" } }).catch(() => undefined);
    await leave();
  },

  async password(current, next) {
    const { id } = await signIn(current).catch((e) => {
      throw e instanceof ApiError && e.code === "bad_password" ? new ApiError(400, e.code, "Mevcut parola hatalı.") : e;
    });
    const pass = await setPassword(id, next);
    if (kept) await keep({ ...kept, refresh: pass.refresh });
    boot.passwordChanged();
  },

  takeOver,
};
