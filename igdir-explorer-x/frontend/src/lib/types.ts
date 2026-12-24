/** Backend ile ortak veri tipleri. Canlı kipte gelmeyen her alan null olur. */

export type Mode = "demo" | "live";
export type Level = "info" | "success" | "warning" | "critical";
export type N = number | null;

export interface Alert {
  level: "warning" | "critical";
  code: string;
  text: string;
}

export interface RoverState {
  t: number;
  mode: string;
  estop: boolean | null;
  night: boolean | null;
  safety: boolean | null;
  pose: { x: number; y: number; z: number; yaw: number; pitch: number; roll: number } | null;
  suspension: { rocker: [number, number]; bogie: [number, number] } | null;
  wheels: { angle: N[]; rate: N[]; temp: N[]; current: N[]; slip: N } | null;
  velocity: { v: N; w: N; limit: N } | null;
  odometer: N;
  battery: { soc: N; voltage: N; current: N; power: N; temp: N; used_wh: N; remaining_wh: N } | null;
  computer: { cpu: N; ram: N; temp: N } | null;
  devices: Record<"camera" | "lidar" | "imu" | "gnss" | "arm", "ok" | "none">;
  comms: { rssi: number; quality: number; los: boolean; latency_ms: number; loss: number; range_m: number } | null;
  gnss: { lat: N; lon: N; alt: N; sats: N } | null;
  arm: { q: N[]; gripper: N; tip: [number, number, number] | null; busy: boolean | null; drilling: boolean | null; step: string | null } | null;
  mast: { pan: N; tilt: N; auto: boolean | null } | null;
  obstacle: { distance: N; bearing: N; level: "clear" | "slow" | "stop" } | null;
  terrain: { type: number; slope: number; hazard: string | null } | null;
  nav: { goal: [number, number] | null; remaining: N } | null;
  explored: N;
  mission: MissionSummary | null;
  alerts: Alert[];
}

export interface MissionSummary {
  id: string;
  name: string;
  strategy: string;
  strategy_name: string;
  profile: string;
  status: "active" | "paused" | "completed" | "aborted" | "failed";
  phase: "evaluate" | "navigate" | "align" | "sample" | "return";
  phase_name?: string;
  target: string | null;
  elapsed: number;
  time_limit: number;
  energy_used: number;
  energy_budget: number;
  distance: number;
  samples: { id: string; kind: string; name: string; value: number; t: number; x: number; y: number }[];
  incidents: { t: number; text: string; x: number; y: number }[];
  success: { science: number; home: number; safety: number; total: number };
  returned: boolean;
  decision_count: number;
  end_reason: string | null;
}

export interface MissionRecord {
  id: string;
  created_at: number;
  name: string;
  strategy: string;
  status: MissionSummary["status"];
  mode: Mode;
  world: WorldParams;
  summary: MissionSummary;
}

export interface MissionDetail extends MissionRecord {
  detail: { config: Record<string, unknown>; decisions: Decision[]; log: LogEvent[]; track: [number, number][]; expected_value: number | null };
}

export interface LogEvent {
  seq?: number;
  t: number;
  level: Level;
  source: string;
  text: string;
}

export interface RouteSummary {
  length: number;
  energy_wh: number;
  time_s: number;
  risk: number;
  unknown: number;
  max_slope: number;
  style: string;
}

export type CriterionId = "science" | "info" | "risk" | "energy" | "time" | "memory";

export interface Candidate {
  id: string;
  kind: string;
  name: string;
  x: number;
  y: number;
  belief: { mean: number; sigma: number; observed: boolean };
  score: number;
  p_best: number;
  horizon: number;
  verdict: string;
  rejected: string | null;
  status: "selected" | "eligible" | "rejected";
  plan: string[];
  failures: number;
  need: { energy_wh: number; time_s: number } | null;
  criteria: Record<CriterionId, { norm: number; points: number; max: number; text: string }>;
  route: (RouteSummary & { points: [number, number][] }) | null;
}

export interface Decision {
  seq?: number;
  t?: number;
  strategy?: string;
  trigger: string;
  profile: string;
  weights: Record<CriterionId, number>;
  horizon_weight: number;
  constraints: { energy_wh: number; time_s: number; reserve: number; risk_max: number; return_wh: number | null };
  position: [number, number];
  candidates: Candidate[];
  selected: string | null;
  kept_current: boolean;
  route: [number, number][] | null;
  route_summary: (RouteSummary & { name?: string }) | null;
  alternatives: (RouteSummary & { name: string; chosen: boolean; points: [number, number][] })[];
  return_route: (RouteSummary & { points: [number, number][] }) | null;
  plan: string[];
  confidence: number | null;
  explanation: string[];
  counterfactual: { criterion: CriterionId; name: string; from: number; to: number; target: string }[];
  memory_size: number;
  elapsed_ms: number;
}

export interface WorldParams {
  seed: number;
  size: number;
  relief: number;
  craters: number;
  rock_density: number;
  sand: number;
  samples: number;
  hazards: number;
  gravity: "earth" | "mars";
}

interface Quant {
  min: number;
  scale: number;
  data: string;
}

export interface Hazard {
  id: string;
  kind: string;
  name: string;
  x: number;
  y: number;
  r: number;
  severity: number;
  known_from_orbit: boolean;
}

export interface SampleSite {
  id: string;
  kind: string;
  name: string;
  x: number;
  y: number;
  context: string;
}

export interface WorldPayload {
  rev: number;
  params: WorldParams;
  size: number;
  nodes: number;
  res: number;
  cell: number;
  cells: number;
  gravity: number;
  base: { x: number; y: number; yaw: number };
  height: Quant;
  types: string;
  outer: { nodes: number; axis: number[]; height: Quant };
  /** [x, y, yarıçap, yükseklik, yön, biçim, ton] */
  rocks: [number, number, number, number, number, number, number][];
  craters: { x: number; y: number; r: number; depth: number; rim: number }[];
  hazards: Hazard[];
  samples: SampleSite[];
}

export interface MapState {
  explored: Uint8Array;
  rocks: Uint8Array;
  hazards: Set<string>;
  targets: Record<string, { status: "open" | "sampled" | "failed"; measured: number | null; observed: boolean; failures: number }>;
}
