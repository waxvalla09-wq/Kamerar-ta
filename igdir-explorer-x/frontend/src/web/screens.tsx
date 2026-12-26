/** Web sürümünün ekranları: açılışın ilerlemesi, "başka sekmede açık" ve çalışırken çıkan bildirimler. */
import { RotateCcw } from "lucide-react";
import { type ReactNode, useEffect } from "react";
import { Link } from "react-router";
import { Emblem } from "@/app/icons";
import { cx, fmt } from "@/lib/format";
import { takeOver } from "@/stores/session";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Spinner } from "@/ui/controls";
import { LevelIcon } from "@/ui/surface";
import { type BootState, useBoot } from "./state";

const mb = (n: number) => fmt(n / 1e6, 1);
/** Üç adımın çubuktaki payı: paketler iner, sunucu paketi çözülür, sunucu başlar */
const SHARE = [6, 1, 3];
const STEP: Record<BootState["stage"], number> = { bekliyor: 0, paket: 1, kod: 1, baslat: 2, hazir: 3, olmadi: 0 };

function words({ stage, done, total, signed }: BootState, busy: boolean): string {
  if (busy && !signed) return "Parola denetleniyor";
  if (stage === "bekliyor") return !total ? "Paketler hazırlanıyor" : done < total ? `Paketler iniyor, ${mb(done)} / ${mb(total)} MB` : "Paketler açılıyor";
  if (stage === "paket") return busy ? "Sunucu paketi iniyor" : "Paketler hazır";
  if (stage === "kod") return "Sunucu paketi çözülüyor";
  return "Platform açılıyor";
}

/** `busy`: giriş yapıldı, açılış bekleniyor. Değilse paketler parola yazılırken iner. */
export function Progress({ busy, className }: { busy: boolean; className?: string }) {
  const s = useBoot();
  const step = STEP[s.stage];
  const loaded = s.total ? s.done / s.total : 0;
  const share = (step ? SHARE.slice(0, step).reduce((a, b) => a + b, 0) : SHARE[0] * loaded) / 10;
  const quiet = !busy && step > 0;
  return (
    <div className={cx("transition-opacity duration-500", quiet && "opacity-0", className)} aria-hidden={quiet}>
      <div role="progressbar" aria-label="Platformun açılışı" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(share * 100)} className="flex gap-1">
        {SHARE.map((grow, i) => (
          <span key={i} className="relative h-[3px] overflow-hidden rounded-[2px] bg-line-strong/60" style={{ flexGrow: grow }}>
            <span className="absolute inset-y-0 left-0 bg-cyan transition-[width] duration-300 ease-out" style={{ width: i < step ? "100%" : i === 0 ? `${loaded * 100}%` : 0 }} />
            {busy && i === step && (i > 0 || loaded === 1) && <span className="absolute inset-y-0 w-1/2 animate-[sweep_1.1s_linear_infinite] bg-gradient-to-r from-transparent via-cyan to-transparent" />}
          </span>
        ))}
      </div>
      <p className="num mt-2 text-[12.5px] leading-[18px] text-soft">{s.failure && !busy ? "Paketler yüklenemedi, girişte yeniden denenecek." : words(s, busy)}</p>
      {!busy && s.stage === "bekliyor" && s.total > 0 && <p className="text-[12.5px] leading-[18px] text-faint">Bir kez iner, sonraki açılışlarda bu cihazdaki kopya kullanılır.</p>}
    </div>
  );
}

export const BusyText = () => (useBoot((s) => s.signed) ? "Açılıyor" : "Doğrulanıyor");

const Stage = ({ children }: { children: ReactNode }) => <main className="graticule grid min-h-dvh place-items-center bg-void px-6 py-10">{children}</main>;

/** Sayfa yenilendi ve oturum sürüyor: parola sorulmadan açılır */
export function Opening() {
  return (
    <Stage>
      <div className="w-full max-w-[340px] animate-[appear_0.4s_0.2s_both]">
        <Emblem className="size-14" />
        <p className="mt-5 text-[24px] font-semibold leading-8 tracking-[-0.02em] text-ink">İĞDIR-EXPLORER X</p>
        <Progress busy className="mt-5" />
      </div>
    </Stage>
  );
}

