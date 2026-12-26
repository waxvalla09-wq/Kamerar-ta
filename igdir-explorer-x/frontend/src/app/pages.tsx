import { type ComponentType, lazy, useState } from "react";

/**
 * Sayfanın kodu ilk açılışta iner, sonraki açılışlarda beklenmez.
 *
 * `lazy` tek başına, kod inmiş olsa da ilk açılışta en az 300 ms "Yükleniyor" gösterir. Bu yüzden inmiş sayfa doğrudan çizilir.
 */
function page(load: () => Promise<{ default: ComponentType }>) {
  let loaded: ComponentType | null = null;
  const fetch = async () => {
    const m = await load();
    loaded = m.default;
    return m;
  };
  const Later = lazy(fetch);
  function Page() {
    const [View] = useState<ComponentType>(() => loaded ?? Later);
    return <View />;
  }
  return { Page, fetch };
}

export const PAGES: Record<string, ReturnType<typeof page>> = {
  "/": page(() => import("@/pages/Command")),
  "/laboratuvar": page(() => import("@/pages/lab/Lab")),
  "/kamera": page(() => import("@/pages/Cameras")),
  "/malzeme": page(() => import("@/pages/Materials")),
  "/merak5": page(() => import("@/pages/Merak5")),
  "/simulasyon": page(() => import("@/pages/Simulation")),
  "/uretim": page(() => import("@/pages/Guide")),
  "/uretim/parcalar": page(() => import("@/pages/Prints")),
  "/yazilim": page(() => import("@/pages/Software")),
  "/canli": page(() => import("@/pages/Live")),
  "/belgeler": page(() => import("@/pages/Documents")),
  "/sistem": page(() => import("@/pages/System")),
};

/** Bağlantının üzerine gelinince çağrılır. İnemezse hata sayfa açılırken gösterilir. */
export const preload = (path: string) => void PAGES[path]?.fetch().catch(() => undefined);
