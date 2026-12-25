import type { CameraControls } from "@react-three/drei";
import { Box, Boxes, Camera, Crosshair, Download, Eye, EyeOff, Layers, Play, Ruler, Rotate3d, Search, Upload, X } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import * as THREE from "three";
import { api } from "@/lib/api";
import { cx, fmt } from "@/lib/format";
import { PART, PARTS, SYSTEMS } from "@/lib/parts";
import { SPEC, TOTAL_MASS } from "@/lib/spec";
import { useLab, type ViewId } from "@/stores/lab";
import { useTelemetry } from "@/stores/telemetry";
import { armTip } from "@/three/rover/joints";
import type { RoverRig } from "@/three/rover/rig";
import { SENSOR_VIEWS } from "@/three/rover/sensors";
import { Studio } from "@/three/Studio";
import { Button, IconButton, Segmented, Slider, Switch } from "@/ui/controls";
import { Row } from "@/ui/readouts";
import { Plate, Tag, toast, useAction } from "@/ui/surface";
import { BenchRover, Dimensions, DIMENSIONS, focusPart, goView, useRigExport } from "./Bench";
import { download } from "@/lib/download";

type Tab = "part" | "motion" | "view";

export default function Lab() {
  const s = useLab();
  const controls = useRef<CameraControls>(null);
  const rig = useRef<RoverRig | null>(null);
  const [tab, setTab] = useState<Tab>("part");
  const [custom, setCustom] = useState<THREE.Object3D | null>(null);
  const [pointer, setPointer] = useState<[number, number]>([0, 0]);
  const onRig = useCallback((r: RoverRig) => {
    rig.current = r;
  }, []);
  const [params, setParams] = useSearchParams();
  const wanted = params.get("parca");
  useEffect(() => {
    if (!wanted) return;
    const p = PARTS.find((p) => p.id === wanted || p.base === wanted);
    if (p) useLab.setState({ selected: p.id });
    setParams({}, { replace: true });
  }, [wanted, setParams]);
  useEffect(() => () => useLab.setState({ hovered: null }), []);
  useEffect(() => {
    if (s.selected) setTab("part");
  }, [s.selected]);

  const view = (id: ViewId) => goView(controls.current, id, s.explode);
  const hovered = s.hovered ? PART.get(s.hovered) : null;

  return (
    <div className="relative flex h-full flex-col max-lg:h-auto">
      <div className="relative min-h-[56dvh] flex-1 overflow-hidden bg-[radial-gradient(ellipse_at_50%_38%,#111d2a_0%,#070c13_52%,#04070c_100%)] lg:absolute lg:inset-0" onPointerMove={(e) => hovered && setPointer([e.nativeEvent.offsetX, e.nativeEvent.offsetY])}>
        <Studio ref={controls} camera={[1.95, 1.4, 2.08]} target={[0, 0.43, 0]} canvas={{ onPointerMissed: () => useLab.setState({ selected: null }) }}>
          {custom ? <primitive object={custom} /> : <BenchRover onRig={onRig} />}
          {s.dims && !custom && <Dimensions />}
        </Studio>
        {hovered && hovered.id !== s.selected && (
          <div className="pointer-events-none absolute z-10 rounded-[4px] border border-ice/30 bg-void/90 px-2.5 py-1.5 text-[12.5px]" style={{ left: pointer[0] + 16, top: pointer[1] + 14 }}>
            <span className="font-medium text-ink">{hovered.name}</span>
          </div>
        )}
      </div>

      <div className="pointer-events-none relative z-10 grid gap-3 p-3 lg:absolute lg:inset-0 lg:grid-cols-[250px_minmax(0,1fr)_330px] lg:grid-rows-[auto_minmax(0,1fr)_auto] lg:p-4">
        <div className="pointer-events-auto lg:col-start-2 lg:row-start-1 lg:justify-self-center">
          <Segmented
            label="Hareket kaynağı"
            value={s.source}
            onChange={(source) => s.set({ source })}
            className="glass"
            options={[
              { value: "bench", label: "Tezgâh", hint: "Eklemleri yalnızca bu ekranda oynatır" },
              { value: "twin", label: "Dijital ikiz", hint: "Çalışan simülasyonun eklem durumunu gösterir" },
            ]}
          />
        </div>

        <PartList className="pointer-events-auto max-lg:max-h-[420px] lg:col-start-1 lg:row-span-3 lg:row-start-1" onFocus={(id) => focusPart(controls.current, rig.current, id)} />

        <Plate className="pointer-events-auto overflow-hidden lg:col-start-3 lg:row-span-3 lg:row-start-1" flush body="flex min-h-0 flex-col">
          <div role="tablist" className="flex shrink-0 border-b border-line px-1.5 pt-1.5">
            {([["part", "Parça"], ["motion", "Hareket"], ["view", "Görünüm"]] as const).map(([id, label]) => (
              <button key={id} role="tab" type="button" aria-selected={tab === id} onClick={() => setTab(id)} className={cx("relative h-9 flex-1 text-[13px] font-medium transition-colors", tab === id ? "text-ink" : "text-faint hover:text-soft")}>
                {label}
                <span className={cx("absolute inset-x-3 bottom-[-1px] h-0.5 bg-cyan transition-opacity", tab === id ? "opacity-100" : "opacity-0")} />
              </button>
            ))}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-3.5">
            {tab === "part" && <PartDetail onFocus={(id) => focusPart(controls.current, rig.current, id)} />}
            {tab === "motion" && <Motion />}
            {tab === "view" && <ViewTab rig={rig} custom={custom} setCustom={setCustom} />}
          </div>
        </Plate>

        <div className="glass pointer-events-auto flex flex-wrap items-center justify-center gap-x-4 gap-y-2 px-3 py-2 lg:col-start-2 lg:row-start-3 lg:justify-self-center">
          <div className="flex items-center gap-0.5">
            {([["persp", "Perspektif"], ["front", "Ön"], ["side", "Yan"], ["back", "Arka"], ["top", "Üst"]] as const).map(([id, label]) => (
              <Button key={id} size="sm" variant="quiet" onClick={() => view(id)}>
                {label}
              </Button>
            ))}
          </div>
          <div className="w-[180px]">
            <Slider label="Patlatılmış görünüm" min={0} max={1} step={0.01} value={s.explode} onChange={(explode) => s.set({ explode })} onCommit={(e) => goView(controls.current, "persp", e)} display={`%${fmt(s.explode * 100)}`} />
          </div>
          <div className="flex items-center gap-0.5">
            <IconButton label="Kabuğu saydamlaştır" active={s.shell} onClick={() => s.set({ shell: !s.shell })}>
              <Layers className="size-4" />
            </IconButton>
            <IconButton label="Ölçüleri göster" active={s.dims} onClick={() => s.set({ dims: !s.dims })}>
              <Ruler className="size-4" />
            </IconButton>
            <IconButton
              label="Görünümü sıfırla"
              onClick={() => {
                s.reset();
                view("persp");
              }}
            >
              <Rotate3d className="size-4" />
            </IconButton>
          </div>
        </div>
      </div>
    </div>
  );
}

