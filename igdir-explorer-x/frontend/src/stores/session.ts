import { create } from "zustand";
import { api } from "@/lib/api";

export interface SessionInfo {
  expires_at: number;
  absolute_expires_at: number;
  seconds_left: number;
}

type Status = "loading" | "anonymous" | "active" | "offline";

interface SessionState {
  status: Status;
  configured: boolean;
  /** Oturum süresi dolduğu için girişe dönüldüyse true */
  expired: boolean;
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
  endsAt: 0,

  async check() {
    try {
      const r = await api.get<{ authenticated: boolean; configured: boolean; session: SessionInfo | null }>("/api/auth/session");
      set({ status: r.authenticated ? "active" : "anonymous", configured: r.configured, endsAt: r.session ? endOf(r.session) : 0 });
    } catch {
      set({ status: "offline" });
    }
  },

  async login(password) {
    const r = await api.post<{ session: SessionInfo }>("/api/auth/login", { password });
    set({ status: "active", expired: false, endsAt: endOf(r.session) });
  },

  async logout() {
    await api.post("/api/auth/logout").catch(() => undefined);
    set({ status: "anonymous", expired: false, endsAt: 0 });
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
