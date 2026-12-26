import { Check as Tick, Minus, PackageCheck, Plus, Truck } from "lucide-react";
import { memo, useEffect, useState } from "react";
import { cx, fmt } from "@/lib/format";
import { CheckIcon } from "./Checks";
import { type Catalog, type Check, CHECK, type Edit, type Item, type Line, lira, type MaterialsState, SOURCE, stockText } from "./data";
import { Thumb } from "./Thumb";

const TEXT: Record<string, string> = { good: "text-good", alert: "text-alert", amber: "text-amber", ice: "text-ice", mute: "text-faint", cyan: "text-cyan" };

function Quantity({ line, onChange }: { line: Line; onChange: (qty: number) => Promise<boolean> }) {
  const [draft, setDraft] = useState(String(line.qty));
  useEffect(() => setDraft(String(line.qty)), [line.qty]);
  // Düğmeler ekrandaki sayıdan sürer: hızlı tıklamada sunucunun yanıtı beklenmez, hiçbir tıklama boşa gitmez
  const now = Math.round(Number(draft)) || line.qty;
  const save = async (v: number) => {
    setDraft(String(v));
    if (!(await onChange(v))) setDraft(String(line.qty));
  };
  const commit = () => {
    const v = Math.round(Number(draft));
    if (v === line.qty) return;
    if (v >= 1 && v <= 999) void save(v);
    else setDraft(String(line.qty));
  };
  const btn = "grid h-7 w-6 place-items-center text-soft transition-colors hover:text-cyan disabled:opacity-30";
  return (
    <div className="flex h-7 w-[84px] items-center rounded-[4px] border border-line-strong bg-void/50">
      <button type="button" aria-label="Azalt" disabled={now <= 1} onClick={() => void save(now - 1)} className={btn}>
        <Minus className="size-3" />
      </button>
      <input aria-label="Adet" inputMode="numeric" value={draft} onChange={(e) => setDraft(e.target.value)} onBlur={commit} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} className="num w-full min-w-0 bg-transparent text-center text-[13px] font-medium text-ink outline-none" />
      <button type="button" aria-label="Artır" disabled={now >= 999} onClick={() => void save(now + 1)} className={btn}>
        <Plus className="size-3" />
      </button>
    </div>
  );
}

interface RowProps {
  item: Item;
  line: Line;
  catalog: Catalog;
  photo?: { at: number };
  status?: "bekliyor" | "siparis" | "geldi";
  /** Kalemle ilgili en ağır denetim sonucu */
  issue?: Check;
  selected: boolean;
  onSelect: (id: string) => void;
  edit: Edit;
}

const Row = memo(function Row({ item, line, catalog, photo, status, issue, selected, onSelect, edit }: RowProps) {
  const p = item.options.find((o) => o.id === line.option) ?? item.options[0];
  const offer = p.offers.find((f) => f.id === line.offer);
  const stock = stockText(line.stock, line.stock_checked);
  const source = line.source ? SOURCE[line.source] : null;
  return (
    <li className={cx("relative border-t border-line/80 transition-colors [contain-intrinsic-size:auto_72px] [content-visibility:auto] first:border-t-0", selected ? "bg-cyan/[0.055]" : "hover:bg-white/[0.02]")}>
      {selected && <span className="absolute inset-y-0 left-0 w-0.5 bg-cyan" />}
      <div className="flex items-center gap-3 px-3 py-2.5">
        <button type="button" role="checkbox" aria-checked={line.included} aria-label={`${item.name} listede`} title={line.included ? "Listeden çıkar" : "Listeye ekle"} onClick={() => void edit.line(item.id, { included: !line.included })} className={cx("grid size-[18px] shrink-0 place-items-center rounded-[3px] border transition-colors", line.included ? "border-cyan bg-cyan text-void" : "border-line-strong bg-void hover:border-soft")}>
          {line.included && <Tick className="size-3" strokeWidth={3} />}
        </button>
        <button type="button" onClick={() => onSelect(item.id)} aria-pressed={selected} className={cx("flex min-w-0 flex-1 items-center gap-3 text-left", !line.included && "opacity-45")}>
          <Thumb item={item.id} option={p.id} photo={photo} className="h-[46px] w-[60px] shrink-0" />
          <span className="min-w-0 flex-1">
            <span className="flex items-center gap-1.5 text-[12px] leading-4 text-faint">
              <span className="truncate">{item.name}</span>
              {issue && issue.status !== "ok" && (
                <span title={`${CHECK[issue.status].label}: ${issue.title}`}>
                  <CheckIcon status={issue.status} className="!size-3.5" />
                </span>
              )}
              {status === "siparis" && <Truck className="size-3.5 shrink-0 text-ice" aria-label="Sipariş verildi" />}
              {status === "geldi" && <PackageCheck className="size-3.5 shrink-0 text-good" aria-label="Elimde" />}
            </span>
            <span className="mt-0.5 line-clamp-2 text-[13.5px] font-medium leading-[18px] text-ink">{p.name}</span>
            <span className="mt-0.5 block truncate text-[12px] leading-4 text-faint">
              {line.made ? "Kendi üretiminiz" : offer ? catalog.sellers[offer.seller].name : "Çevrim içi satıcı yok"}
              {!line.made && <span className={TEXT[stock.tone]}> · {stock.label}</span>}
            </span>
          </span>
        </button>
        <div className={cx("flex shrink-0 items-center gap-3 max-sm:flex-col max-sm:items-end max-sm:gap-1.5", !line.included && "opacity-45")}>
          <Quantity line={line} onChange={(qty) => edit.line(item.id, { qty })} />
          <div className="w-[118px] text-right">
            <div className="num text-[14px] font-semibold leading-5 text-ink">{line.made ? "—" : line.total === null ? "Fiyat yok" : lira(line.total)}</div>
            {!line.made && line.unit_price !== null && line.qty > 1 && <div className="num text-[12px] leading-4 text-faint">birim {lira(line.unit_price)}</div>}
            {source && !line.made && <div className={cx("text-[11.5px] leading-4", TEXT[source.tone])}>{source.short}</div>}
          </div>
        </div>
      </div>
    </li>
  );
});

