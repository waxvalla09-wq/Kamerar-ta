import { ArrowLeft, ArrowRight } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { type Guide, type GuideStep, progressOf, useGuide, useWiring } from "@/guide/data";
import { Electrical } from "@/guide/Electrical";
import { type Marker, Stage } from "@/guide/Stage";
import { StepText } from "@/guide/Step";
import { Timeline } from "@/guide/Timeline";
import { cx } from "@/lib/format";
import { type Catalog, type MaterialsState, useCatalog, useEdit, useMaterials } from "@/materials/data";
import { Button, Segmented } from "@/ui/controls";
import { LoadError, Loading, Page } from "@/ui/surface";

const FRAME = "mx-auto w-full max-w-[1840px] px-4 pt-5 sm:px-6 lg:px-8";

export default function GuidePage() {
  const guide = useGuide();
  const catalog = useCatalog();
  const materials = useMaterials();
  const error = guide.error ?? catalog.error ?? materials.error;
  if (error)
    return (
      <Page title="Üretim ve montaj kılavuzu">
        <LoadError error={error} retry={() => (void guide.refetch(), void catalog.refetch(), void materials.refetch())} />
      </Page>
    );
  if (!guide.data || !catalog.data || !materials.data) return <Loading className="h-full">Kılavuz yükleniyor</Loading>;
  return <Workshop guide={guide.data} catalog={catalog.data} state={materials.data} />;
}

function Workshop({ guide, catalog, state }: { guide: Guide; catalog: Catalog; state: MaterialsState }) {
  const [params, setParams] = useSearchParams();
  const edit = useEdit(state.tier);
  const wiring = useWiring(state);
  const electric = params.get("gorunum") === "elektrik";
  // Adres adım belirtmiyorsa kalınan yerden, tamamlanmamış ilk adımdan açılır
  const [resume] = useState(() => (guide.steps.find((s) => progressOf(guide, s).done < progressOf(guide, s).total) ?? guide.steps[0]).id);
  const step = guide.steps.find((s) => s.id === params.get("adim")) ?? guide.steps.find((s) => s.id === resume)!;
  const patch = useCallback(
    (changes: Record<string, string | null>) =>
      setParams(
        (old) => {
          const next = new URLSearchParams(old);
          for (const [k, v] of Object.entries(changes)) v === null ? next.delete(k) : next.set(k, v);
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );
  const total = useMemo(() => guide.steps.map((s) => progressOf(guide, s)).reduce((a, b) => ({ done: a.done + b.done, total: a.total + b.total })), [guide]);

  const head = (
    <header className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3">
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-5 gap-y-1">
        <h1 className="text-[24px] font-semibold leading-8 tracking-[-0.015em] text-ink">Üretim ve montaj kılavuzu</h1>
        <p className="num text-[13px] text-soft">{total.done ? `${total.total} işlem ve testin ${total.done} tanesi tamam` : `${guide.steps.length} adım, ${total.total} işlem ve test`}</p>
      </div>
      <Segmented
        label="Görünüm"
        value={electric ? "elektrik" : "adimlar"}
        onChange={(v) => patch(v === "elektrik" ? { gorunum: v, sayfa: params.get("sayfa") ?? step.sheets[0] ?? null } : { gorunum: null, sayfa: null })}
        options={[
          { value: "adimlar", label: "Montaj adımları" },
          { value: "elektrik", label: "Bağlantı şemaları" },
        ]}
      />
    </header>
  );

  if (!electric) return <Steps head={head} {...{ guide, catalog, state, step, wiring, patch }} />;
  return (
    <div className={cx(FRAME, "pb-16")}>
      {head}
      <div className="mt-5">
        {wiring.error ? (
          <LoadError error={wiring.error} retry={() => void wiring.refetch()} />
        ) : !wiring.data ? (
          <Loading>Bağlantı planı hesaplanıyor</Loading>
        ) : (
          <Electrical guide={guide} wiring={wiring.data} catalog={catalog} sheet={params.get("sayfa")} onSheet={(id) => patch({ sayfa: id })} onTier={(tier) => void edit.prefs({ tier })} />
        )}
      </div>
    </div>
  );
}

function Steps({ head, guide, catalog, state, step, wiring, patch }: { head: ReactNode; guide: Guide; catalog: Catalog; state: MaterialsState; step: GuideStep; wiring: ReturnType<typeof useWiring>; patch: (c: Record<string, string | null>) => void }) {
  const [active, setActive] = useState<string | null>(null);
  const text = useRef<HTMLElement>(null);
  const order = useMemo(() => new Map(guide.steps.map((s) => [s.id, s.no])), [guide]);
  const markers = useMemo<Marker[]>(() => {
    const on = new Set(state.lines.filter((l) => l.included).map((l) => l.item));
    return step.mounts.filter((m) => m.at && on.has(m.item)).map((m, i) => ({ no: i + 1, item: m.item, name: catalog.items.find((x) => x.id === m.item)!.name, at: m.at! }));
  }, [step, state, catalog]);
  const go = (id: string) => {
    setActive(null);
    patch({ adim: id });
  };
  // Yeni adım başından okunur. Geniş ekranda yalnız metin sütunu, dar ekranda sayfanın kendisi kayar.
  const seen = useRef(step.id);
  useEffect(() => {
    if (seen.current === step.id) return;
    seen.current = step.id;
    const el = text.current;
    if (!el) return;
    el.scrollTop = 0;
    if (el.getBoundingClientRect().top < 80) el.scrollIntoView({ block: "start" });
  }, [step.id]);
  const pick = (item: string) => {
    setActive(item);
    document.getElementById(`kalem-${item}`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  const at = guide.steps.indexOf(step);
  const prev = guide.steps[at - 1];
  const next = guide.steps[at + 1];

  return (
    <div className={cx(FRAME, "flex flex-col lg:h-full lg:min-h-[520px]")}>
      {head}
      <div className="mt-4">
        <Timeline guide={guide} active={step.id} onPick={go} />
      </div>
      <div className="mt-2 grid min-h-0 flex-1 gap-x-7 gap-y-6 lg:grid-cols-[minmax(0,1fr)_minmax(380px,45%)] lg:pb-4">
        <Stage step={step} order={order} markers={markers} active={active} onActive={setActive} onPick={pick} className="h-[46dvh] min-h-[320px] lg:order-2 lg:h-full lg:min-h-0" />
        <article ref={text} tabIndex={-1} aria-label={step.title} className="min-w-0 scroll-mt-3 outline-none lg:order-1 lg:overflow-y-auto lg:border-t lg:border-line lg:pb-8 lg:pr-5 lg:pt-5">
          <StepText key={step.id} {...{ guide, step, catalog, state, wiring, markers, active }} onActive={setActive} onSheet={(id) => patch({ gorunum: "elektrik", sayfa: id })} />
          <nav aria-label="Önceki ve sonraki adım" className="mt-2 flex flex-wrap justify-between gap-3 border-t border-line pt-5 max-lg:pb-12">
            {prev ? <Button onClick={() => go(prev.id)} icon={<ArrowLeft className="size-4" />}>{prev.no}. {prev.title}</Button> : <span />}
            {next && (
              <Button variant="primary" onClick={() => go(next.id)}>
                {next.no}. {next.title} <ArrowRight className="size-4" />
              </Button>
            )}
          </nav>
        </article>
      </div>
    </div>
  );
}
