const nf = new Map<number, Intl.NumberFormat>();

/** Türkçe sayı biçimi. Değer yoksa uzun tire döner. */
export function fmt(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  let f = nf.get(digits);
  if (!f) nf.set(digits, (f = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: digits, maximumFractionDigits: digits })));
  return f.format(Object.is(v, -0) || Math.abs(v) < 0.5 * 10 ** -digits ? 0 : v);
}

export const pct = (v: number | null | undefined, digits = 0) => (v === null || v === undefined ? "—" : `%${fmt(v * 100, digits)}`);

const lira = new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", maximumFractionDigits: 0 });
export const money = (v: number | null | undefined) => (v === null || v === undefined ? "—" : lira.format(v));

export function clock(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "--:--:--";
  const s = Math.max(0, Math.floor(seconds));
  return [s / 3600, (s % 3600) / 60, s % 60].map((x) => String(Math.floor(x)).padStart(2, "0")).join(":");
}

export function duration(seconds: number): string {
  if (seconds < 90) return `${fmt(seconds)} sn`;
  if (seconds < 5400) return `${fmt(seconds / 60, seconds < 600 ? 1 : 0)} dk`;
  return `${fmt(seconds / 3600, 1)} sa`;
}

const dt = new Intl.DateTimeFormat("tr-TR", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const d = new Intl.DateTimeFormat("tr-TR", { day: "2-digit", month: "long", year: "numeric" });
export const dateTime = (epoch: number) => dt.format(new Date(epoch * 1000));
export const date = (iso: string | number) => d.format(typeof iso === "number" ? new Date(iso * 1000) : new Date(iso));

export const deg = (rad: number | null | undefined) => (rad === null || rad === undefined ? null : (rad * 180) / Math.PI);

/** ENU yaw (doğudan saat yönünün tersine) → pusula yönü (kuzeyden saat yönünde) */
export const compass = (yaw: number) => (((90 - (yaw * 180) / Math.PI) % 360) + 360) % 360;

export const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");