export function List({ items, state, catalog, selected, onSelect, edit }: { items: Item[]; state: MaterialsState; catalog: Catalog; selected: string | null; onSelect: (id: string) => void; edit: Edit }) {
  const lines = new Map(state.lines.map((l) => [l.item, l]));
  const issues = new Map<string, Check>();
  for (const c of state.checks) for (const i of c.items) if (!issues.has(i) || CHECK[c.status].order < CHECK[issues.get(i)!.status].order) issues.set(i, c);
  return (
    <div className="space-y-3">
      {catalog.categories.map((c) => {
        const rows = items.filter((i) => i.category === c.id);
        if (!rows.length) return null;
        return (
          <section key={c.id} className="glass overflow-hidden" aria-labelledby={`kategori-${c.id}`}>
            <header className="flex items-baseline justify-between gap-4 border-b border-line px-3 py-2.5">
              <div className="min-w-0">
                <h2 id={`kategori-${c.id}`} className="text-[14px] font-semibold text-ink">
                  {c.name}
                </h2>
                <p className="text-[12.5px] leading-[18px] text-faint">{c.summary}</p>
              </div>
              <span className="num shrink-0 text-[13px] font-medium text-soft">{lira(Math.round(state.totals.by_category[c.id]))}</span>
            </header>
            <ul>
              {rows.map((i) => (
                <Row key={i.id} item={i} line={lines.get(i.id)!} catalog={catalog} photo={state.photos[lines.get(i.id)!.option]} status={state.purchases[i.id]?.status} issue={issues.get(i.id)} selected={selected === i.id} onSelect={onSelect} edit={edit} />
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

/** Kategori süzgeci aynı zamanda maliyet dağılımını gösterir */
export function Categories({ catalog, state, value, onChange }: { catalog: Catalog; state: MaterialsState; value: string | null; onChange: (id: string | null) => void }) {
  const max = Math.max(...Object.values(state.totals.by_category), 1);
  const lines = new Map(state.lines.map((l) => [l.item, l]));
  return (
    <ul className="space-y-0.5">
      {catalog.categories.map((c) => {
        const v = state.totals.by_category[c.id];
        const n = catalog.items.filter((i) => i.category === c.id && lines.get(i.id)?.included).length;
        const on = value === c.id;
        return (
          <li key={c.id}>
            <button type="button" aria-pressed={on} onClick={() => onChange(on ? null : c.id)} title={`${n} kalem, toplamın yüzde ${fmt((v / Math.max(state.totals.total, 1)) * 100)} kadarı`} className={cx("w-full rounded-[4px] px-2 py-1.5 text-left transition-colors", on ? "bg-cyan/10" : "hover:bg-white/[0.04]")}>
              <span className="flex items-baseline justify-between gap-2 text-[12.5px] leading-[18px]">
                <span className={cx("truncate", on ? "font-medium text-cyan" : "text-ink")}>{c.name}</span>
                <span className="num shrink-0 text-soft">{lira(Math.round(v))}</span>
              </span>
              <span className="mt-1 block h-1.5">
                <span className="block h-full rounded-r-[3px] bg-s1 transition-[width] duration-300" style={{ width: `${Math.max((v / max) * 100, 0.6)}%` }} />
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
