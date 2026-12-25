import { ArrowLeft, ArrowRight, X } from "lucide-react";
import { AnimatePresence, motion } from "framer-motion";
import { type MouseEvent, useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { cx } from "@/lib/format";
import { IconButton } from "@/ui/controls";
import type { SlideData } from "./data";
import { Slide, SLIDE } from "./Slide";

const NEXT = new Set(["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"]);
const PREV = new Set(["ArrowLeft", "ArrowUp", "PageUp", "Backspace"]);

/** Tam ekrana geçer. Kullanıcı hareketi gerektiği için tıklama işleyicisinden çağrılır. İzin yoksa pencere içinde sunulur */
export const goFull = () => void document.documentElement.requestFullscreen?.().catch(() => undefined);

/** Sunum kipi: ok tuşları, boşluk ya da tıklama ile ilerler, Esc ile kapanır */
export function Present({ slides, start, onClose }: { slides: SlideData[]; start: number; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [at, setAt] = useState(start);
  const [size, setSize] = useState({ w: window.innerWidth, h: window.innerHeight });
  const [idle, setIdle] = useState(false);
  const last = slides.length - 1;
  const go = useCallback((d: number) => setAt((v) => Math.min(Math.max(v + d, 0), last)), [last]);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    ref.current!.showModal();
    ref.current!.focus();
    let full = !!document.fullscreenElement;
    const change = () => {
      // Tam ekrandan Esc ile çıkmak sunumu da bitirir
      if (full && !document.fullscreenElement) close.current();
      full = !!document.fullscreenElement;
    };
    const resize = () => setSize({ w: window.innerWidth, h: window.innerHeight });
    document.addEventListener("fullscreenchange", change);
    window.addEventListener("resize", resize);
    return () => {
      document.removeEventListener("fullscreenchange", change);
      window.removeEventListener("resize", resize);
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
    };
  }, []);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      if (NEXT.has(e.key)) go(1);
      else if (PREV.has(e.key)) go(-1);
      else if (e.key === "Home") setAt(0);
      else if (e.key === "End") setAt(last);
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [go, last]);

  // İmleç ve düğmeler iki saniye kımıldamayınca gizlenir
  useEffect(() => {
    let id = window.setTimeout(() => setIdle(true), 2600);
    const wake = () => {
      setIdle(false);
      window.clearTimeout(id);
      id = window.setTimeout(() => setIdle(true), 2600);
    };
    window.addEventListener("pointermove", wake);
    return () => {
      window.removeEventListener("pointermove", wake);
      window.clearTimeout(id);
    };
  }, []);

  const k = Math.min(size.w / SLIDE.w, size.h / SLIDE.h);
  const click = (e: MouseEvent) => {
    if (!(e.target as HTMLElement).closest("button,a")) go(e.clientX < size.w * 0.3 ? -1 : 1);
  };
  return createPortal(
    <dialog ref={ref} tabIndex={-1} onClose={onClose} onClick={click} aria-label="Sunum" className={cx("fixed inset-0 m-0 h-dvh max-h-none w-dvw max-w-none overflow-hidden bg-black p-0 text-ink outline-none", idle && "cursor-none")}>
      <AnimatePresence initial={false}>
        <motion.div key={at} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.28 }} className="absolute" style={{ left: (size.w - SLIDE.w * k) / 2, top: (size.h - SLIDE.h * k) / 2, width: SLIDE.w * k, height: SLIDE.h * k }}>
          <div className="origin-top-left" style={{ transform: `scale(${k})` }}>
            <Slide s={slides[at]} n={at + 1} total={slides.length} />
          </div>
        </motion.div>
      </AnimatePresence>
      <div className={cx("glass absolute bottom-5 left-1/2 flex -translate-x-1/2 items-center gap-1 p-1 transition-opacity duration-300", idle && "pointer-events-none opacity-0")}>
        <IconButton label="Önceki slayt" disabled={at === 0} onClick={() => go(-1)}>
          <ArrowLeft className="size-4" />
        </IconButton>
        <span aria-live="polite" className="num min-w-14 text-center text-[13px] text-ink">
          {at + 1} / {slides.length}
        </span>
        <IconButton label="Sonraki slayt" disabled={at === last} onClick={() => go(1)}>
          <ArrowRight className="size-4" />
        </IconButton>
        <IconButton label="Sunumu kapat" onClick={onClose}>
          <X className="size-4" />
        </IconButton>
      </div>
    </dialog>,
    document.body,
  );
}
