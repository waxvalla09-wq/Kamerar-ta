import { useThree } from "@react-three/fiber";
import { useEffect } from "react";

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

/** Yazılımsal çizimde kareler seyrek üretilir: düğmeler ve metinler akıcı kalır. */
export function Pace({ fps = 2 }: { fps?: number }) {
  const invalidate = useThree((s) => s.invalidate);
  const mode = useThree((s) => s.frameloop);
  useEffect(() => {
    if (mode !== "demand") return;
    const t = window.setInterval(invalidate, 1000 / fps);
    return () => window.clearInterval(t);
  }, [mode, fps, invalidate]);
  return null;
}
