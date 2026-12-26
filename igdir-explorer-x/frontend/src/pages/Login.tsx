import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { motion, useReducedMotion } from "framer-motion";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "@/lib/api";
import { clock, cx } from "@/lib/format";
import { mountPlanet, type PlanetFrame } from "@/lib/planet";
import { useSession } from "@/stores/session";
import { Button } from "@/ui/controls";
import { Emblem } from "@/app/icons";
import { BusyText, Progress } from "@/web/screens";

const ATTEMPTS = 5;

/** Gezegenin ekrandaki yeri: geniş ekranda sağ altta, dar ekranda altta ortada */
function planetAt(w: number, h: number): PlanetFrame {
  if (w < 900) return { x: w * 0.62, y: h * 1.02 + w * 0.2, r: Math.max(w * 0.95, h * 0.52) };
  const r = Math.max(h * 1.02, w * 0.48);
  return { x: w * 0.95, y: h * 1.2, r };
}

function useSize() {
  const [s, set] = useState(() => [window.innerWidth, window.innerHeight] as const);
  useEffect(() => {
    const f = () => set([window.innerWidth, window.innerHeight]);
    window.addEventListener("resize", f);
    return () => window.removeEventListener("resize", f);
  }, []);
  return s;
}

/** Yörünge halkası. Beş yay parçası kalan deneme hakkını gösterir; her hata bir parçayı söndürür. */
function Orbit({ left, state }: { left: number; state: "idle" | "busy" | "error" | "locked" | "ok" }) {
  const [w, h] = useSize();
  const { x, y, r } = planetAt(w, h);
  const R = r + Math.max(26, r * 0.045);
  const from = w < 900 ? 200 : 178;
  const span = (w < 900 ? 140 : 86) / ATTEMPTS;
  const pt = (a: number, k = R) => [x + k * Math.cos((a * Math.PI) / 180), y + k * Math.sin((a * Math.PI) / 180)] as const;
  const arc = (a: number, b: number, k = R) => {
    const [x0, y0] = pt(a, k);
    const [x1, y1] = pt(b, k);
    return `M${x0} ${y0}A${k} ${k} 0 0 1 ${x1} ${y1}`;
  };
  const ticks = useMemo(() => {
    let d = "";
    for (let a = 170; a <= 360; a += 1) {
      const long = a % 10 === 0;
      const [x0, y0] = pt(a, R + 9);
      const [x1, y1] = pt(a, R + (long ? 20 : 13));
      d += `M${x0.toFixed(1)} ${y0.toFixed(1)}L${x1.toFixed(1)} ${y1.toFixed(1)}`;
    }
    return d;
  }, [x, y, R]); // eslint-disable-line
  const color = state === "locked" || state === "error" ? "var(--color-alert)" : "var(--color-cyan)";
  return (
    <svg className="pointer-events-none absolute inset-0 size-full" aria-hidden>
      <path d={ticks} stroke="var(--color-ice)" strokeOpacity=".2" />
      <circle cx={x} cy={y} r={R} fill="none" stroke="var(--color-ice)" strokeOpacity=".13" />
      {Array.from({ length: ATTEMPTS }, (_, i) => (
        <path
          key={i}
          d={arc(from + i * span + 0.6, from + (i + 1) * span - 0.6)}
          fill="none"
          stroke={i < left ? "var(--color-cyan)" : "var(--color-alert)"}
          strokeOpacity={i < left ? 0.85 : 0.35}
          strokeWidth={i < left ? 2 : 1.5}
          strokeDasharray={i < left ? undefined : "2 7"}
          style={{ transition: "stroke .4s, stroke-opacity .4s" }}
        />
      ))}
      <g key={state === "busy" ? "fast" : "slow"}>
        <circle r="3.5" fill={color}>
          <animateMotion dur={state === "busy" ? "2.2s" : "46s"} repeatCount="indefinite" path={arc(170, 330)} />
        </circle>
        <circle r="8" fill="none" stroke={color} strokeOpacity=".4">
          <animateMotion dur={state === "busy" ? "2.2s" : "46s"} repeatCount="indefinite" path={arc(170, 330)} />
        </circle>
      </g>
    </svg>
  );
}

