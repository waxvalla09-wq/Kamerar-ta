import { memo, useState } from "react";
import { cx } from "@/lib/format";
import { DRAWINGS } from "./drawings";
import { type Drawing, render } from "./iso";

const cache = new Map<string, Drawing>();
function drawing(item: string): Drawing | null {
  const fn = DRAWINGS[item];
  if (!fn) return null;
  if (!cache.has(item)) cache.set(item, render(fn));
  return cache.get(item) ?? null;
}

/** Kalemin kendi çizdiğimiz eş ölçülü görünümü */
export const Sketch = memo(function Sketch({ item, className }: { item: string; className?: string }) {
  const d = drawing(item);
  if (!d) return null;
  return (
    <svg viewBox={d.view} className={cx("block", className)} aria-hidden>
      {d.shapes.map((s, i) => (
        <path key={i} d={`M${s.pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join("L")}${s.open ? "" : "Z"}`} fill={s.fill} stroke={s.stroke} strokeWidth={s.width} strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
      ))}
    </svg>
  );
});

/** Ürün görseli: satıcı sayfasından alınan fotoğraf varsa o, yoksa temsili çizim */
export function Thumb({ item, option, photo, className }: { item: string; option: string; photo?: { at: number }; className?: string }) {
  const [broken, setBroken] = useState(false);
  // Fotoğraflar satıcı sayfalarıyla birlikte okunur, web sürümü onları okuyamaz
  if (!__WEB__ && photo && !broken) return <img src={`/api/materials/photo/${encodeURIComponent(option)}?t=${Math.round(photo.at)}`} alt="" loading="lazy" onError={() => setBroken(true)} className={cx("rounded-[4px] bg-white object-contain", className)} />;
  return (
    <span className={cx("grid place-items-center overflow-hidden rounded-[4px] border border-line bg-[radial-gradient(120%_120%_at_30%_0%,rgb(169_216_245/0.1),transparent_60%)]", className)}>
      <Sketch item={item} className="h-full w-full p-[6%]" />
    </span>
  );
}
