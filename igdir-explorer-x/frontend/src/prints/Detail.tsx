import { Download, Wrench } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";
import { Link } from "react-router";
import { save } from "@/lib/download";
import { fmt } from "@/lib/format";
import { Button } from "@/ui/controls";
import { Note, useAction } from "@/ui/surface";
import { hours, mass, type PrintEntry, type PrintPiece, type PrintsState, sizeText } from "./data";
import { DimField, GroupWarning, type SaveDims } from "./Dims";

const Block = ({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) => (
  <section className="mt-6">
    <h3 className="text-[13.5px] font-semibold text-ink">{title}</h3>
    {hint && <p className="mt-0.5 text-[12.5px] leading-[18px] text-soft">{hint}</p>}
    <div className="mt-1.5">{children}</div>
  </section>
);

const Fact = ({ name, children }: { name: string; children: ReactNode }) => (
  <div className="flex items-baseline justify-between gap-4 border-b border-line/60 py-1.5">
    <dt className="shrink-0 text-soft">{name}</dt>
    <dd className="num text-right text-ink">{children}</dd>
  </div>
);

export function Detail({ state, entry, piece, onSave, busy }: { state: PrintsState; entry: PrintEntry; piece: PrintPiece; onSave: SaveDims; busy: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => void box.current?.scrollTo(0, 0), [entry.id, piece.id]);
  const [get, getting] = useAction(save);
  const used = new Set(entry.dims);
  const groups = state.groups.map((g) => ({ ...g, dims: g.dims.filter((d) => used.has(d.id)) })).filter((g) => g.dims.length);
  const open = groups.flatMap((g) => g.dims).filter((d) => d.status === "olc").length;
  const base = `/api/prints/${entry.id}`;
  const shared = entry.pieces.filter((p) => p.needed).length > 1;

  return (
    <div ref={box} className="min-w-0 lg:h-full lg:overflow-y-auto lg:pb-8 lg:pr-1.5">
      <p className="text-[12.5px] text-soft">{entry.name}</p>
      <h2 className="mt-0.5 text-[20px] font-semibold leading-[26px] tracking-[-0.01em] text-ink">{piece.name}</h2>
      <Link to={`/uretim?adim=${entry.step}`} className="mt-1.5 inline-flex items-center gap-1.5 text-[13px] text-cyan hover:underline">
        <Wrench className="size-3.5" /> Kılavuzda {entry.step_no}. adım, {entry.step_title}
      </Link>

      {piece.problem && <Note level="critical" className="mt-3" title="Bu dosya üretilemiyor">{piece.problem} Son değiştirdiğiniz ölçüyü denetleyin.</Note>}
      {!piece.needed && <Note className="mt-3" title="Bu parçayı basmanız gerekmiyor">{piece.reason}</Note>}

      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="primary" disabled={!!piece.problem} busy={getting} icon={<Download className="size-4" />} onClick={() => void get(`${base}/${piece.id}.stl`)}>
          STL indir
        </Button>
        <Button disabled={!!piece.problem || getting} onClick={() => void get(`${base}/${piece.id}.3mf`)}>3MF indir</Button>
        {shared && <Button disabled={getting} onClick={() => void get(`${base}.zip`)}>Kalemin hepsi</Button>}
      </div>

      <dl className="mt-4 text-[13px]">
        <Fact name="Basılacak adet">{piece.qty}</Fact>
        <Fact name="Ölçüsü">{sizeText(piece.size)}</Fact>
        <Fact name="Malzeme">{entry.material}</Fact>
        <Fact name="Duvar ve doluluk">{piece.walls} çizgi, %{piece.infill}</Fact>
        <Fact name="Katman">{fmt(state.layer_mm, 1)} mm, desteksiz{entry.brim ? `, ${entry.brim} mm kenarlık` : ""}</Fact>
        <Fact name="Filaman">{mass(piece.grams)}{piece.qty > 1 && `, ${piece.qty} adet ${mass(piece.grams * piece.qty)}`}</Fact>
        <Fact name="Süre">{hours(piece.minutes)}{piece.qty > 1 && `, ${piece.qty} adet ${hours(piece.minutes * piece.qty)}`}</Fact>
      </dl>
      <p className="mt-1.5 text-[12px] leading-4 text-faint">{piece.estimated ? "Parça bu ölçülerle dilimlenmedi. Filaman ve süre hacimden tahmin edildi." : `Filaman ve süre ${state.slicer} sonucudur. Süre yazıcınıza göre değişir.`}</p>

      {(piece.note || entry.note) && (
        <Block title="Basarken ve takarken">
          <div className="space-y-1.5 text-[13px] leading-5 text-soft">
            {piece.note && <p>{piece.note}</p>}
            {entry.note && <p>{entry.note}</p>}
          </div>
        </Block>
      )}

      {groups.length > 0 && (
        <Block title="Bu parçayı belirleyen ölçüler" hint={open ? `${open} ölçü doğrulanmadı. Basmadan önce elinizdeki ürünü ölçün.` : undefined}>
          {groups.map((g) => (
            <div key={g.id} className="mt-2">
              <p className="text-[12.5px] font-medium text-soft">{g.product ?? g.name}</p>
              {(g.misfit || g.unknown) && <div className="my-1.5"><GroupWarning group={g} /></div>}
              <div className="divide-y divide-line/60">
                {g.dims.map((d) => <DimField key={d.id} dim={d} onSave={onSave} busy={busy} />)}
              </div>
            </div>
          ))}
        </Block>
      )}

      {entry.screws.length > 0 && (
        <Block title="Cıvatalar" hint={shared ? "Kalemin bütün parçaları için." : undefined}>
          <ul className="text-[13px] leading-5">
            {entry.screws.map((s, i) => (
              <li key={i} className="flex gap-3 border-b border-line/60 py-1.5">
                <span className="num w-[92px] shrink-0 text-ink">{s.qty} x {s.size.replace(" x ", "x")}</span>
                <span className="min-w-0 text-soft">{s.use}{s.nut ? "" : <span className="text-faint"> (somunsuz)</span>}</span>
              </li>
            ))}
          </ul>
        </Block>
      )}
    </div>
  );
}
