/** backend/igdir/docs/blocks.py ile aynı yapı */
export type P2 = [number, number];

export interface Series {
  name: string;
  points: P2[];
  dash: boolean;
  /** 1-6 sabit renk sırası, 0 nötr gri, null serinin sırası */
  color: number | null;
}
interface Figure {
  type: "chart";
  title: string;
  caption: string;
}
export interface LineFigure extends Figure {
  kind: "line";
  x: string;
  y: string;
  series: Series[];
  refs: [number, string][];
  floor: number | null;
}
export interface BarFigure extends Figure {
  kind: "bar";
  names: string[];
  values: number[];
  unit: string;
  digits: number;
  limit: [number, string] | null;
  errors: number[] | null;
}
export interface PlanFigure extends Figure {
  kind: "plan";
  series: Series[];
  rects: [number, number, number, number][];
  dots: P2[];
  dots_name: string;
  marks: [number, number, string][];
  circles: [number, number, number][];
  /** x0, x1, y0, y1 */
  extent: [number, number, number, number] | null;
}
export type ChartFigure = LineFigure | BarFigure | PlanFigure;

/** backend/igdir/docs/draw.py öğeleri. Renkler ad olarak ya da "koyu|açık" çifti olarak gelir */
interface Mark {
  /** dolgu ve çizgi rengi */
  f?: string;
  s?: string;
  /** çizgi kalınlığı, kesik çizgi, saydamlık */
  sw?: number;
  d?: true | number[];
  o?: number;
  /** kırpma alanının içinde */
  c?: true;
}
export type DrawItem =
  | (Mark & { k: "rect"; x: number; y: number; w: number; h: number; r?: number })
  | (Mark & { k: "circle"; x: number; y: number; r: number })
  | (Mark & { k: "line" | "poly"; p: P2[]; a?: "e" | "b" })
  | (Mark & { k: "text"; x: number; y: number; t: string; z: number; a?: "middle" | "end"; b?: true; m?: true });

export interface DrawingBlock {
  type: "drawing";
  title: string;
  caption: string;
  alt: string;
  /** x, y, genişlik, yükseklik */
  view: [number, number, number, number];
  items: DrawItem[];
  clip?: [number, number, number, number] | null;
  /** Ekranda bundan dar ve bundan geniş çizilmez, 0 sınırsız */
  min_px: number;
  max_px: number;
}
export type ImageBlock = { type: "image"; src: string; alt: string; caption: string; title?: string; width: number; height: number };
export type TableBlock = { type: "table"; head: string[]; rows: string[][]; align: string; widths: number[] | null; caption: string };

export type Block =
  | { type: "h"; text: string; level: number; no?: string }
  | { type: "p"; text: string }
  | { type: "list"; items: string[]; ordered: boolean }
  | { type: "facts"; rows: [string, string][] }
  | TableBlock
  | { type: "note"; text: string; level: "info" | "success" | "warning" | "critical"; title: string }
  | { type: "code"; text: string; lang: string }
  | ImageBlock
  | DrawingBlock
  /** PDF'te yeni sayfa, ekranda çizilmez */
  | { type: "page"; wide: boolean }
  | ChartFigure;
