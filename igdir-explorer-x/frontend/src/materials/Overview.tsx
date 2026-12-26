import { BadgeCheck, GitCompareArrows, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { cx, date, dateTime, fmt } from "@/lib/format";
import { Button } from "@/ui/controls";
import { Dialog, LevelIcon } from "@/ui/surface";
import { CheckIcon } from "./Checks";
import { type Catalog, CHECK, type CheckStatus, type Edit, lira, type MaterialsState, TIERS, type TierId, type useCheckJob } from "./data";
import { Sketch } from "./Thumb";

const HERO: Record<TierId, string[]> = { ekonomik: ["mikrodenetleyici", "servo_orta"], orta: ["ana_bilgisayar", "motor"], gelismis: ["lidar", "kamera_stereo"] };

/** Üç hazır yapılandırma: toplam, kapsam ve mühendislik denetiminin özeti */
export function Tiers({ catalog, state, onPick }: { catalog: Catalog; state: MaterialsState; onPick: (t: TierId) => void }) {
  return (
    <div role="radiogroup" aria-label="Yapılandırma" className="contents">
      {TIERS.map((id) => {
        const t = catalog.tiers[id];
        const s = state.tiers[id];
        const on = state.tier === id;
        const worst = (["fail", "warn", "unknown"] as CheckStatus[]).filter((k) => s.checks[k]);
        return (
          <button key={id} type="button" role="radio" aria-checked={on} onClick={() => !on && onPick(id)} className={cx("glass group flex min-w-0 flex-col overflow-hidden p-4 text-left transition-[box-shadow] duration-200", on ? "shadow-[inset_0_0_0_1.5px_var(--color-cyan)]" : "hover:shadow-[inset_0_0_0_1px_var(--color-line-strong)]")}>
            <span className="flex items-start justify-between gap-3">
              <span>
                <span className={cx("block text-[14px] font-semibold", on ? "text-cyan" : "text-ink")}>{t.name}</span>
                <span className="num mt-1 block whitespace-nowrap text-[26px] font-semibold leading-8 tracking-[-0.015em] text-ink">{lira(Math.round(s.total))}</span>
              </span>
              <span className="-mr-1 -mt-1 flex opacity-80 max-xl:hidden" aria-hidden>
                {HERO[id].map((i) => (
                  <Sketch key={i} item={i} className="h-14 w-[72px] last:max-2xl:hidden" />
                ))}
              </span>
            </span>
            <span className="mt-2 line-clamp-3 text-[12.5px] leading-[18px] text-soft">{t.summary}</span>
            <span className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 pt-3 text-[12px] text-faint">
              <span>{s.count} kalem</span>
              {worst.map((k) => (
                <span key={k} className="inline-flex items-center gap-1 text-soft">
                  <CheckIcon status={k} className="!size-3.5" />
                  {s.checks[k]} {CHECK[k].label.toLocaleLowerCase("tr")}
                </span>
              ))}
              {!worst.length && (
                <span className="inline-flex items-center gap-1 text-soft">
                  <CheckIcon status="ok" className="!size-3.5" /> bütün denetimler uygun
                </span>
              )}
              {s.changed > 0 && <span className="text-ice">{s.changed} değişiklik</span>}
            </span>
          </button>
        );
      })}
    </div>
  );
}

const PARTS = [
  { id: "dogrulandi", label: "Satıcı sayfasında doğrulandı", color: "var(--color-good)" },
  { id: "manuel", label: "Elle girildi", color: "var(--color-ice)" },
  { id: "arama", label: "Doğrulanamadı", color: "var(--color-amber)" },
  { id: "kur", label: "Kurla çevrildi, doğrulanamadı", color: "#a97a2c" },
] as const;

const parse = (s: string) => {
  const v = Number(s.trim().replace(/[\s.]/g, "").replace(",", "."));
  return s.trim() && Number.isFinite(v) && v > 0 ? v : null;
};
const INPUT = "num h-8 w-full rounded-[4px] border border-line-strong bg-void/70 px-2.5 text-right text-[13px] text-ink placeholder:text-faint hover:border-soft/60 focus:border-cyan focus:outline-none";

export function Budget({ state, edit }: { state: MaterialsState; edit: Edit }) {
  const { totals, prefs, spent } = state;
  const [budget, setBudget] = useState("");
  const [rate, setRate] = useState("");
  useEffect(() => setBudget(prefs.budget ? fmt(prefs.budget) : ""), [prefs.budget]);
  useEffect(() => setRate(prefs.usd_rate ? String(prefs.usd_rate).replace(".", ",") : ""), [prefs.usd_rate]);
  const left = prefs.budget === null ? null : prefs.budget - totals.total;
  const scale = Math.max(totals.total, prefs.budget ?? 0, 1);
  return (
    <section className="glass flex min-w-0 flex-col p-4" aria-label="Bütçe">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-[14px] font-semibold text-ink">Bütçem</h2>
        <span className="relative w-[136px]">
          <input
            aria-label="Bütçe, TL"
            inputMode="numeric"
            placeholder="Tutar girin"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            onBlur={() => parse(budget) !== prefs.budget && void edit.prefs({ budget: parse(budget) })}
            onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
            className={cx(INPUT, "pr-8")}
          />
          <span className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[12px] text-faint">TL</span>
        </span>
      </div>
      <div className="relative mt-3 h-2.5" role="img" aria-label={`Listenin toplamı ${lira(Math.round(totals.total))}${prefs.budget ? `, bütçe ${lira(prefs.budget)}` : ""}`}>
        <div className="absolute inset-0 rounded-[3px] bg-line" />
        <div className="absolute inset-y-0 left-0 flex gap-0.5 overflow-hidden rounded-[3px]" style={{ width: `${(totals.total / scale) * 100}%` }}>
          {PARTS.map((p) => (totals.by_source[p.id] ? <span key={p.id} title={`${p.label}: ${lira(totals.by_source[p.id])}`} style={{ flexGrow: totals.by_source[p.id], background: p.color }} /> : null))}
        </div>
        {prefs.budget !== null && totals.total > prefs.budget && <span className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: `${(prefs.budget / scale) * 100}%` }} title="Bütçe sınırı" />}
      </div>
      <p className="mt-2 text-[13px] leading-5 text-soft">
        {left === null ? (
          "Bütçenizi girince kalan tutar burada görünür."
        ) : left >= 0 ? (
          <>
            Bu listeyle <b className="num font-semibold text-ink">{lira(Math.round(left))}</b> artıyor.
          </>
        ) : (
          <>
            Liste bütçeyi <b className="num font-semibold text-alert">{lira(Math.round(-left))}</b> aşıyor.
          </>
        )}
      </p>
      <ul className="mt-2 space-y-0.5 text-[12px] leading-[18px]">
        {PARTS.filter((p) => totals.by_source[p.id]).map((p) => (
          <li key={p.id} className="flex items-center gap-2 text-soft">
            <span className="size-2 shrink-0 rounded-[2px]" style={{ background: p.color }} />
            {p.label}
            <span className="num ml-auto text-ink">{lira(Math.round(totals.by_source[p.id]))}</span>
          </li>
        ))}
        {spent > 0 && (
          <li className="flex justify-between border-t border-line pt-1 text-soft">
            Ödenen <span className="num text-ink">{lira(spent)}</span>
          </li>
        )}
      </ul>
      <label className="mt-auto flex items-center justify-between gap-3 pt-3 text-[12px] leading-4 text-faint">
        <span title="Fiyatı yalnız dolarla verilen birkaç ürün için kullanılır. Kur otomatik alınmaz.">Dolar kuru (dolar fiyatlı ürünler için)</span>
        <input
          aria-label="Bir ABD doları kaç TL"
          inputMode="decimal"
          placeholder="TL"
          value={rate}
          onChange={(e) => setRate(e.target.value)}
          onBlur={() => parse(rate) !== prefs.usd_rate && void edit.prefs({ usd_rate: parse(rate) })}
          onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
          className={cx(INPUT, "!h-7 !w-[72px]")}
        />
      </label>
    </section>
  );
}

