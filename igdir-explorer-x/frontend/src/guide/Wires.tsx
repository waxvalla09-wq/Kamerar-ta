import { useDeferredValue, useMemo, useState } from "react";
import { cx, fmt } from "@/lib/format";
import { Check, Segmented } from "@/ui/controls";
import { Empty, Tag } from "@/ui/surface";
import { amps, type End, type Wire, type Wiring } from "./data";
import { pinName } from "./Schematic";

/** Telin gerçek rengi. Koyu zeminde siyah tel de seçilsin diye çevresinde ince çizgi vardır. */
export const Swatch = ({ hex }: { hex: string }) => <span aria-hidden className="inline-block h-[9px] w-5 shrink-0 rounded-[2px] ring-1 ring-white/20" style={{ background: hex }} />;

const order = (a: Wire, b: Wire) => a.id.localeCompare(b.id, "tr", { numeric: true });

export function WireTable({ wiring, only, active, onActive, done, onDone, joints = true, limit }: { wiring: Wiring; only?: Set<string>; active?: string | null; onActive?: (id: string | null) => void; done: Set<string>; onDone: (id: string, on: boolean) => void; joints?: boolean; limit?: string }) {
  const [text, setText] = useState("");
  const [show, setShow] = useState<"hepsi" | "kalan">("hepsi");
  const query = useDeferredValue(text.trim().toLocaleLowerCase("tr"));
  const dev = useMemo(() => new Map(wiring.devices.map((d) => [d.id, d])), [wiring]);
  const name = ([d, p]: End) => `${dev.get(d)?.name ?? d} ${pinName(dev.get(d), p)}`;
  const base = useMemo(() => wiring.wires.filter((w) => (!only || only.has(w.id)) && (joints || !w.kart)).sort(order), [wiring, only, joints]);
  const rows = base.filter((w) => (show === "hepsi" || !done.has(`w:${w.id}`)) && (!query || `${w.id} ${name(w.a)} ${name(w.b)} ${w.color ?? ""}`.toLocaleLowerCase("tr").includes(query)));
  const ready = base.filter((w) => done.has(`w:${w.id}`)).length;
  const End = ({ end }: { end: End }) => (
    <>
      <span className="text-ink">{dev.get(end[0])?.name ?? end[0]}</span> <span className="text-soft">{pinName(dev.get(end[0]), end[1])}</span>
    </>
  );
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <Segmented label="Gösterilecek teller" value={show} onChange={setShow} options={[{ value: "hepsi", label: `Hepsi (${base.length})` }, { value: "kalan", label: `Bağlanacak (${base.length - ready})` }]} />
        <input type="search" aria-label="Tel ara" placeholder="Kod, parça ya da renk ara" value={text} onChange={(e) => setText(e.target.value)} className="h-8 min-w-[160px] flex-1 rounded-[4px] border border-line-strong bg-void/70 px-2.5 text-[13px] text-ink placeholder:text-faint hover:border-soft/60 focus:border-cyan focus:outline-none" />
      </div>
      {rows.length ? (
        <div className={cx("overflow-auto", limit)}>
          <table className="table min-w-[640px]">
            <thead className="sticky top-0 z-[1] bg-plate">
              <tr>
                <th className="!pl-1.5">Kod</th>
                <th>Nereden</th>
                <th>Nereye</th>
                <th>Tel</th>
                <th className="r">Boy</th>
                <th className="r">Akım</th>
                <th>Bağlandı</th>
              </tr>
            </thead>
            <tbody onPointerLeave={() => onActive?.(null)}>
              {rows.map((w) => {
                const key = `w:${w.id}`;
                return (
                  <tr key={w.id} onPointerEnter={() => onActive?.(w.id)} className={cx("transition-colors", active === w.id && "bg-cyan/[0.09]", done.has(key) && "opacity-55")}>
                    <td className="num whitespace-nowrap !pl-1.5 font-medium text-ink">{w.id}</td>
                    <td><End end={w.a} /></td>
                    <td>
                      <End end={w.b} />
                      {w.note && <span className="block text-[12px] leading-4 text-faint">{w.note}</span>}
                    </td>
                    <td className="whitespace-nowrap">
                      {w.kart ? (
                        <Tag title="Delikli karttaki lehim yolu, ayrı tel kesilmez">Kart üstü</Tag>
                      ) : w.awg ? (
                        <span className="num inline-flex items-center gap-2"><Swatch hex={wiring.colors[w.color ?? ""] ?? "#8b97a3"} /> {w.awg} AWG {w.color}</span>
                      ) : (
                        <span className="block max-w-[24ch] whitespace-normal text-soft">{w.cable || "Fişli kablo"}</span>
                      )}
                    </td>
                    <td className="r whitespace-nowrap">{w.length ? `${fmt(w.length * 100, 0)} cm` : "-"}</td>
                    <td className="r whitespace-nowrap">{w.amps ? amps(w.amps) : "-"}</td>
                    <td><Check checked={done.has(key)} onChange={(v) => onDone(key, v)}><span className="sr-only">{w.id} bağlandı</span></Check></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title={query ? "Eşleşen tel yok" : "Bütün teller bağlandı"} />
      )}
    </div>
  );
}
