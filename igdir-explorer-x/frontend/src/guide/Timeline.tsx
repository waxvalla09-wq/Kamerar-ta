import { useEffect, useRef } from "react";
import { cx } from "@/lib/format";
import { type Guide, progressOf } from "./data";

/** 16 adımlık çizelge: her adımın üst çizgisi, o adımda tamamlanan işlem ve testler kadar dolar */
export function Timeline({ guide, active, onPick }: { guide: Guide; active: string; onPick: (id: string) => void }) {
  const strip = useRef<HTMLDivElement>(null);
  const current = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const s = strip.current;
    const b = current.current;
    if (!s || !b) return;
    const x = b.offsetLeft - (s.clientWidth - b.offsetWidth) / 2;
    s.scrollLeft = x;
  }, [active]);
  return (
    <nav aria-label="Montaj adımları">
      <div ref={strip} className="relative -mx-1 flex gap-4 overflow-x-auto px-1 pb-2">
        {guide.groups.map((g) => {
          const steps = guide.steps.filter((s) => s.group === g.id);
          return (
            <div key={g.id} style={{ flexGrow: steps.length }} className="shrink-0 basis-0">
              <p className="mb-2 whitespace-nowrap text-[12px] leading-4 text-faint">{g.name}</p>
              <ol className="flex gap-1.5">
                {steps.map((s) => {
                  const { done, total } = progressOf(guide, s);
                  const on = s.id === active;
                  return (
                    <li key={s.id} className="min-w-[72px] flex-1">
                      <button
                        ref={on ? current : undefined}
                        type="button"
                        aria-current={on ? "step" : undefined}
                        aria-label={`Adım ${s.no}: ${s.title}, ${done} / ${total} tamam`}
                        title={`${s.title}: ${done} / ${total} tamam`}
                        onClick={() => onPick(s.id)}
                        className={cx("group block w-full rounded-[4px] pb-1.5 pt-1 text-left transition-colors", on ? "text-ink" : "text-soft hover:text-ink")}
                      >
                        <span className={cx("block h-1 overflow-hidden rounded-full transition-colors", on ? "bg-line-strong" : "bg-line group-hover:bg-line-strong")}>
                          <span className={cx("block h-full rounded-full transition-[width] duration-300", done === total ? "bg-good" : "bg-cyan")} style={{ width: `${(done / total) * 100}%` }} />
                        </span>
                        <span className="mt-1.5 block whitespace-nowrap text-[12px] leading-4 min-[1720px]:text-[13px]">
                          <span className={cx("num mr-1.5 font-semibold max-[1719px]:block", on ? "text-cyan" : "text-faint")}>{s.no}</span>
                          <span className={cx(on && "font-semibold")}>{s.short}</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            </div>
          );
        })}
      </div>
    </nav>
  );
}
