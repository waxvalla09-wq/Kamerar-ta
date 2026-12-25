import { CircleAlert, CircleCheck, CircleHelp, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { cx } from "@/lib/format";
import { CHECK, type Check, type CheckStatus } from "./data";

const ICON = { ok: CircleCheck, warn: TriangleAlert, fail: CircleAlert, unknown: CircleHelp } as const;

export function CheckIcon({ status, className }: { status: CheckStatus; className?: string }) {
  const I = ICON[status];
  return <I aria-label={CHECK[status].label} className={cx("size-4 shrink-0", CHECK[status].text, className)} />;
}

export function CheckRow({ c, onItem }: { c: Check; onItem?: (id: string) => void }) {
  return (
    <li className="flex gap-2.5 text-[13px] leading-5">
      <CheckIcon status={c.status} className="mt-0.5" />
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-baseline justify-between gap-x-3">
          {onItem && c.items[0] ? (
            <button type="button" onClick={() => onItem(c.items[0])} className="font-medium text-ink hover:text-cyan">
              {c.title}
            </button>
          ) : (
            <span className="font-medium text-ink">{c.title}</span>
          )}
          {(c.need || c.have) && (
            <span className="num text-[12px] text-soft">
              {c.need && <>gerekli {c.need}</>}
              {c.need && c.have && ", "}
              {c.have && <>seçilen {c.have}</>}
            </span>
          )}
        </p>
        <p className="text-[12.5px] leading-[18px] text-soft">{c.detail}</p>
      </div>
    </li>
  );
}

/** Sorunlu denetimler açık, uygun olanlar katlanmış gelir */
export function CheckList({ checks, onItem }: { checks: Check[]; onItem: (id: string) => void }) {
  const [all, setAll] = useState(false);
  const bad = checks.filter((c) => c.status !== "ok").sort((a, b) => CHECK[a.status].order - CHECK[b.status].order);
  const good = checks.filter((c) => c.status === "ok");
  return (
    <>
      {bad.length > 0 && (
        <ul className="space-y-3">
          {bad.map((c) => (
            <CheckRow key={c.id} c={c} onItem={onItem} />
          ))}
        </ul>
      )}
      <button type="button" onClick={() => setAll(!all)} aria-expanded={all} className={cx("flex w-full items-center gap-2.5 text-left text-[13px] text-soft hover:text-ink", bad.length > 0 && "mt-3 border-t border-line pt-3")}>
        <CheckIcon status="ok" />
        {good.length} denetim uygun
        <span className="ml-auto text-[12px] text-cyan">{all ? "Gizle" : "Göster"}</span>
      </button>
      {all && (
        <ul className="mt-3 space-y-3">
          {good.map((c) => (
            <CheckRow key={c.id} c={c} onItem={onItem} />
          ))}
        </ul>
      )}
    </>
  );
}
