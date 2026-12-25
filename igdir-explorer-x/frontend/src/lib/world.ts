import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { useTelemetry } from "@/stores/telemetry";
import { api } from "./api";
import type { SampleSite, WorldPayload } from "./types";

function bytes(b64: string): Uint8Array<ArrayBuffer> {
  const raw = atob(b64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

function dequant(q: { min: number; scale: number; data: string }): Float32Array<ArrayBuffer> {
  const u = new Uint16Array(bytes(q.data).buffer);
  const out = new Float32Array(u.length);
  for (let i = 0; i < u.length; i++) out[i] = q.min + u[i] * q.scale;
  return out;
}

/** Üzerine rover, rota ve işaret çizilebilen zemin: simülasyonda Mars arazisi, canlı kipte düz zemin */
export interface Terrain {
  readonly data: { size: number; base: { x: number; y: number; yaw: number }; samples: SampleSite[] };
  /** Kuş bakışı görünümün ortası */
  readonly center: readonly [number, number];
  /** Rover'ın yüksek kazançlı anteninin baktığı istasyon. Canlı kipte yeri bilinmez. */
  readonly station?: { x: number; y: number };
  height(x: number, y: number): number;
  raycast(o: [number, number, number], d: [number, number, number]): [number, number, number] | null;
}

/** Canlı kipin zemini: harita düzlemi. Yükseklik ölçülmediği için düz çizilir. */
export class FlatGround implements Terrain {
  readonly data: Terrain["data"];
  constructor(
    size: number,
    readonly center: readonly [number, number] = [0, 0],
  ) {
    this.data = { size, base: { x: 0, y: 0, yaw: 0 }, samples: [] };
  }
  height() {
    return 0;
  }
  raycast(o: [number, number, number], d: [number, number, number]): [number, number, number] | null {
    if (d[2] > -1e-3) return null;
    const t = -o[2] / d[2];
    return [o[0] + d[0] * t, o[1] + d[1] * t, 0];
  }
}

/** Sunucudan gelen arazinin çözülmüş hâli. Koordinatlar ROS düzeninde (x doğu, y kuzey, z yukarı) metredir. */
export class WorldModel implements Terrain {
  readonly center = [0, 0] as const;
  readonly half: number;
  readonly n: number;
  readonly res: number;
  readonly heights: Float32Array<ArrayBuffer>;
  readonly types: Uint8Array<ArrayBuffer>;
  readonly outer: Float32Array<ArrayBuffer>;
  readonly min: number;
  readonly max: number;
  readonly station: { x: number; y: number };

  constructor(readonly data: WorldPayload) {
    this.half = data.size / 2;
    this.n = data.nodes;
    this.res = data.res;
    this.heights = dequant(data.height);
    this.types = bytes(data.types);
    this.outer = dequant(data.outer.height);
    this.min = data.height.min;
    this.max = data.height.min + data.height.scale * 65535;
    this.station = data.base;
  }

  /** Çizilen üçgen ağın yüksekliği. Üzerine konan nesneler zemine tam oturur. */
  height(x: number, y: number): number {
    const lim = this.n - 1.001;
    const fx = Math.min(Math.max((x + this.half) / this.res, 0), lim);
    const fy = Math.min(Math.max((y + this.half) / this.res, 0), lim);
    const i = Math.floor(fx);
    const j = Math.floor(fy);
    const u = fx - i;
    const v = fy - j;
    const h = this.heights;
    const k = j * this.n + i;
    const a = h[k];
    const d = h[k + this.n + 1];
    if (u >= v) {
      const b = h[k + 1];
      return a + (b - a) * u + (d - b) * v;
    }
    const c = h[k + this.n];
    return a + (d - c) * u + (c - a) * v;
  }

  type(x: number, y: number): number {
    const c = (v: number) => Math.min(Math.max(Math.round((v + this.half) / this.res), 0), this.n - 1);
    return this.types[c(y) * this.n + c(x)];
  }

  slope(x: number, y: number): number {
    const e = 0.5;
    return (Math.atan(Math.hypot(this.height(x + e, y) - this.height(x - e, y), this.height(x, y + e) - this.height(x, y - e)) / (2 * e)) * 180) / Math.PI;
  }

  inside(x: number, y: number, margin = 0): boolean {
    return Math.max(Math.abs(x), Math.abs(y)) < this.half - margin;
  }

  /** Işının araziyi kestiği nokta. Girdi ve çıktı ROS eksenindedir. */
  raycast(o: [number, number, number], d: [number, number, number], far = 260): [number, number, number] | null {
    let prev = 0;
    for (let t = 0.1; t < far; t += Math.max(0.12, t * 0.01)) {
      const x = o[0] + d[0] * t;
      const y = o[1] + d[1] * t;
      if (this.inside(x, y) && o[2] + d[2] * t < this.height(x, y)) {
        let a = prev;
        let b = t;
        for (let i = 0; i < 14; i++) {
          const m = (a + b) / 2;
          if (o[2] + d[2] * m < this.height(o[0] + d[0] * m, o[1] + d[1] * m)) b = m;
          else a = m;
        }
        return [o[0] + d[0] * b, o[1] + d[1] * b, o[2] + d[2] * b];
      }
      prev = t;
    }
    return null;
  }

  /** İki nokta arasında arazi görüşü kesiyor mu? */
  occluded(a: [number, number, number], b: [number, number, number]): boolean {
    const n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.3);
    for (let i = 1; i < n; i++) {
      const t = i / n;
      if (this.height(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) > a[2] + (b[2] - a[2]) * t) return true;
    }
    return false;
  }
}

/** Etkin arazi. Sunucuda yeni arazi üretilince kendiliğinden yenilenir. */
export function useWorld(): WorldModel | null {
  const rev = useTelemetry((s) => s.worldRev);
  const q = useQuery({ queryKey: ["world", rev], queryFn: () => api.get<WorldPayload>("/api/world"), staleTime: Infinity, gcTime: 60_000, enabled: rev > 0 });
  return useMemo(() => (q.data ? new WorldModel(q.data) : null), [q.data]);
}
