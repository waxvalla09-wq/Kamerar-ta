// Firebase Hosting ayarı: güvenlik başlıkları, önbellek süreleri ve sayfa adresleri.
// Deneme sunucusu (serve.mjs) da bu ayarı uygular, böylece yayındaki kısıtlar testlerde de geçerlidir.
const GOOGLE = "https://identitytoolkit.googleapis.com https://securetoken.googleapis.com";
const PACKAGES = "https://cdn.jsdelivr.net";
const LOCAL = "ws://127.0.0.1:* ws://localhost:*";

/** Sayfaların adresleri. Bunların dışındaki adres 404 döner: eksik bir dosya yerine sayfa gelirse hata anlaşılmaz olur. */
export const PAGES = ["/laboratuvar", "/kamera", "/malzeme", "/merak5", "/simulasyon", "/uretim", "/uretim/parcalar", "/yazilim", "/canli", "/belgeler", "/sistem"];

const csp = (script) =>
  [
    "default-src 'self'", `script-src ${script}`, "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob: https:", "font-src 'self' data:",
    `connect-src 'self' blob: data: ${PACKAGES} ${GOOGLE} wss: ${LOCAL}`, "worker-src 'self'", "media-src 'self' blob:", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
  ].join("; ");

const header = (source, headers) => ({ source, headers: Object.entries(headers).map(([key, value]) => ({ key, value })) });
const FOREVER = "public, max-age=31536000, immutable";

export function hosting(dir) {
  return {
    hosting: {
      public: dir,
      ignore: ["gizli/**", "**/.*"],
      cleanUrls: false,
      trailingSlash: false,
      headers: [
        header("**", {
          "Content-Security-Policy": csp("'self'"), "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
          "Permissions-Policy": "camera=(self), microphone=(), geolocation=()", "Cross-Origin-Opener-Policy": "same-origin", "Cache-Control": "no-cache",
          // Parolayla girilen bir site, arama sonuçlarında çıkmasın
          "X-Robots-Tag": "noindex",
        }),
        header("/assets/**", { "Cache-Control": FOREVER }),
        header("/py/*/**", { "Cache-Control": FOREVER }),
        header("/sunucu/**", { "Cache-Control": FOREVER }),
        header("/belge/**", { "Cache-Control": "public, max-age=86400" }),
        // Python çekirdeği WebAssembly derler. Yetki yalnız işçinin dosyasındadır, sayfanın kendisinde yoktur.
        header("/assets/worker-*.js", { "Content-Security-Policy": csp("'self' 'wasm-unsafe-eval'") }),
      ],
      rewrites: PAGES.map((source) => ({ source, destination: "/index.html" })),
    },
  };
}
