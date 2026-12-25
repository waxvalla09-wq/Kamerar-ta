import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { cx, fmt } from "@/lib/format";
import { useOrigin } from "@/lib/origin";
import type { LinkStatus, RosTopic } from "@/lib/types";
import { useTelemetry } from "@/stores/telemetry";
import { Loading, LoadError, Note, Plate } from "@/ui/surface";
import { COMMAND_TEXT, type Link, LINKS, listenerOf, NODES, publisherOf, type RosNode } from "./graph";

const W = 172;
const H = 50;
const X = [0, 244, 528, 812, 1028];
const at = (n: RosNode): [number, number] => [X[n.col], 34 + n.row * 116];
const NODE = new Map(NODES.map((n) => [n.id, n]));
const COLUMNS = ["Donanım", "Sürücü düğümleri", "İşleme ve karar", "Köprü", "Platform"];

const flowing = (t?: RosTopic) => !!t && (t.hz > 0 || (t.age !== null && t.age < 3));

/** Düğümler arası eğri. Geri giden komutlar sol kenardan çıkar, aynı sütundakiler yandan dolanır. */
function path(l: Link) {
  const a = NODE.get(l.from)!;
  const b = NODE.get(l.to)!;
  const [ax, ay] = at(a);
  const [bx, by] = at(b);
  const shift = l.command ? 9 : -5;
  const y0 = ay + H / 2 + shift;
  const y1 = by + H / 2 + shift;
  if (a.col === b.col) {
    const side = l.command ? ax : ax + W;
    const k = (l.command ? -1 : 1) * (22 + Math.abs(a.row - b.row) * 9);
    return `M${side} ${y0}C${side + k} ${y0} ${side + k} ${y1} ${side} ${y1}`;
  }
  const back = b.col < a.col;
  const [x0, x1] = back ? [ax, bx + W] : [ax + W, bx];
  const k = Math.max(Math.abs(x1 - x0) * 0.45, 30) * (back ? -1 : 1);
  return `M${x0} ${y0}C${x0 + k} ${y0} ${x1 - k} ${y1} ${x1} ${y1}`;
}

