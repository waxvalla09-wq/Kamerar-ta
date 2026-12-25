import { useEffect } from "react";
import { create } from "zustand";
import { SPEC } from "@/lib/spec";
import { send, useTelemetry } from "@/stores/telemetry";

/** Elle sürüş: klavye ve sanal kumanda kolu aynı komut döngüsünü kullanır. `cap`, canlı kipte operatörün seçtiği en yüksek hızdır (m/s). */
export const useDrive = create<{ v: number; w: number; keys: ReadonlySet<string>; cap: number }>(() => ({ v: 0, w: 0, keys: new Set(), cap: 0.2 }));

const KEY: Record<string, string> = { KeyW: "up", ArrowUp: "up", KeyS: "down", ArrowDown: "down", KeyA: "left", ArrowLeft: "left", KeyD: "right", ArrowRight: "right" };
let stick: [number, number] | null = null;
let timer = 0;

function tick() {
  const { keys, cap } = useDrive.getState();
  let v = (keys.has("up") ? 1 : 0) - (keys.has("down") ? 1 : 0);
  let w = (keys.has("left") ? 1 : 0) - (keys.has("right") ? 1 : 0);
  if (stick) [v, w] = stick;
  // Geri giderken direksiyon yönü araçtaki gibi terslenir
  if (v < 0 && !stick) w = -w;
  useDrive.setState({ v, w });
  const { mode, rover } = useTelemetry.getState();
  const { max_speed, max_yaw_rate } = SPEC.limits;
  const limit = mode === "live" ? cap : (rover?.velocity?.limit ?? max_speed);
  // Canlı kipte dönüş hızı da seçilen hızla azalır
  const turn = mode === "live" ? Math.min(0.3 + (0.7 * cap) / max_speed, 1) : 1;
  send({ type: "drive", v: v * limit, w: w * max_yaw_rate * turn * (v ? 0.7 : 1) });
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

/** Klavyeyle odaklanılmış kaydırıcı, seçenek ya da sekme ok tuşlarını kendisi kullanır, rover'a gitmez */
const adjusting = (e: KeyboardEvent) => e.code.startsWith("Arrow") && (e.target as HTMLElement).matches?.("input[type=range]:focus-visible,[role=radio]:focus-visible,[role=tab]:focus-visible");
const typing = (e: KeyboardEvent) => (e.target as HTMLElement).closest?.("input:not([type=range]):not([type=checkbox]),textarea,select,[contenteditable],.cm-editor,dialog[open]");

export function useKeyboardDrive(enabled = true) {
  useEffect(() => {
    if (!enabled) return;
    const down = (e: KeyboardEvent) => {
      const k = KEY[e.code];
      if (!k || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || typing(e) || adjusting(e)) return;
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
