import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, FlaskConical, Radio, Square } from "lucide-react";
import type { ReactNode } from "react";
import { Code, Rich } from "@/doc/Text";
import { api } from "@/lib/api";
import { change } from "@/lib/change";
import { cx, date, duration, fmt } from "@/lib/format";
import { LOOK_TONE, useOrigin } from "@/lib/origin";
import type { LinkStatus } from "@/lib/types";
import { Tabs } from "@/pages/Simulation";
import { useTelemetry } from "@/stores/telemetry";
import { Button } from "@/ui/controls";
import { LoadError, Loading, Tag, useAction } from "@/ui/surface";
import { type SoftModule, type SoftState, type Software, statusOf, useResult } from "./data";
import { Result } from "./Result";
import { Source } from "./Source";
import { flowsOf } from "./Stack";
import { StatusMark } from "./status";

export type View = "deneme" | "islev" | "kaynak" | "kurulum";
export const VIEWS: [View, string][] = [
  ["deneme", "Deneme"],
  ["islev", "Nasıl çalışır"],
  ["kaynak", "Kaynak kod"],
  ["kurulum", "Kurulum"],
];

export function Module({ software, module: m, state, view, onView, onModule }: { software: Software; module: SoftModule; state: SoftState | undefined; view: View; onView: (v: View) => void; onModule: (id: string) => void }) {
  const client = useQueryClient();
  const status = statusOf(m.id, state);
  const [start, starting] = useAction(() => change(client, ["software", "state"], () => api.post<SoftState>("/api/software/test", { modules: [m.id] })));
  const [stop, stopping] = useAction(() => change(client, ["software", "state"], () => api.post<SoftState>("/api/software/cancel")));
  const run = status === "running" ? state!.running! : null;
  return (
    <article className="flex min-w-0 flex-col">
      <header className="flex items-start justify-between gap-x-6 gap-y-3 px-5 pt-4 max-sm:flex-col">
        <div className="min-w-0 max-w-[68ch]">
          <h2 className="text-[20px] font-semibold leading-7 tracking-[-0.01em] text-ink">{m.name}</h2>
          <p className="mt-0.5 text-[13.5px] leading-[21px] text-soft">{m.purpose}</p>
        </div>
        {run || status === "queued" ? (
          <Button icon={<Square className="size-3 fill-current" />} busy={stopping} onClick={() => void stop()}>
            Denemeyi durdur
          </Button>
        ) : (
          <Button variant="primary" icon={<FlaskConical className="size-4" />} busy={starting} onClick={() => (onView("deneme"), void start())}>
            {status === "none" ? "Dene" : "Yeniden dene"}
          </Button>
        )}
      </header>
      <div className="mt-2 max-w-[560px] px-2">
        <Tabs value={view} onChange={onView} items={VIEWS} />
      </div>
      <div className="-mt-px border-t border-line p-5">
        {view === "deneme" && <Trial {...{ m, state, status, run }} />}
        {view === "islev" && <How {...{ m, software, onModule }} />}
        {view === "kaynak" && <Source key={m.id} module={m} runner={software.runner} />}
        {view === "kurulum" && <Setup m={m} machine={software.machine} />}
      </div>
    </article>
  );
}

const Head = ({ children, className }: { children: ReactNode; className?: string }) => <h3 className={cx("text-[13.5px] font-semibold leading-5 text-ink", className)}>{children}</h3>;

