import { Box, ExternalLink, FileText, Pencil, RotateCcw, Wrench } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { cx, date, dateTime, fmt } from "@/lib/format";
import { Button, IconButton, Segmented } from "@/ui/controls";
import { Note, Tag } from "@/ui/surface";
import { CheckRow } from "./Checks";
import { type Catalog, type Edit, type Item, type Line, lira, type MaterialsState, type Offer, type PriceInfo, type Product, SOURCE, stockText, type useCheckJob } from "./data";
import { Thumb } from "./Thumb";

const LINK = "inline-flex items-center gap-1 text-cyan hover:underline";
const INPUT = "h-8 w-full rounded-[4px] border border-line-strong bg-void/70 px-2.5 text-[13px] text-ink placeholder:text-faint hover:border-soft/60 focus:border-cyan focus:outline-none";
/** "1.234,56" ve "1234.56" yazımlarını kabul eder */
const parse = (s: string) => {
  const t = s.trim().replace(/\s/g, "");
  const v = Number(t.includes(",") ? t.replace(/\./g, "").replace(",", ".") : t);
  return t && Number.isFinite(v) && v > 0 ? v : null;
};

function PriceTag({ p }: { p: PriceInfo }) {
  if (!p.source) return <span className="text-[12px] text-faint">Fiyat yok</span>;
  const s = SOURCE[p.source];
  return (
    <span className={cx("text-[12px]", { good: "text-good", ice: "text-ice", amber: "text-amber" }[s.tone as string] ?? "text-faint")} title={p.at ? (p.source === "arama" ? `${date(p.at)} tarihli arama kaydı` : dateTime(p.at)) : undefined}>
      {s.label}
      {p.source === "dogrulandi" && p.at ? `, ${dateTime(p.at)}` : ""}
    </span>
  );
}

function OfferRow({ offer, price, seller, chosen, onPick, edit }: { offer: Offer | null; price: PriceInfo; seller: string; chosen: boolean; onPick: () => void; edit: (v: number | null) => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  const stock = stockText(price.stock, price.stock_checked);
  const save = () => {
    const v = parse(draft ?? "");
    if (v !== null || draft?.trim() === "") edit(v);
    setDraft(null);
  };
  return (
    <li className={cx("rounded-[5px] border p-2.5 transition-colors", chosen ? "border-cyan/50 bg-cyan/[0.05]" : "border-line hover:border-line-strong")}>
      <div className="flex items-start gap-2.5">
        <button type="button" role="radio" aria-checked={chosen} aria-label={`${seller} satıcısını kullan`} onClick={onPick} className={cx("mt-1 grid size-4 shrink-0 place-items-center rounded-full border", chosen ? "border-cyan" : "border-line-strong hover:border-soft")}>
          {chosen && <span className="size-2 rounded-full bg-cyan" />}
        </button>
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-3">
            {offer ? (
              <a href={offer.url} target="_blank" rel="noreferrer noopener" className={cx(LINK, "min-w-0 text-[13px] font-medium")}>
                <span className="truncate">{seller}</span> <ExternalLink className="size-3 shrink-0" />
              </a>
            ) : (
              <span className="text-[13px] font-medium text-ink">{seller}</span>
            )}
            <span className="flex shrink-0 items-center gap-1">
              <span className="num text-[14px] font-semibold text-ink">{lira(price.value)}</span>
              <IconButton small label="Fiyatı elle gir" onClick={() => setDraft(price.value ? String(price.value).replace(".", ",") : "")}>
                <Pencil className="size-3" />
              </IconButton>
            </span>
          </div>
          <div className="mt-0.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
            <PriceTag p={price} />
            <span className={cx("text-[12px]", { good: "text-good", alert: "text-alert", amber: "text-amber" }[stock.tone as string] ?? "text-faint")}>{stock.label}</span>
          </div>
          {draft !== null && (
            <form
              className="mt-2 flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                save();
              }}
            >
              <input autoFocus inputMode="decimal" aria-label="Birim fiyat, KDV dahil TL" placeholder="KDV dahil birim fiyat" value={draft} onChange={(e) => setDraft(e.target.value)} className={INPUT} />
              <Button size="sm" type="submit" variant="primary">
                Kaydet
              </Button>
              {price.source === "manuel" && (
                <Button size="sm" onClick={() => (edit(null), setDraft(null))}>
                  Sil
                </Button>
              )}
            </form>
          )}
          {price.error && <p className="mt-1 text-[12px] leading-4 text-faint">Son denetim ({dateTime(price.checked_at ?? 0)}): {price.error}</p>}
          {offer?.note && <p className="mt-1 text-[12px] leading-4 text-faint">{offer.note}</p>}
        </div>
      </div>
    </li>
  );
}