/** Fiyatların ne kadarının doğrulandığını ve son denetimi anlatır, doğrulamayı başlatır */
export function PriceStatus({ state, catalog, check }: { state: MaterialsState; catalog: Catalog; check: ReturnType<typeof useCheckJob> }) {
  const { job } = check;
  const lines = state.lines.filter((l) => l.included && !l.made);
  const good = lines.filter((l) => l.source === "dogrulandi").length;
  const errors = Object.entries(job?.errors ?? {});
  const [open, setOpen] = useState(false);
  const name = (offer: string) => catalog.sellers[offer.split("@")[1]]?.name ?? offer;
  return (
    <div className="glass flex flex-wrap items-center gap-x-4 gap-y-2.5 px-4 py-3 text-[13px] leading-5">
      {good === lines.length ? <BadgeCheck className="size-4 text-good" /> : <LevelIcon level="warning" />}
      <p className="min-w-[260px] flex-1 text-soft">
        <span className="font-medium text-ink">
          {good ? `${lines.length} kalemden ${good} tanesinin fiyatı satıcı sayfasında doğrulandı.` : "Bu listedeki fiyatlar henüz satıcı sayfasında doğrulanmadı."}
        </span>{" "}
        {good < lines.length && `Doğrulanmayanlar ${date(state.snapshot_at)} tarihli arama kayıtlarıdır. `}
        {state.last_check_at ? `Son fiyat denetimi: ${dateTime(state.last_check_at)}.` : "Henüz fiyat denetimi yapılmadı."}
        {__WEB__ && " Web sürümü satıcı sayfalarını okuyamaz. Fiyatı satıcının sayfasından bakıp ürünün satırına elle yazabilirsiniz."}
      </p>
      {job?.running ? (
        <div role="status" className="w-[220px]">
          <div className="flex justify-between text-[12px] text-soft">
            <span>Sayfalar okunuyor</span>
            <span className="num">
              {job.done} / {job.total}
            </span>
          </div>
          <div className="mt-1 h-1.5 overflow-hidden rounded-[2px] bg-line">
            <div className="h-full bg-cyan transition-[width] duration-500" style={{ width: `${(job.done / Math.max(job.total, 1)) * 100}%` }} />
          </div>
        </div>
      ) : (
        <>
          {errors.length > 0 && (
            <Button size="sm" variant="quiet" onClick={() => setOpen(true)}>
              {errors.length} sayfa okunamadı
            </Button>
          )}
          <Button size="sm" busy={check.busy} disabled={job?.enabled === false} icon={<RefreshCw className="size-3.5" />} title={job?.enabled === false ? "Sunucu ayarlarında kapalı" : "Seçili ürünlerin satıcı sayfaları tek tek açılıp fiyat okunur"} onClick={() => void check.start({ scope: "liste", tier: state.tier })}>
            Fiyatları doğrula
          </Button>
        </>
      )}
      <Dialog open={open} onClose={() => setOpen(false)} title="Okunamayan satıcı sayfaları" width={620}>
        <p>Bu sayfalardan fiyat alınamadı. Kayıtlı fiyat korunur ve doğrulanamadı olarak gösterilmeye devam eder.</p>
        <ul className="mt-3 space-y-2">
          {errors.map(([id, message]) => (
            <li key={id} className="border-t border-line pt-2">
              <span className="font-medium text-ink">{name(id)}</span>, {catalog.items.flatMap((i) => i.options).find((o) => o.offers.some((f) => f.id === id))?.name}
              <span className="block text-[12.5px] text-faint">{message}</span>
            </li>
          ))}
        </ul>
      </Dialog>
    </div>
  );
}

