import { net } from "@/lib/net";

/**
 * Sunucunun MJPEG yayınını kare kare okur ve `img` içinde gösterir.
 * Web sürümünde gerekir: `<img src>` ağa gider, sayfanın içindeki sunucuya ulaşamaz.
 */
export async function playFrames(path: string, img: HTMLImageElement, shown: () => void, signal: AbortSignal): Promise<void> {
  const res = await net.request(path, { signal });
  if (!res.ok) throw new Error(String(res.status));
  const reader = res.body!.getReader();
  let last = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) return;
      // Sunucu her kareyi tek parça gönderir: başlıklar, boş satır, JPEG
      const at = value.findIndex((_, i) => value[i] === 13 && value[i + 1] === 10 && value[i + 2] === 13 && value[i + 3] === 10);
      if (at < 0) continue;
      const url = URL.createObjectURL(new Blob([value.slice(at + 4, -2)], { type: "image/jpeg" }));
      img.src = url;
      await img.decode();
      if (last) URL.revokeObjectURL(last);
      last = url;
      shown();
    }
  } finally {
    if (last) URL.revokeObjectURL(last);
    void reader.cancel().catch(() => undefined);
  }
}