export function Login() {
  const { login, configured, expired, note, status, check } = useSession();
  const still = useReducedMotion() ?? false;
  const canvas = useRef<HTMLCanvasElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [caps, setCaps] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [left, setLeft] = useState(ATTEMPTS);
  const [unlockAt, setUnlockAt] = useState(0);
  const [now, setNow] = useState(Date.now());
  const wait = Math.max(0, Math.ceil((unlockAt - now) / 1000));
  const offline = status === "offline";

  useEffect(() => {
    if (!canvas.current) return;
    const stop = mountPlanet(canvas.current, planetAt, still);
    return () => stop?.();
  }, [still]);

  useEffect(() => {
    if (!unlockAt) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [unlockAt]);

  useEffect(() => {
    if (unlockAt && wait === 0) {
      setUnlockAt(0);
      setError(null);
      input.current?.focus();
    }
  }, [wait, unlockAt]);

  useEffect(() => {
    if (!offline) return;
    const id = window.setInterval(check, 4000);
    return () => window.clearInterval(id);
  }, [offline, check]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!password || busy || wait) return;
    setBusy(true);
    setError(null);
    try {
      await login(password);
    } catch (err) {
      setPassword("");
      setError(err instanceof Error ? err.message : "Giriş yapılamadı.");
      if (err instanceof ApiError) {
        if (typeof err.info.attempts_left === "number") setLeft(err.info.attempts_left);
        if (typeof err.info.retry_after === "number") {
          setLeft(0);
          setNow(Date.now());
          setUnlockAt(Date.now() + err.info.retry_after * 1000);
        }
      }
      setBusy(false);
      window.setTimeout(() => input.current?.focus(), 0);
    }
  }

  const state = busy ? "busy" : wait ? "locked" : error ? "error" : "idle";
  const rise = (delay: number) => (still ? {} : { initial: { opacity: 0, y: 14 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.7, delay, ease: [0.2, 0.7, 0.2, 1] as const } });

  return (
    <main className="relative isolate min-h-dvh overflow-hidden bg-void">
      <canvas ref={canvas} className="absolute inset-0 -z-10 size-full" aria-hidden />
      <div className="graticule absolute inset-0 -z-10 [mask-image:linear-gradient(115deg,#000_10%,transparent_62%)]" />
      <Orbit left={left} state={state} />

      <div className="relative mx-auto grid min-h-dvh w-full max-w-[1560px] gap-10 px-6 py-8 max-lg:content-between sm:px-10 lg:grid-cols-[minmax(0,1.35fr)_minmax(360px,440px)] lg:items-center lg:gap-16 lg:px-16">
        <motion.div {...rise(0.15)} className="lg:-mt-24">
          <Emblem className="size-14" />
          <h1 className="mt-7 text-[clamp(38px,5.6vw,92px)] font-semibold leading-[0.98] tracking-[-0.035em] text-ink">
            İĞDIR-
            <br className="hidden lg:block" />
            EXPLORER&nbsp;X
          </h1>
          <p lang="en" className="mt-6 text-[clamp(12px,1.05vw,16px)] font-medium tracking-[0.14em] text-ice">
            AUTONOMOUS PLANETARY EXPLORATION SYSTEM
          </p>
          <p lang="en" className="mt-3 text-[clamp(15px,1.25vw,20px)] leading-7 text-soft">
            Beyond Navigation. Towards Autonomous Discovery.
          </p>
        </motion.div>

        <motion.form {...rise(0.45)} onSubmit={submit} className="glass w-full max-w-[440px] justify-self-end rounded-[8px] p-6 shadow-[0_40px_120px_rgb(0_0_0/0.55)] sm:p-8 max-lg:justify-self-stretch" noValidate>
          <h2 className="text-[15px] font-semibold tracking-[0.06em] text-ink">YETKİLİ PERSONEL ERİŞİMİ</h2>
          <p className="mt-2 text-[13.5px] leading-[21px] text-soft">
            {offline
              ? `${__WEB__ ? "Google'ın giriş sunucusuna" : "Sunucuya"} ulaşılamıyor. Bağlantı kurulunca giriş açılacak.`
              : !configured
                ? "Sunucuda henüz parola tanımlı değil. IGDIR_ADMIN_PASSWORD ortam değişkenini ayarlayıp sunucuyu yeniden başlatın."
                : expired
                  ? "Oturum süreniz doldu. Devam etmek için yeniden giriş yapın."
                  : (note ?? "Komuta merkezine girmek için kurulum parolanızı yazın.")}
          </p>

          <label htmlFor="password" className="mt-7 block text-[13px] text-soft">
            Parola
          </label>
          <div className="relative mt-1.5">
            <input
              ref={input}
              id="password"
              name="password"
              type={show ? "text" : "password"}
              autoComplete="current-password"
              autoFocus
              spellCheck={false}
              value={password}
              disabled={busy || wait > 0 || !configured || offline}
              onChange={(e) => {
                setPassword(e.target.value);
                if (error) setError(null);
              }}
              onKeyUp={(e) => setCaps(e.getModifierState?.("CapsLock") ?? false)}
              aria-invalid={!!error}
              aria-describedby="login-message"
              className={cx(
                "h-[52px] w-full rounded-[5px] border bg-void/65 pl-4 pr-12 text-[17px] tracking-[0.02em] text-ink transition-colors focus:outline-none disabled:opacity-50",
                error ? "border-alert/80" : "border-line-strong hover:border-soft/60 focus:border-cyan",
              )}
            />
            <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Parolayı gizle" : "Parolayı göster"} className="absolute right-1.5 top-1.5 grid size-10 place-items-center rounded-[4px] text-soft hover:text-ink">
              {show ? <EyeOff className="size-[18px]" /> : <Eye className="size-[18px]" />}
            </button>
          </div>

          <p id="login-message" role="alert" className={cx("mt-2.5 min-h-[42px] text-[13px] leading-[21px]", error ? "text-alert" : "text-amber")}>
            {wait ? `Çok fazla hatalı deneme. Giriş ${clock(wait).slice(3)} sonra açılacak.` : (error ?? (caps ? "Büyük harf kilidi açık." : ""))}
          </p>

          <Button type="submit" variant="primary" size="lg" busy={busy} disabled={!password || wait > 0 || !configured || offline} className="mt-1 w-full">
            {!busy ? "Sisteme gir" : __WEB__ ? <BusyText /> : "Doğrulanıyor"}
            {!busy && <ArrowRight className="size-[18px]" />}
          </Button>
          {__WEB__ && <Progress busy={busy} className="mt-5 min-h-[47px]" />}
        </motion.form>
      </div>
    </main>
  );
}