export function Network() {
  const live = useTelemetry((s) => s.mode === "live");
  const origin = useOrigin();
  const q = useQuery({ queryKey: ["ops", "link"], queryFn: () => api.get<LinkStatus>("/api/ops/link"), refetchInterval: 2000, staleTime: 0 });
  const [picked, setPicked] = useState("base");
  const topics = useMemo(() => new Map(q.data?.topics.map((t) => [t.topic, t]) ?? []), [q.data]);
  if (q.isLoading) return <Loading />;
  if (!q.data) return <LoadError error={q.error} retry={() => void q.refetch()} />;
  const up = live && q.data.connected;

  /** 2: veri akıyor, 1: gelmiş ama şu an akmıyor, 0: hiç gelmedi, null: köprüden izlenmiyor */
  const health = (n: RosNode): 0 | 1 | 2 | null => {
    if (n.id === "app") return up ? 2 : 0;
    if (n.id === "bridge") return up ? 2 : 0;
    if (n.col === 0) return null;
    const seen = LINKS.filter((l) => l.from === n.id && l.to === "bridge").flatMap((l) => l.topics.map((t) => topics.get(t)));
    if (!seen.length) return null;
    return !up ? 0 : seen.some(flowing) ? 2 : seen.some((t) => t && t.age !== null) ? 1 : 0;
  };
  const moving = (l: Link) => up && (l.to === "app" || (NODE.get(l.from)!.col === 0 && health(NODE.get(l.to)!) === 2) || l.topics.some((t) => flowing(topics.get(t))));
  const node = NODE.get(picked)!;

  return (
    <div className="space-y-3">
      {!live ? (
        <Note title="Demo kipinde ROS 2 kullanılmaz">Ekrandaki veriler platformun kendi simülasyonundan gelir. Aşağıda gerçek rover'daki düğümler ve aralarındaki konular görülür. Canlı kipe geçince her konunun hızı burada ölçülür.</Note>
      ) : (
        !q.data.connected && (
          <Note level="warning" title="Köprüye bağlanılamadı">
            {q.data.url} adresi yanıt vermiyor. {q.data.error}
          </Note>
        )
      )}
      <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Plate title="Düğümler ve konular" meta={up ? (origin.look === "sim" ? "simülasyondaki rover" : "canlı hızlar") : "tasarım"} actions={<Legend up={up} />} body="overflow-x-auto">
          <svg viewBox="-4 0 1208 640" className="block w-full min-w-[880px]" role="group" aria-label="ROS 2 düğüm şeması">
            {COLUMNS.map((c, i) => (
              <text key={c} x={X[i] + (i > 2 ? W / 2 : 0)} y={14} textAnchor={i > 2 ? "middle" : "start"} className="fill-faint text-[14px]">
                {c}
              </text>
            ))}
            <g fill="none" strokeWidth="1.5">
              {LINKS.map((l) => {
                const on = l.from === picked || l.to === picked;
                const color = l.command ? "var(--color-amber)" : "var(--color-cyan)";
                const go = moving(l);
                return (
                  <g key={l.from + l.to + (l.command ? "k" : "")}>
                    <path d={path(l)} stroke={on ? color : "var(--color-line-strong)"} strokeOpacity={on ? (go || !up ? 0.55 : 0.3) : 0.5} />
                    {go && <path d={path(l)} stroke={color} strokeOpacity={on ? 1 : 0.4} strokeDasharray="3 15" strokeLinecap="round" className="flow" />}
                  </g>
                );
              })}
            </g>
            {NODES.map((n) => {
              const [x, y] = at(n);
              const h = health(n);
              const on = n.id === picked;
              return (
                <g
                  key={n.id}
                  role="button"
                  tabIndex={0}
                  aria-pressed={on}
                  aria-label={`${n.name}, ${n.pkg}`}
                  className="group cursor-pointer outline-none"
                  transform={`translate(${x} ${y})`}
                  onClick={() => setPicked(n.id)}
                  onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setPicked(n.id))}
                >
                  <rect width={W} height={H} rx="5" fill={on ? "#12323a" : "var(--color-raised)"} stroke={on ? "var(--color-cyan)" : "var(--color-line-strong)"} strokeWidth={on ? 1.6 : 1} className="transition-colors group-hover:stroke-soft group-focus-visible:stroke-cyan" />
                  <circle cx={W - 14} cy={16} r="4" fill={h === 2 ? "var(--color-good)" : h === 1 ? "var(--color-ice)" : "none"} stroke={h === 2 ? "var(--color-good)" : h === 1 ? "var(--color-ice)" : "var(--color-faint)"} strokeWidth="1.4" strokeDasharray={h === null ? "2 2" : undefined} />
                  <text x="12" y="21" className="fill-ink text-[15.5px] font-medium">
                    {n.name}
                  </text>
                  <text x="12" y="38" className="fill-faint text-[12.5px]">
                    {n.pkg}
                  </text>
                </g>
              );
            })}
          </svg>
        </Plate>
        <Details node={node} topics={topics} up={up} pick={setPicked} />
      </div>
      <Topics rows={q.data.topics} up={up} />
      <Plate title="Platformun rover'a yazdığı konular" body="overflow-x-auto">
        <table className="table w-full min-w-[720px]">
          <thead>
            <tr>
              <th>Konu</th>
              <th>Mesaj türü</th>
              <th>Dinleyen</th>
              <th>Ne zaman</th>
            </tr>
          </thead>
          <tbody>
            {q.data.commands.map((c) => (
              <tr key={c.topic}>
                <td className="whitespace-nowrap font-mono text-[12.5px] text-ink">{c.topic}</td>
                <td className="whitespace-nowrap font-mono text-[12px] text-faint">{c.type.replace("/msg/", "/")}</td>
                <td className="whitespace-nowrap">{listenerOf(c.topic)}</td>
                <td>{COMMAND_TEXT[c.topic]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Plate>
    </div>
  );
}

const Legend = ({ up }: { up: boolean }) => (
  <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-soft max-md:hidden">
    <li className="flex items-center gap-1.5">
      <span className="h-0.5 w-4 rounded bg-cyan" /> Ölçüm ve durum
    </li>
    <li className="flex items-center gap-1.5">
      <span className="h-0.5 w-4 rounded bg-amber" /> Komut
    </li>
    {up && (
      <>
        <li className="flex items-center gap-1.5">
          <span className="size-2 rounded-full bg-good" /> Veri akıyor
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-2 rounded-full bg-ice" /> Değişince yayınlar
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-2 rounded-full border border-faint" /> Gelmedi
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-2 rounded-full border border-dashed border-faint" /> Köprüden izlenmez
        </li>
      </>
    )}
  </ul>
);

function Details({ node, topics, up, pick }: { node: RosNode; topics: Map<string, RosTopic>; up: boolean; pick: (id: string) => void }) {
  const sides = [
    { title: "Yayınladıkları", links: LINKS.filter((l) => l.from === node.id), other: (l: Link) => l.to, out: true },
    { title: "Aldıkları", links: LINKS.filter((l) => l.to === node.id), other: (l: Link) => l.from, out: false },
  ];
  return (
    <Plate title={node.name} meta={node.pkg} body="overflow-y-auto xl:max-h-[540px]">
      <p className="text-[13px] leading-5 text-soft">{node.text}</p>
      {node.file && (
        <p className="mt-1.5 break-all font-mono text-[11.5px] leading-4 text-faint" title="Kaynak dosya">
          {node.file}
        </p>
      )}
      {sides.map(
        ({ title, links, other, out }) =>
          links.length > 0 && (
            <section key={title} className="mt-4">
              <h3 className="text-[12.5px] font-semibold text-ink">{title}</h3>
              <ul className="mt-1 space-y-2">
                {links.map((l) => (
                  <li key={l.from + l.to + String(l.command)} className="border-t border-line pt-1.5">
                    <button type="button" onClick={() => pick(other(l))} className="flex items-center gap-1.5 text-[12.5px] leading-5 text-cyan hover:underline">
                      {out ? <ArrowRight className="size-3.5" /> : <ArrowLeft className="size-3.5" />}
                      {NODE.get(other(l))!.name}
                    </button>
                    {l.topics.map((t) => {
                      const m = topics.get(t);
                      return (
                        <p key={t} className="flex items-baseline justify-between gap-2 text-[12px] leading-[18px]">
                          <span className="min-w-0 break-all font-mono text-soft">{t}</span>
                          {m && up && <span className={cx("num shrink-0", flowing(m) ? "text-ink" : "text-faint")}>{m.hz > 0 ? `${fmt(m.hz, m.hz < 10 ? 1 : 0)} Hz` : m.age !== null ? `${fmt(m.age)} sn önce` : "gelmedi"}</span>}
                        </p>
                      );
                    })}
                  </li>
                ))}
              </ul>
            </section>
          ),
      )}
    </Plate>
  );
}

function Topics({ rows, up }: { rows: RosTopic[]; up: boolean }) {
  const count = rows.filter(flowing).length;
  return (
    <Plate title="Platformun dinlediği konular" meta={up ? `${rows.length} konunun ${count} tanesi akıyor` : `${rows.length} konu`} body="overflow-x-auto">
      <table className="table w-full min-w-[720px]">
        <thead>
          <tr>
            <th>Konu</th>
            <th>Mesaj türü</th>
            <th>Yayınlayan</th>
            <th className="r">Hız</th>
            <th className="r">Son mesaj</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr key={t.topic}>
              <td className="whitespace-nowrap font-mono text-[12.5px] text-ink">{t.topic}</td>
              <td className="whitespace-nowrap font-mono text-[12px] text-faint">{t.type.replace("/msg/", "/")}</td>
              <td className="whitespace-nowrap">{publisherOf(t.topic)}</td>
              <td className="r num">{up && t.hz > 0 ? `${fmt(t.hz, t.hz < 10 ? 1 : 0)} Hz` : "—"}</td>
              <td className={cx("r num", up && t.age === null && "text-faint")}>{!up ? "—" : t.age === null ? "gelmedi" : t.age < 1 ? "şimdi" : `${fmt(t.age)} sn önce`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Plate>
  );
}
