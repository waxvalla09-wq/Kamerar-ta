import { ExternalLink } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { cx, fmt } from "@/lib/format";
import { CheckIcon } from "@/materials/Checks";
import { CHECK, TIERS, type Catalog, type TierId } from "@/materials/data";
import { Segmented, Select } from "@/ui/controls";
import { Note, Plate, Tag } from "@/ui/surface";
import { amps, type Device, type Guide, type Sheet, useMark, type Wire, type Wiring } from "./data";
import { pinName, pinType, SheetCanvas } from "./Schematic";
import { Swatch, WireTable } from "./Wires";

const LEVEL = { belge: "good", yonga: "ice", standart: "amber", edilgen: "mute", fis: "mute", yok: "alert", disi: "mute" } as const;
/** Tel işaretleri tek yerde, kablo adımında tutulur: şemada ve kılavuz adımında aynı görünür */
const STEP = "kablo";
const wiresOf = (s: Sheet) => new Set([...s.wires.map((w) => w.id), ...s.flags.map((f) => f.wire)]);
const volts = (v: [number, number]) => (v[1] - v[0] < 0.05 ? `${fmt(v[0], 1)} V` : `${fmt(v[0], 1)}-${fmt(v[1], 1)} V`);

function WireLine({ wire, wiring }: { wire: Wire; wiring: Wiring }) {
  const name = ([d, p]: Wire["a"]) => {
    const dev = wiring.devices.find((x) => x.id === d);
    return `${dev?.name ?? d} ${pinName(dev, p)}`;
  };
  return (
    <p className="flex flex-wrap items-center gap-x-2.5 gap-y-1 rounded-[5px] border border-line bg-void/90 px-3 py-2 text-[12.5px] leading-4 text-soft">
      <span className="num font-semibold text-ink">{wire.id}</span>
      <span>{name(wire.a)} → {name(wire.b)}</span>
      {wire.awg && <span className="num inline-flex items-center gap-1.5"><Swatch hex={wiring.colors[wire.color ?? ""] ?? "#8b97a3"} /> {wire.awg} AWG {wire.color}{wire.length ? `, ${fmt(wire.length * 100, 0)} cm` : ""}</span>}
      {wire.kart && <span>Kart üstü lehim</span>}
      {wire.cable && <span>{wire.cable}</span>}
      {wire.amps ? <span className="num">en çok {amps(wire.amps)}</span> : null}
    </p>
  );
}

