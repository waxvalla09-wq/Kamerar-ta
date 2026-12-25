import * as THREE from "three";

/** Dış dosya indirmeden, tuvalde üretilen dokular */

type Draw = (c: CanvasRenderingContext2D, w: number, h: number) => void;

export function canvasTexture(w: number, h: number, draw: Draw, { srgb = true, repeat = false, text = false } = {}) {
  const el = document.createElement("canvas");
  el.width = w;
  el.height = h;
  const c = el.getContext("2d")!;
  draw(c, w, h);
  const t = new THREE.CanvasTexture(el);
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.anisotropy = 8;
  if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
  // Yazı içeren dokular, web yazı tipi yüklenince yeniden çizilir
  if (text)
    void Promise.all([document.fonts.load('700 40px "Inter Variable"'), document.fonts.load('600 20px "JetBrains Mono Variable"')]).then(() => {
      c.clearRect(0, 0, w, h);
      draw(c, w, h);
      t.needsUpdate = true;
    });
  return t;
}

const rnd = (seed: number) => () => {
  seed = (seed * 1664525 + 1013904223) >>> 0;
  return seed / 4294967296;
};

/** Döşenebilir değer gürültüsü */
function field(n: number, octaves: [number, number][], seed = 7): Float32Array {
  const r = rnd(seed);
  const out = new Float32Array(n * n);
  for (const [cells, amp] of octaves) {
    const g = Float32Array.from({ length: cells * cells }, r);
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        const fx = (x / n) * cells;
        const fy = (y / n) * cells;
        const ix = Math.floor(fx);
        const iy = Math.floor(fy);
        const sx = (fx - ix) ** 2 * (3 - 2 * (fx - ix));
        const sy = (fy - iy) ** 2 * (3 - 2 * (fy - iy));
        const v = (a: number, b: number) => g[(b % cells) * cells + (a % cells)];
        out[y * n + x] += amp * (v(ix, iy) * (1 - sx) * (1 - sy) + v(ix + 1, iy) * sx * (1 - sy) + v(ix, iy + 1) * (1 - sx) * sy + v(ix + 1, iy + 1) * sx * sy);
      }
  }
  return out;
}

export function normalFrom(h: Float32Array, n: number, strength: number) {
  const data = new Uint8Array(n * n * 4);
  for (let y = 0; y < n; y++)
    for (let x = 0; x < n; x++) {
      const at = (a: number, b: number) => h[((b + n) % n) * n + ((a + n) % n)];
      const dx = (at(x - 1, y) - at(x + 1, y)) * strength;
      const dy = (at(x, y - 1) - at(x, y + 1)) * strength;
      const l = Math.hypot(dx, dy, 1);
      data.set([(dx / l) * 127.5 + 127.5, (dy / l) * 127.5 + 127.5, (1 / l) * 127.5 + 127.5, 255], (y * n + x) * 4);
    }
  const t = new THREE.DataTexture(data, n, n);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true;
  t.needsUpdate = true;
  return t;
}

export const paintNormal = () => normalFrom(field(256, [[64, 1], [128, 0.6]], 3), 256, 0.55);

export function crumpleNormal() {
  const n = 256;
  const r = rnd(19);
  const pts = Array.from({ length: 70 }, () => [r() * n, r() * n, r()] as const);
  const h = new Float32Array(n * n);
  for (let y = 0; y < n; y++)
    for (let x = 0; x < n; x++) {
      let a = 1e9;
      let b = 1e9;
      for (const [px, py] of pts) {
        const dx = Math.min(Math.abs(px - x), n - Math.abs(px - x));
        const dy = Math.min(Math.abs(py - y), n - Math.abs(py - y));
        const d = Math.hypot(dx, dy);
        if (d < a) [a, b] = [d, a];
        else if (d < b) b = d;
      }
      h[y * n + x] = (b - a) * 0.12;
    }
  return normalFrom(h, n, 1.6);
}

export const brushed = () =>
  canvasTexture(
    256,
    256,
    (c, w, h) => {
      c.fillStyle = "#9a9a9a";
      c.fillRect(0, 0, w, h);
      const r = rnd(5);
      for (let i = 0; i < 900; i++) {
        c.fillStyle = `rgba(${r() > 0.5 ? 255 : 40},${r() > 0.5 ? 255 : 40},60,${r() * 0.09})`;
        c.fillRect(0, r() * h, w, 0.5 + r() * 1.6);
      }
    },
    { srgb: false, repeat: true },
  );

