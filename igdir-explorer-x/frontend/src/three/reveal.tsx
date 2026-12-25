import { useFrame, useThree } from "@react-three/fiber";
import { type ReactNode, useEffect, useRef } from "react";
import { cx } from "@/lib/format";
import { Spinner } from "@/ui/controls";

/**
 * İlk tam kare çizilince haber verir. İlk karelerde ışık ve kamera henüz yerinde değildir. Onları yerleştiren etkiler
 * kamera denetimi hazır olunca çalışır, sayım da ondan sonra başlar. İkinci karenin sırası geldiyse birincisi çizilmiştir.
 */
export function FirstFrame({ onChange }: { onChange: (drawn: boolean) => void }) {
  const controls = useThree((s) => s.controls);
  const n = useRef(-1);
  useEffect(() => {
    if (controls) n.current = 0;
  }, [controls]);
  useEffect(() => () => onChange(false), [onChange]);
  useFrame(() => {
    if (n.current >= 0 && ++n.current === 2) onChange(true);
  });
  return null;
}

/** Çizilene kadar görünmeyen, sonra yumuşakça açılan sahne */
export function Reveal({ drawn, wait, children }: { drawn: boolean; /** Sahnenin üstündeki yazı */ wait?: ReactNode; children: ReactNode }) {
  return (
    <>
      <div className={cx("absolute inset-0 transition-opacity duration-500", !drawn && "opacity-0")}>{children}</div>
      {(wait || !drawn) && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center">
          {wait || <Waiting>Sahne hazırlanıyor</Waiting>}
        </div>
      )}
    </>
  );
}

export const Waiting = ({ children }: { children: ReactNode }) => (
  <span role="status" className="flex items-center gap-2.5 text-[13px] text-soft">
    <Spinner className="text-cyan" />
    {children}
  </span>
);
