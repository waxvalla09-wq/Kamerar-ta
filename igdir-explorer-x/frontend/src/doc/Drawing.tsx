import { memo, useId } from "react";
import { cx } from "@/lib/format";
import type { DrawingBlock, DrawItem, P2 } from "./types";

/** backend/igdir/docs/pdf.py içindeki DARK renklerinin aynısı */
const TONE: Record<string, string> = {
  bg: "#070b12", ink: "#e8f1f7", soft: "#a9bccb", faint: "#7f93a5", line: "#1d2a38", edge: "#6f8799", dim: "#647a8c", plate: "#0b1119", raised: "#111b26", part: "#22313f", dark: "#0c141d",
  accent: "#3fe0cf", ice: "#a9d8f5", amber: "#f5b84b", alert: "#ff6b61", good: "#5fd39a", sun: "#3a2f17", blush: "#3d2220", mint: "#15332a",
  s0: "#8fa3b5", s1: "#1fb5a8", s2: "#e07a2f", s3: "#6f9be8", s4: "#c98b0a", s5: "#d8609b", s6: "#9887ef",
};
const tone = (c?: string) => (!c ? "none" : c[0] === "#" ? c.split("|")[0] : TONE[c]);
const dash = (d: DrawItem["d"], sw: number) => (d === true ? `${sw * 3.2} ${sw * 2.4}` : d?.join(" "));
const path = (p: P2[]) => p.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join("");

const HEAD = 6.5;
/** Ok ucu üçgeni. Çizgi, ucun içinde bitsin diye biraz kısaltılır */
const head = ([x, y]: P2, tail: P2): P2[] => {
  const a = Math.atan2(y - tail[1], x - tail[0]);
  return [[x, y], ...[0.36, -0.36].map((d): P2 => [x - HEAD * Math.cos(a + d), y - HEAD * Math.sin(a + d)])];
};
const back = (tip: P2, tail: P2): P2 => {
  const n = Math.hypot(tip[0] - tail[0], tip[1] - tail[1]) || 1;
  const q = Math.min(HEAD * 0.7, n * 0.45) / n;
  return [tip[0] + (tail[0] - tip[0]) * q, tip[1] + (tail[1] - tip[1]) * q];
};

function Item({ i }: { i: DrawItem }) {
  const paint = { fill: tone(i.f), stroke: tone(i.s), strokeWidth: i.sw ?? 1, strokeDasharray: dash(i.d, i.sw ?? 1), opacity: i.o };
  switch (i.k) {
    case "rect":
      return <rect x={i.x} y={i.y} width={i.w} height={i.h} rx={i.r || undefined} {...paint} />;
    case "circle":
      return <circle cx={i.x} cy={i.y} r={i.r} {...paint} />;
    case "text":
      return (
        <text x={i.x} y={i.y} fontSize={i.z} fill={tone(i.f)} textAnchor={i.a} fontWeight={i.b ? 600 : undefined} className={i.m ? "font-mono" : undefined}>
          {i.t}
        </text>
      );
    default: {
      const p = [...i.p];
      const tips: P2[][] = [];
      if (i.a && p.length > 1) {
        const [first, last] = [p[0], p[p.length - 1]];
        tips.push(head(last, p[p.length - 2]));
        const end = back(last, p[p.length - 2]);
        if (i.a === "b") {
          tips.push(head(first, p[1]));
          p[0] = back(first, p[1]);
        }
        p[p.length - 1] = end;
      }
      return (
        <>
          <path d={path(p) + (i.k === "poly" ? "Z" : "")} strokeLinejoin="round" strokeLinecap={i.d ? "butt" : "round"} {...paint} />
          {tips.map((t, n) => (
            <path key={n} d={`${path(t)}Z`} fill={tone(i.s)} />
          ))}
        </>
      );
    }
  }
}

/** Teknik çizim. Aynı öğeler PDF'te açık renklerle çizilir. */
export const Drawing = memo(function Drawing({ d, className, centre = true }: { d: DrawingBlock; className?: string; centre?: boolean }) {
  const id = useId();
  const free = d.items.filter((i) => !i.c);
  // Kırpılan öğeler, kırpma alanından önce çizilenlerle sonra çizilenlerin arasındadır
  const at = d.items.findIndex((i) => i.c);
  const list = (rows: DrawItem[]) => rows.map((i, n) => <Item key={n} i={i} />);
  return (
    <svg viewBox={d.view.join(" ")} preserveAspectRatio={centre ? "xMidYMid" : "xMinYMin"} role="img" aria-label={d.alt} className={cx("block w-full select-none", className)}>
      {d.clip && at >= 0 ? (
        <>
          <clipPath id={id}>
            <rect x={d.clip[0]} y={d.clip[1]} width={d.clip[2]} height={d.clip[3]} />
          </clipPath>
          {list(free.slice(0, at))}
          <g clipPath={`url(#${id})`}>{list(d.items.filter((i) => i.c))}</g>
          {list(free.slice(at))}
        </>
      ) : (
        list(d.items)
      )}
    </svg>
  );
});
