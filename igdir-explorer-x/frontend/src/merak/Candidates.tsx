import { useState } from "react";
import { cx, fmt } from "@/lib/format";
import type { Candidate, CriterionId, Decision } from "@/lib/types";
import { Segmented } from "@/ui/controls";
import { Plate, Tag } from "@/ui/surface";

export const CRITERIA: { id: CriterionId; name: string; color: string; hint: string }[] = [
  { id: "science", name: "Bilimsel değer", color: "var(--color-s1)", hint: "Beklenen değer × aynı türden alınan numuneye göre yenilik" },
  { id: "info", name: "Bilinmeyen alan", color: "var(--color-s2)", hint: "Rota boyunca ilk kez görülecek alan" },
  { id: "risk", name: "Engel riski", color: "var(--color-s3)", hint: "Rotada olay yaşanma olasılığı düştükçe puan artar" },
  { id: "energy", name: "Enerji", color: "var(--color-s4)", hint: "Gidiş, numune ve uzayan dönüşün kalan enerjiye oranı düştükçe puan artar" },
  { id: "time", name: "Süre", color: "var(--color-s5)", hint: "Gidiş ve numune süresinin kalan süreye oranı düştükçe puan artar" },
  { id: "memory", name: "Keşif hafızası", color: "var(--color-s6)", hint: "Daha önce incelenmemiş, başarısız olunmamış bölge puan kazandırır" },
];
const HORIZON = { name: "Görev ufku", color: "#8fa3b5", hint: "Önce buraya gidilirse kalan bütçeyle toplanabilecek toplam değer" };

/** Toplam puanı oluşturan parçalar */
export function parts(c: Candidate, d: Decision) {
  const hw = d.horizon_weight;
  return [...CRITERIA.map((k) => ({ ...k, value: c.criteria[k.id].points * (1 - hw), text: c.criteria[k.id].text })), { ...HORIZON, id: "horizon" as const, value: hw * 100 * c.horizon, text: `${c.plan.length} hedeflik sıra: ${c.plan.join(" → ")}` }];
}

export function Candidates({ d, selected, onSelect }: { d: Decision; selected: string | null; onSelect: (id: string | null) => void }) {
  const [mode, setMode] = useState<"chart" | "table">("chart");
  return (
    <Plate title="Adaylar" meta={`${d.candidates.length} hedef, ${fmt(d.elapsed_ms)} ms`} actions={<Segmented label="Gösterim" value={mode} onChange={setMode} options={[{ value: "chart", label: "Grafik" }, { value: "table", label: "Tablo" }]} />}>
      <div className="mb-2 flex flex-wrap gap-x-3 gap-y-0.5 text-[11.5px] text-soft">
        {[...CRITERIA, HORIZON].map((k) => (
          <span key={k.name} title={k.hint} className="inline-flex items-center gap-1.5">
            <span className="size-2 rounded-[2px]" style={{ background: k.color }} />
            {k.name}
          </span>
        ))}
      </div>
      {mode === "chart" ? (
        <ul>
          {d.candidates.map((c) => (
            <Bar key={c.id} c={c} d={d} open={selected === c.id} onClick={() => onSelect(selected === c.id ? null : c.id)} />
          ))}
        </ul>
      ) : (
        <Matrix d={d} />
      )}
    </Plate>
  );
}

