import { type ReactNode, useEffect, useRef, useState } from "react";
import { cx } from "@/lib/format";

/** Düğmeye bağlı küçük pencere. Dışarı tıklanınca ya da Escape ile kapanır. */
export function Popover({ trigger, children, align = "end", side = "top", className }: { trigger: (p: { open: boolean; toggle: () => void }) => ReactNode; children: ReactNode; align?: "start" | "end" | "center"; side?: "top" | "bottom"; className?: string }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("pointerdown", away);
    window.addEventListener("keydown", esc);
    return () => {
      window.removeEventListener("pointerdown", away);
      window.removeEventListener("keydown", esc);
    };
  }, [open]);
  return (
    <div ref={box} className="relative">
      {trigger({ open, toggle: () => setOpen((o) => !o) })}
      {open && (
        <div
          className={cx(
            "absolute z-40 max-h-[62dvh] w-[288px] overflow-y-auto rounded-[6px] border border-line-strong bg-plate/[0.97] p-3.5 shadow-[0_24px_60px_rgb(0_0_0/0.55)]",
            side === "top" ? "bottom-[calc(100%+10px)]" : "top-[calc(100%+10px)]",
            align === "end" ? "right-0" : align === "start" ? "left-0" : "left-1/2 -translate-x-1/2",
            className,
          )}
        >
          {children}
        </div>
      )}
    </div>
  );
}
