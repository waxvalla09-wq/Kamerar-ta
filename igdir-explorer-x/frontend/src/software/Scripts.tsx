import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FilePlus2, Play, Save, Square, Trash2 } from "lucide-react";
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import { api } from "@/lib/api";
import { cx, dateTime, duration } from "@/lib/format";
import { useWorld } from "@/lib/world";
import { Tabs } from "@/pages/Simulation";
import { useTelemetry } from "@/stores/telemetry";
import { Button, IconButton, Segmented } from "@/ui/controls";
import { Dialog, LoadError, Loading, Note, Plate, useAction } from "@/ui/surface";
import { useAbortOnLeave } from "./data";
import { type Command, Editor, type EditorHandle } from "./Editor";
import { clearRun, startRun, stopRun, useRun } from "./run";
import { Console, Plots, RunMap } from "./RunView";

interface Saved {
  id: string;
  name: string;
  updated_at: number;
}
interface Library {
  scripts: Saved[];
  examples: { id: string; name: string; text: string; code: string }[];
  reference: Command[];
  limits: { compute_s: number; simulated_s: number; at_once: number };
  runner: boolean;
}
interface Desk {
  /** Açık belgenin kimliği: kayıtlı betik, örnek ya da yeni */
  key: string;
  id: string | null;
  name: string;
  code: string;
  /** Son kaydedilen ya da açılan hali */
  base: { name: string; code: string } | null;
  pace: 0 | 1 | 5 | 20;
}
const BLANK = 'import rover\n\nrover.move(2)\nprint("Konum:", rover.pose())\n';
/** Üzerinde çalışılan betik. Tarayıcıda saklanır, sayfa değişince kaybolmaz. */
const useDesk = create<Desk>()(persist((): Desk => ({ key: "", id: null, name: "", code: "", base: null, pace: 5 }), { name: "igdir-betik" }));
const open = (key: string, id: string | null, name: string, code: string) => {
  clearRun();
  useDesk.setState({ key, id, name, code, base: { name, code } });
};
const SPEEDS = [
  { value: 1, label: "1×" },
  { value: 5, label: "5×" },
  { value: 20, label: "20×" },
  { value: 0, label: "En hızlı" },
] as const;

export function Scripts({ head }: { head: ReactNode }) {
  const library = useQuery({ queryKey: ["scripts"], queryFn: () => api.get<Library>("/api/scripts") });
  if (library.error) return <div className="p-6"><LoadError error={library.error} retry={() => void library.refetch()} /></div>;
  if (!library.data) return <Loading className="h-full">Betikler yükleniyor</Loading>;
  return <Bench head={head} library={library.data} />;
}