export const carbon = () =>
  canvasTexture(
    64,
    64,
    (c, w) => {
      const s = w / 8;
      for (let y = 0; y < 8; y++)
        for (let x = 0; x < 8; x++) {
          const over = (x + y) % 4 < 2;
          const g = c.createLinearGradient(x * s, y * s, over ? (x + 1) * s : x * s, over ? y * s : (y + 1) * s);
          g.addColorStop(0, over ? "#1b1f24" : "#0c0e11");
          g.addColorStop(0.5, over ? "#33393f" : "#1a1d21");
          g.addColorStop(1, over ? "#1b1f24" : "#0c0e11");
          c.fillStyle = g;
          c.fillRect(x * s, y * s, s, s);
        }
    },
    { repeat: true },
  );

// ------------------------------------------------------------------ üst güverte (0,5 m x 0,356 m)

const DECK = { w: 0.5, h: 0.356 };

function deckLines(w: number, h: number) {
  const X = (m: number) => ((m + DECK.w / 2) / DECK.w) * w;
  const Y = (m: number) => h - ((m + DECK.h / 2) / DECK.h) * h;
  return { X, Y, k: w / DECK.w };
}

export const deckMap = () =>
  canvasTexture(
    2048,
    1458,
    (c, w, h) => {
      const { X, Y, k } = deckLines(w, h);
      c.fillStyle = "#e3e7e8";
      c.fillRect(0, 0, w, h);
      const r = rnd(9);
      for (let i = 0; i < 2600; i++) {
        c.fillStyle = `rgba(${90 + r() * 60},${90 + r() * 60},${95 + r() * 60},${r() * 0.05})`;
        c.fillRect(r() * w, r() * h, 1 + r() * 26, 1 + r() * 3);
      }
      // Montaj deliği ızgarası: 25 mm aralık, M4
      for (let x = -0.225; x <= 0.2251; x += 0.025)
        for (let y = -0.15; y <= 0.1501; y += 0.025) {
          c.fillStyle = "#b9c0c3";
          c.beginPath();
          c.arc(X(x), Y(y), 0.0034 * k, 0, 7);
          c.fill();
          c.fillStyle = "#1a1e22";
          c.beginPath();
          c.arc(X(x), Y(y), 0.0021 * k, 0, 7);
          c.fill();
        }
      c.strokeStyle = "rgba(40,50,58,.75)";
      c.lineWidth = 3;
      for (const x of [-0.145, 0.052]) {
        c.beginPath();
        c.moveTo(X(x), 0);
        c.lineTo(X(x), h);
        c.stroke();
      }
      c.strokeStyle = "#1fb5a8";
      c.lineWidth = 5;
      c.beginPath();
      c.moveTo(X(-0.24), Y(0.168));
      c.lineTo(X(0.24), Y(0.168));
      c.moveTo(X(-0.24), Y(-0.168));
      c.lineTo(X(0.24), Y(-0.168));
      c.stroke();
      c.fillStyle = "#20282e";
      c.textAlign = "center";
      c.textBaseline = "middle";
      c.font = '700 44px "Inter Variable", Inter, sans-serif';
      c.save();
      c.translate(X(-0.1), Y(-0.1625));
      c.fillText("İĞDIR-EXPLORER X", 0, -4);
      c.restore();
      c.font = '600 22px "JetBrains Mono Variable", monospace';
      c.fillStyle = "#53616b";
      c.fillText("KALDIRMA NOKTASI", X(0.12), Y(0.1585));
      c.fillText("M4 x 25 mm IZGARA", X(-0.09), Y(0.1585));
    },
    { text: true },
  );

export const deckBump = () =>
  canvasTexture(
    1024,
    729,
    (c, w, h) => {
      const { X, Y, k } = deckLines(w, h);
      c.fillStyle = "#ccc";
      c.fillRect(0, 0, w, h);
      c.fillStyle = "#000";
      for (let x = -0.225; x <= 0.2251; x += 0.025)
        for (let y = -0.15; y <= 0.1501; y += 0.025) {
          c.beginPath();
          c.arc(X(x), Y(y), 0.0024 * k, 0, 7);
          c.fill();
        }
      c.fillRect(X(-0.145) - 1, 0, 2, h);
      c.fillRect(X(0.052) - 1, 0, 2, h);
    },
    { srgb: false },
  );

// ------------------------------------------------------------------ yazılar ve etiketler

