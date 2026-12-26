import { ArrowLeft, ArrowRight, FileDown, PencilLine, Presentation } from "lucide-react";
import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { Blocks } from "@/doc/Blocks";
import { type Doc, docPath, type Entry, figure, type Identity, reportPath, useDoc, useLibrary, usePdf } from "@/doc/data";
import { IdentityDialog } from "@/doc/IdentityDialog";
import { goFull, Present } from "@/doc/Present";
import { SlideFrame } from "@/doc/Slide";
import { cx, dateTime, fmt } from "@/lib/format";
import { LOOK_TONE, recordOrigin } from "@/lib/origin";
import type { MissionRecord } from "@/lib/types";
import { useMissions } from "@/sim/HistoryPanel";
import { MISSION_STATUS } from "@/sim/MissionPanel";
import { Button, IconButton, Spinner } from "@/ui/controls";
import { LoadError, Loading, Page, Tag } from "@/ui/surface";

const FRAME = "mx-auto w-full max-w-[1440px] px-4 sm:px-6 lg:px-8";
const LINE = "inline-flex h-9 items-center gap-2 whitespace-nowrap rounded-[4px] border border-line-strong bg-white/[0.02] px-3.5 text-[13px] font-medium text-ink transition-colors hover:border-cyan/70 hover:bg-cyan/[0.07]";

export default function DocumentsPage() {
  const [params] = useSearchParams();
  const id = params.get("belge");
  const mission = params.get("gorev");
  if (mission) return <Reader key={mission} path={reportPath(mission)} />;
  if (id) return <Reader key={id} path={docPath(id)} id={id} />;
  return <Shelf />;
}

// ------------------------------------------------------------------ raf

function Shelf() {
  const lib = useLibrary();
  const missions = useMissions();
  const [edit, setEdit] = useState(false);
  if (lib.error)
    return (
      <Page title="Belge ve rapor merkezi">
        <LoadError error={lib.error} retry={() => void lib.refetch()} />
      </Page>
    );
  if (!lib.data) return <Loading className="h-full">Belgeler hazırlanıyor</Loading>;
  const { groups, identity } = lib.data;
  return (
    <div className="pb-20">
      <header className="relative isolate overflow-hidden">
        <img src={figure("/api/documents/figures/hero-genis.jpg")} alt="" className="absolute inset-0 -z-10 size-full object-cover object-[50%_58%]" />
        <div className="absolute inset-0 -z-10 bg-[linear-gradient(0deg,var(--color-void)_2%,rgb(4_7_12/0.3)_45%,transparent),linear-gradient(90deg,rgb(4_7_12/0.94)_8%,rgb(4_7_12/0.6)_42%,transparent_80%)] max-md:bg-[linear-gradient(0deg,var(--color-void)_8%,rgb(4_7_12/0.78)_60%,rgb(4_7_12/0.35))]" />
        <div className={cx(FRAME, "flex min-h-[320px] flex-col justify-end pb-9 pt-16")}>
          <h1 className="text-[30px] font-semibold leading-9 tracking-[-0.018em] text-ink">Belge ve rapor merkezi</h1>
          <p className="mt-2 max-w-[56ch] text-[14.5px] leading-[23px] text-soft">
            {groups.reduce((n, g) => n + g.items.length, 0)} belge proje verisinden üretilir. Malzeme, şema ya da deneme sonucu değişince belge de değişir. Hepsi ekranda okunur ve PDF olarak indirilir.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            <Link to="?belge=sunum" className={LINE}>
              <Presentation className="size-4" /> Sunumu aç
            </Link>
            <Button icon={<PencilLine className="size-4" />} onClick={() => setEdit(true)}>
              Kapak bilgileri
            </Button>
          </div>
          <Cover q={identity} />
        </div>
      </header>

      <div className={cx(FRAME, "space-y-12 pt-6")}>
        {groups.map((g) => (
          <Group key={g.id} title={g.title}>
            {g.items.map((e) => (
              <Row key={e.id} to={`?belge=${e.id}`} title={e.title} text={e.lead} path={docPath(e.id)} file={e.file} />
            ))}
          </Group>
        ))}
        <Group title="Görev raporları">
          {missions.error ? <LoadError error={missions.error} retry={() => void missions.refetch()} /> : !missions.data ? <Loading className="p-6" /> : <Reports list={missions.data} />}
        </Group>
      </div>
      <IdentityDialog open={edit} value={identity} onClose={() => setEdit(false)} />
    </div>
  );
}

