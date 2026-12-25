import { Check as Tick, Copy } from "lucide-react";
import { Fragment, useState } from "react";
import { cx } from "@/lib/format";
import { toast } from "@/ui/surface";

/** Sayı ile birimi satır sonunda ayrılmasın */
export const units = (s: string) => s.replace(/(\d) (?=(?:mV|mA|mAh|Ah|Wh|V|A|W|mm|cm|m|km|kg|g|Ω|AWG|MHz|kHz|Hz|dBm|µs|ms|sn|dk|Nm|kg·cm|°C)(?!\p{L}))/gu, "$1\u00a0");

/** Metindeki `kod` ve **kalın** parçaları ayırır */
export function Rich({ children }: { children: string }) {
  return (
    <>
      {children.split("`").map((s, i) =>
        i % 2 ? (
          <code key={i} className="rounded-[3px] bg-white/[0.06] px-1 py-px font-mono text-[0.92em] text-ice [overflow-wrap:anywhere]">
            {s}
          </code>
        ) : (
          s.split("**").map((q, j) => (j % 2 ? <strong key={`${i}-${j}`} className="font-semibold text-ink">{units(q)}</strong> : <Fragment key={`${i}-${j}`}>{units(q)}</Fragment>))
        ),
      )}
    </>
  );
}

export function Code({ children, className }: { children: string; className?: string }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(children);
      setDone(true);
      window.setTimeout(() => setDone(false), 1600);
    } catch {
      toast("Tarayıcı panoya yazmaya izin vermedi. Metni seçip kopyalayın.", "warning");
    }
  };
  return (
    <div className={cx("group relative rounded-[5px] border border-line bg-void/80", className)}>
      <pre className="overflow-x-auto px-3.5 py-3 pr-12 font-mono text-[12.5px] leading-[20px] text-ink">{children}</pre>
      <button type="button" onClick={() => void copy()} aria-label={done ? "Kopyalandı" : "Komutu kopyala"} title="Komutu kopyala" className="absolute right-1.5 top-1.5 grid size-8 place-items-center rounded-[4px] bg-void text-soft transition-colors hover:bg-white/[0.07] hover:text-ink">
        {done ? <Tick className="size-4 text-good" /> : <Copy className="size-4" />}
      </button>
    </div>
  );
}
