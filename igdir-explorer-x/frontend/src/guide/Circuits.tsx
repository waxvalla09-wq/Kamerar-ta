import { cx, fmt } from "@/lib/format";
import type { Circuit } from "./data";
import { units } from "@/doc/Text";

const range = (v: Circuit["volts"]) => (v ? (v[1] - v[0] < 0.05 ? `${fmt(v[0], 1)} V` : `${fmt(v[0], 1)}-${fmt(v[1], 1)} V`) : "-");

/** Hattın sınırına göre en yüksek yük. Ana sigorta bütün motorlar kilitliyken aşılır, bunu yazılımdaki akım sınırı önler. */
function Load({ c }: { c: Circuit }) {
  const k = c.limit ? c.amps / c.limit : 0;
  const over = k > 1.001;
  return (
    <div className="min-w-[104px]">
      <p className="num flex items-baseline justify-between gap-2">
        <span className={cx("font-medium", over ? "text-amber" : "text-ink")}>{c.unknown.length && !c.amps ? "Bilinmiyor" : `${fmt(c.amps, 1)} A`}</span>
        <span className="text-faint">{c.limit ? `${fmt(c.limit, 0)} A` : "-"}</span>
      </p>
      <div className="mt-1 h-[3px] overflow-hidden rounded-full bg-line-strong" aria-hidden>
        <div className={cx("h-full rounded-full", over ? "bg-amber" : "bg-s1")} style={{ width: `${Math.min(k, 1) * 100}%` }} />
      </div>
    </div>
  );
}

export function CircuitTable({ rows }: { rows: Circuit[] }) {
  if (!rows.length) return null;
  const main = rows.find((c) => c.id === "sig_ana.2" && c.limit && c.amps > c.limit);
  return (
    <>
      <div className="overflow-x-auto">
        <table className="table w-full min-w-[600px]">
          <thead>
            <tr>
              <th>Hat</th>
              <th>Gerilim</th>
              <th>En yüksek yük ve sınır</th>
              <th>Kablo</th>
              <th>Beslediği</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.id}>
                <td className="min-w-[148px]">
                  <span className="font-medium text-ink">{units(c.name)}</span>
                  <span className="block text-[12px] text-faint">{c.type === "sigorta" ? `${fmt(c.limit ?? 0, 0)} A sigorta` : `${fmt(c.limit ?? 0, 0)} A dönüştürücü`}</span>
                </td>
                <td className="num whitespace-nowrap">{range(c.volts)}</td>
                <td><Load c={c} /></td>
                <td className="num whitespace-nowrap">{c.awg ? `${c.awg} AWG` : "-"}</td>
                <td className="text-soft">
                  {c.loads.join(", ")}
                  {c.unknown.length > 0 && <span className="block text-[12px] text-faint">{c.unknown.join(", ")}: akımı belgesiz</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {main && (
        <p className="mt-2.5 text-[12.5px] leading-[18px] text-soft">
          Ana hattaki {fmt(main.amps, 1)} A, altı motor aynı anda kilitlenirse oluşur. Kontrol kartı motor başına akımı sürekli 3 A ile sınırlar, böylece toplam {main.limit} A'in altında kalır.
        </p>
      )}
    </>
  );
}