function Bar({ c, d, open, onClick }: { c: Candidate; d: Decision; open: boolean; onClick: () => void }) {
  const [hover, setHover] = useState<string | null>(null);
  const out = c.status === "rejected";
  const list = parts(c, d);
  const h = list.find((p) => p.id === hover);
  return (
    <li className={cx("border-t border-line/70 first:border-t-0", c.status === "selected" && "bg-cyan/[0.05]")}>
      <button type="button" aria-expanded={open} onClick={onClick} className="grid w-full grid-cols-[34px_minmax(0,1fr)_52px] items-center gap-x-2 px-2 py-2 text-left hover:bg-white/[0.03]">
        <span className={cx("grid size-7 place-items-center rounded-full border text-[13px] font-semibold", c.status === "selected" ? "border-cyan bg-cyan text-void" : out ? "border-line-strong text-faint" : "border-ice/60 text-ink")}>{c.id}</span>
        <span className="min-w-0">
          <span className="flex items-baseline justify-between gap-2 text-[13px] leading-5">
            <span className={cx("truncate", out ? "text-faint" : "text-ink")}>
              {c.name}
              <span className={cx("ml-2 text-[12px]", out ? "text-amber" : "text-soft")}>{out ? `Elendi: ${c.rejected}` : c.verdict}</span>
            </span>
          </span>
          <span className="relative mt-1 flex h-3 w-full gap-[2px]" onPointerLeave={() => setHover(null)}>
            {list.map((p) => (
              <span
                key={p.id}
                onPointerEnter={() => setHover(p.id)}
                className={cx("h-full first:rounded-l-[2px] last:rounded-r-[4px]", out && "opacity-30 grayscale")}
                style={{ width: `calc(${p.value}% - 2px)`, minWidth: p.value > 0.3 ? 1 : 0, background: p.color }}
              />
            ))}
            {h && (
              <span className="pointer-events-none absolute bottom-full left-0 z-20 mb-1 max-w-full truncate rounded-[4px] border border-line-strong bg-raised px-2 py-1 text-[12px] leading-4 text-ink shadow-lg">
                {h.name}: <span className="num font-medium">{fmt(h.value, 1)}</span> puan <span className="text-soft">({h.text})</span>
              </span>
            )}
          </span>
        </span>
        <span className={cx("num text-right text-[17px] font-semibold", out ? "text-faint" : "text-ink")}>{fmt(c.score, 1)}</span>
      </button>
      {open && <Detail c={c} d={d} />}
    </li>
  );
}

function Detail({ c, d }: { c: Candidate; d: Decision }) {
  return (
    <div className="px-2 pb-3 pl-[44px]">
      <table className="w-full text-[12.5px] leading-5">
        <tbody>
          {CRITERIA.map((k) => {
            const v = c.criteria[k.id];
            return (
              <tr key={k.id} className="border-t border-line/60" title={k.hint}>
                <td className="py-1 pr-2 text-soft">{k.name}</td>
                <td className="num py-1 pr-2 text-ink">{v.text}</td>
                <td className="w-24 py-1">
                  <span className="block h-1.5 overflow-hidden rounded-[2px] bg-line">
                    <span className="block h-full rounded-[2px]" style={{ width: `${v.max ? (v.points / v.max) * 100 : 0}%`, background: k.color }} />
                  </span>
                </td>
                <td className="num w-20 py-1 text-right text-soft">
                  <span className="font-medium text-ink">{fmt(v.points, 1)}</span> / {fmt(v.max, 1)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mt-2 text-[12.5px] leading-[18px] text-soft">
        {c.need && (
          <>
            Gidiş, numune ve güvenli dönüş için <span className="num text-ink">{fmt(c.need.energy_wh, 2)} Wh</span> ve <span className="num text-ink">{fmt(c.need.time_s / 60, 1)} dk</span> gerekir; eldeki <span className="num">{fmt(d.constraints.energy_wh, 2)} Wh</span> ve <span className="num">{fmt(d.constraints.time_s / 60, 1)} dk</span>.{" "}
          </>
        )}
        {c.status !== "rejected" && (
          <>
            Belirsizlik denemelerinin <span className="num text-ink">%{fmt(c.p_best * 100)}</span> kadarında en iyi aday çıktı.{" "}
          </>
        )}
        {c.belief.observed ? "Değer tahmini uzaktan gözlemle güncellendi." : "Değer tahmini yörünge verisine dayanıyor."}
      </p>
    </div>
  );
}

function Matrix({ d }: { d: Decision }) {
  return (
    <div className="overflow-x-auto">
      <table className="table num whitespace-nowrap">
        <thead>
          <tr>
            <th className="text-left">Hedef</th>
            {CRITERIA.map((k) => (
              <th key={k.id} title={k.hint} className="r">
                {k.name}
              </th>
            ))}
            <th className="r" title={HORIZON.hint}>
              Ufuk
            </th>
            <th className="r">Toplam</th>
          </tr>
        </thead>
        <tbody>
          {d.candidates.map((c) => (
            <tr key={c.id}>
              <td className="text-left">
                <span className="font-semibold text-ink">{c.id}</span> <span className="text-soft">{c.name}</span> {c.status === "selected" && <Tag tone="cyan">Seçildi</Tag>}
                {c.status === "rejected" && <Tag title={c.rejected ?? undefined}>Elendi</Tag>}
              </td>
              {parts(c, d).map((p) => (
                <td key={p.id} title={p.text} className="r">
                  {fmt(p.value, 1)}
                </td>
              ))}
              <td className="r font-semibold text-ink">{fmt(c.score, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
