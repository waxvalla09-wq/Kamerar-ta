import { ArrowLeft, Download, ScanSearch } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { cx, fmt } from "@/lib/format";
import { type CheckResult, hours, mass, type PrintEntry, type PrintsState, save, useAssemblyCheck, useDims, usePrints } from "@/prints/data";
import { Detail } from "@/prints/Detail";
import { Dims } from "@/prints/Dims";
import { Metal } from "@/prints/Plates";
import { Viewer } from "@/prints/Viewer";
import { Button, Segmented } from "@/ui/controls";
import { Dialog, LevelIcon, LoadError, Loading, Page, useAction } from "@/ui/surface";

type Tab = "parcalar" | "olculer" | "metal";
const FRAME = "mx-auto w-full max-w-[1840px] px-4 pt-5 sm:px-6 lg:px-8";

export default function Prints() {
  const { data, error, refetch } = usePrints();
  if (data) return <Room state={data} />;
  if (error)
    return (
      <Page title="Baskı parçaları">
        <LoadError error={error} retry={() => void refetch()} />
      </Page>
    );
  return <Loading className="h-full">Parçalar üretiliyor</Loading>;
}

function Room({ state }: { state: PrintsState }) {
  const [params, setParams] = useSearchParams();
  const [saveDims, busy] = useDims();
  const [all, packing] = useAction(() => save("/api/prints/tumu.zip"), "Bütün dosyalar indirildi.");
  const check = useAssemblyCheck(state.revision);
  const patch = (changes: Record<string, string | null>) =>
    setParams(
      (old) => {
        const next = new URLSearchParams(old);
        for (const [k, v] of Object.entries(changes)) v === null ? next.delete(k) : next.set(k, v);
        return next;
      },
      { replace: true },
    );
  const tab = (["olculer", "metal"].find((t) => t === params.get("gorunum")) ?? "parcalar") as Tab;
  const entry = state.entries.find((e) => e.id === params.get("kalem")) ?? state.entries[0];
  const piece = entry.pieces.find((p) => p.id === params.get("parca")) ?? entry.pieces.find((p) => p.needed) ?? entry.pieces[0];
  const pick = (e: string, p: string | null) => patch({ kalem: e, parca: p });
  const todo = state.groups.flatMap((g) => g.dims).filter((d) => d.status === "olc").length;
  const t = state.totals;

  return (
    <div className={cx(FRAME, "flex flex-col", tab === "parcalar" && "lg:h-full lg:min-h-[560px]")}>
      <header className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
        <div className="min-w-0">
          <Link to={`/uretim?adim=${entry.step}`} className="inline-flex items-center gap-1.5 text-[13px] text-soft hover:text-cyan">
            <ArrowLeft className="size-3.5" /> Üretim kılavuzu
          </Link>
          <h1 className="mt-0.5 text-[24px] font-semibold leading-8 tracking-[-0.015em] text-ink">Baskı parçaları</h1>
          <p className="num mt-0.5 text-[13px] leading-5 text-soft">
            {t.files} dosya, {t.copies} parça. {Object.entries(t.grams).map(([m, g]) => `${mass(g)} ${m}`).join(", ")}. Tek yazıcıyla yaklaşık {hours(t.minutes)}.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button busy={check.busy} icon={<ScanSearch className="size-4" />} onClick={() => void check.run()} title="Parçalar 17 duruşta birbirine çarpıyor mu diye bakar">
            Montajı denetle
          </Button>
          <Button variant="primary" busy={packing} icon={<Download className="size-4" />} onClick={() => void all()}>Hepsini indir</Button>
        </div>
      </header>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2">
        <Segmented
          label="Bölüm"
          value={tab}
          onChange={(v) => patch({ gorunum: v === "parcalar" ? null : v })}
          options={[
            { value: "parcalar", label: "Parçalar" },
            { value: "olculer", label: todo ? `Ölçüler (${todo} ölçülecek)` : "Ölçüler" },
            { value: "metal", label: "Plaka ve cıvata" },
          ]}
        />
        <CheckLine result={check.result} />
      </div>

      {tab === "olculer" ? (
        <div className="mt-5"><Dims state={state} onSave={saveDims} busy={busy} /></div>
      ) : tab === "metal" ? (
        <div className="mt-5"><Metal state={state} /></div>
      ) : (
        <div className="mt-4 grid min-h-0 flex-1 gap-x-6 gap-y-6 pb-14 lg:grid-cols-[minmax(240px,300px)_minmax(0,1fr)_minmax(320px,372px)] lg:pb-4">
          <List entries={state.entries} entry={entry.id} piece={piece.id} onPick={pick} />
          <Viewer state={state} entry={entry} piece={piece} view={params.get("yer") === "montaj" ? "montaj" : "tabla"} onView={(v) => patch({ yer: v === "montaj" ? v : null })} onPick={pick} className="h-[54dvh] min-h-[340px] max-lg:order-first lg:h-full lg:min-h-0" />
          <Detail state={state} entry={entry} piece={piece} onSave={saveDims} busy={busy} />
        </div>
      )}
    </div>
  );
}

