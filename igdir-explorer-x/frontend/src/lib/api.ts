import { useSession } from "@/stores/session";
import { net } from "./net";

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

/** İsteği gönderir. Başarısız yanıtı, sunucunun Türkçe iletisini taşıyan hataya çevirir. */
async function open(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  let res: Response;
  try {
    res = await net.request(path, {
      method,
      credentials: "same-origin",
      headers: { "X-Requested-With": "igdir", ...(body === undefined ? {} : { "Content-Type": body instanceof Blob ? body.type || "application/octet-stream" : "application/json" }) },
      body: body === undefined || body instanceof Blob ? body : JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "offline", __WEB__ ? "Platformun bu sekmedeki sunucusu kapalı. Sayfayı yenileyin." : "Sunucuya ulaşılamıyor. Backend çalışıyor mu?");
  }
  if (res.ok) return res;
  const data = (await res.json().catch(() => null)) as { detail?: ({ code?: string; message?: string } & Record<string, unknown>) | unknown[] } | null;
  const detail = data?.detail;
  const known = detail && !Array.isArray(detail) ? detail : null;
  const message = known?.message ?? (res.status === 422 ? "Girilen değerlerden biri geçersiz." : `Sunucu hatası (${res.status}).`);
  if (res.status === 401 && known?.code === "no_session") useSession.getState().expire();
  throw new ApiError(res.status, known?.code ?? "http", message, known ?? {});
}

const request = async <T>(method: string, path: string, body?: unknown, signal?: AbortSignal) => (await (await open(method, path, body, signal)).json()) as T;

/** Satır satır gelen JSON yanıtını okur. `onLines` aynı anda gelen satırları birlikte alır. */
export async function stream<T>(path: string, body: unknown, onLines: (rows: T[]) => void, signal?: AbortSignal): Promise<void> {
  const res = await open("POST", path, body, signal);
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    const parts = (rest + (value ?? "")).split("\n");
    rest = done ? "" : parts.pop()!;
    const rows = parts.filter(Boolean).map((l) => JSON.parse(l) as T);
    if (rows.length) onLines(rows);
    if (done) return;
  }
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request<T>("GET", path, undefined, signal),
  /** Blob olduğu gibi, öteki gövdeler JSON olarak gider */
  post: <T = { ok: boolean }>(path: string, body: unknown = {}) => request<T>("POST", path, body),
  put: <T = { ok: boolean }>(path: string, body: unknown = {}) => request<T>("PUT", path, body),
  del: <T = { ok: boolean }>(path: string) => request<T>("DELETE", path),
  blob: async (path: string) => (await open("GET", path)).blob(),
  /** Dosya ve sunucunun verdiği adı */
  file: async (path: string) => {
    const res = await open("GET", path);
    return { blob: await res.blob(), name: /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") ?? "")?.[1] ?? "dosya" };
  },
};

export const errorText = (e: unknown) => (e instanceof Error ? e.message : "Bilinmeyen hata.");
