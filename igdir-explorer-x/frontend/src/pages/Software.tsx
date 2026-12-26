import { useQueryClient } from "@tanstack/react-query";
import { FlaskConical, Square } from "lucide-react";
import { type ReactNode, useMemo } from "react";
import { useSearchParams } from "react-router";
import { api } from "@/lib/api";
import { change } from "@/lib/change";
import { cx, duration } from "@/lib/format";
import { type SoftState, type Software, statusOf, useSoftState, useSoftware } from "@/software/data";
import { Module, type View, VIEWS } from "@/software/Module";
import { Scripts } from "@/software/Scripts";
import { flowsOf, Stack } from "@/software/Stack";
import { Button, Segmented } from "@/ui/controls";
import { LoadError, Loading, Page, Plate, useAction } from "@/ui/surface";

export default function SoftwarePage() {
  const software = useSoftware();
  const [params, setParams] = useSearchParams();
  const tab = params.get("bolum") === "betik" ? "betik" : "modul";
  if (software.error)
    return (
      <Page title="Yazılım merkezi">
        <LoadError error={software.error} retry={() => void software.refetch()} />
      </Page>
    );
  if (!software.data) return <Loading className="h-full">Modüller yükleniyor</Loading>;
  const head = (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
      <h1 className="text-[24px] font-semibold leading-8 tracking-[-0.015em] text-ink">Yazılım merkezi</h1>
      <Segmented
        label="Bölüm"
        value={tab}
        onChange={(v) => setParams(v === "betik" ? { bolum: "betik" } : {}, { replace: true })}
        options={[
          { value: "modul", label: "Modüller" },
          { value: "betik", label: "Betikler" },
        ]}
      />
    </div>
  );
  return tab === "betik" ? <Scripts head={head} /> : <Modules head={head} software={software.data} />;
}

function Modules({ head, software }: { head: ReactNode; software: Software }) {
  const [params, setParams] = useSearchParams();
  const client = useQueryClient();
  const state = useSoftState();
  const module = software.modules.find((m) => m.id === params.get("modul")) ?? software.modules.find((m) => m.id === "merak5")!;
  const view = (VIEWS.find(([v]) => v === params.get("gorunum"))?.[0] ?? "deneme") as View;
  const go = (id: string, v: View) => setParams({ modul: id, ...(v === "deneme" ? {} : { gorunum: v }) }, { replace: true });
  const [all, starting] = useAction(() => change(client, ["software", "state"], () => api.post<SoftState>("/api/software/test", { modules: [] })));
  const [stop, stopping] = useAction(() => change(client, ["software", "state"], () => api.post<SoftState>("/api/software/cancel")));
  const flows = useMemo(() => flowsOf(software.modules), [software]);
  const s = state.data;
  const count = (k: string) => software.modules.filter((m) => statusOf(m.id, s) === k).length;
  const left = (s?.queue.length ?? 0) + (s?.running && !s.running.draft ? 1 : 0);
  const total = software.modules.reduce((n, m) => n + m.test.seconds, 0);
  const parts = [
    [count("ok"), "geçti"],
    [count("fail"), "kaldı"],
    [count("stale"), "eski sonuç"],
    [count("none"), "denenmedi"],
  ].filter(([n]) => n) as [number, string][];
  return (
    <div className="mx-auto flex min-h-full w-full max-w-[1840px] flex-col px-4 pb-16 pt-5 sm:px-6 lg:px-8">
      <header className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3">
        {head}
        <div className="flex items-center gap-4">
          {s && <p className="num text-[13px] text-soft">{left ? `${left} deneme kaldı` : `${software.modules.length} modül: ${parts.map(([n, t]) => `${n} ${t}`).join(", ")}`}</p>}
          {left ? (
            <Button icon={<Square className="size-3 fill-current" />} busy={stopping} onClick={() => void stop()}>
              Hepsini durdur
            </Button>
          ) : (
            <Button icon={<FlaskConical className="size-4" />} busy={starting} title={`Yaklaşık ${duration(total)} sürer`} onClick={() => void all()}>
              Hepsini dene
            </Button>
          )}
        </div>
      </header>
      <div className="mt-5 grid flex-1 items-start gap-5 lg:grid-cols-[400px_minmax(0,1fr)] xl:grid-cols-[460px_minmax(0,1fr)]">
        <div className="lg:sticky lg:top-4">
          <Stack software={software} state={s} selected={module.id} onSelect={(id) => go(id, view)} />
          <div className="mt-6 flex flex-wrap gap-x-5 gap-y-1 pl-[70px] text-[12px] leading-4 text-faint">
            {flows.some((f) => f.to === module.id) && <Line color="var(--color-ice)">{module.name} buradan veri alır</Line>}
            {flows.some((f) => f.from === module.id) && <Line color="var(--color-cyan)">{module.name} buraya veri verir</Line>}
            {module.layer === "taban" && <span>Taban katmanı bütün modüllerin altında çalışır.</span>}
          </div>
        </div>
        <Plate flush className="min-h-[420px]">
          <Module key={module.id} {...{ software, module, view }} state={s} onView={(v) => go(module.id, v)} onModule={(id) => go(id, view)} />
        </Plate>
      </div>
    </div>
  );
}

const Line = ({ color, children }: { color: string; children: ReactNode }) => (
  <span className="inline-flex items-center gap-1.5">
    <svg width="20" height="8" aria-hidden>
      <path d="M1 4h13" stroke={color} strokeWidth="1.6" strokeDasharray="5 4" className={cx("flow")} />
      <path d="M13 .8v6.4l6-3.2z" fill={color} />
    </svg>
    {children}
  </span>
);
