import { api } from "./api";

/** Tarayıcıda üretilen dosyayı indirir */
export function download(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  window.setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

/** Dosyayı sunucudan alır ve sunucunun verdiği adla kaydeder */
export async function save(path: string) {
  const { blob, name } = await api.file(path);
  download(blob, name);
}
