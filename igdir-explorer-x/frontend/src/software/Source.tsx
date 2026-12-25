import { useQueryClient } from "@tanstack/react-query";
import { Download, FlaskConical, Square, Undo2 } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { ApiError, errorText, stream } from "@/lib/api";
import { download } from "@/lib/download";
import { cx, fmt } from "@/lib/format";
import { Button, Spinner } from "@/ui/controls";
import { LoadError, Loading, Note, Tag, toast } from "@/ui/surface";
import { type DraftEvent, type SoftModule, type TestResult, useAbortOnLeave, useDrafts, useSource } from "./data";
import { Editor } from "./Editor";
import { langOf } from "./langs";
import { Result } from "./Result";

const base = (path: string) => path.slice(path.lastIndexOf("/") + 1);
/** Aynı adlı dosyalar karışmasın: klasörüyle birlikte */
const short = (path: string) => path.split("/").slice(-2).join("/");

/** Modülün kaynak dosyaları. Değişiklik taslak olarak tarayıcıda durur ve projenin geçici kopyasında denenir. */
export function Source({ module: m, runner }: { module: SoftModule; runner: boolean }) {
  const [path, setPath] = useState(m.files[0].path);
  const file = useSource(path);
  const drafts = useDrafts();
  const client = useQueryClient();
  const [step, setStep] = useState<string | null>(null);
  const [tried, setTried] = useState<{ result: TestResult; paths: string[] } | null>(null);
  const abort = useRef<AbortController | null>(null);
  useAbortOnLeave(() => abort.current?.abort());

  const mine = useMemo(() => m.files.filter((f) => drafts.files[f.path]), [m, drafts.files]);
  const draft = drafts.files[path];
  const can = !!file.data?.editable && runner;
  const change = (code: string) => {
    if (!file.data) return;
    drafts.put(path, code === file.data.code ? null : { code, base: draft?.base ?? file.data.changed });
  };

  const run = async () => {
    const paths = mine.map((f) => f.path);
    if (!paths.length || step !== null) return;
    abort.current = new AbortController();
    setStep("Başlatılıyor");
    setTried(null);
    try {
      let result: TestResult | null = null;
      await stream<DraftEvent>(`/api/software/${m.id}/draft`, { files: paths.map((p) => ({ path: p, code: drafts.files[p].code })) }, (rows) => {
        for (const e of rows) {
          if (e.t === "step") setStep(e.text);
          else result = e.result;
        }
      }, abort.current.signal);
      if (result) setTried({ result, paths });
      else toast("Deneme sonuç vermeden kapandı.", "critical");
    } catch (e) {
      if (!abort.current.signal.aborted) toast(e instanceof ApiError ? e.message : errorText(e), "critical");
    } finally {
      setStep(null);
      void client.invalidateQueries({ queryKey: ["software", "state"] });
    }
  };
  const unused = tried?.paths.filter((p) => !tried.result.used.includes(p)) ?? [];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex min-w-0 flex-col gap-2.5">
        <ul className="flex flex-wrap gap-1.5" aria-label="Kaynak dosyalar">
          {m.files.map((f) => (
            <li key={f.path}>
              <button
                type="button"
                aria-current={f.path === path}
                title={f.path}
                onClick={() => setPath(f.path)}
                className={cx("flex h-8 items-center gap-1.5 rounded-[4px] border px-2.5 font-mono text-[12px] transition-colors", f.path === path ? "border-cyan/60 bg-cyan/[0.1] text-cyan" : "border-line-strong text-soft hover:border-soft/70 hover:text-ink")}
              >
                {short(f.path)}
                {drafts.files[f.path] && <span className="size-1.5 shrink-0 rounded-full bg-amber" title="Taslak değişiklik var" />}
              </button>
            </li>
          ))}
        </ul>
        <div className="min-w-0 rounded-[5px] border border-line bg-void/70">
          <div className="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-line px-3 py-1.5">
            <span className="min-w-0 flex-1 truncate text-[12.5px] text-soft" title={path}>
              {m.files.find((f) => f.path === path)!.text}
              <span className="num pl-2.5 text-[12px] text-faint">
                {path}
                {file.data && `, ${fmt(file.data.lines)} satır`}
              </span>
            </span>
            {draft && <Tag tone="amber">Taslak</Tag>}
            {file.data && !file.data.editable && <Tag title="Bu dosya sanal denemede çalışmıyor">Yalnız okunur</Tag>}
            {draft && (
              <>
                <Button size="sm" variant="quiet" icon={<Undo2 className="size-3.5" />} onClick={() => drafts.put(path, null)}>
                  Aslına dön
                </Button>
                <Button size="sm" variant="quiet" icon={<Download className="size-3.5" />} onClick={() => download(new Blob([draft.code], { type: "text/plain" }), base(path))}>
                  İndir
                </Button>
              </>
            )}
            {mine.length > 0 && step === null && (
              <Button size="sm" variant="primary" icon={<FlaskConical className="size-3.5" />} onClick={() => void run()}>
                Taslakla dene
              </Button>
            )}
            {step !== null && (
              <Button size="sm" variant="danger" icon={<Square className="size-3 fill-current" />} onClick={() => abort.current?.abort()}>
                Durdur
              </Button>
            )}
          </div>
          {file.error ? (
            <div className="p-3">
              <LoadError error={file.error} retry={() => void file.refetch()} />
            </div>
          ) : !file.data ? (
            <Loading className="h-[min(56vh,560px)]" />
          ) : (
            <Editor className="h-[min(56vh,560px)]" docKey={path} value={draft?.code ?? file.data.code} onChange={change} lang={langOf(path)} readOnly={!can} onRun={() => void run()} label={base(path)} />
          )}
        </div>
      </div>
      {draft && file.data && draft.base !== file.data.changed && (
        <Note level="warning" title="Dosyanın aslı taslaktan sonra değişti">
          Taslağınız eski sürümden başlıyor. Değişikliklerinizi indirip güncel dosyaya yeniden uygulayın.
        </Note>
      )}
      {!tried && step === null && (
        <p className="max-w-[78ch] text-[12.5px] leading-5 text-faint">
          {!runner ? "Kod çalıştırma sunucu ayarlarında kapalı, dosyalar yalnız okunabilir." : "Kodda değişiklik yaparsanız taslak bu tarayıcıda saklanır ve projenin geçici bir kopyasında denenir. Projedeki dosyalar değişmez. Beğendiğiniz taslağı indirip yerine koyabilirsiniz."}
        </p>
      )}
      {step !== null && (
        <p role="status" className="flex items-center gap-2.5 text-[13px] text-soft">
          <Spinner className="text-cyan" />
          {step}
        </p>
      )}
      {tried && (
        <section className="rounded-[5px] border border-amber/30 bg-amber/[0.03] p-4" aria-label="Taslak denemesi">
          <h3 className="mb-3 text-[13px] font-semibold text-amber">Taslağın sonucu ({tried.paths.map(short).join(", ")})</h3>
          {unused.length > 0 && (
            <Note level="warning" title="Değişiklik sınanmadı" className="mb-4">
              {unused.map(short).join(", ")} bu denemede hiç okunmadı. Aşağıdaki sonuç o değişiklik hakkında bir şey söylemez.
            </Note>
          )}
          <Result result={tried.result} />
        </section>
      )}
    </div>
  );
}