function Bench({ head, library }: { head: ReactNode; library: Library }) {
  const client = useQueryClient();
  const desk = useDesk();
  const world = useWorld();
  const live = useTelemetry((s) => s.mode === "live");
  const running = useRun((s) => s.status === "running");
  const error = useRun((s) => s.error);
  const plots = useRun((s) => s.plots.length);
  const [side, setSide] = useState<"liste" | "komut">("liste");
  const [out, setOut] = useState<"cikti" | "grafik">("cikti");
  const [next, setNext] = useState<{ go: () => void } | null>(null);
  const [remove, setRemove] = useState<Saved | null>(null);
  const editor = useRef<EditorHandle>(null);
  useAbortOnLeave(stopRun);

  const example = library.examples[0];
  useEffect(() => {
    if (!useDesk.getState().key) open(`ornek:${example.id}`, null, example.name, example.code);
  }, [example]);
  // Yeni arazi üretilince eski iz haritada kalmasın
  const rev = useRef(world?.data.rev);
  useEffect(() => {
    if (rev.current !== undefined && world && world.data.rev !== rev.current) clearRun();
    rev.current = world?.data.rev ?? rev.current;
  }, [world]);

  const dirty = !!desk.base && (desk.base.code !== desk.code || desk.base.name !== desk.name);
  const refresh = () => client.invalidateQueries({ queryKey: ["scripts"] });
  const [save, saving] = useAction(async () => {
    const { id, name, code } = useDesk.getState();
    const body = { name: name.trim() || "Adsız betik", code };
    const r = id ? await api.put<Saved & { code: string }>(`/api/scripts/${id}`, body) : await api.post<Saved & { code: string }>("/api/scripts", body);
    // Kaydederken yazılan harfler kaybolmasın: yalnız kaydın kimliği ve son hali güncellenir
    useDesk.setState({ id: r.id, base: { name: r.name, code: r.code }, name: r.name });
    await refresh();
  }, "Betik kaydedildi.");
  const [load] = useAction(async (s: Saved) => {
    const r = await api.get<Saved & { code: string }>(`/api/scripts/${s.id}`);
    open(`kayit:${r.id}`, r.id, r.name, r.code);
  });
  const [drop, dropping] = useAction(async (s: Saved) => {
    await api.del(`/api/scripts/${s.id}`);
    if (useDesk.getState().id === s.id) useDesk.setState({ id: null, base: { name: "", code: "" } });
    setRemove(null);
    await refresh();
  }, "Betik silindi.");
  const leave = (go: () => void) => (dirty ? setNext({ go }) : go());
  const run = useCallback(() => {
    if (!library.runner) return;
    setOut("cikti");
    const { code, pace } = useDesk.getState();
    void startRun(code, pace);
  }, [library.runner]);
  const commands = useMemo(() => library.reference, [library.reference]);
  const about = library.examples.find((e) => desk.key === `ornek:${e.id}` && !desk.id)?.text;

  return (
    <div className="flex min-h-full flex-col gap-3 px-4 pb-4 pt-5 sm:px-6 lg:h-full lg:min-h-[640px] lg:px-8">
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-x-8 gap-y-2">
        {head}
        <p className="max-w-[70ch] text-[12.5px] leading-[18px] text-faint xl:text-right">
          {live ? "Betikler yalnız simülasyondaki rover'ı sürer, bağlı rover'a komut göndermez." : "Betik, simülasyondaki arazinin bir kopyasında kendi rover'ını sürer."} En çok {duration(library.limits.compute_s)} işlemci süresi kullanabilir.
        </p>
      </header>
      {!library.runner && (
        <Note level="warning" title="Kod çalıştırma kapalı">
          Sunucu ayarlarında kapatılmış. Açmak için .env dosyasında IGDIR_CODE_RUNNER_ENABLED=true yazıp sunucuyu yeniden başlatın.
        </Note>
      )}
      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[210px_minmax(0,1.05fr)_minmax(340px,0.95fr)] xl:grid-cols-[250px_minmax(0,1.05fr)_minmax(420px,0.95fr)]">
        <Plate flush className="min-h-0 max-lg:max-h-[300px]" body="flex min-h-0 flex-col">
          <Tabs value={side} onChange={setSide} items={[["liste", "Betikler"], ["komut", "Komutlar"]]} />
          <div className="min-h-0 flex-1 overflow-y-auto p-2">
            {side === "liste" ? (
              <>
                <Button size="sm" variant="quiet" className="mb-2 w-full !justify-start" icon={<FilePlus2 className="size-4" />} onClick={() => leave(() => open(`yeni:${Date.now()}`, null, "Yeni betik", BLANK))}>
                  Yeni betik
                </Button>
                {library.scripts.length > 0 && <h2 className="px-2.5 pb-1 pt-1 text-[12px] font-medium text-faint">Kayıtlı</h2>}
                <ul className="mb-3">
                  {library.scripts.map((s) => (
                    <li key={s.id} className="group flex items-center">
                      <Entry on={desk.id === s.id} name={s.name} text={dateTime(s.updated_at)} onClick={() => desk.id !== s.id && leave(() => void load(s))} />
                      <IconButton small label={`${s.name} betiğini sil`} className="opacity-0 focus-visible:opacity-100 group-hover:opacity-100" onClick={() => setRemove(s)}>
                        <Trash2 className="size-3.5" />
                      </IconButton>
                    </li>
                  ))}
                </ul>
                <h2 className="px-2.5 pb-1 text-[12px] font-medium text-faint">Örnekler</h2>
                <ul>
                  {library.examples.map((e) => (
                    <li key={e.id}>
                      <Entry on={desk.key === `ornek:${e.id}` && !desk.id} name={e.name} text={e.text} onClick={() => leave(() => open(`ornek:${e.id}`, null, e.name, e.code))} />
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <ul className="flex flex-col">
                {library.reference.map((c) => (
                  <li key={c.name}>
                    <button type="button" title="İmlecin olduğu yere ekle" onClick={() => editor.current?.insert(c.call)} className="w-full rounded-[4px] px-2.5 py-1.5 text-left hover:bg-white/[0.04]">
                      <span className="block font-mono text-[12px] leading-[18px] text-ice [overflow-wrap:anywhere]">{c.call}</span>
                      <span className="block text-[12px] leading-4 text-faint">{c.doc.replaceAll("`", "")}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Plate>

        <Plate flush className="min-h-0 max-lg:h-[560px]" body="flex min-h-0 flex-col">
          <div className="flex shrink-0 items-center gap-2 px-3 pt-2.5">
            <label className="sr-only" htmlFor="betik-adi">
              Betiğin adı
            </label>
            <input id="betik-adi" value={desk.name} maxLength={80} onChange={(e) => useDesk.setState({ name: e.target.value })} className="h-8 min-w-0 flex-1 rounded-[4px] border border-transparent bg-transparent px-2 text-[14px] font-semibold text-ink hover:border-line-strong focus:border-cyan focus:outline-none" />
            {dirty && <span className="shrink-0 text-[12px] text-amber max-xl:sr-only">kaydedilmedi</span>}
            <Button size="sm" variant="quiet" busy={saving} disabled={!dirty && !!desk.id} title="Ctrl+S" icon={<Save className="size-4" />} onClick={() => void save()}>
              Kaydet
            </Button>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-line px-3 py-2.5">
            {running ? (
              <Button variant="danger" icon={<Square className="size-3 fill-current" />} onClick={stopRun}>
                Durdur
              </Button>
            ) : (
              <Button variant="primary" disabled={!library.runner} title="Ctrl+Enter" icon={<Play className="size-4 fill-current" />} onClick={run}>
                Çalıştır
              </Button>
            )}
            <Segmented label="Hız" value={desk.pace} onChange={(pace) => useDesk.setState({ pace })} options={[...SPEEDS]} />
          </div>
          {about && <p className="shrink-0 border-b border-line px-4 py-2 text-[12.5px] leading-[18px] text-soft">{about}</p>}
          <Editor ref={editor} className="flex-1" docKey={desk.key} value={desk.code} onChange={(code) => useDesk.setState({ code })} lang="python" errorLine={error?.line ?? null} commands={commands} onRun={run} onSave={() => void save()} label="Betik" />
        </Plate>

        <div className="flex min-h-0 min-w-0 flex-col gap-3">
          <RunMap world={world} className="min-h-[260px] flex-[1.15]" />
          <Plate flush className="min-h-[200px] flex-1 overflow-hidden" body="flex min-h-0 flex-col">
            <Tabs value={out} onChange={setOut} items={[["cikti", "Çıktı"], ["grafik", plots ? `Grafikler (${plots})` : "Grafikler"]]} />
            {out === "cikti" ? (
              <Console className="min-h-0 flex-1" onLine={(l) => editor.current?.goTo(l)} />
            ) : (
              <div className="min-h-0 flex-1 overflow-y-auto p-3.5">{plots ? <Plots /> : <p className="text-[13px] leading-5 text-faint">Betik rover.plot("ad", değer) çağırdıkça burada grafik çizilir.</p>}</div>
            )}
          </Plate>
        </div>
      </div>

      <Dialog
        open={!!next}
        onClose={() => setNext(null)}
        title="Kaydedilmemiş değişiklik var"
        footer={
          <>
            <Button variant="quiet" onClick={() => setNext(null)}>
              Vazgeç
            </Button>
            <Button onClick={() => (next?.go(), setNext(null))}>Kaydetmeden aç</Button>
            <Button
              variant="primary"
              busy={saving}
              onClick={async () => {
                if (await save()) next?.go();
                setNext(null);
              }}
            >
              Kaydet ve aç
            </Button>
          </>
        }
      >
        “{desk.name}” betiğinde kaydetmediğiniz değişiklikler var.
      </Dialog>
      <Dialog
        open={!!remove}
        onClose={() => setRemove(null)}
        title="Betiği sil"
        footer={
          <>
            <Button variant="quiet" onClick={() => setRemove(null)}>
              Vazgeç
            </Button>
            <Button variant="danger" busy={dropping} onClick={() => void drop(remove!)}>
              Sil
            </Button>
          </>
        }
      >
        “{remove?.name}” kalıcı olarak silinir.
      </Dialog>
    </div>
  );
}

function Entry({ on, name, text, onClick }: { on: boolean; name: string; text: string; onClick: () => void }) {
  return (
    <button type="button" aria-current={on} onClick={onClick} className={cx("block w-full min-w-0 rounded-[4px] px-2.5 py-1.5 text-left transition-colors", on ? "bg-cyan/[0.1]" : "hover:bg-white/[0.04]")}>
      <span className={cx("block truncate text-[13px] font-medium leading-[18px]", on ? "text-cyan" : "text-ink")}>{name}</span>
      <span className="line-clamp-2 text-[12px] leading-4 text-faint">{text}</span>
    </button>
  );
}
