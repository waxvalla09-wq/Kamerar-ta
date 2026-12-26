import { cx } from "@/lib/format";
import { Note } from "@/ui/surface";
import { Chart } from "./Chart";
import { figure } from "./data";
import { Drawing } from "./Drawing";
import { Code, Rich } from "./Text";
import type { Block } from "./types";

const SIDE: Record<string, string> = { l: "", r: "r", c: "!text-center" };

/** Belge ve deneme sonuçlarının ortak yapı taşları. Aynı bloklar sunucuda PDF'e de çizilir. */
export function Blocks({ blocks, className }: { blocks: Block[]; className?: string }) {
  return (
    <div className={cx("flex min-w-0 flex-col gap-4 text-[13.5px] leading-[22px] text-soft", className)}>
      {blocks.map((b, i) => (
        <One key={i} b={b} />
      ))}
    </div>
  );
}

/** Numaralı belge başlığı. Bölüm listesi buraya kayar */
function Section({ no, text, small }: { no: string; text: string; small: boolean }) {
  const H = small ? "h3" : "h2";
  return (
    <H id={`bolum-${no}`} tabIndex={-1} className={cx("flex scroll-mt-20 items-baseline font-semibold text-ink outline-none first:mt-0", small ? "mt-4 gap-3 text-[15px] leading-6" : "mt-10 gap-3.5 text-[21px] leading-8 tracking-[-0.012em]")}>
      <span className="num shrink-0 text-cyan">{no}</span>
      {text}
    </H>
  );
}

function One({ b }: { b: Block }) {
  switch (b.type) {
    case "h":
      return b.no ? (
        <Section no={b.no} text={b.text} small={b.level > 2} />
      ) : b.level <= 2 ? (
        <h2 className="mt-5 text-[18px] font-semibold leading-7 tracking-[-0.01em] text-ink first:mt-0">{b.text}</h2>
      ) : (
        <h3 className="mt-2 text-[14.5px] font-semibold leading-6 text-ink first:mt-0">{b.text}</h3>
      );
    case "p":
      return (
        <p className="max-w-[78ch]">
          <Rich>{b.text}</Rich>
        </p>
      );
    case "list": {
      const L = b.ordered ? "ol" : "ul";
      return (
        <L className={cx("max-w-[76ch] space-y-1 pl-5 marker:text-faint", b.ordered ? "list-decimal" : "list-disc")}>
          {b.items.map((t, i) => (
            <li key={i}>
              <Rich>{t}</Rich>
            </li>
          ))}
        </L>
      );
    }
    case "facts":
      return (
        <dl className="grid max-w-[78ch] grid-cols-[minmax(120px,auto)_minmax(0,1fr)] border-t border-line">
          {b.rows.map(([k, v], i) => (
            <div key={i} className="col-span-2 grid grid-cols-subgrid gap-x-6 border-b border-line py-1.5">
              <dt className="text-faint">{k}</dt>
              <dd className="min-w-0 text-ink">
                <Rich>{v}</Rich>
              </dd>
            </div>
          ))}
        </dl>
      );
    case "table":
      return (
        <div className="min-w-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  {b.head.map((t, i) => (
                    <th key={i} className={SIDE[b.align[i]]}>
                      {t}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {b.rows.map((r, i) => (
                  <tr key={i}>
                    {r.map((c, j) => (
                      <td key={j} className={cx(SIDE[b.align[j]], j === 0 && "text-ink")}>
                        <Rich>{c}</Rich>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {b.caption && <p className="mt-1.5 text-[12px] leading-[18px] text-faint">{b.caption}</p>}
        </div>
      );
    case "note":
      return (
        <Note level={b.level} title={b.title || undefined} className="max-w-[80ch]">
          <Rich>{b.text}</Rich>
        </Note>
      );
    case "code":
      return <Code className="max-w-full">{b.text}</Code>;
    case "image":
      return (
        <figure className="min-w-0">
          {b.title && <figcaption className="mb-1.5 text-[13px] font-semibold leading-5 text-ink">{b.title}</figcaption>}
          <img src={figure(b.src)} alt={b.alt} width={b.width || undefined} height={b.height || undefined} className="h-auto max-w-full rounded-[4px] border border-line" />
          {b.caption && <p className="mt-1.5 max-w-[78ch] text-[12px] leading-[18px] text-faint">{b.caption}</p>}
        </figure>
      );
    case "drawing":
      return (
        <figure className="min-w-0">
          {b.title && <figcaption className="mb-2 text-[13px] font-semibold leading-5 text-ink">{b.title}</figcaption>}
          <div className="overflow-x-auto">
            <div style={{ minWidth: b.min_px || undefined, maxWidth: b.max_px || undefined }}>
              <Drawing d={b} />
            </div>
          </div>
          {b.caption && <p className="mt-1.5 max-w-[78ch] text-[12px] leading-[18px] text-faint">{b.caption}</p>}
        </figure>
      );
    case "page":
      return null;
    case "chart":
      return <Chart figure={b} />;
  }
}
