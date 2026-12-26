import { LogOut, OctagonX, RotateCcw } from "lucide-react";
import { type ReactNode, Suspense, useEffect, useRef, useState } from "react";
import { NavLink, useLocation } from "react-router";
import { useShallow } from "zustand/shallow";
import { api } from "@/lib/api";
import { clock, cx, fmt } from "@/lib/format";
import { useOrigin } from "@/lib/origin";
import { useSession } from "@/stores/session";
import { connectTelemetry, useTelemetry } from "@/stores/telemetry";
import { Button, IconButton } from "@/ui/controls";
import { Dialog, Loading, Toaster, useAction } from "@/ui/surface";
import { WebStatus } from "@/web/screens";
import { Emblem } from "./icons";
import { NAV, titleOf } from "./nav";
import { preload } from "./pages";

export function Shell({ children }: { children: ReactNode }) {
  useEffect(connectTelemetry, []);
  const main = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  // Sayfalar kipi bilmeden çizilmez: canlı kipte bir an demo ekranı görünmesin. Sunucu susarsa yine de açılırlar.
  const ready = useTelemetry((s) => s.ready);
  const [late, setLate] = useState(false);
  useEffect(() => {
    const id = window.setTimeout(() => setLate(true), 2500);
    return () => window.clearTimeout(id);
  }, []);
  useEffect(() => {
    main.current?.scrollTo(0, 0);
    const title = titleOf(pathname);
    document.title = title ? `${title} · İĞDIR-EXPLORER X` : "İĞDIR-EXPLORER X";
  }, [pathname]);

  return (
    <div className="grid h-dvh grid-cols-1 grid-rows-[auto_auto_minmax(0,1fr)_auto] bg-void lg:grid-cols-[84px_minmax(0,1fr)] lg:grid-rows-[auto_auto_minmax(0,1fr)]">
      <a href="#icerik" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-cyan focus:px-3 focus:py-2 focus:text-void">
        İçeriğe geç
      </a>
      <MissionBar />
      <ModeBand />
      <Rail />
      <main ref={main} id="icerik" tabIndex={-1} className="relative row-start-3 min-h-0 min-w-0 overflow-y-auto overflow-x-hidden outline-none lg:col-start-2">
        {ready || late ? <Suspense fallback={<Loading className="h-full" />}>{children}</Suspense> : <Loading className="h-full">Sunucuya bağlanılıyor</Loading>}
      </main>
      <SessionGuard />
      {__WEB__ && <WebStatus />}
      <Toaster />
    </div>
  );
}

