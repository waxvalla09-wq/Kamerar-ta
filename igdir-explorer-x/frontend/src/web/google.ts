/** Google Firebase Authentication'ın web adresleri. Parola yalnız buraya gider. */
import { ApiError } from "@/lib/api";
import type { Identity } from "./protocol";

const ACCOUNTS = "https://identitytoolkit.googleapis.com/v1/accounts:";
const TOKENS = "https://securetoken.googleapis.com/v1/token";

export interface Pass {
  /** Bir saat geçerli kimlik belirteci. Şifreli sunucu paketinin anahtarını taşır */
  id: string;
  /** Yenileme belirteci. Parola değişince Google geçersiz kılar */
  refresh: string;
}

let known: Promise<Identity> | null = null;
/** Sitenin herkese açık ayarı */
export function identity(): Promise<Identity> {
  known ??= fetch("/kimlik.json", { cache: "no-cache" }).then(
    (r) => (r.ok ? (r.json() as Promise<Identity>) : Promise.reject(new ApiError(503, "no_identity", "Bu sitede giriş henüz açılmadı. Yayın betiği tamamlanmamış."))),
    () => Promise.reject(offline()),
  );
  known.catch(() => (known = null));
  return known;
}

const offline = () => new ApiError(0, "offline", "Google'ın giriş sunucusuna ulaşılamıyor. İnternet bağlantısını denetleyin.");

/** Google'ın hata kodu -> bizim kodumuz ve operatöre söylenecek */
const TROUBLE: [RegExp, number, string, string][] = [
  [/INVALID_LOGIN_CREDENTIALS|INVALID_PASSWORD|EMAIL_NOT_FOUND|MISSING_PASSWORD/, 401, "bad_password", "Parola hatalı."],
  [/TOO_MANY_ATTEMPTS/, 429, "google_locked", "Google, çok sayıda hatalı deneme yüzünden girişi geçici olarak durdurdu. Birkaç dakika sonra yeniden deneyin."],
  [/USER_DISABLED/, 403, "disabled", "Bu hesap kapatılmış. Firebase konsolundan açabilirsiniz."],
  [/TOKEN_EXPIRED|INVALID_REFRESH_TOKEN|INVALID_ID_TOKEN|USER_NOT_FOUND|CREDENTIAL_TOO_OLD/, 401, "revoked", "Oturum artık geçerli değil. Yeniden giriş yapın."],
  [/OPERATION_NOT_ALLOWED|PASSWORD_LOGIN_DISABLED|CONFIGURATION_NOT_FOUND/, 503, "not_open", "Bu sitede parolayla giriş açılmamış. Yayın betiğini yeniden çalıştırın."],
  [/WEAK_PASSWORD|PASSWORD_DOES_NOT_MEET/, 422, "weak", "Google bu parolayı yeterince güçlü bulmadı."],
];

async function post<T>(url: string, body: Record<string, unknown> | URLSearchParams): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${url}?key=${encodeURIComponent((await identity()).apiKey)}`, {
      method: "POST",
      headers: { "Content-Type": body instanceof URLSearchParams ? "application/x-www-form-urlencoded" : "application/json" },
      body: body instanceof URLSearchParams ? body : JSON.stringify(body),
    });
  } catch (e) {
    if (e instanceof ApiError) throw e;
    throw offline();
  }
  const data = (await res.json().catch(() => ({}))) as T & { error?: { message?: string } };
  if (res.ok) return data;
  const said = data.error?.message ?? "";
  const row = TROUBLE.find(([t]) => t.test(said));
  if (row) throw new ApiError(row[1], row[2], row[3]);
  throw new ApiError(res.status, "google", res.status >= 500 ? "Google'ın giriş sunucusu şu an yanıt vermiyor. Biraz sonra yeniden deneyin." : `Google girişi kabul etmedi (${said.split(" ")[0] || res.status}).`);
}

export async function signIn(password: string): Promise<Pass> {
  const { email } = await identity();
  const r = await post<{ idToken: string; refreshToken: string }>(`${ACCOUNTS}signInWithPassword`, { email, password, returnSecureToken: true });
  return { id: r.idToken, refresh: r.refreshToken };
}

export async function renew(refresh: string): Promise<Pass> {
  const r = await post<{ id_token: string; refresh_token: string }>(TOKENS, new URLSearchParams({ grant_type: "refresh_token", refresh_token: refresh }));
  return { id: r.id_token, refresh: r.refresh_token };
}

export async function setPassword(id: string, password: string): Promise<Pass> {
  const r = await post<{ idToken: string; refreshToken: string }>(`${ACCOUNTS}update`, { idToken: id, password, returnSecureToken: true });
  return { id: r.idToken, refresh: r.refreshToken };
}

/** Kurulumda verilen parola hiç değişmedi mi? Bilinemiyorsa false. */
export async function untouched(id: string): Promise<boolean> {
  const r = await post<{ users?: { createdAt?: string; passwordUpdatedAt?: number }[] }>(`${ACCOUNTS}lookup`, { idToken: id });
  const u = r.users?.[0];
  return !!u?.createdAt && !!u.passwordUpdatedAt && u.passwordUpdatedAt - Number(u.createdAt) < 60_000;
}

/** Belirtecin taşıdığı paket anahtarı. İmzası burada denetlenmez: yanlış anahtar paketi zaten açamaz. */
export function keyIn(id: string): string {
  const body = id.split(".")[1]?.replace(/-/g, "+").replace(/_/g, "/") ?? "";
  try {
    const key = (JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(body), (c) => c.charCodeAt(0)))) as { paket?: string }).paket;
    if (key) return key;
  } catch {
    // aşağıdaki hata yeter
  }
  throw new ApiError(503, "no_key", "Bu hesap sitenin paketini açamıyor. Yayın betiğini yeniden çalıştırın.");
}