export function Elsewhere() {
  return (
    <Stage>
      <div className="glass w-full max-w-[460px] rounded-[8px] p-7">
        <Emblem className="size-11" />
        <h1 className="mt-5 text-[20px] font-semibold leading-7 text-ink">Platform başka bir sekmede açık</h1>
        <p className="mt-2 text-[14px] leading-[22px] text-soft">Kayıtlar karışmasın diye aynı anda tek sekmede çalışır. Burada açarsanız öteki sekmedeki platform kapanır, süren görev orada sonlanır. Kayıtlar korunur.</p>
        <Button variant="primary" size="lg" className="mt-6 w-full" onClick={() => void takeOver()}>
          Burada aç
        </Button>
      </div>
    </Stage>
  );
}

/** Bir bölümün ilk açılışında yüklenen paket */
const PACKAGE = { pdf: "Belge hazırlayıcı", goruntu: "Görüntü algılayıcı", geometri: "Parça üreteci", scipy: "Hesap paketi", ek: "Belge resimleri" } as const;

/** Kabuğun altında: süren paket yüklemesi, yazılamayan kayıt, duran sunucu */
export function WebStatus() {
  const { helper, unsaved, failure, stage } = useBoot();
  const running = useTelemetry((s) => s.mode === "demo" && ["active", "paused"].includes(s.rover?.mission?.status ?? ""));
  useEffect(() => {
    if (!running) return;
    // Sayfa kapanınca sunucu da kapanır: süren görev yarıda kalır
    const ask = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [running]);

  const what = helper && (Object.keys(PACKAGE) as (keyof typeof PACKAGE)[]).find((n) => helper.needs.includes(n));
  if (stage === "olmadi")
    return (
      <Bar level="critical" title="Platformun sunucusu durdu" action={<Button size="sm" icon={<RotateCcw className="size-3.5" />} onClick={() => location.reload()}>Yeniden başlat</Button>}>
        {failure} Yazılmış kayıtlar bu tarayıcıda duruyor.
      </Bar>
    );
  if (unsaved)
    return (
      <Bar level="warning" title="Yeni kayıtlar saklanamıyor" action={<Link to="/sistem?bolum=yedek" className="text-cyan hover:underline">Yedek indir</Link>}>
        Tarayıcı, deposuna yazmaya izin vermedi: {unsaved} Sayfayı kapatırsanız son değişiklikler kaybolur.
      </Bar>
    );
  if (!what) return null;
  const { done, total } = helper!;
  return (
    <div role="status" className="glass pointer-events-none fixed bottom-[84px] left-1/2 z-[70] flex -translate-x-1/2 items-center gap-2.5 whitespace-nowrap rounded-full px-4 py-2 text-[12.5px] leading-[18px] text-soft lg:bottom-6">
      <Spinner className="text-cyan" />
      {PACKAGE[what]} {total && done < total ? "iniyor" : "açılıyor"}
      {total > 0 && done < total && <span className="num text-ink">{`${mb(done)} / ${mb(total)} MB`}</span>}
    </div>
  );
}

const Bar = ({ level, title, action, children }: { level: "warning" | "critical"; title: string; action: ReactNode; children: ReactNode }) => (
  <div role="alert" className="fixed inset-x-4 bottom-[84px] z-[70] mx-auto flex max-w-[640px] items-start gap-3 rounded-[6px] border border-line-strong bg-raised px-4 py-3 text-[13px] leading-5 shadow-[0_16px_48px_rgb(0_0_0/0.5)] lg:bottom-6">
    <LevelIcon level={level} className="mt-0.5" />
    <div className="min-w-0 flex-1">
      <p className="font-semibold text-ink">{title}</p>
      <p className="text-soft [overflow-wrap:anywhere]">{children}</p>
    </div>
    <div className="shrink-0">{action}</div>
  </div>
);
