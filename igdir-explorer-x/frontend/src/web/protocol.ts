/** Sayfa ile işçiler arasındaki iletiler. */

/** Yayındaki Python dosyalarının listesi (`py/liste.json`, `web/build.mjs` yazar) */
export interface FileList {
  /** Dosyaların sitedeki klasörü */
  dir: string;
  /** Paket ağının adresi. Ulaşılamazsa sitedeki kopyalar kullanılır */
  cdn: string;
  python: string;
  /** size: açılmış boy, transfer: ağdan inen boy, remote: paket ağında da var */
  files: Record<string, { sha256: string; size: number; transfer: number; remote: boolean }>;
  packages: Record<string, { version: string; file: string; sha256: string }>;
  full: Record<string, { version: string; file: string; sha256: string; size: number; transfer: number }>;
}

/** Şifreli sunucu paketi */
export interface Sealed {
  url: string;
  size: number;
}

/** `kimlik.json`: yayın sırasında yazılır, gizli bilgi içermez */
export interface Identity {
  apiKey: string;
  email: string;
  files: { sunucu: Sealed; ek: Sealed };
}

/** Yardımcı işçiye ayrıca yüklenen paketler */
export type Need = "goruntu" | "pdf" | "geometri" | "ek" | "scipy";
export type Role = "sunucu" | "yardimci" | "is" | "surec";

/** Girişi yapanın oturumu. `created` yoksa yeni giriştir */
export interface Admission {
  agent: string;
  created?: number;
  seen?: number;
  /** Google'ın kaydına göre kurulumda verilen parola hiç değişmedi */
  initial: boolean;
  /** Bu tarayıcıdaki hatalı denemelerin anları (s) */
  failures: number[];
  origin: string;
}

export interface Ask {
  t: "istek";
  id: number;
  method: string;
  url: string;
  headers: [string, string][];
  body: ArrayBuffer | null;
}

export type Phase = "paket" | "kod" | "baslat";

export type ToServer =
  | { t: "hazirla"; list: FileList }
  | { t: "ac"; files: Identity["files"]; key: string; admission: Admission; device: Record<string, unknown>; owner: string }
  | { t: "oturum"; id: number; admission: Admission }
  | { t: "parola" }
  | { t: "kapat"; id: number }
  | { t: "gozlem"; device: Record<string, unknown> }
  | Ask
  | { t: "birak"; id: number }
  | { t: "soket"; id: number; url: string }
  | { t: "yaz"; id: number; text: string };

export type FromServer =
  | { t: "ilerleme"; who: Role; done: number; total: number }
  | { t: "asama"; phase: Phase }
  | { t: "acildi" }
  | { t: "olmadi"; text: string; detail: string }
  | { t: "tamam"; id: number }
  | { t: "bas"; id: number; status: number; headers: [string, string][] }
  | { t: "parca"; id: number; data: Uint8Array<ArrayBuffer> }
  | { t: "son"; id: number }
  | { t: "ileti"; id: number; text: string }
  | { t: "koptu"; id: number; code: number }
  | { t: "yardimci"; state: "yukleniyor" | "hazir" | "kapali"; needs: Need[] }
  /** Başka bir sekme veritabanını devraldı */
  | { t: "devredildi" }
  /** Kayıt tarayıcının deposuna yazılamadı */
  | { t: "yazilamadi"; text: string };

/** Sunucunun işçisinden öteki işçilere */
export type ToChild =
  | { t: "basla"; role: Role; list: FileList; code: Uint8Array<ArrayBuffer>; needs: Need[]; extra: Uint8Array<ArrayBuffer> | null }
  | { t: "gerek"; needs: Need[]; extra: Uint8Array<ArrayBuffer> | null }
  | (Ask & { image: Uint8Array<ArrayBuffer> | null; mission: string })
  | { t: "birak"; id: number }
  | { t: "is"; id: number; call: Uint8Array<ArrayBuffer> }
  | { t: "calistir"; job: string };

export type FromChild =
  | { t: "hazir"; needs: Need[] }
  | { t: "olmadi"; text: string; detail: string }
  | { t: "ilerleme"; done: number; total: number }
  | { t: "yazdi"; writes: string }
  | Extract<FromServer, { t: "bas" | "parca" | "son" }>
  | { t: "sonuc"; id: number; answer: Uint8Array<ArrayBuffer> }
  | { t: "satir"; text: string }
  | { t: "cikis"; code: number; trouble: string };
