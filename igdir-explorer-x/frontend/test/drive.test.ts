import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { SPEC } from "@/lib/spec";
import { setStick, stopDrive, useDrive } from "@/sim/drive";
import { useTelemetry } from "@/stores/telemetry";

const sent = vi.hoisted(() => [] as { type: string; v: number; w: number }[]);
vi.mock("@/stores/telemetry", async (load) => ({ ...(await load<object>()), send: (m: (typeof sent)[0]) => sent.push(m) }));

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("window", globalThis);
  sent.length = 0;
});
afterEach(() => {
  stopDrive();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("elle sürüş", () => {
  test("basılıyken saniyede on komut gider, bırakınca son komut durmaktır", () => {
    setStick([1, 0]);
    vi.advanceTimersByTime(1000);
    expect(sent.length).toBe(11);
    setStick(null);
    expect(sent.at(-1)).toMatchObject({ type: "drive", v: 0, w: 0 });
    const n = sent.length;
    vi.advanceTimersByTime(5000);
    expect(sent.length, "durduktan sonra komut gitmez").toBe(n);
  });
  test("canlı kipte operatörün seçtiği hız aşılmaz", () => {
    useTelemetry.setState({ mode: "live" });
    useDrive.setState({ cap: 0.15 });
    setStick([1, 1]);
    expect(sent[0].v).toBeCloseTo(0.15);
    expect(sent[0].w).toBeLessThan(SPEC.limits.max_yaw_rate * 0.7);
    useTelemetry.setState({ mode: "demo" });
  });
  test("geri giderken direksiyon araçtaki gibi terslenir", () => {
    useDrive.setState({ keys: new Set(["down", "left"]) });
    setStick(null);
    expect(sent.at(-1)!.v).toBeLessThan(0);
    expect(sent.at(-1)!.w).toBeLessThan(0);
  });
});