function Cover({ q }: { q: Identity }) {
  const parts = [q.team, q.school, q.event].filter(Boolean);
  return <p className="mt-3 max-w-[72ch] text-[12.5px] leading-[18px] text-soft">{parts.length ? `Kapakta: ${parts.join(", ")}` : "Takım ve kurum adı girilmedi. Kapaklar bu bilgiler olmadan hazırlanır."}</p>;
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="grid gap-x-10 gap-y-3 lg:grid-cols-[180px_minmax(0,1fr)]">
      <h2 className="text-[15px] font-semibold leading-6 text-ink lg:pt-4">{title}</h2>
      <div className="min-w-0 border-t border-line">{children}</div>
    </section>
  );
}

function Row({ to, title, text, path, file, side }: { to: string; title: string; text: ReactNode; path: string; file: string; side?: ReactNode }) {
  const [pdf, busy] = usePdf();
  return (
    <div className="group relative flex items-center gap-4 border-b border-line py-3.5 pl-1 pr-1 transition-colors hover:bg-white/[0.025]">
      <div className="min-w-0 flex-1">
        <Link to={to} className="text-[15px] font-medium leading-6 text-ink outline-offset-4 transition-colors after:absolute after:inset-0 group-hover:text-cyan">
          {title}
        </Link>
        <p className="mt-0.5 max-w-[78ch] text-[13px] leading-5 text-soft">{text}</p>
      </div>
      {side}
      <IconButton label={`${title}, PDF indir`} disabled={busy} onClick={() => void pdf(path, file)} className="relative">
        {busy ? <Spinner /> : <FileDown className="size-4" />}
      </IconButton>
      <ArrowRight className="size-4 shrink-0 text-faint transition-[transform,color] duration-200 group-hover:translate-x-1 group-hover:text-cyan max-sm:hidden" aria-hidden />
    </div>
  );
}

const FEW = 6;

function Reports({ list }: { list: MissionRecord[] }) {
  const [all, setAll] = useState(false);
  if (!list.length) return <p className="py-4 text-[13px] leading-5 text-soft">Henüz tamamlanmış görev yok. Simülasyonda ya da rover'da biten her görevin raporu burada açılır.</p>;
  return (
    <>
      {list.slice(0, all ? undefined : FEW).map((m) => {
        const o = recordOrigin(m);
        const s = m.summary;
        return (
          <Row
            key={m.id}
            to={`?gorev=${m.id}`}
            title={m.name}
            text={`${dateTime(m.created_at)}. ${s.samples.length} numune, ${fmt(s.distance, 1)} m yol, başarı puanı ${fmt(s.success.total)}`}
            path={reportPath(m.id)}
            file={`igdir-explorer-x-gorev-raporu-${m.id}.pdf`}
            side={
              <span className="flex shrink-0 gap-1.5 max-md:hidden">
                <Tag tone={LOOK_TONE[o.look]}>{o.id === "demo" ? "Simülasyon" : o.id === "real" ? "Rover" : o.id === "gazebo" ? "Gazebo" : o.id === "virtual" ? "Sanal kart" : "Kaynağı bilinmiyor"}</Tag>
                <Tag tone={MISSION_STATUS[m.status].tone}>{MISSION_STATUS[m.status].text}</Tag>
              </span>
            }
          />
        );
      })}
      {list.length > FEW && (
        <Button size="sm" variant="quiet" className="mt-3" onClick={() => setAll(!all)}>
          {all ? "Yalnız son görevleri göster" : `Bütün görevleri göster (${list.length})`}
        </Button>
      )}
    </>
  );
}

// ------------------------------------------------------------------ okuyucu

