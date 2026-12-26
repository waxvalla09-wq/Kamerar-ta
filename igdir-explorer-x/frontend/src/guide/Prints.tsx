import { Download } from "lucide-react";
import { Link } from "react-router";
import { save } from "@/lib/download";
import { hours, mass, type PrintEntry, usePrints } from "@/prints/data";
import { IconButton } from "@/ui/controls";
import { LevelIcon, LoadError, Loading, useAction } from "@/ui/surface";

/** Adımda basılacak kalemler. Adet, filaman ve süre üretilen dosyalardan gelir, malzeme listesine göre değişir. */
export function StepPrints({ ids }: { ids: string[] }) {
  const { data, error, refetch } = usePrints();
  const [get, busy] = useAction(save);
  if (!data) return error ? <LoadError error={error} retry={() => void refetch()} /> : <Loading className="!justify-start !p-0">Parçalar üretiliyor</Loading>;
  return (
    <ul className="divide-y divide-line/60">
      {ids.map((id) => data.entries.find((e) => e.id === id)).map((e) => e && <Row key={e.id} entry={e} busy={busy} onGet={() => void get(`/api/prints/${e.id}.zip`)} />)}
    </ul>
  );
}

function Row({ entry, busy, onGet }: { entry: PrintEntry; busy: boolean; onGet: () => void }) {
  const on = entry.pieces.filter((p) => p.needed);
  const copies = on.reduce((n, p) => n + p.qty, 0);
  return (
    <li className="flex items-start gap-3 py-3 text-[13.5px] leading-5 first:pt-0">
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-baseline gap-x-2">
          <Link to={`/uretim/parcalar?kalem=${entry.id}`} className="font-medium text-ink transition-colors hover:text-cyan">{entry.name}</Link>
          <span className="text-faint">{entry.material}</span>
          {on.some((p) => p.problem) && <span className="flex items-center gap-1.5 text-alert"><LevelIcon level="critical" className="size-3.5" /> Dosya üretilemiyor</span>}
        </p>
        <p className="num mt-0.5 text-[12.5px] text-soft">{on.length ? `${on.length} dosya, ${copies} parça, ${mass(entry.grams)}, ${hours(entry.minutes)}` : "Listenizdeki ürünlerle gerekmiyor"}</p>
        {entry.note && on.length > 0 && <p className="mt-1 text-soft">{entry.note}</p>}
      </div>
      {on.length > 0 && <IconButton label={`${entry.name} dosyalarını indir`} disabled={busy} onClick={onGet}><Download className="size-4" /></IconButton>}
    </li>
  );
}
