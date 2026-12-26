import { create } from "zustand";
import { api } from "@/lib/api";

export interface SessionInfo {
  expires_at: number;
  absolute_expires_at: number;
  seconds_left: number;
}

interface Answer {
  authenticated: boolean;
  configured: boolean;
  session: SessionInfo | null;
}

/** Girişin yapıldığı yer: sunucunun uçları. Web sürümünde `web/gate.ts` bunun yerine geçer. */
export interface Door {
  /** "elsewhere": platform başka bir sekmede açık (yalnız web sürümü) */
  check(): Promise<Answer | "elsewhere">;
  login(password: string): Promise<SessionInfo | "elsewhere">;
  logout(): Promise<unknown>;
  password(current: string, next: string): Promise<unknown>;
  /** Platformu öteki sekmeden bu sekmeye alır */
  takeOver?(): Promise<void>;
}

let door: Door = {
  check: () => api.get<Answer>("/api/auth/session"),
  login: async (password) => (await api.post<{ session: SessionInfo }>("/api/auth/login", { password })).session,
  logout: () => api.post("/api/auth/logout"),
  password: (current, next) => api.post("/api/auth/password", { current, new: next }),
};
export const setDoor = (d: Door) => (door = d);
export const changePassword = (current: string, next: string) => door.password(current, next);
export const takeOver = () => door.takeOver?.();

type Status = "loading" | "anonymous" | "active" | "offline" | "elsewhere";

interface SessionState {
  status: Status;
  configured: boolean;
  /** Oturum süresi dolduğu için girişe dönüldüyse true */
  expired: boolean;
  /** Oturumun başka bir nedenle kapandığını giriş ekranında açıklayan yazı */
  note: string | null;
  /** Yerel saate göre bitiş anı (ms) */
  endsAt: number;
  check: () => Promise<void>;
  login: (password: string) => Promise<void>;
  logout: () => Promise<void>;
  expire: () => void;
  keepalive: () => Promise<void>;
}

const endOf = (s: SessionInfo) => Date.now() + s.seconds_left * 1000;

export const useSession = create<SessionState>((set, get) => ({
  status: "loading",
  configured: true,
  expired: false,
  note: null,
  endsAt: 0,

  async check() {
    try {
      const r = await door.check();
      if (r === "elsewhere") return set({ status: r, endsAt: 0 });
      const ended = get().status === "active" && !r.authenticated;
      set({ status: r.authenticated ? "active" : "anonymous", configured: r.configured, endsAt: r.session ? endOf(r.session) : 0, ...(ended ? { expired: true } : {}) });
    } catch {
      set({ status: "offline" });
    }
  },

  async login(password) {
    const s = await door.login(password);
    if (s === "elsewhere") return set({ status: s, endsAt: 0 });
    set({ status: "active", expired: false, note: null, endsAt: endOf(s) });
  },

  async logout() {
    await door.logout().catch(() => undefined);
    set({ status: "anonymous", expired: false, note: null, endsAt: 0 });
  },

  expire() {
    if (get().status === "active") set({ status: "anonymous", expired: true, endsAt: 0 });
  },

  async keepalive() {
    if (get().status !== "active") return;
    const r = await api.post<{ session: SessionInfo }>("/api/auth/keepalive").catch(() => null);
    if (r) set({ endsAt: endOf(r.session) });
  },
}));