export const sideDecal = () =>
  canvasTexture(
    1536,
    256,
    (c, w, h) => {
      c.textBaseline = "middle";
      c.textAlign = "left";
      c.fillStyle = "#1a2228";
      c.font = '700 118px "Inter Variable", Inter, sans-serif';
      c.fillText("İĞDIR-EXPLORER X", 150, h * 0.44);
      c.font = '600 36px "Inter Variable", Inter, sans-serif';
      c.fillStyle = "#4b5963";
      c.fillText("OTONOM GEZEGEN KEŞİF ARACI", 156, h * 0.82);
      c.strokeStyle = "#1a2228";
      c.lineWidth = 9;
      c.lineJoin = "round";
      c.beginPath();
      c.moveTo(14, 150);
      c.lineTo(58, 68);
      c.lineTo(80, 100);
      c.lineTo(94, 80);
      c.lineTo(128, 150);
      c.stroke();
      c.strokeStyle = "#1fb5a8";
      c.lineWidth = 8;
      c.beginPath();
      c.ellipse(71, 138, 66, 34, 0, 0.15, Math.PI - 0.15);
      c.stroke();
      void w;
    },
    { text: true },
  );

export const batteryLabel = () =>
  canvasTexture(
    1024,
    400,
    (c, w, h) => {
      c.fillStyle = "#12171c";
      c.fillRect(0, 0, w, h);
      c.fillStyle = "#1fb5a8";
      c.fillRect(0, 0, 26, h);
      c.fillStyle = "#e8eef1";
      c.textBaseline = "middle";
      c.font = '700 108px "Inter Variable", Inter, sans-serif';
      c.fillText("Li-Po 3S", 78, 116);
      c.font = '600 56px "JetBrains Mono Variable", monospace';
      c.fillText("11,1 V  10 Ah  111 Wh", 82, 228);
      c.fillStyle = "#f5b84b";
      c.font = '600 34px "Inter Variable", Inter, sans-serif';
      c.fillText("Dengeli şarj aletiyle şarj edin. Delmeyin, kısa devre yapmayın.", 82, 322);
    },
    { text: true },
  );

type Pad = [number, number, number, number, string];

/** Baskı devre: 1 birim = kart uzunluğu */
export const pcb = (base: string, ratio: number, seed: number, silk: string, extra: Pad[] = []) =>
  canvasTexture(
    1024,
    Math.round(1024 * ratio),
    (c, w, h) => {
      c.fillStyle = base;
      c.fillRect(0, 0, w, h);
      const r = rnd(seed);
      c.lineWidth = 3;
      for (let i = 0; i < 120; i++) {
        c.strokeStyle = `rgba(255,255,255,${0.04 + r() * 0.07})`;
        let x = r() * w;
        let y = r() * h;
        c.beginPath();
        c.moveTo(x, y);
        for (let k = 0; k < 4; k++) {
          const d = 20 + r() * 90;
          const a = (Math.floor(r() * 8) * Math.PI) / 4;
          x += Math.cos(a) * d;
          y += Math.sin(a) * d;
          c.lineTo(x, y);
        }
        c.stroke();
        c.fillStyle = "#cbb26a";
        c.beginPath();
        c.arc(x, y, 3.5, 0, 7);
        c.fill();
      }
      for (let i = 0; i < 160; i++) {
        const x = r() * w;
        const y = r() * h;
        c.fillStyle = "#c9c2ad";
        c.fillRect(x, y, 5, 9);
        c.fillRect(x + 13, y, 5, 9);
        c.fillStyle = r() > 0.4 ? "#1a1c1f" : "#a3835b";
        c.fillRect(x + 4, y, 10, 9);
      }
      for (const [x, y, a, b, col] of extra) {
        c.fillStyle = col;
        c.fillRect(x * w, y * h, a * w, b * h);
      }
      c.fillStyle = "rgba(255,255,255,.88)";
      c.font = '700 38px "Inter Variable", Inter, sans-serif';
      c.fillText(silk, w * 0.06, h * 0.93);
    },
    { text: true },
  );

export const antennaFace = () =>
  canvasTexture(512, 512, (c, w, h) => {
    c.fillStyle = "#dfe4e5";
    c.fillRect(0, 0, w, h);
    c.fillStyle = "#b8793e";
    const n = 6;
    for (let y = 0; y < n; y++)
      for (let x = 0; x < n; x++) {
        const s = w / n;
        c.fillRect(x * s + s * 0.2, y * s + s * 0.2, s * 0.6, s * 0.6);
        c.fillRect(x * s + s * 0.47, y * s, s * 0.06, s);
      }
  });

export const hazard = () =>
  canvasTexture(
    128,
    128,
    (c, w, h) => {
      c.fillStyle = "#e9b73c";
      c.fillRect(0, 0, w, h);
      c.fillStyle = "#17191c";
      for (let i = -2; i < 4; i++) {
        c.beginPath();
        c.moveTo(i * 64, 0);
        c.lineTo(i * 64 + 32, 0);
        c.lineTo(i * 64 + 32 + 128, 128);
        c.lineTo(i * 64 + 128, 128);
        c.fill();
      }
    },
    { repeat: true },
  );
