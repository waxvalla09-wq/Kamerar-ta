import { AlertTriangle, CircleAlert, CircleCheck, Info, X } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { create } from "zustand";
import { errorText } from "@/lib/api";
import { cx } from "@/lib/format";
import type { Level } from "@/lib/types";
import { Button, IconButton, Spinner } from "./controls";

/** Cam plaka: bütün panellerin temeli */
export function Plate({ title, meta, actions, children, className, body, flush }: { title?: ReactNode; meta?: ReactNode; actions?: ReactNode; children?: ReactNode; className?: string; body?: string; flush?: boolean }) {
  return (
    <section className={cx("glass flex min-w-0 flex-col", className)}>
      {(title || actions) && (
        <header className="flex min-h-10 shrink-0 items-center justify-between gap-3 px-3.5 pt-2">
          <div className="flex min-w-0 items-baseline gap-2">
            <h2 className="truncate text-[13px] font-semibold text-ink">{title}</h2>
            {meta && <span className="shrink-0 text-[12px] text-faint">{meta}</span>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-1">{actions}</div>}
        </header>
      )}
      <div className={cx("min-h-0 flex-1", !flush && "px-3.5 pb-3.5 pt-1.5", !title && !actions && !flush && "pt-3.5", body)}>{children}</div>
    </section>
  );
}

/** Sayfa düzeni: üstte başlık ve eylemler, altında içerik */
export function Page({ title, lead, actions, children, wide }: { title: string; lead?: ReactNode; actions?: ReactNode; children: ReactNode; wide?: boolean }) {
  return (
    <div className={cx("mx-auto w-full px-4 pb-16 pt-6 sm:px-6 lg:px-8", wide ? "max-w-[1840px]" : "max-w-[1440px]")}>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="min-w-0 max-w-[70ch]">
          <h1 className="text-[26px] font-semibold leading-8 tracking-[-0.015em] text-ink">{title}</h1>
          {lead && <p className="mt-1.5 text-[14px] leading-[22px] text-soft">{lead}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}

const TONE = {
  cyan: "border-cyan/40 bg-cyan/10 text-cyan",
  ice: "border-ice/30 bg-ice/[0.08] text-ice",
  amber: "border-amber/45 bg-amber/10 text-amber",
  alert: "border-alert/50 bg-alert/10 text-alert",
  good: "border-good/40 bg-good/10 text-good",
  mute: "border-line-strong bg-white/[0.03] text-soft",
} as const;
export type Tone = keyof typeof TONE;

export function Tag({ tone = "mute", children, className, title }: { tone?: Tone; children: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cx("inline-flex h-5 shrink-0 items-center gap-1 whitespace-nowrap rounded-[3px] border px-1.5 text-[11px] font-medium leading-none", TONE[tone], className)}>
      {children}
    </span>
  );
}

const NOTE_ICON = { info: Info, success: CircleCheck, warning: AlertTriangle, critical: CircleAlert } as const;
const NOTE_TONE = { info: "border-ice/25 bg-ice/[0.05]", success: "border-good/30 bg-good/[0.06]", warning: "border-amber/35 bg-amber/[0.07]", critical: "border-alert/45 bg-alert/[0.08]" } as const;
export const LEVEL_TEXT = { info: "text-ice", success: "text-good", warning: "text-amber", critical: "text-alert" } as const;

export function LevelIcon({ level, className }: { level: Level; className?: string }) {
  const I = NOTE_ICON[level];
  return <I className={cx("size-4 shrink-0", LEVEL_TEXT[level], className)} aria-label={{ info: "Bilgi", success: "Başarılı", warning: "Uyarı", critical: "Kritik" }[level]} />;
}

export function Note({ level = "info", title, children, actions, className }: { level?: Level; title?: ReactNode; children?: ReactNode; actions?: ReactNode; className?: string }) {
  return (
    <div className={cx("flex gap-3 rounded-[5px] border p-3 text-[13px] leading-5", NOTE_TONE[level], className)}>
      <LevelIcon level={level} className="mt-0.5" />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold text-ink">{title}</p>}
        {children && <div className="text-soft">{children}</div>}
        {actions && <div className="mt-2.5 flex flex-wrap gap-2">{actions}</div>}
      </div>
    </div>
  );
}

export function Loading({ children = "Yükleniyor", className }: { children?: ReactNode; className?: string }) {
  return (
    <div role="status" className={cx("flex items-center justify-center gap-2.5 p-10 text-[13px] text-soft", className)}>
      <Spinner className="text-cyan" />
      {children}
    </div>
  );
}

export function LoadError({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <Note level="critical" title="Veri alınamadı" actions={retry && <Button size="sm" onClick={retry}>Yeniden dene</Button>}>
      {errorText(error)}
    </Note>
  );
}

export function Empty({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="graticule grid place-items-center rounded-[5px] border border-dashed border-line-strong px-6 py-12 text-center">
      <div className="max-w-[46ch]">
        <p className="text-[14px] font-semibold text-ink">{title}</p>
        {children && <p className="mt-1.5 text-[13px] leading-5 text-soft">{children}</p>}
        {actions && <div className="mt-4 flex justify-center gap-2">{actions}</div>}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ pencere

export function Dialog({ open, onClose, title, children, footer, width = 520 }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; width?: number }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      // Olay, pencere kapandıktan sonra gelir. O arada yeniden açılmış pencereyi kapatmasın
      onClose={() => open && !ref.current?.open && onClose()}
      onPointerDown={(e) => e.target === ref.current && onClose()}
      style={{ width: `min(${width}px, calc(100vw - 32px))` }}
      className="m-auto max-h-[86dvh] overflow-hidden rounded-[8px] border border-line-strong bg-plate p-0 text-ink shadow-[0_32px_80px_rgb(0_0_0/0.6)] backdrop:bg-void/75 backdrop:backdrop-blur-sm"
    >
      {open && (
        <div className="flex max-h-[86dvh] flex-col">
          <header className="flex shrink-0 items-center justify-between gap-4 px-5 pt-4">
            <h2 className="text-[16px] font-semibold">{title}</h2>
            <IconButton label="Kapat" onClick={onClose}>
              <X className="size-4" />
            </IconButton>
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4 text-[13px] leading-5 text-soft">{children}</div>
          {footer && <footer className="flex shrink-0 justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer>}
        </div>
      )}
    </dialog>
  );
}

// ------------------------------------------------------------------ bildirim

interface Toast {
  id: number;
  level: Level;
  text: string;
}
const useToasts = create<{ list: Toast[] }>(() => ({ list: [] }));
let toastId = 0;

export function toast(text: string, level: Level = "success") {
  const id = ++toastId;
  useToasts.setState((s) => ({ list: [...s.list.filter((t) => t.text !== text).slice(-3), { id, level, text }] }));
  window.setTimeout(() => useToasts.setState((s) => ({ list: s.list.filter((t) => t.id !== id) })), level === "critical" ? 7000 : 4000);
}

export function Toaster() {
  const list = useToasts((s) => s.list);
  return (
    <div aria-live="polite" className="pointer-events-none fixed bottom-6 left-1/2 z-[80] flex w-[min(440px,calc(100vw-32px))] -translate-x-1/2 flex-col gap-2">
      <AnimatePresence>
        {list.map((t) => (
          <motion.div
            key={t.id}
            layout
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            transition={{ duration: 0.18 }}
            className="pointer-events-auto flex items-start gap-3 rounded-[6px] border border-line-strong bg-raised/95 px-4 py-3 text-[13px] leading-5 shadow-[0_16px_48px_rgb(0_0_0/0.5)]"
          >
            <LevelIcon level={t.level} className="mt-0.5" />
            {t.text}
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

/** Sunucu komutunu çalıştırır, hatayı bildirim olarak gösterir. Başarıda true döner. */
export function useAction<A extends unknown[]>(fn: (...args: A) => Promise<unknown>, success?: string) {
  const [running, setRunning] = useState(0);
  const ref = useRef(fn);
  ref.current = fn;
  const run = useCallback(
    async (...args: A) => {
      setRunning((n) => n + 1);
      try {
        await ref.current(...args);
        if (success) toast(success);
        return true;
      } catch (e) {
        toast(errorText(e), "critical");
        return false;
      } finally {
        setRunning((n) => n - 1);
      }
    },
    [success],
  );
  return [run, running > 0] as const;
}