function Trial({ m, state, status, run }: { m: SoftModule; state: SoftState | undefined; status: ReturnType<typeof statusOf>; run: SoftState["running"] }) {
  const last = state?.results[m.id];
  const result = useResult(m.id, last?.ts);
  return (
    <div className="flex flex-col gap-7">
      <div className="grid gap-x-10 gap-y-4 md:grid-cols-2">
        <div>
          <Head>Ne deneniyor</Head>
          <p className="mt-1 max-w-[62ch] text-[13px] leading-5 text-soft">
            <Rich>{m.test.text}</Rich>
          </p>
        </div>
        <div>
          <Head>Neyi göstermez</Head>
          <p className="mt-1 max-w-[62ch] text-[13px] leading-5 text-soft">
            <Rich>{m.test.limits}</Rich>
          </p>
        </div>
      </div>
      {run && (
        <div role="status" className="rounded-[5px] border border-cyan/30 bg-cyan/[0.05] px-4 py-3">
          <div className="flex items-baseline justify-between gap-4 text-[13px] leading-5">
            <StatusMark status="running" text={run.step} className="text-ink" />
            <span className="num shrink-0 text-faint">
              {fmt(run.elapsed)} sn, yaklaşık {fmt(m.test.seconds)} sn sürer
            </span>
          </div>
          <div className="mt-2 h-1 overflow-hidden rounded-[2px] bg-line">
            <div className="h-full origin-left rounded-[2px] bg-cyan transition-transform duration-500 ease-linear" style={{ transform: `scaleX(${Math.min(run.elapsed / m.test.seconds, 0.96)})` }} />
          </div>
        </div>
      )}
      {status === "queued" && (
        <p role="status" className="text-[13px] text-soft">
          <StatusMark status="queued" text={`Sırada, önünde ${state!.queue.indexOf(m.id) + (state!.running ? 1 : 0)} deneme var`} />
        </p>
      )}
      {last && (result.error ? <LoadError error={result.error} retry={() => void result.refetch()} /> : result.data ? <div className={cx("transition-opacity", run && "opacity-45")}><Result result={result.data} when={last.ts} stale={last.stale} /></div> : <Loading />)}
      {!last && !run && status !== "queued" && <p className="text-[13px] leading-5 text-faint">Bu modül bu bilgisayarda henüz denenmedi. Deneme yaklaşık {duration(m.test.seconds)} sürer ve yalnız sanal ortamda çalışır.</p>}
      {m.measured.length > 0 && (
        <div>
          <Head>Geliştirme sırasında yapılan ölçümler</Head>
          <p className="mt-0.5 text-[12.5px] leading-5 text-faint">Bu sayfadan yapılamayan denemelerin kaydı. Hiçbiri gerçek rover'da yapılmadı.</p>
          <div className="mt-1 overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Ölçüm</th>
                  <th>Sonuç</th>
                  <th>Nerede</th>
                  <th className="r !pr-0">Tarih</th>
                </tr>
              </thead>
              <tbody>
                {m.measured.map((v) => (
                  <tr key={v.text}>
                    <td className="text-soft">{v.text}</td>
                    <td className="font-medium text-ink">{v.value}</td>
                    <td className="text-soft">{v.where}</td>
                    <td className="r whitespace-nowrap !pr-0 text-faint">{date(v.date)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function How({ m, software, onModule }: { m: SoftModule; software: Software; onModule: (id: string) => void }) {
  const live = useTelemetry((s) => s.mode === "live");
  const flows = flowsOf(software.modules);
  const name = (id: string) => software.modules.find((x) => x.id === id)!.name;
  const table = (rows: SoftModule["inputs"], incoming: boolean) => (
    <table className="table">
      <tbody>
        {rows.map((r) => {
          const peers = flows.filter((f) => (incoming ? f.to : f.from) === m.id && f.topics.includes(r.topic)).map((f) => (incoming ? f.from : f.to));
          return (
            <tr key={r.topic}>
              <td className={cx("w-[44%] break-all", r.topic.startsWith("/") || r.topic.startsWith("ws:") ? "font-mono text-[12px] text-ice" : "text-ink")}>{r.topic}</td>
              <td className="!pr-0 text-soft">
                {r.text}
                {peers.length > 0 && (
                  <span className="block text-[12px] leading-4 text-faint">
                    {incoming ? "Veren: " : "Alan: "}
                    {peers.map((id, i) => (
                      <span key={id}>
                        {i > 0 && ", "}
                        <button type="button" className="text-soft underline decoration-line-strong underline-offset-2 hover:text-cyan" onClick={() => onModule(id)}>
                          {name(id)}
                        </button>
                      </span>
                    ))}
                  </span>
                )}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
  return (
    <div className="flex flex-col gap-7">
      <ul className="max-w-[78ch] space-y-2.5 text-[13.5px] leading-[22px] text-soft">
        {m.how.map((t) => (
          <li key={t} className="relative pl-4 before:absolute before:left-0 before:top-[10px] before:h-px before:w-2 before:bg-cyan">
            <Rich>{t}</Rich>
          </li>
        ))}
      </ul>
      {(m.inputs.length > 0 || m.outputs.length > 0) && (
        <div className="grid gap-x-10 gap-y-6 xl:grid-cols-2">
          <div className="min-w-0">
            <Head className="mb-1">Aldığı veri</Head>
            {table(m.inputs, true)}
          </div>
          <div className="min-w-0">
            <Head className="mb-1">Verdiği veri</Head>
            {table(m.outputs, false)}
          </div>
        </div>
      )}
      {live && m.topics.length > 0 && <Arriving topics={m.topics} />}
    </div>
  );
}

/** Canlı kipte modülün konuları gerçekten geliyor mu */
function Arriving({ topics }: { topics: string[] }) {
  const origin = useOrigin();
  const q = useQuery({ queryKey: ["ops", "link"], queryFn: () => api.get<LinkStatus>("/api/ops/link"), refetchInterval: 2000, staleTime: 0 });
  const seen = new Map(q.data?.topics.map((t) => [t.topic, t]));
  return (
    <div>
      <div className="flex items-center gap-2.5">
        <Head>Bağlı rover'dan gelen</Head>
        <Tag tone={LOOK_TONE[origin.look]}>{origin.stamp}</Tag>
      </div>
      <table className="table mt-1 max-w-[640px]">
        <tbody>
          {topics.map((t) => {
            const v = seen.get(t);
            const on = !!q.data?.connected && !!v && (v.hz > 0 || (v.age !== null && v.age < 3));
            return (
              <tr key={t}>
                <td className="font-mono text-[12px] text-ice">{t}</td>
                <td className={cx("r !pr-0", on ? "text-good" : "text-faint")}>
                  <span className="inline-flex items-center gap-1.5">
                    <Radio className="size-3.5" />
                    {on ? (v.hz > 0 ? `${fmt(v.hz, v.hz < 10 ? 1 : 0)} Hz` : "geldi") : v?.age != null && q.data?.connected ? `${fmt(v.age)} sn önce geldi` : "gelmiyor"}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const PLACE: Record<string, string> = { platform: "Platform bilgisayarı", rover: "Rover", "her yer": "Platform ve rover", geliştirme: "Geliştirme bilgisayarı" };

function Setup({ m, machine }: { m: SoftModule; machine: Software["machine"] }) {
  return (
    <div className="flex flex-col gap-8">
      {m.deps.length > 0 && (
        <div>
          <Head>Bağımlılıklar</Head>
          <div className="mt-1 overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Paket</th>
                  <th>Ne için</th>
                  <th>Nereye kurulur</th>
                  <th className="r !pr-0">Bu bilgisayarda</th>
                </tr>
              </thead>
              <tbody>
                {m.deps.map((d) => (
                  <tr key={d.name}>
                    <td className="font-mono text-[12px] text-ink">
                      {d.name}
                      {d.wanted && <span className="text-faint"> {d.wanted}</span>}
                    </td>
                    <td className="text-soft">{d.need}</td>
                    <td className="text-soft">{PLACE[d.where] ?? d.where}</td>
                    <td className="r !pr-0">{!d.dist ? <span className="text-faint">rover'da denetlenir</span> : d.version ? <span className="text-ink">{d.version}</span> : <span className="text-amber">kurulu değil</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-1.5 text-[12px] leading-[18px] text-faint">
            Platform bu bilgisayarda Python {machine.python} ile çalışıyor ({machine.system}).
          </p>
        </div>
      )}
      <ol className="flex flex-col gap-5">
        {m.install.map((s, i) => (
          <li key={s.title} className="grid grid-cols-[22px_minmax(0,1fr)] gap-x-2">
            <span className="num pt-px text-[13px] font-medium text-faint">{i + 1}</span>
            <div className="min-w-0">
              <p className="flex flex-wrap items-baseline gap-x-2.5 text-[13.5px] font-medium leading-5 text-ink">
                {s.title}
                <span className="text-[12px] font-normal text-faint">{s.where}</span>
              </p>
              <Code className="mt-2">{s.code}</Code>
            </div>
          </li>
        ))}
      </ol>
      {m.docs.length > 0 && (
        <div>
          <Head>Resmi belgeler</Head>
          <ul className="mt-1.5 flex flex-col gap-1 text-[13px] leading-5">
            {m.docs.map((d) => (
              <li key={d.url}>
                <a href={d.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-ice hover:text-cyan">
                  {d.title}
                  <ArrowUpRight className="size-3.5" />
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
