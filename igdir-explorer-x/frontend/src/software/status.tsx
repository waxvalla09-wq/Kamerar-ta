import { CircleCheck, CircleDashed, CircleX, Clock3, History, Info, MinusCircle } from "lucide-react";
import type { ComponentType, ReactNode } from "react";
import { cx } from "@/lib/format";
import { Spinner } from "@/ui/controls";
import type { CheckRow, Status } from "./data";

const LOOK: Record<Status, { icon: ComponentType<{ className?: string }>; tone: string; text: string }> = {
  running: { icon: Spinner, tone: "text-cyan", text: "Deneniyor" },
  queued: { icon: Clock3, tone: "text-ice", text: "Sırada" },
  ok: { icon: CircleCheck, tone: "text-good", text: "Geçti" },
  fail: { icon: CircleX, tone: "text-alert", text: "Kaldı" },
  stale: { icon: History, tone: "text-amber", text: "Eski sonuç" },
  none: { icon: CircleDashed, tone: "text-faint", text: "Denenmedi" },
};

export function StatusMark({ status, text, className }: { status: Status; text?: ReactNode; className?: string }) {
  const { icon: I, tone, text: label } = LOOK[status];
  return (
    <span className={cx("inline-flex min-w-0 items-center gap-1.5", className)}>
      <I className={cx("size-3.5 shrink-0", tone)} />
      <span className="truncate">{text ?? label}</span>
    </span>
  );
}

const ROW: Record<CheckRow["state"], { icon: ComponentType<{ className?: string; "aria-label"?: string }>; tone: string; text: string }> = {
  ok: { icon: CircleCheck, tone: "text-good", text: "Geçti" },
  fail: { icon: CircleX, tone: "text-alert", text: "Kaldı" },
  info: { icon: Info, tone: "text-faint", text: "Bilgi" },
  skip: { icon: MinusCircle, tone: "text-amber", text: "Yapılamadı" },
};
export function RowMark({ state }: { state: CheckRow["state"] }) {
  const { icon: I, tone, text } = ROW[state];
  return <I className={cx("mt-0.5 size-4", tone)} aria-label={text} />;
}