function Rail() {
  return (
    <nav aria-label="Bölümler" className="z-20 col-start-1 row-start-4 flex overflow-x-auto border-line bg-deep [--rail-bg:var(--color-deep)] max-lg:border-t lg:row-start-3 lg:flex-col lg:overflow-y-auto lg:overflow-x-hidden lg:border-r lg:py-2">
      {NAV.map(({ path, label, title, icon: Icon }) => (
        <NavLink
          key={path}
          to={path}
          end={path === "/"}
          title={title}
          onPointerEnter={() => preload(path)}
          onFocus={() => preload(path)}
          className={({ isActive }) =>
            cx(
              "group relative flex min-w-[74px] flex-col items-center gap-1 px-1 py-2.5 text-[11.5px] leading-4 transition-colors duration-150 focus-visible:outline-offset-[-3px]",
              isActive ? "text-cyan" : "text-faint hover:text-ink",
            )
          }
        >
          {({ isActive }) => (
            <>
              <span className={cx("absolute bg-cyan transition-all duration-300 max-lg:inset-x-4 max-lg:top-0 max-lg:h-0.5 lg:left-0 lg:top-1/2 lg:w-0.5 lg:-translate-y-1/2", isActive ? "opacity-100 lg:h-9" : "opacity-0 lg:h-2")} />
              <Icon className="size-[22px]" />
              {label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}

const LOOK = {
  sim: { text: "text-amber bg-amber/[0.07]", edge: "hatch-amber opacity-70" },
  real: { text: "text-cyan bg-cyan/[0.09]", edge: "bg-cyan" },
  mute: { text: "text-soft bg-white/[0.04]", edge: "bg-line-strong" },
  alert: { text: "text-alert bg-alert/[0.1]", edge: "bg-alert" },
};

/** Verinin kaynağı her ekranda görünür: simülasyon amber taramalı, gerçek donanım kesintisiz turkuaz */
function ModeBand() {
  const origin = useOrigin();
  const armed = useTelemetry((s) => s.armed);
  const look = LOOK[origin.look];
  return (
    <div role="status" data-origin={origin.id} className={cx("relative col-span-full row-start-2 flex h-6 items-center gap-3 overflow-hidden text-[11.5px] leading-6", look.text)}>
      <Edge look={look.edge} />
      <strong className="shrink-0 font-semibold tracking-[0.05em]">{origin.title}</strong>
      <span className="truncate text-soft max-sm:hidden">{origin.text}</span>
      <span className="ml-auto" />
      {armed && <strong className="shrink-0 bg-alert px-2 font-semibold text-void">HAREKET İZNİ AÇIK</strong>}
      <Edge look={look.edge} />
    </div>
  );
}

const Edge = ({ look }: { look: string }) => <span className={cx("h-full w-[84px] shrink-0 max-lg:w-6", look)} />;

function MissionBar() {
  const { rover, mode, latency, socket } = useTelemetry(useShallow((s) => ({ rover: s.rover, mode: s.mode, latency: s.latency, socket: s.socket })));
  const m = rover?.mission;
  const running = m && (m.status === "active" || m.status === "paused");
  const soc = rover?.battery?.soc ?? null;
  const q = rover?.comms?.quality ?? null;
  return (
    <header className="z-20 col-span-full row-start-1 flex h-14 items-center gap-4 border-b border-line bg-deep pr-3 lg:gap-6 lg:pr-4">
      <NavLink to="/" className="flex shrink-0 items-center" aria-label="İĞDIR-EXPLORER X, komuta merkezi">
        <span className="grid w-14 place-items-center lg:w-[84px]">
          <Emblem className="size-8" />
        </span>
        <span className="text-[14px] font-semibold tracking-[0.01em] text-ink max-md:hidden">İĞDIR-EXPLORER X</span>
      </NavLink>

      <div className="flex min-w-0 flex-1 items-center gap-3 border-l border-line pl-4 text-[13px] max-sm:hidden lg:pl-6">
        {running ? (
          <>
            <span className={cx("size-1.5 shrink-0 rounded-full", m.status === "active" ? "live-dot bg-cyan text-cyan" : "bg-amber")} />
            <span className="truncate font-medium text-ink">{m.name}</span>
            <span className="truncate text-soft max-xl:hidden">{m.status === "paused" ? "Duraklatıldı" : m.phase_name}</span>
            <span className="num shrink-0 font-mono text-[13px] text-ice" title="Görev süresi">
              {clock(m.elapsed)}
            </span>
          </>
        ) : (
          <span className="truncate text-faint">{socket !== "open" ? "Telemetri bekleniyor" : mode === "live" && !rover ? "Rover verisi yok" : "Etkin görev yok"}</span>
        )}
      </div>

      <Readout label="Bağlantı" value={q === null ? "—" : `%${fmt(q * 100)}`} title={latency !== null ? `Sunucu gidiş-dönüş süresi ${fmt(latency)} ms` : undefined}>
        <Bars q={q} />
      </Readout>
      <Readout label="Batarya" value={soc === null ? "—" : `%${fmt(soc * 100)}`}>
        <Cell soc={soc} />
      </Readout>
      <EStop active={rover?.estop ?? false} />
      <LogoutButton />
    </header>
  );
}

const Readout = ({ label, value, title, children }: { label: string; value: string; title?: string; children: ReactNode }) => (
  <div className="flex shrink-0 items-center gap-2 max-md:hidden" title={title}>
    {children}
    <div className="leading-none">
      <div className="text-[11px] leading-[14px] text-faint">{label}</div>
      <div className="num text-[13px] font-medium leading-4 text-ink">{value}</div>
    </div>
  </div>
);

const Bars = ({ q }: { q: number | null }) => (
  <svg viewBox="0 0 18 16" className="h-4 w-[18px]" aria-hidden>
    {[0, 1, 2, 3].map((i) => (
      <rect key={i} x={i * 4.7} y={12 - i * 3.6} width="3" height={4 + i * 3.6} rx=".6" fill={q !== null && q > i * 0.25 ? (q < 0.3 ? "var(--color-amber)" : "var(--color-cyan)") : "var(--color-line-strong)"} />
    ))}
  </svg>
);

const Cell = ({ soc }: { soc: number | null }) => (
  <svg viewBox="0 0 26 14" className="h-3.5 w-[26px]" aria-hidden>
    <rect x=".7" y=".7" width="21.6" height="12.6" rx="2" fill="none" stroke="var(--color-soft)" strokeWidth="1.2" />
    <path d="M24.6 4.6v4.8" stroke="var(--color-soft)" strokeWidth="1.6" strokeLinecap="round" />
    <rect x="2.7" y="2.7" width={17.6 * (soc ?? 0)} height="8.6" rx=".8" fill={soc !== null && soc < 0.2 ? "var(--color-alert)" : soc !== null && soc < 0.35 ? "var(--color-amber)" : "var(--color-cyan)"} />
  </svg>
);

/** Her ekranda görünür. Canlı kipte donanım izni kapalıyken de komut gönderir. */
function EStop({ active }: { active: boolean }) {
  const [ask, setAsk] = useState(false);
  const real = useOrigin().id !== "demo";
  const [stop, stopping] = useAction(() => api.post("/api/rover/estop"));
  const [release, releasing] = useAction(() => api.post("/api/rover/estop/release"), "Acil durdurma kaldırıldı.");

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.shiftKey && e.code === "KeyE" && !e.ctrlKey && !e.metaKey && !el.closest("input,textarea,select,[contenteditable]")) void stop();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [stop]);

  return (
    <>
      {active ? (
        <button type="button" onClick={() => setAsk(true)} disabled={releasing} className="flex h-10 shrink-0 items-center gap-2 rounded-[4px] border-2 border-alert bg-alert/15 px-3 text-[13px] font-semibold text-alert hover:bg-alert/25">
          <RotateCcw className="size-4" />
          <span className="max-sm:hidden">Durduruldu, serbest bırak</span>
        </button>
      ) : (
        <button type="button" onClick={() => void stop()} disabled={stopping} title="Acil durdurma (Shift+E)" className="flex h-10 shrink-0 items-center gap-2 rounded-[4px] bg-alert px-3 text-[13px] font-bold tracking-[0.03em] text-void transition-colors hover:bg-[#ff8a82] active:translate-y-px">
          <OctagonX className="size-[18px]" strokeWidth={2.4} />
          <span className="max-sm:sr-only">ACİL DURDUR</span>
        </button>
      )}
      <Dialog
        open={ask}
        onClose={() => setAsk(false)}
        title="Acil durdurma kaldırılsın mı?"
        width={440}
        footer={
          <>
            <Button variant="quiet" onClick={() => setAsk(false)}>
              Durdurulmuş kalsın
            </Button>
            <Button
              variant="amber"
              busy={releasing}
              onClick={() => {
                setAsk(false);
                void release();
              }}
            >
              Serbest bırak
            </Button>
          </>
        }
      >
        {real ? "Gerçek motorlara yeniden enerji verilebilir. Rover çevresinde kimsenin olmadığından ve fiziksel acil durdurma düğmesinin elinizin altında olduğundan emin olun." : "Dijital ikizdeki rover yeniden hareket komutu kabul edecek."}
      </Dialog>
    </>
  );
}

function LogoutButton() {
  const { logout, endsAt } = useSession(useShallow((s) => ({ logout: s.logout, endsAt: s.endsAt })));
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);
  return (
    <div className="flex shrink-0 items-center gap-1 border-l border-line pl-2 lg:pl-3">
      <span className="num text-[12px] text-faint max-xl:hidden" title="Hareketsiz kalırsanız oturum bu süre sonunda kapanır">
        Oturum {clock((endsAt - now) / 1000).slice(endsAt - now > 3_600_000 ? 0 : 3)}
      </span>
      <IconButton label="Çıkış yap" onClick={() => void logout()}>
        <LogOut className="size-4" />
      </IconButton>
    </div>
  );
}

/** Kullanıcı etkinliği oturumu uzatır. Süre dolmak üzereyse uyarır, dolunca girişe döndürür. */
function SessionGuard() {
  const { endsAt, keepalive, check, logout } = useSession(useShallow((s) => ({ endsAt: s.endsAt, keepalive: s.keepalive, check: s.check, logout: s.logout })));
  const [left, setLeft] = useState(Infinity);
  const lastBeat = useRef(Date.now());

  useEffect(() => {
    const active = () => {
      if (Date.now() - lastBeat.current > 45_000) {
        lastBeat.current = Date.now();
        void keepalive();
      }
    };
    const ev = ["pointerdown", "keydown", "wheel", "pointermove"] as const;
    ev.forEach((n) => window.addEventListener(n, active, { passive: true }));
    return () => ev.forEach((n) => window.removeEventListener(n, active));
  }, [keepalive]);

  useEffect(() => {
    const id = window.setInterval(() => {
      const s = (endsAt - Date.now()) / 1000;
      setLeft(s);
      if (s < -1) void check();
    }, 1000);
    return () => window.clearInterval(id);
  }, [endsAt, check]);

  return (
    <Dialog
      open={left > 0 && left < 90}
      onClose={() => void keepalive()}
      title="Oturum kapanmak üzere"
      width={420}
      footer={
        <>
          <Button variant="quiet" onClick={() => void logout()}>
            Çıkış yap
          </Button>
          <Button variant="primary" onClick={() => void keepalive()}>
            Oturumu sürdür
          </Button>
        </>
      }
    >
      Bir süredir işlem yapılmadı. Oturum <span className="num font-medium text-ink">{fmt(Math.max(left, 0))} saniye</span> içinde güvenlik nedeniyle kapanacak.
    </Dialog>
  );
}
