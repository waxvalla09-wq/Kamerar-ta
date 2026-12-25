import raw from "@data/parts.json";
import { WHEELS } from "./spec";

export interface PartInfo {
  id: string;
  /** Birden çok kopyası olan parçalarda ortak kimlik (ör. tekerlek) */
  base: string;
  name: string;
  system: string;
  function: string;
  specs: [string, string][];
  mount: string;
  slots: string[];
  step: string;
}

type Raw = Omit<PartInfo, "base" | "specs"> & { specs: string[][]; wheels?: boolean; sides?: string[] };

export const SYSTEMS = raw.systems;
export const PARTS: PartInfo[] = (raw.parts as Raw[]).flatMap(({ wheels, sides, ...p }) => {
  const base = { ...p, base: p.id, specs: p.specs as [string, string][] };
  if (wheels) return WHEELS.map((w) => ({ ...base, id: `${p.id}_${w.id}`, name: `${p.name}, ${w.name.toLocaleLowerCase("tr")}` }));
  if (sides) return sides.map((s) => ({ ...base, id: `${p.id}_${s}`, name: `${p.name}, ${s === "sol" ? "sol" : "sağ"}` }));
  return [base];
});
export const PART = new Map(PARTS.map((p) => [p.id, p]));

/** Kabuk açılınca görünmesi istenen iç parçalar için saydamlaştırılan dış parçalar */
export const SHELL = ["govde", "guverte", "kablo_demeti"];
