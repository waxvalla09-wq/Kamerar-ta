import { useSession } from "@/stores/session";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly info: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: { "X-Requested-With": "igdir", ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "offline", "Sunucuya ulaşılamıyor. Backend çalışıyor mu?");
  }
  if (res.ok) return (await res.json()) as T;
  const data = (await res.json().catch(() => null)) as { detail?: ({ code?: string; message?: string } & Record<string, unknown>) | unknown[] } | null;
  const detail = data?.detail;
  const known = detail && !Array.isArray(detail) ? detail : null;
  const message = known?.message ?? (res.status === 422 ? "Girilen değerlerden biri geçersiz." : `Sunucu hatası (${res.status}).`);
  if (res.status === 401 && known?.code === "no_session") useSession.getState().expire();
  throw new ApiError(res.status, known?.code ?? "http", message, known ?? {});
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>("GET", path, undefined, signal),
  post: <T = { ok: boolean }>(path: string, body: unknown = {}) => request<T>("POST", path, body),
  put: <T = { ok: boolean }>(path: string, body: unknown = {}) => request<T>("PUT", path, body),
  del: <T = { ok: boolean }>(path: string) => request<T>("DELETE", path),
};

export const errorText = (e: unknown) => (e instanceof Error ? e.message : "Bilinmeyen hata.");
