import { type ReactNode, useEffect, useRef, useState } from "react";
import { cx } from "@/lib/format";
import { figure, type SlideData } from "./data";
import { Drawing } from "./Drawing";
import { Rich } from "./Text";
import type { TableBlock } from "./types";

export const SLIDE = { w: 960, h: 540 };

/** Tek slayt, 960 x 540. PDF'teki yerleşimin aynısı: `docs/pdf.py` render_slides */
export function Slide({ s, n, total }: { s: SlideData; n: number; total: number }) {
  if (s.layout === "cover")
    return (
      <Sheet>
        {s.visual?.type === "image" && <img src={figure(s.visual.src)} alt="" className="absolute inset-0 size-full object-cover" />}
        <div className="absolute inset-0 bg-[linear-gradient(90deg,rgb(7_11_18/0.95),rgb(7_11_18/0.55)_35%,transparent_80%)]" />
        <div className="absolute left-[54px] top-[170px] w-[500px]">
          <h2 className="text-[44px] font-bold leading-[52px] tracking-[-0.015em]">{s.title}</h2>
          <p className="mt-3 text-[20px] leading-[29px]">{s.text}</p>
        </div>
        <p className="absolute left-[54px] top-[430px] w-[440px] text-[13.5px] leading-5 text-soft">{s.points.join(" ")}</p>
      </Sheet>
    );
  const words = !!s.text || s.points.length > 0;
  const full = s.layout === "full" || !words;
  const v = s.visual;
  return (
    <Sheet className="flex flex-col px-[54px] pb-[52px] pt-[42px]">
      <h2 className="text-[30px] font-bold leading-[37px] tracking-[-0.01em]">{s.title}</h2>
      {s.stats.length > 0 && (
        <dl className="mt-6 flex gap-7">
          {s.stats.map(([value, unit, label]) => (
            <div key={label} className="flex-1 border-t border-soft/60 pt-3">
              <dd className="text-[38px] font-semibold leading-[46px]">
                {value} <span className="text-[17px] font-normal text-faint">{unit}</span>
              </dd>
              <dt className="text-[14px] leading-5 text-soft">{label}</dt>
            </div>
          ))}
        </dl>
      )}
      <div className={cx("mt-6 min-h-0 flex-1", full || !v ? "flex flex-col gap-4" : "grid grid-cols-[40%_minmax(0,1fr)] grid-rows-[minmax(0,1fr)] gap-x-[34px]")}>
        {words && (
          <div className="shrink-0">
            {s.text && (
              <p className="mb-4 text-[17px] leading-[25.5px] text-soft">
                <Rich>{s.text}</Rich>
              </p>
            )}
            <ul className="space-y-3 text-[16px] leading-[23px] text-soft">
              {s.points.map((t) => (
                <li key={t} className="relative pl-5 before:absolute before:left-0 before:text-faint before:content-['–']">
                  <Rich>{t}</Rich>
                </li>
              ))}
            </ul>
          </div>
        )}
        {v && (
          <div className={cx("flex min-h-0 min-w-0 flex-col", full && "flex-1", full && v.type !== "table" && "justify-center")}>
            {v.type === "image" ? (
              <img src={figure(v.src)} alt={v.alt} className={cx("max-h-full w-full object-contain", full ? "object-center" : "object-top")} />
            ) : v.type === "drawing" ? (
              <Drawing d={v} centre={full} className="max-h-full min-h-0" />
            ) : (
              <Grid t={v} />
            )}
            {v.caption && v.type !== "table" && <p className="mt-1.5 shrink-0 text-[10.5px] leading-[15px] text-faint">{v.caption}</p>}
          </div>
        )}
      </div>
      {s.note && <p className="absolute bottom-[21px] left-[54px] w-[740px] text-[10.5px] leading-[15px] text-faint">{s.note}</p>}
      <span className="num absolute bottom-[21px] right-[54px] text-[10.5px] leading-[15px] text-faint">
        {n} / {total}
      </span>
    </Sheet>
  );
}

const Sheet = ({ children, className }: { children: ReactNode; className?: string }) => (
  <div style={{ width: SLIDE.w, height: SLIDE.h }} className={cx("relative overflow-hidden bg-[#070b12] text-left text-ink", className)}>
    {children}
  </div>
);

function Grid({ t }: { t: TableBlock }) {
  const all = t.widths?.reduce((a, b) => a + b, 0) ?? 1;
  return (
    <table className="w-full self-start text-[15px] leading-[21px]">
      {t.widths && (
        <colgroup>
          {t.widths.map((w, i) => (
            <col key={i} style={{ width: `${(100 * w) / all}%` }} />
          ))}
        </colgroup>
      )}
      <thead>
        <tr className="border-b border-line">
          {t.head.map((c) => (
            <th key={c} className="pb-3 pr-4 font-semibold text-ink">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {t.rows.map((r, i) => (
          <tr key={i} className="border-b border-line align-top">
            {r.map((c, j) => (
              <td key={j} className={cx("py-2.5 pr-4", j ? "text-soft" : "text-ink", t.align[j] === "r" && "whitespace-nowrap")}>
                <Rich>{c}</Rich>
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Slaydı bulunduğu genişliğe ölçekler */
export function SlideFrame(props: { s: SlideData; n: number; total: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [k, setK] = useState(0);
  useEffect(() => {
    const el = ref.current!;
    const o = new ResizeObserver(() => setK(el.clientWidth / SLIDE.w));
    o.observe(el);
    return () => o.disconnect();
  }, []);
  return (
    <div ref={ref} className="relative aspect-[16/9] w-full overflow-hidden">
      {k > 0 && (
        <div className="absolute left-0 top-0 origin-top-left" style={{ transform: `scale(${k})` }}>
          <Slide {...props} />
        </div>
      )}
    </div>
  );
}
