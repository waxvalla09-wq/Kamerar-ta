import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { Blocks } from "@/doc/Blocks";
import { Rich } from "@/doc/Text";
import { cx, dateTime, fmt } from "@/lib/format";
import { Note } from "@/ui/surface";
import type { TestResult } from "./data";
import { RowMark, StatusMark } from "./status";

/** Bir denemenin sonucu: özet, denetimler ve çizimler */
export function Result({ result: r, when, stale }: { result: TestResult; when?: number; stale?: boolean }) {
  const [files, setFiles] = useState(false);
  return (
    <div className="@container flex min-w-0 flex-col gap-5">
      <div>
        <p className="flex items-start gap-2 text-[14px] font-medium leading-[22px] text-ink">
          <StatusMark status={r.ok ? "ok" : "fail"} text="" className="mt-1" />
          {r.summary}
        </p>
        <p className="num mt-0.5 pl-[22px] text-[12.5px] leading-5 text-faint">
          {r.total} denetimin {r.passed} tanesi geçti, {fmt(r.took_s, 1)} sn sürdü{when ? `, ${dateTime(when)}` : ""}
        </p>
      </div>
      {stale && (
        <Note level="warning" title="Bu sonuç eski">
          Denemenin okuduğu dosyalardan biri sonradan değişti. Güncel sonuç için yeniden deneyin.
        </Note>
      )}
      <div className={cx("grid min-w-0 gap-x-10 gap-y-7", r.blocks.length > 0 && "@5xl:grid-cols-2")}>
        <div className="min-w-0 overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th className="w-7">
                  <span className="sr-only">Sonuç</span>
                </th>
                <th>Denetim</th>
                <th className="r">Ölçülen</th>
                <th className="r !pr-0">Sınır</th>
              </tr>
            </thead>
            <tbody>
              {r.checks.map((c) => (
                <tr key={c.name}>
                  <td className="!pr-0">
                    <RowMark state={c.state} />
                  </td>
                  <td className="text-soft">
                    {c.name}
                    {c.note && (
                      <span className="block max-w-[64ch] text-[12px] leading-[18px] text-faint">
                        <Rich>{c.note}</Rich>
                      </span>
                    )}
                  </td>
                  <td className={cx("r font-medium", c.state === "fail" ? "text-alert" : c.state === "info" || c.state === "skip" ? "text-soft" : "text-ink")}>
                    {c.value}
                    {c.unit && <span className="font-normal text-faint"> {c.unit}</span>}
                  </td>
                  <td className="r whitespace-nowrap !pr-0 text-faint">{c.limit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {r.blocks.length > 0 && <Blocks blocks={r.blocks} className="gap-7" />}
      </div>
      {r.used.length > 0 && (
        <div>
          <button type="button" aria-expanded={files} onClick={() => setFiles(!files)} className="inline-flex items-center gap-1 text-[12.5px] text-soft hover:text-ink">
            <ChevronRight className={cx("size-3.5 transition-transform", files && "rotate-90")} />
            Denemenin okuduğu {r.used.length} proje dosyası
          </button>
          {files && <ul className="mt-2 columns-1 gap-x-6 pl-5 font-mono text-[11.5px] leading-5 text-faint md:columns-2">{r.used.map((f) => <li key={f} className="break-all">{f}</li>)}</ul>}
        </div>
      )}
    </div>
  );
}
