import { Download } from "lucide-react";
import { Link } from "react-router";
import { save } from "@/lib/download";
import { fmt } from "@/lib/format";

import { useAction } from "@/ui/surface";
import type { CutSet, Guide } from "./data";

const cm = (mm: number) => `${fmt(mm, Number.isInteger(mm) ? 0 : 1)} mm`;

/** Kesim planı: her çubuk 1 m, parçalar uzundan kısaya yerleştirilir */
export function CutPlan({ set, bar, kerf }: { set: CutSet; bar: number; kerf: number }) {
  return (
    <div>
      <p className="text-[13px] text-soft">
        <span className="font-medium text-ink">{set.title}:</span> {set.bars.length} adet {fmt(bar / 1000, 0)} m çubuk. Her kesimde {kerf} mm testere payı var.
      </p>
      <ol className="mt-2.5 space-y-1.5">
        {set.bars.map((b, i) => {
          const used = b.reduce((n, c) => n + c.length_mm + kerf, 0);
          return (
            <li key={i} className="flex h-8 w-full overflow-hidden rounded-[3px] border border-line-strong bg-void/60" aria-label={`${i + 1}. çubuk: ${b.map((c) => `${c.name} ${cm(c.length_mm)}`).join(", ")}`}>
              {b.map((c, k) => (
                <span key={k} title={`${c.name}, ${cm(c.length_mm)}`} style={{ width: `${(c.length_mm / bar) * 100}%`, marginRight: `${(kerf / bar) * 100}%` }} className="grid min-w-0 place-items-center overflow-hidden bg-[linear-gradient(180deg,#31475c,#22364a)] px-1">
                  <span className="num truncate text-[11.5px] font-medium text-ink">{fmt(c.length_mm, 0)}</span>
                </span>
              ))}
              {bar - used > 60 && <span className="grid flex-1 place-items-center overflow-hidden text-[11.5px] text-faint">artan</span>}
            </li>
          );
        })}
      </ol>
      <ul className="mt-3 grid gap-x-6 gap-y-1 text-[13px] sm:grid-cols-2">
        {set.cuts.map((c) => (
          <li key={c.name} className="flex items-baseline justify-between gap-3 border-b border-line/70 py-1">
            <span className="text-soft">{c.name}</span>
            <span className="num shrink-0 text-ink">{c.count} x {cm(c.length_mm)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Plates({ rows }: { rows: Guide["cutting"]["plates"] }) {
  const [get, busy] = useAction(save);
  return (
    <div>
      <p className="text-[13px] text-soft">
        <span className="font-medium text-ink">Alüminyum plakalar:</span> çizimleri ve delik listesi <Link to="/uretim/parcalar?gorunum=metal" className="text-cyan hover:underline">Plaka ve cıvata</Link> bölümünde.
      </p>
      <ul className="mt-2 grid gap-x-6 text-[13px] sm:grid-cols-2">
        {rows.map((p) => (
          <li key={p.id} className="flex items-center justify-between gap-3 border-b border-line/70 py-1.5">
            <span className="min-w-0">
              <span className="block text-soft">{p.name}</span>
              <span className="num block text-ink">{p.count} x {fmt(p.size_mm[0], 0)} x {fmt(p.size_mm[1], 0)} x {p.thick_mm} mm</span>
            </span>
            <button type="button" disabled={busy} onClick={() => void get(`/api/prints/plaka/${p.id}.dxf`)} aria-label={`${p.name} DXF dosyasını indir`} className="flex shrink-0 items-center gap-1.5 rounded-[4px] px-1.5 py-1 text-[12.5px] text-cyan transition-colors hover:bg-cyan/10 disabled:opacity-50">
              <Download className="size-3.5" /> DXF
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