function DeviceCard({ d, wiring, onWire }: { d: Device; wiring: Wiring; onWire: (id: string) => void }) {
  const level = wiring.levels[d.level];
  const dev = (id: string) => wiring.devices.find((x) => x.id === id);
  const wires = wiring.wires.filter((w) => w.a[0] === d.id || w.b[0] === d.id);
  return (
    <div className="text-[13px] leading-5">
      <h3 className="text-[15px] font-semibold text-ink">{d.name}</h3>
      <p className="mt-0.5 text-soft">{d.where}</p>
      {d.product && (
        <Link to={`/malzeme?kalem=${d.item}`} className="mt-1 block text-cyan hover:underline">
          {d.product}
        </Link>
      )}
      <div className="mt-3 rounded-[5px] border border-line bg-void/50 p-3">
        <Tag tone={LEVEL[d.level as keyof typeof LEVEL] ?? "mute"}>{level?.name ?? d.level}</Tag>
        <p className="mt-1.5 text-[12.5px] leading-[18px] text-soft">{level?.text}</p>
        {d.source && (
          <a href={d.source.url} target="_blank" rel="noreferrer noopener" className="mt-1.5 inline-flex items-center gap-1 text-[12.5px] text-cyan hover:underline">
            {d.source.label} <ExternalLink className="size-3 shrink-0" />
          </a>
        )}
      </div>
      {d.why && <p className="mt-3 text-soft">{d.why}</p>}
      {d.note && <Note className="mt-3">{d.note}</Note>}
      <table className="table mt-3">
        <thead>
          <tr>
            <th>Uç</th>
            <th>Görevi</th>
            <th>Bağlandığı yer</th>
          </tr>
        </thead>
        <tbody>
          {d.pins.map((p) => {
            const mine = wires.filter((w) => (w.a[0] === d.id && w.a[1] === p.id) || (w.b[0] === d.id && w.b[1] === p.id));
            return (
              <tr key={p.id}>
                <td className="font-medium text-ink">{p.label}</td>
                <td className="text-soft">
                  {pinType(p.type)}
                  {p.v && <span className="num block text-[12px] text-faint">{volts(p.v)}{p.a ? `, ${amps(p.a)}` : ""}</span>}
                </td>
                <td>
                  {mine.length ? (
                    mine.map((w) => {
                      const [o, pin] = w.a[0] === d.id && w.a[1] === p.id ? w.b : w.a;
                      return (
                        <button key={w.id} type="button" onClick={() => onWire(w.id)} className="block text-left text-soft hover:text-cyan">
                          <span className="num text-ink">{w.id}</span> {dev(o)?.name} {pinName(dev(o), pin)}
                        </button>
                      );
                    })
                  ) : (
                    <span className="text-faint">Boş</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Pins({ wiring }: { wiring: Wiring }) {
  return (
    <>
      <p className="text-[12.5px] leading-[18px] text-soft">{wiring.pinmap.note}</p>
      <table className="table mt-3">
        <thead>
          <tr>
            <th>GPIO</th>
            <th>Sol kart</th>
            <th>Sağ kart</th>
          </tr>
        </thead>
        <tbody>
          {wiring.pinmap.rows.map((r) => (
            <tr key={r.gpio}>
              <td className="num font-medium text-ink">{r.gpio}</td>
              <td className="text-soft">{r.sol || <span className="text-faint">Boş</span>}</td>
              <td className="text-soft">{r.sag || <span className="text-faint">Boş</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function Cables({ wiring, catalog }: { wiring: Wiring; catalog: Catalog }) {
  const name = (id: string) => catalog.items.find((i) => i.id === id)?.name ?? id;
  return (
    <>
      <p className="text-[12.5px] leading-[18px] text-soft">Boylar tellerin toplamıdır, her uçta bağlantı payı içinde.</p>
      <table className="table mt-2">
        <thead>
          <tr>
            <th>Kablo</th>
            <th className="r">Tel</th>
            <th className="r">Gereken</th>
            <th className="r">Listede</th>
          </tr>
        </thead>
        <tbody>
          {wiring.cables.map((c) => (
            <tr key={`${c.awg}${c.color}`}>
              <td>
                <Link to={`/malzeme?kalem=${c.item}`} title={name(c.item)} className="num inline-flex items-center gap-2 text-ink hover:text-cyan">
                  <Swatch hex={wiring.colors[c.color] ?? "#8b97a3"} /> {c.awg} AWG {c.color}
                </Link>
              </td>
              <td className="r">{c.count}</td>
              <td className="r">{fmt(c.need, 2)} m</td>
              <td className={cx("r", c.have !== null && c.have < c.need && "text-alert")}>{c.have === null ? "Belgesiz" : `${fmt(c.have, 1)} m`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3 className="mt-5 text-[13px] font-semibold text-ink">USB bağlantıları</h3>
      <ul className="mt-1.5 divide-y divide-line/60 text-[13px] leading-5">
        {wiring.ports.map((p) => {
          const [port, what] = p.split(": ");
          return (
            <li key={p} className="flex justify-between gap-4 py-1.5">
              <span className="text-soft">{port}</span>
              <span className="shrink-0 text-ink">{what}</span>
            </li>
          );
        })}
      </ul>
    </>
  );
}

function Checks({ wiring, onDevice }: { wiring: Wiring; onDevice: (id: string) => void }) {
  const rows = [...wiring.checks].sort((a, b) => CHECK[a.status].order - CHECK[b.status].order);
  return (
    <ul className="space-y-3.5">
      {rows.map((c) => (
        <li key={c.id} className="flex gap-2.5 text-[13px] leading-5">
          <CheckIcon status={c.status} className="mt-0.5" />
          <div className="min-w-0">
            <p className="font-medium text-ink">{c.title}</p>
            <p className="text-[12.5px] leading-[18px] text-soft">{c.detail}</p>
            {c.status !== "ok" && c.devices.length > 0 && (
              <p className="mt-1 flex flex-wrap gap-x-3">
                {c.devices.slice(0, 6).map((id) => {
                  const d = wiring.devices.find((x) => x.id === id);
                  return d && <button key={id} type="button" onClick={() => onDevice(id)} className="text-[12.5px] text-cyan hover:underline">{d.name}</button>;
                })}
              </p>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

type Tab = "aygit" | "pinler" | "kablo" | "denetim";

export function Electrical({ guide, wiring, catalog, sheet: wanted, onSheet, onTier }: { guide: Guide; wiring: Wiring; catalog: Catalog; sheet: string | null; onSheet: (id: string) => void; onTier: (t: TierId) => void }) {
  const mark = useMark();
  const sheet = wiring.sheets.find((s) => s.id === wanted) ?? wiring.sheets[0];
  const [wire, setWire] = useState<string | null>(null);
  const [device, setDevice] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("aygit");
  const done = useMemo(() => new Set(guide.progress[STEP]), [guide.progress]);
  const ids = useMemo(() => new Map(wiring.sheets.map((s) => [s.id, wiresOf(s)])), [wiring]);
  const current = ids.get(sheet.id)!;
  const active = wiring.wires.find((w) => w.id === wire);
  const picked = wiring.devices.find((d) => d.id === device);
  const bad = wiring.checks.filter((c) => c.status !== "ok").length;
  const undrawn = wiring.missing.length > 0;

  const pick = (id: string | null) => {
    setDevice(id);
    if (id) setTab("aygit");
  };
  /** Aygıt başka sayfadaysa o sayfa açılır */
  const locate = (id: string) => {
    const home = sheet.boxes.some((b) => b.id === id) ? sheet : wiring.sheets.find((s) => s.boxes.some((b) => b.id === id && !b.ghost));
    if (home && home.id !== sheet.id) onSheet(home.id);
    pick(id);
  };

  return (
    <div className="grid gap-3 xl:grid-cols-[228px_minmax(0,1fr)] 2xl:grid-cols-[236px_minmax(0,1fr)_400px]">
      <nav aria-label="Şema sayfaları" className="max-xl:hidden">
        <ol className="space-y-0.5">
          {wiring.sheets.map((s) => {
            const all = ids.get(s.id)!;
            const ready = [...all].filter((w) => done.has(`w:${w}`)).length;
            const on = s.id === sheet.id;
            return (
              <li key={s.id}>
                <button type="button" aria-current={on ? "page" : undefined} onClick={() => (onSheet(s.id), setWire(null))} className={cx("block w-full rounded-[5px] border px-3 py-2 text-left transition-colors", on ? "border-cyan/50 bg-cyan/[0.07]" : "border-transparent hover:bg-white/[0.04]")}>
                  <span className={cx("block text-[13px] leading-[18px]", on ? "font-semibold text-ink" : "text-soft")}>{s.name}</span>
                  <span className={cx("num text-[12px] leading-4", ready === all.size ? "text-good" : "text-faint")}>{ready} / {all.size} tel bağlı</span>
                </button>
              </li>
            );
          })}
        </ol>
      </nav>

      <div className="min-w-0 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
          <div className="min-w-0 max-w-[76ch]">
            <h2 className="text-[19px] font-semibold leading-6 text-ink max-xl:sr-only">{sheet.name}</h2>
            <Select bare label="Şema sayfası" value={sheet.id} onChange={(e) => onSheet(e.target.value)} className="mb-2 xl:hidden">
              {wiring.sheets.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>
            <p className="mt-1 text-[13.5px] leading-[21px] text-soft">{sheet.lead}</p>
          </div>
          <Segmented label="Malzeme listesi" value={wiring.tier} onChange={onTier} options={TIERS.map((t) => ({ value: t, label: catalog.tiers[t].name }))} />
        </div>
        <div className="relative">
          <SheetCanvas key={sheet.id} sheet={sheet} wiring={wiring} wire={wire} device={device} onWire={setWire} onDevice={pick} onSheet={(id, w) => (onSheet(id), setWire(w))} className="h-[clamp(340px,calc(100dvh-330px),760px)] max-sm:h-[280px]" />
          <div aria-live="polite" className="pointer-events-none absolute inset-x-2.5 top-2.5">{active && <WireLine wire={active} wiring={wiring} />}</div>
        </div>
        <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-[12.5px] text-soft" aria-label="Hat renkleri">
          {[...new Set([...sheet.wires, ...sheet.flags].map((w) => w.kind)), ...(sheet.grounds.length ? ["gnd"] : [])].filter((k, i, a) => a.indexOf(k) === i).map((k) => (
            <li key={k} className="flex items-center gap-1.5">
              <span aria-hidden className="h-[3px] w-4 rounded-full" style={{ background: wiring.kinds[k].color }} /> {wiring.kinds[k].name}
            </li>
          ))}
          {sheet.wires.some((w) => w.kart) && <li className="flex items-center gap-1.5"><span aria-hidden className="w-4 border-t-2 border-dashed border-soft" /> Kart üstü lehim</li>}
        </ul>
        {undrawn && (
          <Note level="warning" title={`${wiring.missing.length} ürünün bağlantısı çizilmedi`}>
            {wiring.missing.map((m) => `${m.name} (${m.option}): ${m.reason}`).join(" ")}
          </Note>
        )}
        <Plate title="Bu sayfadaki teller">
          <WireTable wiring={wiring} only={current} active={wire} onActive={setWire} done={done} onDone={(id, v) => void mark(STEP, id, v)} />
        </Plate>
      </div>

      <aside aria-label="Şema ayrıntıları" className="glass min-w-0 self-start xl:max-2xl:col-start-2 2xl:sticky 2xl:top-3">
        <div className="border-b border-line p-2">
          <Segmented stretch label="Ayrıntı" value={tab} onChange={setTab} options={[{ value: "aygit", label: "Parça" }, { value: "pinler", label: "GPIO" }, { value: "kablo", label: "Kablo" }, { value: "denetim", label: bad ? `Denetim (${bad})` : "Denetim" }]} />
        </div>
        <div className="p-4 2xl:max-h-[calc(100dvh-160px)] 2xl:overflow-y-auto">
          {tab === "aygit" &&
            (picked ? (
              <DeviceCard d={picked} wiring={wiring} onWire={setWire} />
            ) : (
              <>
                <p className="text-[13px] leading-5 text-soft">Şemada bir parçaya tıklayın ya da listeden seçin.</p>
                <ul className="mt-2 divide-y divide-line/60">
                  {sheet.boxes.map((b) => {
                    const d = wiring.devices.find((x) => x.id === b.id)!;
                    return (
                      <li key={b.id}>
                        <button type="button" onClick={() => pick(b.id)} className="flex w-full items-center justify-between gap-3 py-2 text-left text-[13px] text-ink hover:text-cyan">
                          <span className="min-w-0 truncate">{d.name}</span>
                          <Tag tone={LEVEL[d.level as keyof typeof LEVEL] ?? "mute"}>{wiring.levels[d.level]?.name}</Tag>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </>
            ))}
          {tab === "pinler" && <Pins wiring={wiring} />}
          {tab === "kablo" && <Cables wiring={wiring} catalog={catalog} />}
          {tab === "denetim" && <Checks wiring={wiring} onDevice={locate} />}
        </div>
      </aside>
    </div>
  );
}
