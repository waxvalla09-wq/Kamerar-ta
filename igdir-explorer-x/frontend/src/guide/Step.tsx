import { ArrowRight, Check as Tick, ExternalLink, Hand, Plug, Ruler } from "lucide-react";
import { type ReactNode, useMemo } from "react";
import { Link } from "react-router";
import { cx } from "@/lib/format";
import type { Catalog, Line, MaterialsState } from "@/materials/data";
import { Thumb } from "@/materials/Thumb";
import { Check, Spinner } from "@/ui/controls";
import { LevelIcon, Loading, LoadError, Tag } from "@/ui/surface";
import { CircuitTable } from "./Circuits";
import { CutPlan, Plates } from "./Cutting";
import { type Guide, type GuideStep, type Mount, progressOf, useMark, useNote, type Wiring } from "./data";
import { SheetThumb } from "./Schematic";
import type { Marker } from "./Stage";
import { Code, Rich } from "@/doc/Text";
import { WireTable } from "./Wires";

function Section({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <section className="grid gap-x-7 gap-y-3 border-t border-line py-6 2xl:grid-cols-[132px_minmax(0,1fr)]">
      <div>
        <h3 className="text-[14px] font-semibold leading-5 text-ink">{title}</h3>
        {hint && <p className="mt-1 text-[12px] leading-4 text-faint">{hint}</p>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

const SAFETY = { critical: "border-alert/45 bg-alert/[0.08]", warning: "border-amber/35 bg-amber/[0.07]", info: "border-ice/25 bg-ice/[0.05]" } as const;
function Safety({ rows }: { rows: GuideStep["safety"] }) {
  const top = (["critical", "warning", "info"] as const).find((l) => rows.some((r) => r.level === l))!;
  return (
    <section aria-label="Güvenlik uyarıları" className={cx("mt-5 rounded-[6px] border px-4 py-3.5", SAFETY[top])}>
      <h3 className="text-[13px] font-semibold text-ink">Güvenlik</h3>
      <ul className="mt-2 space-y-2">
        {rows.map((r) => (
          <li key={r.text} className="flex gap-2.5 text-[13.5px] leading-5 text-ink/90">
            <LevelIcon level={r.level} className="mt-0.5" />
            <span className="min-w-0"><Rich>{r.text}</Rich></span>
          </li>
        ))}
      </ul>
    </section>
  );
}

const BUY = { geldi: ["good", "Elinizde"], siparis: ["ice", "Yolda"] } as const;

function MountRow({ m, marker, line, catalog, state, active, onActive }: { m: Mount; marker?: Marker; line?: Line; catalog: Catalog; state: MaterialsState; active: boolean; onActive: (item: string | null) => void }) {
  const item = catalog.items.find((i) => i.id === m.item)!;
  const product = item.options.find((o) => o.id === line?.option);
  const buy = BUY[state.purchases[m.item]?.status as keyof typeof BUY];
  return (
    <li id={`kalem-${m.item}`} onPointerEnter={() => onActive(m.item)} onPointerLeave={() => onActive(null)} className={cx("flex scroll-mt-6 gap-3 rounded-[5px] px-2 py-3 transition-colors", active && "bg-cyan/[0.07]")}>
      <span aria-hidden={!marker} className={cx("num mt-0.5 grid size-[22px] shrink-0 place-items-center rounded-full border text-[11.5px] font-semibold", marker ? (active ? "border-cyan bg-cyan text-void" : "border-cyan/70 text-cyan") : "border-dashed border-line-strong text-faint")}>
        {marker?.no}
      </span>
      {product && <Thumb item={m.item} option={product.id} photo={state.photos[product.id]} className="size-14 shrink-0" />}
      <div className="min-w-0 flex-1 text-[13.5px] leading-5">
        <p className="flex flex-wrap items-baseline gap-x-2">
          <span className="font-medium text-ink">{item.name}</span>
          {line && <span className="num text-[12.5px] text-soft">{line.qty} {item.unit}</span>}
          {line?.made && <Tag tone="ice">3B baskı</Tag>}
          {buy && <Tag tone={buy[0]}>{buy[1]}</Tag>}
        </p>
        <p className="mt-1 text-soft">{m.where}.</p>
        <p className="mt-0.5 flex gap-1.5 text-soft">
          <Ruler className="mt-[3px] size-3.5 shrink-0 text-faint" aria-label="Bağlantı" />
          <span className="min-w-0"><Rich>{`${m.fix}.`}</Rich></span>
        </p>
        {product && (
          <Link to={`/malzeme?kalem=${m.item}`} className="mt-1 inline-block max-w-full truncate text-[12.5px] text-faint transition-colors hover:text-cyan">
            {product.name}
          </Link>
        )}
      </div>
    </li>
  );
}

function Mounts({ step, catalog, state, markers, active, onActive }: { step: GuideStep; catalog: Catalog; state: MaterialsState; markers: Marker[]; active: string | null; onActive: (item: string | null) => void }) {
  const lines = new Map(state.lines.map((l) => [l.item, l]));
  const on = step.mounts.filter((m) => lines.get(m.item)?.included);
  const off = step.mounts.filter((m) => !lines.get(m.item)?.included);
  const mark = new Map(markers.map((m) => [m.item, m]));
  const rows = [...on.filter((m) => mark.has(m.item)), ...on.filter((m) => !mark.has(m.item))];
  return (
    <>
      <ul className="-mx-2 divide-y divide-line/60">
        {rows.map((m) => (
          <MountRow key={m.item} {...{ m, catalog, state, onActive }} marker={mark.get(m.item)} line={lines.get(m.item)} active={active === m.item} />
        ))}
      </ul>
      {off.length > 0 && (
        <details className="group mt-3 text-[13px]">
          <summary className="cursor-pointer text-soft hover:text-ink">{catalog.tiers[state.tier].name} listenizde olmayan {off.length} kalem</summary>
          <ul className="mt-2 space-y-1.5 border-l border-line pl-3.5">
            {off.map((m) => (
              <li key={m.item} className="leading-5 text-soft">
                <Link to={`/malzeme?kalem=${m.item}`} className="font-medium text-ink hover:text-cyan">{catalog.items.find((i) => i.id === m.item)!.name}:</Link> {m.where}.
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

function Notes({ step, saved }: { step: string; saved: string }) {
  const { text, setText, state, flush } = useNote(step, saved);
  return (
    <div>
      <textarea
        aria-label="Bu adımın notları"
        value={text}
        maxLength={4000}
        rows={4}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => void flush()}
        placeholder="Ölçtüğünüz değerler, değiştirdiğiniz parçalar, karşılaştığınız sorunlar"
        className="block w-full resize-y rounded-[5px] border border-line-strong bg-void/70 px-3 py-2.5 text-[13.5px] leading-5 text-ink placeholder:text-faint hover:border-soft/60 focus:border-cyan focus:outline-none"
      />
      <p role="status" className="mt-1.5 flex h-4 items-center gap-1.5 text-[12px] text-faint">
        {state === "saving" ? <><Spinner className="!size-3" /> Kaydediliyor</> : state === "typing" ? "Kaydedilmedi" : state === "error" ? <span className="text-alert">Kaydedilemedi, yeniden yazınca denenir</span> : text ? <><Tick className="size-3 text-good" /> Kaydedildi</> : null}
      </p>
    </div>
  );
}

export function StepText({ guide, step, catalog, state, wiring, markers, active, onActive, onSheet }: { guide: Guide; step: GuideStep; catalog: Catalog; state: MaterialsState; wiring: { data?: Wiring; error: unknown; refetch: () => unknown }; markers: Marker[]; active: string | null; onActive: (item: string | null) => void; onSheet: (id: string) => void }) {
  const mark = useMark();
  const done = useMemo(() => new Set(guide.progress[step.id]), [guide.progress, step.id]);
  const { done: ready, total } = progressOf(guide, step);
  const set = (id: string) => (v: boolean) => void mark(step.id, id, v);
  const plan = wiring.data;
  const cuts = guide.cutting.sets.filter((s) => step.cuts.includes(s.item));
  const circuits = plan?.circuits.filter((c) => step.circuits.includes(c.id)) ?? [];
  const sheets = plan?.sheets.filter((s) => step.sheets.includes(s.id)) ?? [];
  const missing = plan?.missing.filter((m) => sheets.some((s) => s.boxes.some((b) => plan.devices.find((d) => d.id === b.id)?.name === m.name))) ?? [];

  return (
    <>
      <header>
        <p className="text-[13px] text-soft">
          {guide.groups.find((g) => g.id === step.group)!.name}, adım {step.no}
        </p>
        <h2 className="mt-1 text-[28px] font-semibold leading-[34px] tracking-[-0.018em] text-ink">{step.title}</h2>
        <p className="mt-2 max-w-[68ch] text-[15px] leading-[23px] text-soft">{step.summary}</p>
        <p className="mt-3 flex max-w-[68ch] gap-2 text-[14px] leading-[21px] text-ink">
          <ArrowRight className="mt-[3px] size-4 shrink-0 text-cyan" aria-label="Adımın sonucu" />
          {step.goal}
        </p>
        <Safety rows={step.safety} />
      </header>

      <div className="mt-6">
        {step.mounts.length > 0 && (
          <Section title="Malzeme ve yeri" hint={`${catalog.tiers[state.tier].name} listenizdeki ürünler. Numaralar 3B modeldeki yeri gösterir.`}>
            <Mounts {...{ step, catalog, state, markers, active, onActive }} />
          </Section>
        )}
        <Section title="Aletler">
          <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-[13.5px] leading-5">
            {step.tools.map((t) => (
              <li key={t}>
                <span className="text-ink">{guide.tools[t].name}</span>
                {guide.tools[t].note && <span className="text-faint"> ({guide.tools[t].note})</span>}
              </li>
            ))}
          </ul>
        </Section>
        {(cuts.length > 0 || step.plates) && (
          <Section title="Kesim planı">
            <div className="space-y-6">
              {cuts.map((c) => <CutPlan key={c.item} set={c} bar={guide.cutting.bar_mm} kerf={guide.cutting.kerf_mm} />)}
              {step.plates && <Plates rows={guide.cutting.plates} />}
            </div>
          </Section>
        )}
        {step.prints.length > 0 && (
          <Section title="3B baskı" hint="Ölçüler Rover laboratuvarındaki modelden alınır.">
            <ul className="divide-y divide-line/60">
              {step.prints.map((p) => (
                <li key={p.id} className="flex gap-4 py-2 text-[13.5px] leading-5 first:pt-0">
                  <span className="num w-8 shrink-0 text-right text-soft">{p.qty} x</span>
                  <span className="min-w-0">
                    <span className="font-medium text-ink">{p.name}</span> <span className="text-faint">{p.material}</span>
                    {p.note && <span className="block text-soft">{p.note}</span>}
                  </span>
                </li>
              ))}
            </ul>
          </Section>
        )}
        <Section title="Yapılış" hint={`${step.actions.filter((a) => done.has(`a:${a.id}`)).length} / ${step.actions.length} tamam`}>
          <ol className="space-y-4">
            {step.actions.map((a, i) => (
              <li key={a.id}>
                <Check checked={done.has(`a:${a.id}`)} onChange={set(`a:${a.id}`)}>
                  <span className={cx("block text-[14px] font-medium leading-5 transition-colors", done.has(`a:${a.id}`) ? "text-soft" : "text-ink")}>
                    {i + 1}. {a.title}
                  </span>
                  <span className="mt-0.5 block text-[13.5px] leading-[21px] text-soft"><Rich>{a.text}</Rich></span>
                </Check>
              </li>
            ))}
          </ol>
        </Section>

        <Section title="Elektrik" hint={plan && step.circuits.length > 0 ? `${catalog.tiers[state.tier].name} listenize göre hesaplandı.` : undefined}>
          <div className="space-y-5">
            {step.electrical && <p className="max-w-[68ch] text-[13.5px] leading-[21px] text-soft"><Rich>{step.electrical}</Rich></p>}
            {(step.circuits.length > 0 || step.sheets.length > 0 || step.cables) &&
              (wiring.error ? <LoadError error={wiring.error} retry={() => void wiring.refetch()} /> : !plan && <Loading className="!justify-start !p-0">Bağlantı planı hesaplanıyor</Loading>)}
            {circuits.length > 0 && <CircuitTable rows={circuits} />}
            {step.polarity.length > 0 && (
              <ul className="space-y-2">
                {step.polarity.map((p) => (
                  <li key={p} className="flex gap-2.5 text-[13.5px] leading-[21px] text-soft">
                    <Plug className="mt-1 size-3.5 shrink-0 text-ice" aria-hidden />
                    <span className="min-w-0"><Rich>{p}</Rich></span>
                  </li>
                ))}
              </ul>
            )}
            {plan && sheets.length > 0 && (
              <ul className="grid gap-3 sm:grid-cols-2">
                {sheets.map((s) => (
                  <li key={s.id}>
                    <button type="button" onClick={() => onSheet(s.id)} className="group block w-full overflow-hidden rounded-[6px] border border-line bg-plate text-left transition-colors hover:border-cyan/60">
                      <SheetThumb sheet={s} wiring={plan} className="aspect-[2.3] p-1.5 opacity-85 transition-opacity group-hover:opacity-100" />
                      <span className="flex items-center justify-between gap-2 border-t border-line px-3 py-2 text-[13px] font-medium text-ink">
                        {s.name} <ArrowRight className="size-3.5 shrink-0 text-cyan" />
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {missing.length > 0 && <p className="text-[13px] leading-5 text-amber">{missing.map((m) => m.option).join(", ")} için belge bulunamadı, bu ürünlerin bağlantısı şemada çizilmedi.</p>}
            {plan && step.cables && <WireTable wiring={plan} joints={false} done={done} onDone={(id, v) => void mark(step.id, id, v)} limit="max-h-[620px]" />}
          </div>
        </Section>

        <Section title="Yazılım">
          {step.software.length ? (
            <ol className="space-y-5">
              {step.software.map((s) => (
                <li key={s.title}>
                  <p className="text-[14px] font-medium leading-5 text-ink">{s.title}</p>
                  {s.text && <p className="mt-0.5 text-[13.5px] leading-[21px] text-soft"><Rich>{s.text}</Rich></p>}
                  {s.code && <Code className="mt-2">{s.code}</Code>}
                </li>
              ))}
            </ol>
          ) : (
            <p className="max-w-[68ch] text-[13.5px] leading-[21px] text-soft"><Rich>{step.softwareNote}</Rich></p>
          )}
        </Section>

        <Section title="Test" hint={`${step.tests.filter((t) => done.has(`t:${t.id}`)).length} / ${step.tests.length} geçti`}>
          <ul className="divide-y divide-line/60">
            {step.tests.map((t) => (
              <li key={t.id} className="py-3 first:pt-0 last:pb-0">
                <Check checked={done.has(`t:${t.id}`)} onChange={set(`t:${t.id}`)}>
                  <span className="block text-[13.5px] leading-[21px] text-ink"><Rich>{t.do}</Rich></span>
                  <span className="mt-0.5 block text-[13.5px] leading-[21px] text-soft"><span className="text-good">Beklenen:</span> <Rich>{t.expect}</Rich></span>
                </Check>
              </li>
            ))}
          </ul>
        </Section>

        <Section title="Sık yapılan hatalar">
          <ul className="space-y-3">
            {step.mistakes.map((x) => (
              <li key={x.wrong} className="flex gap-2.5 text-[13.5px] leading-[21px]">
                <Hand className="mt-1 size-3.5 shrink-0 text-amber" aria-hidden />
                <span className="min-w-0"><span className="font-medium text-ink">{x.wrong}.</span> <span className="text-soft"><Rich>{x.fix}</Rich></span></span>
              </li>
            ))}
          </ul>
        </Section>

        {step.docs.length > 0 && (
          <Section title="Kaynaklar">
            <ul className="flex flex-wrap gap-x-5 gap-y-1.5 text-[13.5px]">
              {step.docs.map((d) => (
                <li key={d.url}><a href={d.url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-cyan hover:underline">{d.label} <ExternalLink className="size-3" /></a></li>
              ))}
            </ul>
          </Section>
        )}
        <Section title="Notlarınız" hint="Sunucuda saklanır.">
          <Notes key={step.id} step={step.id} saved={guide.notes[step.id] ?? ""} />
        </Section>
      </div>
      {ready === total && (
        <p className="flex items-center gap-2 border-t border-line pt-5 text-[14px] font-medium text-good">
          <Tick className="size-4" /> Bu adımın bütün işlem ve testleri tamam.
        </p>
      )}
    </>
  );
}