function List({ entries, entry, piece, onPick }: { entries: PrintEntry[]; entry: string; piece: string; onPick: (e: string, p: string | null) => void }) {
  const steps = useMemo(() => {
    const out = new Map<number, PrintEntry[]>();
    for (const e of entries) out.set(e.step_no, [...(out.get(e.step_no) ?? []), e]);
    return [...out];
  }, [entries]);
  const box = useRef<HTMLElement>(null);
  // Montaj görünümünde tıklanan parça listede de görünür
  useEffect(() => {
    const el = box.current?.querySelector<HTMLElement>("[aria-current=true]");
    if (el && box.current && box.current.scrollHeight > box.current.clientHeight) el.scrollIntoView({ block: "nearest" });
  }, [entry, piece]);
  return (
    <nav ref={box} aria-label="Baskı listesi" className="min-w-0 max-lg:max-h-[46dvh] max-lg:overflow-y-auto max-lg:rounded-[6px] max-lg:border max-lg:border-line max-lg:p-2 lg:overflow-y-auto lg:pr-1.5">
      {steps.map(([no, rows]) => (
        <section key={no} className="mb-4">
          <h2 className="mb-1 px-2 text-[12px] font-medium text-faint">{no}. {rows[0].step_title}</h2>
          <ul>
            {rows.map((e) => {
              const open = e.id === entry;
              const on = e.pieces.filter((p) => p.needed);
              return (
                <li key={e.id}>
                  <button type="button" aria-expanded={open} onClick={() => onPick(e.id, null)} className={cx("flex w-full items-baseline justify-between gap-3 rounded-[4px] px-2 py-1.5 text-left text-[13.5px] leading-5 transition-colors", open ? "font-medium text-ink" : "text-soft hover:bg-white/[0.04] hover:text-ink")}>
                    <span className="min-w-0">{e.name}</span>
                    <span className="num shrink-0 text-[12px] font-normal text-faint">{on.length ? mass(e.grams) : "gerekmez"}</span>
                  </button>
                  {open && (
                    <ul className="mb-1.5 ml-2 border-l border-line">
                      {e.pieces.map((p) => (
                        <li key={p.id}>
                          <button
                            type="button"
                            aria-current={p.id === piece}
                            onClick={() => onPick(e.id, p.id)}
                            className={cx("-ml-px flex w-full items-baseline justify-between gap-2 border-l-2 py-1 pl-3 pr-2 text-left text-[13px] leading-[18px] transition-colors", p.id === piece ? "border-cyan bg-cyan/[0.09] text-cyan" : "border-transparent hover:text-ink", p.id !== piece && (p.needed ? "text-soft" : "text-faint"))}
                          >
                            <span className="min-w-0">{p.name}{p.problem && <LevelIcon level="critical" className="ml-1.5 inline size-3.5" />}</span>
                            <span className="num shrink-0 text-[12px]">{p.needed ? `${p.qty} x` : "—"}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </nav>
  );
}

function CheckLine({ result }: { result: CheckResult | null }) {
  const [open, setOpen] = useState(false);
  if (!result) return null;
  const n = result.hits.length;
  return (
    <div className="flex items-center gap-2 text-[13px] text-soft">
      <LevelIcon level={n ? "critical" : "success"} />
      <span role="status">{n ? `${result.poses.length} duruş denendi, ${n} çift çakışıyor.` : `${result.poses.length} duruş denendi, çakışan parça yok.`}</span>
      <button type="button" className="text-cyan hover:underline" onClick={() => setOpen(true)}>Ayrıntı</button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Montaj denetimi" width={620}>
        <p>Baskı parçaları montajdaki yerlerine kondu ve eklemler {result.poses.length} duruşa getirildi. Her duruşta parçaların birbirine ve satın alınan ürünlerin gövdelerine girip girmediğine bakıldı.</p>
        {n > 0 && (
          <ul className="mt-3 divide-y divide-line/70 border-y border-line/70">
            {result.hits.map((h) => (
              <li key={`${h.a}${h.b}`} className="py-2">
                <span className="font-medium text-ink">{h.a} ile {h.b}</span>
                <span className="num block">{fmt(h.volume)} mm³, {h.poses.slice(0, 3).join(", ")}{h.poses.length > 3 && ` ve ${h.poses.length - 3} duruş daha`}</span>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3">Duruşlar: {result.poses.join(", ")}.</p>
        <p className="mt-3">Ürün gövdeleri kabadır, kablolar ve cıvata uçları hesaba katılmaz. Bu denetim çizimlerin tutarlı olduğunu gösterir, gerçek montajın yerine geçmez.</p>
      </Dialog>
    </div>
  );
}