function Reader({ path, id }: { path: string; id?: string }) {
  const doc = useDoc(path);
  const lib = useLibrary();
  const list = useMemo(() => lib.data?.groups.flatMap((g) => g.items) ?? [], [lib.data]);
  useEffect(() => {
    document.getElementById("icerik")?.scrollTo(0, 0);
  }, []);
  const at = list.findIndex((e) => e.id === id);
  return (
    <div className="pb-24">
      <Bar doc={doc.data} path={path} file={list[at]?.file} />
      {doc.error ? (
        <div className={cx(FRAME, "pt-8")}>
          <LoadError error={doc.error} retry={() => void doc.refetch()} />
        </div>
      ) : !doc.data ? (
        <Loading className="py-24">Belge hazırlanıyor</Loading>
      ) : doc.data.slides ? (
        <Deck doc={doc.data} />
      ) : (
        <Text doc={doc.data} />
      )}
      {doc.data && at >= 0 && at < list.length - 1 && <Next e={list[at + 1]} />}
    </div>
  );
}

function Bar({ doc, path, file }: { doc?: Doc; path: string; file?: string }) {
  const [pdf, busy] = usePdf();
  return (
    <div className="sticky top-0 z-10 border-b border-line bg-void/90 backdrop-blur-md">
      <div className={cx(FRAME, "flex h-14 items-center gap-4")}>
        <Link to="/belgeler" className="flex shrink-0 items-center gap-2 text-[13px] text-soft transition-colors hover:text-ink">
          <ArrowLeft className="size-4" /> Belgeler
        </Link>
        <span className="min-w-0 flex-1 truncate border-l border-line pl-4 text-[13px] font-medium text-ink">{doc?.title}</span>
        <Button variant="primary" size="sm" disabled={!doc} busy={busy} icon={<FileDown className="size-4" />} onClick={() => void pdf(path, file ?? `igdir-explorer-x-${doc!.id}.pdf`)}>
          PDF indir
        </Button>
      </div>
    </div>
  );
}

function Head({ doc, children }: { doc: Doc; children?: ReactNode }) {
  return (
    <header className="border-b border-line pb-7">
      <h1 className="max-w-[24ch] text-[34px] font-semibold leading-[42px] tracking-[-0.02em] text-ink [text-wrap:balance]">{doc.title}</h1>
      <p className="mt-2.5 max-w-[64ch] text-[15px] leading-6 text-soft">{doc.lead}</p>
      <dl className="mt-5 flex flex-wrap gap-x-9 gap-y-3 text-[13px] leading-5">
        {doc.facts.map(([k, v]) => (
          <div key={k}>
            <dt className="text-faint">{k}</dt>
            <dd className="text-ink">{v}</dd>
          </div>
        ))}
      </dl>
      {children}
    </header>
  );
}

/** Ekranda görünen bölümün numarası */
function useActive(list: string[]) {
  const [active, setActive] = useState(list[0]);
  useEffect(() => {
    const root = document.getElementById("icerik");
    if (!root) return;
    const read = () => {
      const line = root.getBoundingClientRect().top + 140;
      const seen = list.filter((no) => (document.getElementById(`bolum-${no}`)?.getBoundingClientRect().top ?? Infinity) < line);
      // Son bölüm kısa olduğunda başlığı yukarı ulaşamaz: sayfanın sonunda o seçilir
      setActive(root.scrollTop + root.clientHeight >= root.scrollHeight - 4 ? list[list.length - 1] : (seen[seen.length - 1] ?? list[0]));
    };
    read();
    root.addEventListener("scroll", read, { passive: true });
    return () => root.removeEventListener("scroll", read);
  }, [list]);
  return [active, setActive] as const;
}

