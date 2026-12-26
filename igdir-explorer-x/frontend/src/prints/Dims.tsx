import { RotateCcw } from "lucide-react";
import { useEffect, useId, useState } from "react";
import { Link } from "react-router";
import { cx } from "@/lib/format";
import { IconButton, Segmented } from "@/ui/controls";
import { Empty, Note, Tag, toast } from "@/ui/surface";
import { type Dim, type DimGroup, mm, type PrintsState, STATUS } from "./data";

export type SaveDims = (values: Record<string, number | null>) => Promise<boolean>;

/** Bir ölçü: değer kumpasla ölçülüp yazılır, alandan çıkınca kaydedilir */
export function DimField({ dim, onSave, busy }: { dim: Dim; onSave: SaveDims; busy: boolean }) {
  const id = useId();
  const [text, setText] = useState(mm(dim.value));
  useEffect(() => setText(mm(dim.value)), [dim.value]);
  const st = STATUS[dim.status];
  const commit = async () => {
    const v = Number(text.trim().replace(",", "."));
    if (!text.trim() || v === dim.value) return setText(mm(dim.value));
    if (!Number.isFinite(v) || v < dim.min || v > dim.max) {
      toast(`${dim.name}: ${mm(dim.min)} ile ${mm(dim.max)} mm arasında olmalı.`, "warning");
      return setText(mm(dim.value));
    }
    if (!(await onSave({ [dim.id]: Math.round(v * 100) / 100 }))) setText(mm(dim.value));
  };
  return (
    <div className="flex items-start gap-3 py-2">
      <div className="min-w-0 flex-1">
        <label htmlFor={id} className="block text-[13px] leading-[18px] text-ink">{dim.name}</label>
        <p className="mt-0.5 text-[12px] leading-4 text-faint">
          {dim.note} {dim.source && (dim.source.url ? <a href={dim.source.url} target="_blank" rel="noreferrer" className="text-soft underline decoration-line-strong underline-offset-2 hover:text-cyan">{dim.source.label}</a> : dim.source.label)}
          {dim.status === "elle" && ` Başlangıç değeri ${mm(dim.start)} mm.`}
        </p>
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1">
        <div className="flex items-center">
          {dim.status === "elle" && (
            <IconButton small label={`${dim.name}: başlangıç değerine dön`} disabled={busy} onClick={() => void onSave({ [dim.id]: null })} className="mr-1">
              <RotateCcw className="size-3.5" />
            </IconButton>
          )}
          <span className="relative">
            <input
              id={id}
              inputMode="decimal"
              value={text}
              disabled={busy}
              onChange={(e) => setText(e.target.value)}
              onBlur={() => void commit()}
              onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
              className={cx("num h-8 w-[88px] rounded-[4px] border bg-void/70 pl-2 pr-8 text-right text-[13px] text-ink transition-colors focus:border-cyan focus:outline-none disabled:opacity-60", dim.status === "olc" ? "border-amber/50" : dim.status === "elle" ? "border-cyan/60" : "border-line-strong")}
            />
            <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-[12px] text-faint">mm</span>
          </span>
        </div>
        <Tag tone={st.tone}>{st.label}</Tag>
      </div>
    </div>
  );
}

/** Ürünün baskı parçalarına uymadığı ya da ölçüsünün bulunamadığı durumlar */
export function GroupWarning({ group }: { group: DimGroup }) {
  if (group.misfit)
    return (
      <Note level="critical" title={`${group.product} bu parçalara uymaz`} actions={group.item && <Link className="text-[13px] font-medium text-cyan hover:underline" to={`/malzeme?kalem=${group.item}`}>Malzeme listesinde değiştir</Link>}>
        {group.misfit}
      </Note>
    );
  if (group.unknown) return <Note level="warning">{group.product} için ölçü bulunamadı. Buradaki değerler benzer bir ürüne ait, hepsini ölçün.</Note>;
  return null;
}

type Show = "hepsi" | "olc" | "elle";

export function Dims({ state, onSave, busy }: { state: PrintsState; onSave: SaveDims; busy: boolean }) {
  const all = state.groups.flatMap((g) => g.dims);
  const count = (s: Dim["status"]) => all.filter((d) => d.status === s).length;
  const [show, setShow] = useState<Show>("hepsi");
  const groups = state.groups.map((g) => ({ ...g, dims: g.dims.filter((d) => show === "hepsi" || d.status === show) })).filter((g) => g.dims.length);
  return (
    <div className="pb-14">
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
        <p className="max-w-[78ch] text-[14px] leading-[22px] text-soft">
          Dosyalar bu ölçülerden üretilir. Yeşil olanlar üretici ya da satıcı belgesinde bulundu. Sarı olanlar doğrulanamadı: ürün elinize geçince kumpasla ölçüp yazın, parçalar yeniden üretilir.
        </p>
        <Segmented
          label="Gösterilen ölçüler"
          value={show}
          onChange={setShow}
          options={[
            { value: "hepsi", label: `Hepsi (${all.length})` },
            { value: "olc", label: `Ölçülecekler (${count("olc")})` },
            { value: "elle", label: `Elle girilenler (${count("elle")})` },
          ]}
        />
      </div>
      {groups.length ? (
        <div className="mt-5 columns-1 gap-4 md:columns-2 xl:columns-3">
          {groups.map((g) => (
            <section key={g.id} className="mb-4 break-inside-avoid rounded-[6px] border border-line bg-plate/70 px-4 pb-2 pt-3">
              <h2 className="text-[14px] font-semibold text-ink">{g.name}</h2>
              {g.product && <p className="text-[12.5px] leading-[18px] text-soft">Listenizde: {g.product}</p>}
              {g.note && <p className="mt-1 text-[12.5px] leading-[18px] text-soft">{g.note}</p>}
              {(g.misfit || g.unknown) && <div className="mt-2"><GroupWarning group={g} /></div>}
              <div className="mt-1 divide-y divide-line/60">
                {g.dims.map((d) => <DimField key={d.id} dim={d} onSave={onSave} busy={busy} />)}
              </div>
            </section>
          ))}
        </div>
      ) : (
        <div className="mt-6">
          <Empty title={show === "elle" ? "Elle girilen ölçü yok" : "Ölçülecek bir şey kalmadı"}>{show === "elle" ? "Bir ölçüyü değiştirdiğinizde burada görünür." : "Bütün ölçüler kaynaklı ya da sizin ölçümünüz."}</Empty>
        </div>
      )}
    </div>
  );
}
