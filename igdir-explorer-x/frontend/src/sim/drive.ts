import { useEffect } from "react";
import { create } from "zustand";
import { SPEC } from "@/lib/spec";
import { send, useTelemetry } from "@/stores/telemetry";

/** Elle sürüş: klavye ve sanal kumanda kolu aynı komut döngüsünü kullanır. */
export const useDrive = create<{ v: number; w: number; keys: ReadonlySet<string> }>(() => ({ v: 0, w: 0, keys: new Set() }));

const KEY: Record<string, string> = { KeyW: "up", ArrowUp: "up", KeyS: "down", ArrowDown: "down", KeyA: "left", ArrowLeft: "left", KeyD: "right", ArrowRight: "right" };
let stick: [number, number] | null = null;
let timer = 0;

function tick() {
  const { keys } = useDrive.getState();
  let v = (keys.has("up") ? 1 : 0) - (keys.has("down") ? 1 : 0);
  let w = (keys.has("left") ? 1 : 0) - (keys.has("right") ? 1 : 0);
  if (stick) [v, w] = stick;
  // Geri giderken direksiyon yönü araçtaki gibi terslenir
  if (v < 0 && !stick) w = -w;
  useDrive.setState({ v, w });
  const limit = useTelemetry.getState().rover?.velocity?.limit ?? SPEC.limits.max_speed;
  send({ type: "drive", v: v * limit, w: w * SPEC.limits.max_yaw_rate * (v ? 0.7 : 1) });
  if (!v && !w) {
    window.clearInterval(timer);
    timer = 0;
  }
}
function wake() {
  tick();
  if (!timer && (stick || useDrive.getState().keys.size)) timer = window.setInterval(tick, 100);
}

export function setStick(p: [number, number] | null) {
  stick = p;
  wake();
}

export function stopDrive() {
  stick = null;
  useDrive.setState({ keys: new Set() });
  tick();
}

const typing = (e: KeyboardEvent) => (e.target as HTMLElement).closest?.("input:not([type=range]):not([type=checkbox]),textarea,select,[contenteditable],.cm-editor,dialog[open]");

export function useKeyboardDrive(enabled = true) {
  useEffect(() => {
    if (!enabled) return;
    const down = (e: KeyboardEvent) => {
      const k = KEY[e.code];
      if (!k || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || typing(e)) return;
      e.preventDefault();
      if (e.repeat) return;
      useDrive.setState((s) => ({ keys: new Set(s.keys).add(k) }));
      wake();
    };
    const up = (e: KeyboardEvent) => {
      const k = KEY[e.code];
      if (!k || !useDrive.getState().keys.has(k)) return;
      useDrive.setState((s) => {
        const keys = new Set(s.keys);
        keys.delete(k);
        return { keys };
      });
      tick();
    };
    // Sekme değişirse tuş bırakma olayı gelmez: güvenlik için hareket kesilir
    const halt = () => (useDrive.getState().keys.size || stick) && stopDrive();
    const hide = () => document.hidden && halt();
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    window.addEventListener("blur", halt);
    document.addEventListener("visibilitychange", hide);
    return () => {
      halt();
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      window.removeEventListener("blur", halt);
      document.removeEventListener("visibilitychange", hide);
    };
  }, [enabled]);
}
