import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import { cx, fmt } from "@/lib/format";
import { armTip, SPEC } from "@/lib/spec";
import { PAN, TILT, useMast } from "@/stores/mast";
import { useTelemetry } from "@/stores/telemetry";
import { Button, Slider } from "@/ui/controls";
import { useAction } from "@/ui/surface";
import { Locked, useMovement } from "./permission";

const JOINTS = SPEC.arm.joints;
const GRIP = SPEC.arm.gripper;

export const usePoses = () => useQuery({ queryKey: ["arm-poses"], queryFn: () => api.get<{ id: string; name: string; q: number[] }[]>("/api/rover/arm/poses"), staleTime: Infinity });

/** Kamera direğinin yönü */
export function MastControl() {
  const m = useMast();
  const { ok } = useMovement();
  return (
    <>
      <Slider label="Dönüş" min={PAN[0]} max={PAN[1]} value={Math.round(m.pan)} disabled={!ok} onChange={(v) => m.go(v, m.tilt)} display={`${fmt(m.pan)}°`} />
      <Slider label="Eğim" min={TILT[0]} max={TILT[1]} value={Math.round(m.tilt)} disabled={!ok} onChange={(v) => m.go(m.pan, v)} display={`${fmt(m.tilt)}°`} />
    </>
  );
}

/** Rover'ın kolu: hazır pozlar, eklemler, tutucu. Komut kaydırıcı bırakılınca gider, ekranda hep rover'ın bildirdiği açı durur. */
export function ArmControl() {
  const arm = useTelemetry((s) => s.rover?.arm ?? null);
  const poses = usePoses();
  const { ok, why } = useMovement();
  const [send] = useAction((body: { pose?: string; q?: number[]; gripper?: number }) => api.post("/api/rover/arm", body));
  const [draft, setDraft] = useState<number[] | null>(null);
  const [grip, setGrip] = useState<number | null>(null);
  const known = arm?.q.every((v) => v !== null) ?? false;
  const q = draft ?? arm?.q.map((v, i) => v ?? JOINTS[i].home) ?? JOINTS.map((j) => j.home);
  const tip = known ? armTip(q) : null;
  const open = grip ?? arm?.gripper ?? null;
  const at = (p: number[]) => known && p.every((v, i) => Math.abs(v - (arm!.q[i] ?? 999)) < 3);
  return (
    <div className="space-y-2.5">
      {why && <Locked why={why} />}
      <div className="flex flex-wrap gap-1.5">
        {poses.data?.map((p) => (
          <Button
            key={p.id}
            size="sm"
            variant={at(p.q) ? "amber" : "line"}
            disabled={!ok}
            onClick={() => {
              setDraft(null);
              void send({ pose: p.id });
            }}
          >
            {p.name}
          </Button>
        ))}
      </div>
      {JOINTS.map((j, i) => (
        <Slider
          key={j.id}
          label={j.name}
          min={j.min}
          max={j.max}
          value={Math.round(q[i])}
          disabled={!ok || !known}
          onChange={(v) => setDraft(q.map((x, k) => (k === i ? v : x)))}
          onCommit={async (v) => {
            await send({ q: q.map((x, k) => (k === i ? v : x)) });
            setDraft(null);
          }}
          display={arm?.q[i] == null ? "—" : `${fmt(q[i])}°`}
        />
      ))}
      <Slider
        label="Tutucu açıklığı"
        min={GRIP.min_mm}
        max={GRIP.max_mm}
        value={Math.round(open ?? GRIP.min_mm)}
        disabled={!ok || open === null}
        onChange={setGrip}
        onCommit={async (v) => {
          await send({ gripper: v });
          setGrip(null);
        }}
        display={open === null ? "—" : `${fmt(open)} mm`}
      />
      <div className="grid grid-cols-3 gap-2 rounded-[4px] border border-line bg-void/40 p-2.5">
        {(["Uç x", "Uç y", "Uç z"] as const).map((l, i) => (
          <div key={l}>
            <div className="label">{l}</div>
            <div className={cx("num text-[13px] font-medium", tip && i === 2 && tip[2] < 0 ? "text-alert" : "text-ink")}>{tip ? `${fmt(tip[i] * 1000)} mm` : "—"}</div>
          </div>
        ))}
      </div>
      {tip && tip[2] < 0 && <p className="text-[12.5px] text-alert">Uç nokta zemin seviyesinin altında.</p>}
    </div>
  );
}