function Text({ doc }: { doc: Doc }) {
  const heads = useMemo(() => doc.blocks.flatMap((b) => (b.type === "h" && b.no && b.level <= 2 ? [{ no: b.no, text: b.text }] : [])), [doc]);
  const [active] = useActive(useMemo(() => heads.map((h) => h.no), [heads]));
  const go = (no: string) => {
    const el = document.getElementById(`bolum-${no}`);
    el?.focus({ preventScroll: true });
    el?.scrollIntoView({ block: "start", behavior: "smooth" });
  };
  const items = (
    <ol className="text-[13px] leading-[19px]">
      {heads.map((h) => (
        <li key={h.no}>
          <button type="button" aria-current={active === h.no || undefined} onClick={() => go(h.no)} className={cx("flex w-full gap-3 border-l py-1.5 pl-3.5 pr-1 text-left transition-colors", active === h.no ? "border-cyan text-ink" : "border-line text-soft hover:border-soft/60 hover:text-ink")}>
            <span className={cx("num w-4 shrink-0", active === h.no ? "text-cyan" : "text-faint")}>{h.no}</span>
            {h.text}
          </button>
        </li>
      ))}
    </ol>
  );
  return (
    <div className={cx(FRAME, "grid gap-x-14 pt-9 lg:grid-cols-[212px_minmax(0,1fr)]")}>
      <nav aria-label="Belgenin bölümleri" className="sticky top-[92px] max-h-[calc(100dvh-210px)] self-start overflow-y-auto max-lg:hidden">
        {items}
      </nav>
      <article className="min-w-0 max-w-[1040px]">
        <Head doc={doc} />
        <details className="mt-5 rounded-[5px] border border-line lg:hidden">
          <summary className="cursor-pointer px-3.5 py-2.5 text-[13px] font-medium text-ink">İçindekiler</summary>
          <div className="px-3.5 pb-3">{items}</div>
        </details>
        <Blocks blocks={doc.blocks} className="mt-8 !text-[14px] !leading-[23px]" />
        <p className="mt-14 text-[12px] leading-[18px] text-faint">{doc.stamp}</p>
      </article>
    </div>
  );
}

function Deck({ doc }: { doc: Doc }) {
  const slides = doc.slides!;
  const [show, setShow] = useState<number | null>(null);
  const start = (n: number) => {
    goFull();
    setShow(n);
  };
  return (
    <div className={cx(FRAME, "pt-9")}>
      <Head doc={doc}>
        <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3">
          <Button variant="primary" size="lg" icon={<Presentation className="size-5" />} onClick={() => start(0)}>
            Sunumu başlat
          </Button>
          <p className="max-w-[52ch] text-[13px] leading-5 text-faint">Ok tuşları, boşluk ya da tıklama ile ilerler. Esc kapatır. Bir slayta tıklarsanız sunum oradan başlar.</p>
        </div>
      </Head>
      <ol className="mt-8 grid gap-6 md:grid-cols-2 2xl:grid-cols-3">
        {slides.map((s, i) => (
          <li key={s.title}>
            <button type="button" onClick={() => start(i)} aria-label={`${i + 1}. slayt: ${s.title}`} className="block w-full overflow-hidden rounded-[5px] border border-line-strong transition-[border-color,box-shadow] duration-200 hover:border-cyan/70 hover:shadow-[0_18px_48px_rgb(0_0_0/0.55)]">
              <SlideFrame s={s} n={i + 1} total={slides.length} />
            </button>
          </li>
        ))}
      </ol>
      {show !== null && <Present slides={slides} start={show} onClose={() => setShow(null)} />}
    </div>
  );
}

function Next({ e }: { e: Entry }) {
  return (
    <div className={cx(FRAME, "mt-16")}>
      <Link to={`?belge=${e.id}`} className="group flex items-center justify-between gap-6 border-t border-line pt-5">
        <span className="min-w-0">
          <span className="block text-[12.5px] text-faint">Sonraki belge</span>
          <span className="block text-[17px] font-semibold leading-7 text-ink transition-colors group-hover:text-cyan">{e.title}</span>
          <span className="block max-w-[70ch] text-[13px] leading-5 text-soft">{e.lead}</span>
        </span>
        <ArrowRight className="size-5 shrink-0 text-faint transition-[transform,color] duration-200 group-hover:translate-x-1 group-hover:text-cyan" aria-hidden />
      </Link>
    </div>
  );
}
