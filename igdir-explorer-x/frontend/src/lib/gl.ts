let name: string | null = null;

/** Tarayıcının 3B çizimi yaptığı donanımın adı. WebGL yoksa boş döner */
export function glName(): string {
  if (name !== null) return name;
  try {
    const gl = document.createElement("canvas").getContext("webgl2");
    const info = gl?.getExtension("WEBGL_debug_renderer_info");
    name = String(gl?.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER) ?? "");
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
  } catch {
    name = "";
  }
  return name;
}

/** Ekran kartı yerine işlemciyle mi çiziliyor (donanım hızlandırması kapalı) */
export const glSoft = () => /swiftshader|llvmpipe|software|basic render/i.test(glName());

let full: boolean | null = null;

/** Çizim hafifletilsin mi: ekran kartı yoksa evet. Belge resimleri gibi tam kalite istenen yerde oturum anahtarı bunu kapatır. */
export function softwareGL(): boolean {
  if (full === null) {
    try {
      full = !!sessionStorage.getItem("igdir-tam-cizim");
    } catch {
      full = false; // depolama kapalı
    }
  }
  return !full && glSoft();
}
