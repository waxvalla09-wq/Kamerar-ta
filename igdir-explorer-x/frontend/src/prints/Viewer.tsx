import { useQuery } from "@tanstack/react-query";
import type { CameraControls } from "@react-three/drei";
import { type ThreeEvent, useThree } from "@react-three/fiber";
import { type RefObject, useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";
import { api } from "@/lib/api";
import { cx } from "@/lib/format";
import { Waiting } from "@/three/reveal";
import { Studio } from "@/three/Studio";
import { Segmented, Switch } from "@/ui/controls";
import { LoadError } from "@/ui/surface";
import { type PrintEntry, type PrintPiece, type PrintsState, sizeText } from "./data";

const MM = 0.001;
/** Basılan parçalar rover ekseninde (z yukarı) gelir */
const UP = -Math.PI / 2;
const TINT: Record<string, string> = { PETG: "#cfdbe3", "TPU 95A": "#39434d" };

const paint = (color: string, extra: THREE.MeshStandardMaterialParameters = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.62, metalness: 0.02, flatShading: true, ...extra });
const ghost = (color: string, opacity: number) => paint(color, { transparent: true, opacity, depthWrite: false });

/** Kadraj: verilen kutu alana sığacak uzaklığa çekilir */
function Fit({ box, dir, controls, nonce }: { box: THREE.Box3 | null; dir: [number, number, number]; controls: RefObject<CameraControls | null>; nonce: string }) {
  const ready = useThree((s) => s.controls);
  const aspect = useThree((s) => s.size.width / Math.max(s.size.height, 1));
  const shape = Math.round(aspect * 12);
  useEffect(() => {
    if (!ready || !box) return;
    const c = box.getCenter(new THREE.Vector3());
    const r = box.getSize(new THREE.Vector3()).length() / 2;
    const tan = Math.tan(THREE.MathUtils.degToRad(16));
    const eye = new THREE.Vector3(...dir).normalize().multiplyScalar((r / tan / Math.min(1, aspect)) * 1.02).add(c);
    void controls.current?.setLookAt(eye.x, eye.y, eye.z, c.x, c.y, c.z, false);
  }, [ready, box, shape, nonce]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

/** 220 x 220 mm yazıcı tablası, 10 mm ızgara */
function Bed({ size }: { size: number }) {
  const lines = useMemo(() => {
    const h = size / 2;
    const thin: number[] = [];
    const bold: number[] = [];
    for (let i = -h; i <= h + 0.1; i += 10) (Math.round(i + h) % 50 === 0 || Math.abs(i) === h ? bold : thin).push(i, 0, -h, i, 0, h, -h, 0, i, h, 0, i);
    return [thin, bold].map((p) => new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(p.map((v) => v * MM), 3)));
  }, [size]);
  return (
    <group position-y={-0.0004}>
      <mesh rotation-x={UP} position-y={-0.0016} receiveShadow>
        <planeGeometry args={[size * MM, size * MM]} />
        <meshStandardMaterial color="#0c151e" roughness={0.85} metalness={0.1} />
      </mesh>
      {lines.map((g, i) => (
        <lineSegments key={i} geometry={g}>
          <lineBasicMaterial color={i ? "#3f7f8f" : "#24404f"} transparent opacity={i ? 0.75 : 0.6} />
        </lineSegments>
      ))}
    </group>
  );
}

const PLAIN = { PETG: paint(TINT.PETG), "TPU 95A": paint("#4a5662", { roughness: 0.9 }) } as Record<string, THREE.Material>;
const EDGE = new THREE.LineBasicMaterial({ color: "#0c1822", transparent: true, opacity: 0.55 });

function OnBed({ data, material, bed, controls, nonce }: { data: ArrayBuffer; material: string; bed: number; controls: RefObject<CameraControls | null>; nonce: string }) {
  const [body, edges, box] = useMemo(() => {
    const g = new STLLoader().parse(data);
    g.scale(MM, MM, MM);
    g.rotateX(UP);
    g.computeBoundingBox();
    // Küçük parça da tablanın üstünde görünsün diye kadraj en az 60 mm'dir
    const b = g.boundingBox!.clone().expandByVector(new THREE.Vector3(0.004, 0, 0.004));
    const s = b.getSize(new THREE.Vector3());
    b.expandByVector(new THREE.Vector3(Math.max(0, 0.06 - s.x) / 2, 0, Math.max(0, 0.06 - s.z) / 2));
    return [g, new THREE.EdgesGeometry(g, 24), b] as const;
  }, [data]);
  useEffect(() => () => (body.dispose(), edges.dispose()), [body, edges]);
  return (
    <>
      <mesh geometry={body} material={PLAIN[material]} castShadow receiveShadow />
      <lineSegments geometry={edges} material={EDGE} />
      <Bed size={bed} />
      <Fit box={box} dir={[0.75, 0.72, 1]} controls={controls} nonce={nonce} />
    </>
  );
}

interface Tag {
  entry?: string;
  piece?: string;
  name: string;
  material?: string;
}

function Assembled({ data, entry, piece, faded, goods, onHover, onPick, controls, nonce }: { data: ArrayBuffer; entry: string; piece: string; faded: boolean; goods: boolean; onHover: (name: string | null) => void; onPick: (entry: string, piece: string) => void; controls: RefObject<CameraControls | null>; nonce: string }) {
  const [root, setRoot] = useState<THREE.Group | null>(null);
  const [box, setBox] = useState<THREE.Box3 | null>(null);
  const down = useRef<[number, number] | null>(null);
  useEffect(() => {
    let live = true;
    void new GLTFLoader().parseAsync(data, "").then((g) => {
      if (!live) return;
      g.scene.updateMatrixWorld(true);
      setRoot(g.scene);
    });
    return () => void (live = false);
  }, [data]);
  const skin = useMemo(
    () => ({
      PETG: paint(TINT.PETG), "TPU 95A": paint(TINT["TPU 95A"], { roughness: 0.9 }), goods: paint("#5b6b79", { roughness: 0.45, metalness: 0.45 }),
      on: paint("#3fe0cf", { emissive: new THREE.Color("#0b5f58") }), dim: ghost("#8fa6b6", 0.13), dimGoods: ghost("#5b7386", 0.07),
    }),
    [],
  );
  useEffect(() => {
    if (!root) return;
    const own = new THREE.Box3();
    root.traverse((o) => {
      if (!(o instanceof THREE.Mesh)) return;
      const t = o.userData as Tag;
      const on = t.entry === entry && t.piece === piece;
      const bought = !t.entry;
      o.visible = goods || !bought;
      o.material = on ? skin.on : faded ? (bought ? skin.dimGoods : skin.dim) : bought ? skin.goods : skin[t.material as "PETG"];
      o.castShadow = o.receiveShadow = !faded || on;
      o.renderOrder = on ? 0 : 1;
      if (on) own.expandByObject(o);
    });
    setBox((old) => old ?? new THREE.Box3().setFromObject(root));
    if (import.meta.env.DEV) Object.assign(window, { __parca: own });
  }, [root, entry, piece, faded, goods, skin]);
  const tag = (e: ThreeEvent<PointerEvent | MouseEvent>) => e.object.userData as Tag;
  if (!root) return null;
  return (
    <>
      <primitive
        object={root}
        onPointerMove={(e: ThreeEvent<PointerEvent>) => (e.stopPropagation(), onHover(tag(e).name))}
        onPointerOut={() => onHover(null)}
        onPointerDown={(e: ThreeEvent<PointerEvent>) => (down.current = [e.clientX, e.clientY])}
        onClick={(e: ThreeEvent<MouseEvent>) => {
          const [x, y] = down.current ?? [e.clientX, e.clientY];
          if (Math.hypot(e.clientX - x, e.clientY - y) > 5) return;
          // Soluk çizilen parçaların arkasındaki seçili parça tıklamayı onlara bırakır
          const t = tag(e);
          if (t.entry && t.piece) (e.stopPropagation(), onPick(t.entry, t.piece));
        }}
      />
      <Fit box={box} dir={[1, 0.62, 1.05]} controls={controls} nonce={nonce} />
    </>
  );
}

export function Viewer({ state, entry, piece, view, onView, onPick, className }: { state: PrintsState; entry: PrintEntry; piece: PrintPiece; view: "tabla" | "montaj"; onView: (v: "tabla" | "montaj") => void; onPick: (entry: string, piece: string) => void; className?: string }) {
  const controls = useRef<CameraControls>(null);
  const [faded, setFaded] = useState(true);
  const [goods, setGoods] = useState(true);
  const [hover, setHover] = useState<string | null>(null);
  const whole = view === "montaj";
  const read = (path: string) => async () => (await api.blob(path)).arrayBuffer();
  const stl = useQuery({ queryKey: ["stl", entry.id, piece.id, state.revision], queryFn: read(`/api/prints/${entry.id}/${piece.id}.stl`), enabled: !whole && !piece.problem, staleTime: Infinity, gcTime: 120_000 });
  const glb = useQuery({ queryKey: ["montaj", state.revision], queryFn: read("/api/prints/montaj.glb"), enabled: whole, staleTime: Infinity, gcTime: 120_000 });
  const got = whole ? glb : stl;
  useEffect(() => setHover(null), [view]);

  return (
    <section aria-label="3B görünüm" className={cx("relative overflow-hidden rounded-[6px] border border-line bg-[radial-gradient(90%_70%_at_50%_42%,#142230,#070c14_72%)]", className)}>
      <Studio ref={controls} floor={whole} camera={whole ? [1.35, 0.95, 1.5] : [0.3, 0.3, 0.4]} target={whole ? [0, 0.36, 0] : [0, 0.03, 0]} key={view}>
        {whole
          ? glb.data && <Assembled data={glb.data} {...{ faded, goods, onPick, controls }} entry={entry.id} piece={piece.id} onHover={setHover} nonce={view} />
          : stl.data && <OnBed data={stl.data} material={entry.material} bed={state.bed_mm} controls={controls} nonce={`${entry.id}/${piece.id}`} />}
      </Studio>
      {got.isLoading && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center">
          <Waiting>{whole ? "Montaj kuruluyor" : "Parça üretiliyor"}</Waiting>
        </div>
      )}
      {got.error && (
        <div className="absolute inset-x-4 top-16">
          <LoadError error={got.error} retry={() => void got.refetch()} />
        </div>
      )}
      <div className="pointer-events-none absolute inset-x-3 top-3 flex flex-wrap items-start justify-between gap-2">
        <Segmented label="Görünüm" className="pointer-events-auto !bg-void/85" value={view} onChange={onView} options={[{ value: "tabla", label: "Tablada" }, { value: "montaj", label: "Montajda" }]} />
        <p className="max-w-[44ch] rounded-[4px] bg-void/75 px-2 py-1 text-right text-[12.5px] leading-[18px] text-soft">
          {whole ? (hover ?? "Seçili parça turkuazdır. Başka bir parçaya tıklayıp seçebilirsiniz.") : <><span className="font-medium text-ink">{sizeText(piece.size)}</span>, basılacak yönde</>}
        </p>
      </div>
      {whole && (
        <div className="absolute bottom-3 left-3 w-[232px] rounded-[5px] border border-line bg-void/85 px-3 py-1.5">
          <Switch checked={faded} onChange={setFaded} label="Öteki parçaları soldur" />
          <Switch checked={goods} onChange={setGoods} label="Satın alınan ürünler" />
        </div>
      )}
    </section>
  );
}
