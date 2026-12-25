import { useThree } from "@react-three/fiber";
import { useEffect } from "react";
import { create } from "zustand";

let soft: boolean | null = null;

/** Ekran kartı yerine işlemciyle çizim yapan (donanım hızlandırması kapalı) tarayıcıyı tanır. */
export function softwareGL(): boolean {
  if (soft !== null) return soft;
  try {
    if (sessionStorage.getItem("igdir-tam-cizim")) return (soft = false);
    const gl = document.createElement("canvas").getContext("webgl2");
    const info = gl?.getExtension("WEBGL_debug_renderer_info");
    const name = String(gl?.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER) ?? "");
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
    soft = /swiftshader|llvmpipe|software|basic render/i.test(name);
  } catch {
    soft = false;
  }
  return soft;
}

const useSoft = create<{ scale: number }>(() => ({ scale: 1 }));

/** Yazılımsal çizimde tuval ölçeği. Kareler uzun sürüyorsa çözünürlük kendiliğinden düşer. */
export const useSoftDpr = (base: number) => base * useSoft((s) => s.scale);

/**
 * Yazılımsal çizimde (frameloop="never") kareleri tek başına bu bileşen ister. Kareler seyrektir, önceki kare
 * bitmeden yenisi başlamaz ve her kareden sonra en az onun kadar ara verilir: düğmeler ve metinler akıcı kalır.
 */
export function Pace({ fps = 2 }: { fps?: number }) {
  const advance = useThree((s) => s.advance);
  const gl = useThree((s) => s.gl);
  const mode = useThree((s) => s.frameloop);
  useEffect(() => {
    if (mode !== "never") return;
    const ctx = gl.getContext() as WebGL2RenderingContext;
    let fence: WebGLSync | null = null;
    let began = 0;
    let rest = 0;
    let raf = 0;
    let slow = 0;
    let held = false;
    const hold = () => (held = true);
    const free = () => (held = false);
    gl.domElement.addEventListener("pointerdown", hold);
    window.addEventListener("pointerup", free);
    window.addEventListener("pointercancel", free);
    const t = window.setInterval(() => {
      const now = performance.now();
      if (raf || now < rest) return;
      if (fence) {
        if (ctx.getSyncParameter(fence, ctx.SYNC_STATUS) !== ctx.SIGNALED) return;
        ctx.deleteSync(fence);
        fence = null;
        const took = now - began;
        slow = took > 260 ? slow + 1 : 0;
        if (slow > 2) {
          slow = 0;
          useSoft.setState((s) => ({ scale: Math.max(s.scale * 0.8, 0.4) }));
        }
        // Görüntü sürüklenirken bekleme kısalır
        rest = held ? now + took * 0.3 : Math.max(began + 1000 / fps, now + took);
        if (now < rest) return;
      }
      raf = requestAnimationFrame(() => {
        raf = 0;
        began = performance.now();
        advance(began / 1000);
        fence = ctx.fenceSync(ctx.SYNC_GPU_COMMANDS_COMPLETE, 0);
        ctx.flush();
      });
    }, 30);
    return () => {
      window.clearInterval(t);
      cancelAnimationFrame(raf);
      gl.domElement.removeEventListener("pointerdown", hold);
      window.removeEventListener("pointerup", free);
      window.removeEventListener("pointercancel", free);
      if (fence) ctx.deleteSync(fence);
    };
  }, [mode, fps, gl, advance]);
  return null;
}