/** Üç önerinin farklılaştığı kalemler yan yana */
export function Compare({ catalog, onItem }: { catalog: Catalog; onItem: (id: string) => void }) {
  const [open, setOpen] = useState(false);
  const rows = catalog.items.filter((i) => new Set(TIERS.map((t) => { const p = catalog.tiers[t].picks[i.id]; return p ? `${p.option}×${p.qty}` : ""; })).size > 1);
  return (
    <>
      <Button icon={<GitCompareArrows className="size-4" />} onClick={() => setOpen(true)}>
        Yapılandırma farkları
      </Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Yapılandırmalar nerede ayrılıyor?" width={980}>
        <p>{catalog.items.length - rows.length} kalem üç öneride de aynı. Aşağıdaki {rows.length} kalem farklı.</p>
        <div className="mt-3 overflow-x-auto">
          <table className="table min-w-[720px]">
            <thead>
              <tr>
                <th className="w-[22%]">Kalem</th>
                {TIERS.map((t) => (
                  <th key={t} className="w-[26%]">
                    {catalog.tiers[t].name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((i) => (
                <tr key={i.id}>
                  <td>
                    <button type="button" className="text-left font-medium text-ink hover:text-cyan" onClick={() => (setOpen(false), onItem(i.id))}>
                      {i.name}
                    </button>
                  </td>
                  {TIERS.map((t) => {
                    const p = catalog.tiers[t].picks[i.id];
                    return (
                      <td key={t} className={p ? "text-soft" : "text-faint"}>
                        {p ? `${p.qty > 1 ? `${p.qty} × ` : ""}${i.options.find((o) => o.id === p.option)?.name}` : "Yok"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Dialog>
    </>
  );
}
