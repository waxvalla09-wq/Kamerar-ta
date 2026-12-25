import { fmt } from "@/lib/format";
import { G, LINKS, SPEC, WHEEL_R } from "@/lib/spec";
import { useTelemetry } from "@/stores/telemetry";

const RAD = Math.PI / 180;
const BASE = G.arm_base;
/** Kolun yerdeki numuneyi alabildiği uzaklık, taban ekseninden (metre). robot/collect.py REACH ile aynı */
const PICK = [0.4, 0.585];

/** Kolun kendi düzleminde yandan ve üstten görünüşü. Ölçekli çizilir, eklem açıları rover'dan gelir. */
export function ArmView() {
  const arm = useTelemetry((s) => s.rover?.arm ?? null);
  const known = arm?.q.every((v) => v !== null) ?? false;
  const [j1, j2, j3, j4] = (known ? (arm!.q as number[]) : SPEC.arm.joints.map((j) => j.home)).map((v) => v * RAD);
  const s: [number, number] = [0, BASE.z + LINKS.shoulder_height];
  const e: [number, number] = [s[0] + LINKS.upper * Math.cos(j2), s[1] + LINKS.upper * Math.sin(j2)];
  const w: [number, number] = [e[0] + LINKS.fore * Math.cos(j2 + j3), e[1] + LINKS.fore * Math.sin(j2 + j3)];
  const a = j2 + j3 + j4;
  const t: [number, number] = [w[0] + LINKS.wrist * Math.cos(a), w[1] + LINKS.wrist * Math.sin(a)];
  const open = ((arm?.gripper ?? 20) / 2000) * 0.9 + 0.006;
  const finger = (k: number): string => {
    const [nx, nz] = [-Math.sin(a) * open * k, Math.cos(a) * open * k];
    const [bx, bz] = [t[0] - 0.045 * Math.cos(a), t[1] - 0.045 * Math.sin(a)];
    return `M${bx} ${-bz}L${bx + nx} ${-(bz + nz)}L${t[0] + nx} ${-(t[1] + nz)}`;
  };
  const reach = t[0];
  const front = G.body.length / 2 - BASE.x;
  const ink = known ? "var(--color-ink)" : "var(--color-faint)";
  return (
    <figure>
      <div className="grid grid-cols-[1fr_104px] overflow-hidden rounded-[5px] border border-line bg-void/50">
        <svg viewBox="-0.5 -1.08 1.28 1.14" className="block w-full" role="img" aria-label={known ? `Kolun yandan görünüşü. Uç, taban ekseninden ${fmt(reach * 100)} santimetre uzakta ve yerden ${fmt(t[1] * 100)} santimetre yüksekte.` : "Kolun yandan görünüşü, veri yok"}>
          <g stroke="var(--color-line)" strokeWidth=".002">
            {[0.2, 0.4, 0.6, 0.8, 1].map((z) => (
              <path key={z} d={`M-.5 ${-z}H.78`} />
            ))}
            {[-0.4, -0.2, 0, 0.2, 0.4, 0.6].map((x) => (
              <path key={x} d={`M${x} -1.08V0`} />
            ))}
          </g>
          <rect x={PICK[0]} y="-.012" width={PICK[1] - PICK[0]} height=".024" fill="var(--color-amber)" fillOpacity=".5" />
          <path d="M-.5 0H.78" stroke="var(--color-line-strong)" strokeWidth=".006" />
          <g fill="var(--color-raised)" stroke="var(--color-line-strong)" strokeWidth=".004">
            <rect x={front - 0.42} y={-(G.body.bottom + G.body.height)} width=".42" height={G.body.height} rx=".02" />
            <circle cx={G.wheel_x.front - BASE.x} cy={-WHEEL_R} r={WHEEL_R} />
            <rect x="-.032" y={-s[1]} width=".064" height={LINKS.shoulder_height} />
          </g>
          <g fill="none" stroke={ink} strokeLinecap="round" strokeLinejoin="round">
            <path d={`M${s[0]} ${-s[1]}L${e[0]} ${-e[1]}`} strokeWidth=".034" />
            <path d={`M${e[0]} ${-e[1]}L${w[0]} ${-w[1]}`} strokeWidth=".026" />
            <path d={`M${w[0]} ${-w[1]}L${t[0] - 0.045 * Math.cos(a)} ${-(t[1] - 0.045 * Math.sin(a))}`} strokeWidth=".018" />
            <path d={finger(1) + finger(-1)} strokeWidth=".01" />
          </g>
          <g fill="var(--color-void)" stroke="var(--color-cyan)" strokeWidth=".008">
            {[s, e, w].map(([x, z], i) => (
              <circle key={i} cx={x} cy={-z} r=".017" />
            ))}
          </g>
          {known && (
            <g stroke="var(--color-amber)" strokeWidth=".004" strokeDasharray=".014 .012">
              <path d={`M${t[0]} ${-t[1]}V0`} />
            </g>
          )}
        </svg>
        <svg viewBox="-0.62 -0.86 1.24 1.36" className="block h-full w-full border-l border-line" role="img" aria-label={`Kolun üstten görünüşü, taban dönüşü ${fmt(arm?.q[0])} derece`}>
          <g fill="var(--color-raised)" stroke="var(--color-line-strong)" strokeWidth=".008">
            <rect x={-G.body.width / 2} y={-G.body.length / 2 + 0.1} width={G.body.width} height={G.body.length} rx=".03" />
          </g>
          <g transform={`translate(${-BASE.y} ${0.1 - BASE.x}) rotate(${(-j1 / RAD).toFixed(2)})`}>
            <path d={`M0 0V${-Math.max(Math.abs(reach), 0.05) * Math.sign(reach || 1)}`} stroke={ink} strokeWidth=".04" strokeLinecap="round" />
            <circle cy={-reach} r=".035" fill="var(--color-amber)" />
          </g>
          <circle cx={-BASE.y} cy={0.1 - BASE.x} r=".04" fill="var(--color-void)" stroke="var(--color-cyan)" strokeWidth=".016" />
        </svg>
      </div>
      <figcaption className="mt-1.5 flex justify-between gap-3 text-[12px] leading-4 text-faint">
        <span>Yandan ve üstten görünüş, ölçekli</span>
        <span className="inline-flex shrink-0 items-center gap-1.5">
          <span className="h-1 w-3.5 bg-amber/60" /> numune alma bölgesi
        </span>
      </figcaption>
    </figure>
  );
}
