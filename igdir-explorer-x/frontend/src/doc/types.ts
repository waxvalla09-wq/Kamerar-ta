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

export type Block =
  | { type: "h"; text: string; level: number }
  | { type: "p"; text: string }
  | { type: "list"; items: string[]; ordered: boolean }
  | { type: "facts"; rows: [string, string][] }
  | { type: "table"; head: string[]; rows: string[][]; align: string; widths: number[] | null; caption: string }
  | { type: "note"; text: string; level: "info" | "success" | "warning" | "critical"; title: string }
  | { type: "code"; text: string; lang: string }
  | { type: "image"; src: string; alt: string; caption: string; width: number; height: number }
  | ChartFigure;
