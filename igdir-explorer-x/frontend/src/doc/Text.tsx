import { Check as Tick, Copy } from "lucide-react";
import { type ReactNode, useState } from "react";
import { cx } from "@/lib/format";
import { toast } from "@/ui/surface";

/** Sayı ile birimi satır sonunda ayrılmasın */
export const units = (s: string) => s.replace(/(\d) (?=(?:mV|mA|mAh|Ah|Wh|V|A|W|mm|cm|m|km|kg|g|Ω|AWG|MHz|kHz|Hz|dBm|µs|ms|sn|dk|Nm|kg·cm|°C)(?!\p{L}))/gu, "$1\u00a0");

const MARK = /`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\((https?:[^)\s]+)\)/g;

/** Metindeki `kod`, **kalın** ve [bağlantı](https://…) parçalarını ayırır */
export function Rich({ children }: { children: string }) {
  const out: ReactNode[] = [];
  let at = 0;
  for (const m of children.matchAll(MARK)) {
    if (m.index > at) out.push(units(children.slice(at, m.index)));
    at = m.index + m[0].length;
    out.push(
      m[1] ? (
        <code key={m.index} className="rounded-[3px] bg-white/[0.06] px-1 py-px font-mono text-[0.92em] text-ice [overflow-wrap:anywhere]">
          {m[1]}
        </code>
      ) : m[2] ? (
        <strong key={m.index} className="font-semibold text-ink">
          {units(m[2])}
        </strong>
      ) : (
        <a key={m.index} href={m[4]} target="_blank" rel="noreferrer" className="text-cyan underline decoration-cyan/35 underline-offset-[3px] transition-colors hover:decoration-cyan">
          {m[3]}
        </a>
      ),
    );
  }
  out.push(units(children.slice(at)));
  return <>{out}</>;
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
