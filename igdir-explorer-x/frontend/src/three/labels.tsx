import { useFrame, useThree } from "@react-three/fiber";
import { createContext, type ReactNode, useCallback, useContext, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import * as THREE from "three";
import { cx } from "@/lib/format";

/**
 * 3B noktalara bağlı HTML etiketleri. Etiketler tuvalin içindeki bileşenlerden gelir ama sayfanın kendi React ağacında çizilir.
 * Her etikete ayrı React kökü açan hazır bileşen, görünüm değişirken kökleri çizim sırasında söküp hata veriyordu.
 */
interface Slot {
  node: ReactNode;
  center: boolean;
  pointer: boolean;
  el: HTMLDivElement | null;
}

export class LabelStore {
  ids: number[] = [];
  host: HTMLElement | null = null;
  slots = new Map<number, Slot>();
  private subs = new Set<() => void>();

  subscribe = (f: () => void) => {
    this.subs.add(f);
    return () => void this.subs.delete(f);
  };
  put(id: number, s: Omit<Slot, "el">) {
    const old = this.slots.get(id);
    this.slots.set(id, { ...s, el: old?.el ?? null });
    if (!old) this.ids = [...this.ids, id];
    this.emit();
  }
  drop(id: number) {
    if (!this.slots.delete(id)) return;
    this.ids = this.ids.filter((q) => q !== id);
    this.emit();
  }
  private emit() {
    this.subs.forEach((f) => f());
  }
}

export const useLabels = () => useState(() => new LabelStore())[0];
export const LabelContext = createContext<LabelStore | null>(null);

/** Tuvalin yanına konur, etiketleri tuvalin kutusuna yerleştirir */
export function LabelLayer({ store }: { store: LabelStore }) {
  const ids = useSyncExternalStore(store.subscribe, () => store.ids);
  if (!store.host || !ids.length) return null;
  return createPortal(
    <div className="pointer-events-none absolute inset-0 isolate z-0 overflow-hidden">
      {ids.map((id) => (
        <Item key={id} store={store} id={id} />
      ))}
    </div>,
    store.host,
  );
}

function Item({ store, id }: { store: LabelStore; id: number }) {
  const s = useSyncExternalStore(
    store.subscribe,
    useCallback(() => store.slots.get(id), [store, id]),
  );
  const ref = useCallback(
    (el: HTMLDivElement | null) => {
      const slot = store.slots.get(id);
      if (slot) slot.el = el;
    },
    [store, id],
  );
  if (!s) return null;
  return (
    <div ref={ref} className="invisible absolute left-0 top-0 will-change-transform">
      <div className={cx("absolute", s.center && "-translate-x-1/2 -translate-y-1/2", s.pointer && "pointer-events-auto")}>{s.node}</div>
    </div>
  );
}

let count = 0;
const at = new THREE.Vector3();

export function Label({ children, position, center = false, pointer = false }: { children: ReactNode; position?: [number, number, number]; center?: boolean; pointer?: boolean }) {
  const store = useContext(LabelContext);
  const [id] = useState(() => ++count);
  const group = useRef<THREE.Group>(null);
  const last = useRef("");
  const canvas = useThree((s) => s.gl.domElement);
  const connected = useThree((s) => s.events.connected as HTMLElement | undefined);
  useLayoutEffect(() => {
    if (!store) return;
    store.host = connected ?? canvas.parentElement;
    store.put(id, { node: children, center, pointer });
  }, [store, id, children, center, pointer, connected, canvas]);
  useLayoutEffect(() => () => store?.drop(id), [store, id]);

  useFrame(({ camera, size }) => {
    const el = store?.slots.get(id)?.el;
    if (!el || !group.current) return;
    group.current.updateWorldMatrix(true, false);
    at.setFromMatrixPosition(group.current.matrixWorld);
    const d = at.distanceTo(camera.position);
    at.project(camera);
    // Kameranın arkasında kalan noktanın izdüşümü 1'in ötesine düşer
    const text = at.z > 1 ? "" : `translate3d(${((at.x + 1) * size.width) / 2}px, ${((1 - at.y) * size.height) / 2}px, 0)`;
    if (text === last.current && el.style.visibility) return;
    last.current = text;
    el.style.visibility = text ? "visible" : "hidden";
    el.style.transform = text;
    el.style.zIndex = String(Math.max(1, 9999 - Math.round(d * 10)));
  });
  return <group ref={group} position={position} />;
}