function PartList({ className, onFocus }: { className?: string; onFocus: (id: string) => void }) {
  const { hidden, selected, toggleHidden, set } = useLab();
  const [q, setQ] = useState("");
  const list = useMemo(() => PARTS.filter((p) => p.name.toLocaleLowerCase("tr").includes(q.trim().toLocaleLowerCase("tr"))), [q]);
  const row = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    void row.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);
  return (
    <Plate title="Parçalar" meta={hidden.size ? `${PARTS.length - hidden.size} / ${PARTS.length}` : PARTS.length} className={cx("min-h-0", className)} body="flex min-h-0 flex-col !px-0 !pb-0" actions={hidden.size > 0 && <Button size="sm" variant="quiet" onClick={() => set({ hidden: new Set() })}>Hepsini göster</Button>}>
      <div className="relative mx-3.5 mb-2">
        <Search className="pointer-events-none absolute left-2.5 top-2 size-3.5 text-faint" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Parça ara" aria-label="Parça ara" className="h-8 w-full rounded-[4px] border border-line bg-void/60 pl-8 pr-2 text-[13px] placeholder:text-faint focus:border-cyan focus:outline-none" />
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto pb-3">
        {SYSTEMS.map((sys) => {
          const items = list.filter((p) => p.system === sys.id);
          if (!items.length) return null;
          const ids = items.map((p) => p.id);
          const off = ids.every((i) => hidden.has(i));
          return (
            <section key={sys.id} className="mt-2 first:mt-0">
              <header className="flex items-center justify-between pl-3.5 pr-2">
                <h3 className="text-[12px] font-medium text-faint">{sys.name}</h3>
                <IconButton label={off ? `${sys.name}: göster` : `${sys.name}: gizle`} small onClick={() => toggleHidden(ids, !off)}>
                  {off ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
                </IconButton>
              </header>
              {items.map((p) => {
                const isOff = hidden.has(p.id);
                const on = selected === p.id;
                return (
                  <div key={p.id} className={cx("group flex items-center pr-2", on ? "bg-cyan/[0.12]" : "hover:bg-white/[0.04]")}>
                    <button
                      ref={on ? row : undefined}
                      type="button"
                      onClick={() => set({ selected: on ? null : p.id })}
                      onDoubleClick={() => onFocus(p.id)}
                      onPointerEnter={() => set({ hovered: p.id })}
                      onPointerLeave={() => set({ hovered: null })}
                      className={cx("min-w-0 flex-1 truncate py-1 pl-3.5 text-left text-[13px] leading-5 focus-visible:outline-offset-[-2px]", on ? "font-medium text-cyan" : isOff ? "text-faint line-through decoration-faint/50" : "text-soft group-hover:text-ink")}
                    >
                      {p.name}
                    </button>
                    <IconButton label={isOff ? `${p.name}: göster` : `${p.name}: gizle`} small className={cx(!isOff && "opacity-0 focus-visible:opacity-100 group-hover:opacity-100")} onClick={() => toggleHidden([p.id])}>
                      {isOff ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
                    </IconButton>
                  </div>
                );
              })}
            </section>
          );
        })}
        {!list.length && <p className="px-3.5 py-4 text-[13px] text-faint">Bu adla eşleşen parça yok.</p>}
      </div>
    </Plate>
  );
}

function PartDetail({ onFocus }: { onFocus: (id: string) => void }) {
  const { selected, focusOnly, set, toggleHidden } = useLab();
  const p = selected ? PART.get(selected) : null;
  if (!p)
    return (
      <div className="space-y-4">
        <p className="text-[13px] leading-5 text-soft">Bir parçayı incelemek için modelde ya da listede üzerine tıklayın. Çift tıklama kamerayı parçaya yaklaştırır.</p>
        <div>
          <h3 className="mb-1 text-[13px] font-semibold text-ink">Araç özeti</h3>
          <Row label="Uzunluk">{fmt(DIMENSIONS.length * 1000)} mm</Row>
          <Row label="Genişlik">{fmt(DIMENSIONS.width * 1000)} mm</Row>
          <Row label="Yükseklik">{fmt(DIMENSIONS.height * 1000)} mm</Row>
          <Row label="Yerden yükseklik">{fmt(DIMENSIONS.clearance * 1000)} mm</Row>
          <Row label="İz genişliği">{fmt(DIMENSIONS.track * 1000)} mm</Row>
          <Row label="Dingil açıklığı">{fmt(DIMENSIONS.wheelbase * 1000)} mm</Row>
          <Row label="Kütle bütçesi">{fmt(TOTAL_MASS, 1)} kg</Row>
          <Row label="Azami hız">{fmt(SPEC.limits.max_speed, 1)} m/s</Row>
          <Row label="Azami eğim">{fmt(SPEC.limits.max_slope_deg)}°</Row>
        </div>
        <p className="text-[12px] leading-[18px] text-faint">Ölçüler tasarım değerleridir. Kütleler parça seçilmeden önceki bütçedir, tartım sonucu değildir.</p>
      </div>
    );
  return (
    <div>
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[12px] text-faint">{SYSTEMS.find((s) => s.id === p.system)?.name}</p>
          <h3 className="text-[18px] font-semibold leading-6 text-ink">{p.name}</h3>
        </div>
        <IconButton label="Seçimi kaldır" onClick={() => set({ selected: null })}>
          <X className="size-4" />
        </IconButton>
      </div>
      <p className="mt-2.5 text-[13px] leading-[21px] text-soft">{p.function}</p>
      <div className="mt-3.5 flex flex-wrap gap-1.5">
        <Button size="sm" icon={<Crosshair className="size-3.5" />} onClick={() => onFocus(p.id)}>
          Yaklaş
        </Button>
        <Button size="sm" icon={<Layers className="size-3.5" />} variant={focusOnly ? "amber" : "line"} onClick={() => set({ focusOnly: !focusOnly })}>
          {focusOnly ? "Diğerlerini geri getir" : "Yalnız bunu göster"}
        </Button>
        <Button size="sm" icon={<EyeOff className="size-3.5" />} onClick={() => { toggleHidden([p.id], true); set({ selected: null }); }}>
          Gizle
        </Button>
      </div>
      <h4 className="mb-1 mt-5 text-[13px] font-semibold text-ink">Teknik bilgiler</h4>
      {p.specs.map(([k, v]) => (
        <div key={k} className="grid grid-cols-[112px_1fr] gap-3 border-t border-line/70 py-1.5 text-[13px] leading-5 first-of-type:border-t-0">
          <span className="text-faint">{k}</span>
          <span className="text-ink">{v}</span>
        </div>
      ))}
      <h4 className="mb-1 mt-5 text-[13px] font-semibold text-ink">Montaj yeri</h4>
      <p className="text-[13px] leading-5 text-soft">{p.mount}</p>
      <div className="mt-5 flex flex-wrap gap-2 border-t border-line pt-3.5 text-[13px]">
        <Link to={`/malzeme?parca=${p.base}`} className="text-cyan hover:underline">
          Uygun ürünleri gör
        </Link>
        <span className="text-line-strong">·</span>
        <Link to={`/uretim?adim=${p.step}`} className="text-cyan hover:underline">
          Montaj adımına git
        </Link>
      </div>
    </div>
  );
}

const JOINTS = SPEC.arm.joints;

function Motion() {
  const s = useLab();
  const twin = s.source === "twin";
  const mode = useTelemetry((t) => t.mode);
  const live = useTelemetry((t) => t.rover);
  const poses = useQuery({ queryKey: ["poses"], queryFn: () => api.get<{ id: string; name: string; q: number[] }[]>("/api/rover/arm/poses"), staleTime: Infinity });
  const [send] = useAction((body: unknown) => api.post("/api/rover/arm", body));
  const [mast] = useAction((pan: number, tilt: number) => api.post("/api/rover/mast", { pan, tilt }));
  const [draft, setDraft] = useState<number[] | null>(null);
  const [cycling, setCycling] = useState(false);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => void (alive.current = false);
  }, []);

  const q = twin ? (draft ?? (live?.arm?.q.map((v) => v ?? 0) || JOINTS.map((j) => j.home))) : s.arm;
  const tip = armTip(q);
  const setJoint = (i: number, v: number) => {
    const next = q.map((x, k) => (k === i ? v : x));
    if (twin) setDraft(next);
    else s.set({ arm: next });
  };

  /** Hazır → numune → depo → katlı: mekanizmanın çalışma sırasını gösterir */
  const cycle = async () => {
    const by = Object.fromEntries((poses.data ?? []).map((p) => [p.id, p.q]));
    if (!by.ready) return;
    setCycling(true);
    const wait = (ms: number) => new Promise((r) => window.setTimeout(r, ms));
    const steps: [Partial<typeof s>, number][] = [
      [{ arm: by.ready, gripper: 50 }, 2600],
      [{ arm: by.sample }, 1200],
      [{ drilling: true }, 1800],
      [{ drilling: false, gripper: 14 }, 900],
      [{ arm: by.ready }, 1200],
      [{ arm: by.deposit }, 3400],
      [{ gripper: 40, samples: (s.samples % 6) + 1 }, 1100],
      [{ arm: by.home, gripper: 24 }, 2400],
    ];
    for (const [p, ms] of steps) {
      if (!alive.current) return;
      useLab.setState(p);
      await wait(ms);
    }
    setCycling(false);
  };

  return (
    <div className="space-y-5">
      {twin && (
        <p className="rounded-[4px] border border-line bg-void/40 p-2.5 text-[12.5px] leading-[18px] text-soft">
          {mode === "live" ? "Eklemler gerçek rover telemetrisinden okunuyor." : "Eklemler çalışan simülasyondan okunuyor. Kaydırıcıyı bıraktığınızda komut sunucuya gider."}
        </p>
      )}
      <section className="space-y-2.5">
        <h3 className="text-[13px] font-semibold text-ink">Tekerlekler ve süspansiyon</h3>
        {twin ? (
          <p className="text-[12.5px] leading-[18px] text-soft">
            Rover'ı <Link to="/simulasyon" className="text-cyan hover:underline">simülasyon sayfasından</Link> sürün. Tekerler ve kollar burada da hareket eder.
          </p>
        ) : (
          <>
            <Slider label="Teker hızı" min={-5} max={5} step={0.1} value={s.wheelSpeed} onChange={(wheelSpeed) => s.set({ wheelSpeed })} display={`${fmt(s.wheelSpeed * SPEC.wheel.radius, 2)} m/s`} />
            <Slider label="Süspansiyon hareketi" min={-1} max={1} step={0.01} value={s.suspension} onChange={(suspension) => s.set({ suspension })} display={`${fmt(s.suspension * 13.75, 1)}°`} hint="Rocker kolları zıt yönde döner, diferansiyel çubuğu bunu dengeler." />
            <div className="flex gap-1.5">
              <Button size="sm" onClick={() => s.set({ wheelSpeed: s.wheelSpeed ? 0 : 3 })}>{s.wheelSpeed ? "Tekerleri durdur" : "Tekerleri döndür"}</Button>
              <Button size="sm" variant="quiet" onClick={() => s.set({ suspension: 0 })}>Süspansiyonu düzelt</Button>
            </div>
          </>
        )}
      </section>

      <section className="space-y-2.5">
        <h3 className="text-[13px] font-semibold text-ink">Kamera başlığı</h3>
        <Slider label="Dönüş" min={SPEC.mast.pan.min} max={SPEC.mast.pan.max} value={twin ? Math.round(live?.mast?.pan ?? 0) : s.pan} onChange={(pan) => (twin ? void mast(pan, live?.mast?.tilt ?? 0) : s.set({ pan }))} display={`${fmt(twin ? live?.mast?.pan : s.pan)}°`} />
        <Slider label="Eğim" min={SPEC.mast.tilt.min} max={SPEC.mast.tilt.max} value={twin ? Math.round(live?.mast?.tilt ?? 0) : s.tilt} onChange={(tilt) => (twin ? void mast(live?.mast?.pan ?? 0, tilt) : s.set({ tilt }))} display={`${fmt(twin ? live?.mast?.tilt : s.tilt)}°`} />
      </section>

      <section className="space-y-2.5">
        <div className="flex items-center justify-between">
          <h3 className="text-[13px] font-semibold text-ink">Robotik kol</h3>
          {!twin && (
            <Button size="sm" variant="quiet" icon={<Play className="size-3.5" />} disabled={cycling || !poses.data} onClick={() => void cycle()}>
              {cycling ? "Döngü sürüyor" : "Numune döngüsü"}
            </Button>
          )}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {poses.data?.map((p) => (
            <Button
              key={p.id}
              size="sm"
              onClick={() => {
                if (twin) {
                  setDraft(null);
                  void send({ pose: p.id });
                } else s.set({ arm: p.q });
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
            onChange={(v) => setJoint(i, v)}
            onCommit={async (v) => {
              if (!twin) return;
              await send({ q: q.map((x, k) => (k === i ? v : x)) });
              setDraft(null);
            }}
            display={`${fmt(q[i])}°`}
          />
        ))}
        <Slider label="Tutucu açıklığı" min={SPEC.arm.gripper.min_mm} max={SPEC.arm.gripper.max_mm} value={Math.round(twin ? (live?.arm?.gripper ?? 0) : s.gripper)} onChange={(g) => (twin ? void send({ gripper: g }) : s.set({ gripper: g }))} display={`${fmt(twin ? live?.arm?.gripper : s.gripper)} mm`} />
        <div className="grid grid-cols-3 gap-2 rounded-[4px] border border-line bg-void/40 p-2.5">
          {(["Uç x", "Uç y", "Uç z"] as const).map((l, i) => (
            <div key={l}>
              <div className="label">{l}</div>
              <div className={cx("num text-[13px] font-medium", i === 2 && tip[2] < 0 ? "text-alert" : "text-ink")}>{fmt(tip[i] * 1000)} mm</div>
            </div>
          ))}
        </div>
        {tip[2] < 0 && <p className="text-[12.5px] text-alert">Uç nokta zemin seviyesinin altında.</p>}
      </section>
    </div>
  );
}

function ViewTab({ rig, custom, setCustom }: { rig: React.RefObject<RoverRig | null>; custom: THREE.Object3D | null; setCustom: (o: THREE.Object3D | null) => void }) {
  const s = useLab();
  const file = useRef<HTMLInputElement>(null);
  const exportGlb = useRigExport(rig);
  const [run, busy] = useAction(exportGlb, "Model GLB olarak kaydedildi.");
  const snapshot = () => {
    const c = document.querySelector<HTMLCanvasElement>("canvas[data-engine]");
    requestAnimationFrame(() => c?.toBlob((b) => b && download(b, "rover-goruntu.png")));
  };
  const load = async (f: File) => {
    const { GLTFLoader } = await import("three/examples/jsm/loaders/GLTFLoader.js");
    try {
      const g = await new GLTFLoader().parseAsync(await f.arrayBuffer(), "");
      const box = new THREE.Box3().setFromObject(g.scene);
      const size = box.getSize(new THREE.Vector3());
      const k = Math.max(size.x, size.y, size.z) > 5 || Math.max(size.x, size.y, size.z) < 0.2 ? 1 / Math.max(size.x, size.y, size.z) : 1;
      g.scene.scale.setScalar(k);
      const c = box.getCenter(new THREE.Vector3());
      g.scene.position.set(-c.x * k, -box.min.y * k, -c.z * k);
      setCustom(g.scene);
    } catch {
      toast("Dosya okunamadı. Geçerli bir GLB ya da gömülü GLTF seçin.", "critical");
    }
  };
  return (
    <div className="space-y-5">
      <section>
        <h3 className="mb-1.5 text-[13px] font-semibold text-ink">Sensör görüş alanları</h3>
        {SENSOR_VIEWS.map((v) => (
          <Switch
            key={v.id}
            checked={s.sensors.has(v.id)}
            onChange={() => s.toggleSensor(v.id)}
            label={
              <span className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-[2px]" style={{ background: v.color }} />
                {v.name}
              </span>
            }
            hint={v.note}
          />
        ))}
      </section>
      <section>
        <h3 className="mb-1.5 text-[13px] font-semibold text-ink">Model</h3>
        <Switch checked={s.shell} onChange={(shell) => s.set({ shell })} label="Kabuğu saydamlaştır" hint="Batarya ve elektronik bölmesi görünür." />
        <Switch checked={s.dims} onChange={(dims) => s.set({ dims })} label="Ana ölçüleri göster" />
      </section>
      <section className="space-y-2">
        <h3 className="text-[13px] font-semibold text-ink">Dışa aktar ve yükle</h3>
        <div className="flex flex-wrap gap-1.5">
          <Button size="sm" busy={busy} icon={<Download className="size-3.5" />} onClick={() => void run()}>
            GLB indir
          </Button>
          <Button size="sm" icon={<Camera className="size-3.5" />} onClick={snapshot}>
            Görüntü kaydet
          </Button>
          <Button size="sm" icon={<Upload className="size-3.5" />} onClick={() => file.current?.click()}>
            Kendi GLB modelim
          </Button>
          {custom && (
            <Button size="sm" variant="amber" icon={<Boxes className="size-3.5" />} onClick={() => setCustom(null)}>
              Rover modeline dön
            </Button>
          )}
        </div>
        <input ref={file} type="file" accept=".glb,.gltf" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) void load(f); e.target.value = ""; }} />
        <p className="text-[12px] leading-[18px] text-faint">Yüklenen dosya yalnızca bu tarayıcıda açılır, sunucuya gönderilmez.</p>
      </section>
      <section>
        <Tag tone="mute">
          <Box className="size-3" /> {fmt((rig.current?.triangles() ?? 0) / 1000)} bin üçgen, {PARTS.length} parça
        </Tag>
      </section>
    </div>
  );
}
