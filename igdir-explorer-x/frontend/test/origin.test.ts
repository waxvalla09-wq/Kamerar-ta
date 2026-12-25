import { describe, expect, test } from "vitest";
import { originOf, recordOrigin } from "@/lib/origin";
import type { LiveSource, Mode } from "@/lib/types";
import type { SocketStatus } from "@/stores/telemetry";

const all = (["open", "connecting", "lost"] as SocketStatus[]).flatMap((socket) =>
  [true, false].flatMap((ready) => (["demo", "live"] as Mode[]).flatMap((mode) => [true, false].flatMap((connected) => ([null, "donanim", "sanal", "gazebo"] as (LiveSource | null)[]).map((source) => ({ socket, ready, mode, connected, source }))))),
);

describe("verinin kaynağı", () => {
  test("yalnız canlı kipte, köprü bağlıyken ve rover donanım dediğinde gerçek görünür", () => {
    const real = all.filter((s) => originOf(s).look === "real");
    expect(real).toEqual([{ socket: "open", ready: true, mode: "live", connected: true, source: "donanim" }]);
  });
  test("demo kipi rover'ın bildirdiği kaynaktan etkilenmez", () => {
    for (const source of [null, "donanim", "sanal", "gazebo"] as const) expect(originOf({ socket: "open", ready: true, mode: "demo", connected: true, source }).title).toBe("DEMO / SIMULATION");
  });
  test("sanal kart ve Gazebo simülasyon olarak işaretlenir", () => {
    for (const source of ["sanal", "gazebo"] as const) {
      const o = originOf({ socket: "open", ready: true, mode: "live", connected: true, source });
      expect([o.look, o.stamp.startsWith("SİMÜLASYON")]).toEqual(["sim", true]);
    }
  });
  test("kaynağını bildirmeyen rover gerçek sayılmaz", () => {
    expect(originOf({ socket: "open", ready: true, mode: "live", connected: true, source: null }).id).toBe("unknown");
    expect(recordOrigin({ mode: "live", world: {} }).id).toBe("unknown");
  });
  test("görev kaydı", () => {
    expect(recordOrigin({ mode: "demo", world: { source: "donanim" } }).id).toBe("demo");
    expect(recordOrigin({ mode: "live", world: { source: "donanim" } }).id).toBe("real");
    expect(recordOrigin({ mode: "live", world: { source: "gazebo" } }).look).toBe("sim");
  });
});