const Specs = ({ p }: { p: Product }) => (
  <dl className="text-[12.5px] leading-5">
    {[["Marka", p.brand], ["Model", p.model], ...p.specs].map(([k, v]) => (
      <div key={k} className="flex justify-between gap-4 border-t border-line/70 py-1 first:border-t-0">
        <dt className="shrink-0 text-soft">{k}</dt>
        <dd className="min-w-0 text-right text-ink">{v}</dd>
      </div>
    ))}
  </dl>
);

function Alternative({ item, p, line, state, catalog, onPick }: { item: Item; p: Product; line: Line; state: MaterialsState; catalog: Catalog; onPick: () => void }) {
  const [open, setOpen] = useState(false);
  const offers = p.offers.map((f) => ({ f, i: state.prices[f.id] })).sort((a, b) => Number(a.i.value === null) - Number(b.i.value === null) || Number(a.i.stock === "yok") - Number(b.i.stock === "yok") || (a.i.value ?? 0) - (b.i.value ?? 0));
  const best = p.make ? null : (offers[0]?.i.value ?? state.prices[p.id]?.value ?? null);
  const sold = offers.length > 0 && offers.every((o) => o.i.stock === "yok");
  return (
    <li className="rounded-[5px] border border-line">
      <div className="flex items-center gap-3 p-2.5">
        <Thumb item={item.id} option={p.id} photo={state.photos[p.id]} className="h-11 w-14 shrink-0" />
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="min-w-0 flex-1 text-left">
          <span className="block text-[13px] font-medium leading-[18px] text-ink">{p.name}</span>
          <span className="mt-0.5 block text-[12px] leading-4 text-faint">
            {p.make ? "Kendi üretiminiz" : best === null ? "Fiyat yok" : `${lira(best)}, ${offers.length} satıcı`}
            {sold && <span className="text-alert"> · tükendi</span>}
          </span>
        </button>
        <Button size="sm" onClick={onPick}>
          Bunu kullan
        </Button>
      </div>
      {open && (
        <div className="border-t border-line px-3 pb-3 pt-1.5">
          <Specs p={p} />
          {p.caution && <Note level="warning" className="mt-2 !p-2.5 !text-[12.5px]">{p.caution}</Note>}
          {p.note && <p className="mt-2 text-[12.5px] leading-[18px] text-soft">{p.note}</p>}
          <ul className="mt-2 space-y-1">
            {offers.map(({ f, i }) => (
              <li key={f.id} className="flex items-baseline justify-between gap-3 text-[12.5px]">
                <a href={f.url} target="_blank" rel="noreferrer noopener" className={LINK}>
                  {catalog.sellers[f.seller].name} <ExternalLink className="size-3" />
                </a>
                <span className="num text-soft">
                  {lira(i.value)} {i.stock === "yok" && <span className="text-alert">tükendi</span>}
                </span>
              </li>
            ))}
          </ul>
          {!line.made && p.units && p.units > 1 ? <p className="mt-2 text-[12px] text-faint">Bir pakette {fmt(p.units)} birim var, adet buna göre hesaplanır.</p> : null}
        </div>
      )}
    </li>
  );
}

function Buying({ item, state, edit }: { item: Item; state: MaterialsState; edit: Edit }) {
  const now = state.purchases[item.id];
  // Yazılanlar ayrı tutulur: bir alan kaydedilirken gelen yanıt öteki alanda yazılmakta olanı silmez
  const [draft, setDraft] = useState<{ paid?: string; note?: string }>({});
  const paid = draft.paid ?? (now?.paid ? String(now.paid).replace(".", ",") : "");
  const note = draft.note ?? now?.note ?? "";
  const setPaid = (v: string) => setDraft((d) => ({ ...d, paid: v }));
  const setNote = (v: string) => setDraft((d) => ({ ...d, note: v }));
  const save = (status = now?.status ?? "bekliyor") => edit.purchase(item.id, { status, note, paid: parse(paid) });
  return (
    <div>
      <Segmented
        label="Satın alma durumu"
        stretch
        value={now?.status ?? "bekliyor"}
        options={[
          { value: "bekliyor", label: "Alınmadı" },
          { value: "siparis", label: "Sipariş verildi" },
          { value: "geldi", label: "Elimde" },
        ]}
        onChange={(v) => void save(v)}
      />
      {(now?.status ?? "bekliyor") !== "bekliyor" && (
        <div className="mt-2 grid grid-cols-[120px_1fr] gap-2">
          <input aria-label="Ödenen toplam tutar" inputMode="decimal" placeholder="Ödenen, TL" value={paid} onChange={(e) => setPaid(e.target.value)} onBlur={() => void save()} className={INPUT} />
          <input aria-label="Satın alma notu" placeholder="Not: sipariş no, teslim tarihi" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} onBlur={() => void save()} className={INPUT} />
        </div>
      )}
    </div>
  );
}

