import { Download, RotateCcw, Search, X } from "lucide-react";
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { cx } from "@/lib/format";
import { PARTS } from "@/lib/parts";
import { CheckList } from "@/materials/Checks";
import { CHECK, useCatalog, useCheckJob, useEdit, useMaterials } from "@/materials/data";
import { Detail } from "@/materials/Detail";
import { Categories, List } from "@/materials/List";
import { Budget, Compare, PriceStatus, Tiers } from "@/materials/Overview";
import { Button, IconButton, Segmented } from "@/ui/controls";
import { Empty, LoadError, Loading, Page, Plate, Tag } from "@/ui/surface";

type Show = "hepsi" | "liste" | "dikkat" | "alinacak";

export default function Materials() {
  const catalog = useCatalog();
  const materials = useMaterials();
  if (catalog.isLoading || materials.isLoading) return <Loading className="h-full">Katalog yükleniyor</Loading>;
  if (catalog.error || materials.error || !catalog.data || !materials.data)
    return (
      <Page title="Malzeme ve satın alma">
        <LoadError error={catalog.error ?? materials.error} retry={() => (void catalog.refetch(), void materials.refetch())} />
      </Page>
    );
  return <Workbench catalog={catalog.data} state={materials.data} />;
}

function Workbench({ catalog, state }: { catalog: NonNullable<ReturnType<typeof useCatalog>["data"]>; state: NonNullable<ReturnType<typeof useMaterials>["data"]> }) {
  const [params, setParams] = useSearchParams();
  const edit = useEdit(state.tier);
  const check = useCheckJob();
  const [show, setShow] = useState<Show>("liste");
  const [text, setText] = useState("");
  const query = useDeferredValue(text.trim().toLocaleLowerCase("tr"));
  const part = params.get("parca");
  const category = params.get("kategori");
  const picked = params.get("kalem");
  const patch = (changes: Record<string, string | null>) =>
    setParams(
      (old) => {
        const next = new URLSearchParams(old);
        for (const [k, v] of Object.entries(changes)) v === null ? next.delete(k) : next.set(k, v);
        return next;
      },
      { replace: true },
    );

  const items = useMemo(() => {
    const lines = new Map(state.lines.map((l) => [l.item, l]));
    const bad = new Set(state.checks.filter((c) => c.status !== "ok").flatMap((c) => c.items));
    return catalog.items.filter((i) => {
      const l = lines.get(i.id)!;
      if (part && !i.parts.includes(part)) return false;
      if (category && i.category !== category) return false;
      if (query && !`${i.name} ${i.where} ${i.options.map((o) => `${o.name} ${o.brand} ${o.model}`).join(" ")}`.toLocaleLowerCase("tr").includes(query)) return false;
      // Arama ve parça süzgeci listede olmayan kalemleri de bulur
      if (part || query) return true;
      if (show === "liste") return l.included;
      if (show === "dikkat") return l.included && (bad.has(i.id) || l.stock === "yok" || (!l.made && l.total === null));
      if (show === "alinacak") return l.included && !l.made && (state.purchases[i.id]?.status ?? "bekliyor") === "bekliyor";
      return true;
    });
  }, [catalog, state, part, category, query, show]);

  const item = catalog.items.find((i) => i.id === picked) ?? items[0] ?? null;
  const line = item && state.lines.find((l) => l.item === item.id);
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => void panel.current?.scrollTo(0, 0), [item?.id]);
  const select = (id: string) => patch({ kalem: id });
  const partName = part && PARTS.find((p) => p.base === part)?.name.split(",")[0];
  const counts = state.check_counts;

  return (
    <Page
      wide
      title="Malzeme ve satın alma"
      lead={`${catalog.items.length} kalem ve ${catalog.items.reduce((n, i) => n + i.options.length, 0)} ürün. Satıcıların hepsi Türkiye'de. Her kalem için en az üç ürün ya da satıcı seçeneği var.`}
      actions={
        <>
          <Compare catalog={catalog} onItem={select} />
          <a href={`/api/materials/export.csv?tier=${state.tier}`} download className="inline-flex h-9 items-center gap-2 rounded-[4px] border border-line-strong bg-white/[0.02] px-3.5 text-[13px] font-medium text-ink transition-colors hover:border-cyan/70 hover:bg-cyan/[0.07]">
            <Download className="size-4" /> Excel için indir
          </a>
        </>
      }
    >
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tiers catalog={catalog} state={state} onPick={(tier) => void edit.prefs({ tier })} />
        <Budget state={state} edit={edit} />
      </div>
      <div className="mt-3">
        <PriceStatus state={state} catalog={catalog} check={check} />
      </div>

      <div className="mt-3 grid items-start gap-3 lg:grid-cols-[minmax(0,1fr)_390px] 2xl:grid-cols-[250px_minmax(0,1fr)_420px]">
        <div className="space-y-3 2xl:sticky 2xl:top-3">
          <Plate title="Maliyet dağılımı" actions={category && <Button size="sm" variant="quiet" onClick={() => patch({ kategori: null })}>Hepsi</Button>} body="!px-1.5">
            <div className="max-2xl:[&>ul]:grid max-2xl:[&>ul]:grid-cols-4 max-2xl:[&>ul]:gap-x-3 max-xl:[&>ul]:grid-cols-2 max-sm:[&>ul]:grid-cols-1">
              <Categories catalog={catalog} state={state} value={category} onChange={(id) => patch({ kategori: id })} />
            </div>
          </Plate>
          <Plate title="Mühendislik denetimi" meta={counts.fail ? `${counts.fail} ${CHECK.fail.label.toLocaleLowerCase("tr")}` : undefined}>
            <CheckList checks={state.checks} onItem={select} />
          </Plate>
        </div>

        <div className="min-w-0 max-lg:row-start-3 lg:max-2xl:col-start-1 lg:max-2xl:row-start-2">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <Segmented
              label="Gösterilecek kalemler"
              value={show}
              onChange={(v) => (setShow(v), patch({ parca: null }), setText(""))}
              options={[
                { value: "liste", label: `Listem (${state.totals.count})` },
                { value: "alinacak", label: "Alınacaklar" },
                { value: "dikkat", label: "Dikkat isteyen" },
                { value: "hepsi", label: `Bütün katalog (${catalog.items.length})` },
              ]}
            />
            <div className="relative min-w-[180px] flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-faint" />
              <input type="search" aria-label="Katalogda ara" placeholder="Ürün, marka ya da model ara" value={text} onChange={(e) => setText(e.target.value)} className="h-8 w-full rounded-[4px] border border-line-strong bg-void/70 pl-8 pr-2.5 text-[13px] text-ink placeholder:text-faint hover:border-soft/60 focus:border-cyan focus:outline-none" />
            </div>
            {part && (
              <Tag tone="cyan" className="!h-8 !px-2.5 !text-[12.5px]">
                {partName ?? part}
                <button type="button" aria-label="Parça süzgecini kaldır" onClick={() => patch({ parca: null })}>
                  <X className="size-3.5" />
                </button>
              </Tag>
            )}
            {state.tiers[state.tier].changed > 0 && (
              <Button size="sm" variant="quiet" icon={<RotateCcw className="size-3.5" />} onClick={() => void edit.reset()}>
                {state.tiers[state.tier].changed} değişikliği geri al
              </Button>
            )}
          </div>
          {items.length ? (
            <List items={items} state={state} catalog={catalog} selected={item?.id ?? null} onSelect={select} edit={edit} />
          ) : (
            <Empty title={show === "dikkat" && !query ? "Dikkat isteyen kalem yok" : "Eşleşen kalem yok"} actions={<Button size="sm" onClick={() => (setShow("hepsi"), setText(""), patch({ parca: null, kategori: null }))}>Bütün kataloğu göster</Button>}>
              {show === "dikkat" && !query ? "Seçili ürünlerin hepsi denetimlerden geçti, fiyatı ve stoğu olmayan kalem yok." : "Aramayı kısaltın ya da süzgeçleri kaldırın."}
            </Empty>
          )}
        </div>

        {item && line && (
          <>
            <aside aria-label={`${item.name} ayrıntıları`} className={cx("glass flex flex-col overflow-hidden lg:sticky lg:top-3 lg:max-h-[calc(100dvh-104px)]", "lg:max-2xl:col-start-2 lg:max-2xl:row-span-2 lg:max-2xl:row-start-1", picked ? "max-lg:fixed max-lg:inset-y-0 max-lg:right-0 max-lg:z-40 max-lg:w-[min(440px,100vw)] max-lg:!rounded-none max-lg:!bg-plate" : "max-lg:hidden")}>
              <div className="flex h-11 shrink-0 items-center justify-between border-b border-line pl-4 pr-2 lg:hidden">
                <span className="truncate text-[13.5px] font-medium text-ink">{item.name}</span>
                <IconButton label="Ayrıntıyı kapat" onClick={() => patch({ kalem: null })}>
                  <X className="size-4" />
                </IconButton>
              </div>
              <div ref={panel} className="min-h-0 flex-1 overflow-y-auto p-4">
                <Detail key={item.id} item={item} line={line} state={state} catalog={catalog} edit={edit} check={check} />
              </div>
            </aside>
            {picked && <button type="button" aria-label="Ayrıntıyı kapat" className="fixed inset-0 z-30 bg-void/70 lg:hidden" onClick={() => patch({ kalem: null })} />}
          </>
        )}
      </div>
    </Page>
  );
}
