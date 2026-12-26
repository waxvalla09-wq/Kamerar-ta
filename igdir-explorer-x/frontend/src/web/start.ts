/** Web sürümünün başlangıcı: istekler ağa değil sayfanın içindeki sunucuya gider, girişi Google denetler. */
import { net } from "@/lib/net";
import { setDoor } from "@/stores/session";
import * as boot from "./boot";
import { gate, touch } from "./gate";

export function start() {
  net.request = async (path, init) => {
    const res = await boot.request(path, init);
    if (init.method !== "GET" && res.status !== 401) touch();
    return res;
  };
  net.socket = boot.socket;
  setDoor(gate);
  // Yeni sürüm yayınlanınca eski sayfanın dosyaları siteden kalkar
  window.addEventListener("vite:preloadError", (e) => {
    if (Date.now() - Number(sessionStorage.getItem("yenilendi") ?? 0) < 60_000) return;
    e.preventDefault();
    sessionStorage.setItem("yenilendi", String(Date.now()));
    location.reload();
  });
}