const Head = ({ children, aside }: { children: React.ReactNode; aside?: React.ReactNode }) => (
  <div className="mb-2 mt-5 flex items-baseline justify-between gap-3">
    <h3 className="text-[13px] font-semibold text-ink">{children}</h3>
    {aside}
  </div>
);

export function Detail({ item, line, state, catalog, edit, check }: { item: Item; line: Line; state: MaterialsState; catalog: Catalog; edit: Edit; check: ReturnType<typeof useCheckJob> }) {
  const product = item.options.find((o) => o.id === line.option) ?? item.options[0];
  const others = item.options.filter((o) => o.id !== product.id);
  const photo = state.photos[product.id];
  const checks = state.checks.filter((c) => c.items.includes(item.id));
  return (
    <div className="text-[13px] leading-5 text-soft">
      <figure>
        <Thumb item={item.id} option={product.id} photo={photo} className="aspect-[16/10] w-full" />
        <figcaption className="mt-1.5 text-[12px] text-faint">{photo ? `Fotoğraf: ${catalog.sellers[photo.seller].name}` : "Temsili çizim. Ürün fotoğrafı satıcı sayfası okunduğunda eklenir."}</figcaption>
      </figure>
      <div className="mt-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[12px] text-faint">{item.name}</p>
          <h2 className="text-[16px] font-semibold leading-[22px] text-ink">{product.name}</h2>
        </div>
        {line.changed && (
          <Button size="sm" variant="quiet" icon={<RotateCcw className="size-3.5" />} onClick={() => void edit.reset(item.id)}>
            Öneriye dön
          </Button>
        )}
      </div>
      <p className="mt-2">{item.why}</p>
      <p className="mt-1.5">
        <span className="text-faint">Yeri: </span>
        {item.where}
      </p>
      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[12.5px]">
        {item.parts[0] && (
          <Link to={`/laboratuvar?parca=${item.parts[0]}`} className={LINK}>
            <Box className="size-3.5" /> 3B modelde göster
          </Link>
        )}
        <Link to={`/uretim?adim=${item.step}`} className={LINK}>
          <Wrench className="size-3.5" /> Montaj adımı
        </Link>
        {product.source && (
          <a href={product.source.url} target="_blank" rel="noreferrer noopener" className={LINK}>
            <FileText className="size-3.5" /> {product.source.label}
          </a>
        )}
      </div>
      {product.caution && <Note level="warning" className="mt-3">{product.caution}</Note>}
      {product.note && <Note className="mt-3">{product.note}</Note>}

      <Head>Teknik özellikler</Head>
      <Specs p={product} />
      {!product.source && !product.make && <p className="mt-1.5 text-[12px] leading-4 text-faint">Özellikler satıcı açıklamasından alındı. Üretici belgesi bulunamadı.</p>}

      <Head
        aside={
          !__WEB__ &&
          product.offers.length > 0 && (
            <Button size="sm" variant="quiet" busy={check.busy || check.job?.running} onClick={() => void check.start({ scope: "kalem", item: item.id })}>
              Fiyatları doğrula
            </Button>
          )
        }
      >
        {product.make ? "Maliyet" : "Satıcılar"}
      </Head>
      {product.make ? (
        <p>{product.make}</p>
      ) : (
        <ul className="space-y-2" role="radiogroup" aria-label="Satıcı">
          {(product.offers.length ? product.offers : [null]).map((f) => {
            const key = f?.id ?? product.id;
            return <OfferRow key={key} offer={f} price={state.prices[key]} seller={f ? catalog.sellers[f.seller].name : "Çevrim içi satıcı bulunamadı"} chosen={line.offer === key} onPick={() => void edit.line(item.id, { offer: f ? f.id : null })} edit={(v) => void edit.price(key, v)} />;
          })}
        </ul>
      )}

      {others.length > 0 && (
        <>
          <Head aside={<span className="text-[12px] text-faint">{others.length} ürün</span>}>Alternatifler</Head>
          <ul className="space-y-2">
            {others.map((p) => (
              <Alternative key={p.id} item={item} p={p} line={line} state={state} catalog={catalog} onPick={() => void edit.line(item.id, { option: p.id })} />
            ))}
          </ul>
        </>
      )}

      {checks.length > 0 && (
        <>
          <Head>Mühendislik denetimi</Head>
          <ul className="space-y-2">
            {checks.map((c) => (
              <CheckRow key={c.id} c={c} />
            ))}
          </ul>
        </>
      )}

      {!product.make && (
        <>
          <Head aside={state.purchases[item.id] && <Tag tone={state.purchases[item.id].status === "geldi" ? "good" : "ice"}>{state.purchases[item.id].status === "geldi" ? "Elimde" : "Yolda"}</Tag>}>Satın alma</Head>
          <Buying item={item} state={state} edit={edit} />
        </>
      )}
    </div>
  );
}
