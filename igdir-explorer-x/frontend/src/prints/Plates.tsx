import { Download } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { save } from "@/lib/download";
import { fmt } from "@/lib/format";
import { Button } from "@/ui/controls";
import { useAction } from "@/ui/surface";
import { type Cut, type CutPlate, mass, mm, type PrintsState } from "./data";

const Shape = ({ c, ...rest }: { c: Cut } & React.SVGProps<SVGRectElement>) => <rect x={c.x - c.w / 2} y={-c.y - c.h / 2} width={c.w} height={c.h} rx={c.r} {...rest} />;

function Drawing({ plate, over, onOver }: { plate: CutPlate; over: string | null; onOver: (name: string | null) => void }) {
  const { x, y, w, h } = plate.outline;
  const pad = Math.max(w, h) * 0.02 + 2;
  return (
    <svg viewBox={`${x - w / 2 - pad} ${-y - h / 2 - pad} ${w + 2 * pad} ${h + 2 * pad}`} role="img" aria-label={`${plate.name} kesim çizimi`} className="max-h-[360px] w-full">
      <Shape c={plate.outline} fill="#16232f" stroke="var(--color-ice)" strokeWidth={1.4} vectorEffect="non-scaling-stroke" />
      {plate.holes.map((c, i) => (
        <Shape key={i} c={c} fill="#04070c" stroke={over === c.name ? "var(--color-cyan)" : "#7d95a8"} strokeWidth={over === c.name ? 2 : 1} vectorEffect="non-scaling-stroke" onPointerEnter={() => onOver(c.name)} onPointerLeave={() => onOver(null)} />
      ))}
    </svg>
  );
}

function PlateCard({ plate }: { plate: CutPlate }) {
  const [over, setOver] = useState<string | null>(null);
  const [get, busy] = useAction(() => save(`/api/prints/plaka/${plate.id}.dxf`));
  const kinds = new Map<string, { n: number; c: Cut }>();
  for (const c of plate.holes) kinds.set(c.name, { n: (kinds.get(c.name)?.n ?? 0) + 1, c });
  return (
    <section className="grid gap-x-6 gap-y-4 rounded-[6px] border border-line bg-plate/70 p-4 md:grid-cols-[minmax(0,3fr)_minmax(240px,2fr)]">
      <div className="min-w-0 self-center">
        <Drawing plate={plate} over={over} onOver={setOver} />
      </div>
      <div className="min-w-0">
        <h2 className="text-[15px] font-semibold text-ink">{plate.name}</h2>
        <p className="num mt-0.5 text-[13px] text-soft">
          {plate.qty} adet, {fmt(plate.outline.w)} x {fmt(plate.outline.h)} x {fmt(plate.thick_mm)} mm, {plate.qty > 1 ? "tanesi " : ""}{mass(plate.grams)}
        </p>
        {plate.note && <p className="mt-1.5 text-[13px] leading-[19px] text-soft">{plate.note}</p>}
        <Button size="sm" className="mt-3" icon={<Download className="size-3.5" />} busy={busy} onClick={() => void get()} aria-label={`${plate.name} DXF dosyasını indir`}>
          DXF indir
        </Button>
        <ul className="mt-3 text-[13px] leading-5">
          {[...kinds].map(([name, { n, c }]) => (
            <li key={name} onPointerEnter={() => setOver(name)} onPointerLeave={() => setOver(null)} className={`flex items-baseline justify-between gap-3 border-b border-line/60 py-1 transition-colors ${over === name ? "text-cyan" : "text-soft"}`}>
              <span>{name}</span>
              <span className="num shrink-0">{n} x {c.w === c.h ? `Ø${mm(c.w)}` : `${mm(c.w)} x ${mm(c.h)}`}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function Metal({ state }: { state: PrintsState }) {
  return (
    <div className="grid items-start gap-6 pb-14 xl:grid-cols-[minmax(0,1fr)_400px]">
      <div className="space-y-4">
        <p className="max-w-[78ch] text-[14px] leading-[22px] text-soft">
          Plakalar 3 mm alüminyum levhadan lazer, su jeti ya da freze ile kesilir. Delik yerleri baskı parçalarının cıvatalarıyla aynı modelden gelir. Elle kesecekseniz çizimi 1:1 bastırıp levhaya yapıştırın.
        </p>
        {state.plates.map((p) => <PlateCard key={p.id} plate={p} />)}
      </div>
      <section className="rounded-[6px] border border-line bg-plate/70 p-4">
        <h2 className="text-[15px] font-semibold text-ink">Cıvata dökümü</h2>
        <p className="mt-1 text-[13px] leading-[19px] text-soft">Baskı parçalarını bağlayan cıvatalar, rover'ın tamamı için. Boya tıklayınca malzeme listesindeki ürün açılır.</p>
        <table className="num mt-3 w-full text-[13px]">
          <thead>
            <tr className="border-b border-line-strong text-left text-[12px] text-faint">
              <th className="py-1.5 font-medium">Cıvata</th>
              <th className="py-1.5 text-right font-medium">Adet</th>
              <th className="py-1.5 text-right font-medium">Somun</th>
            </tr>
          </thead>
          <tbody>
            {state.screws.map((s) => (
              <tr key={s.size} className="border-b border-line/60">
                <td className="py-1.5"><Link to={`/malzeme?kalem=${s.item}`} className="text-ink underline decoration-line-strong underline-offset-[3px] transition-colors hover:text-cyan hover:decoration-cyan">{s.size}</Link></td>
                <td className="py-1.5 text-right text-ink">{s.qty}</td>
                <td className="py-1.5 text-right text-soft">{s.nuts || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-[12.5px] leading-[18px] text-faint">Şasi köşe bağlantıları, plakaların M5 cıvataları ve elektronik kartların cıvataları bu dökümde yoktur. Onlar kılavuzun ilgili adımındadır.</p>
      </section>
    </div>
  );
}
