import * as THREE from "three";
import { acceleratedRaycast, MeshBVH } from "three-mesh-bvh";
import { G, LINKS, PIVOT_Z, WHEELS } from "@/lib/spec";
import { CLAW, DRILL, EYE_Y, EYE_Z, geometry, type GeoName, HGA_ELEV, HGA_Z, type Hub, hubAt, jointAt, TUBE_R } from "./geometry";
import { highlight, materials, xray } from "./materials";

export interface Joints {
  pose: { x: number; y: number; z: number; yaw: number; pitch: number; roll: number };
  rocker: [number, number];
  bogie: [number, number];
  wheels: number[];
  /** derece */
  pan: number;
  tilt: number;
  arm: number[];
  /** mm açıklık */
  gripper: number;
  drilling: boolean;
  carousel: number;
  samples: number;
  hga: [number, number];
}

export const REST: Joints = {
  pose: { x: 0, y: 0, z: 0, yaw: 0, pitch: 0, roll: 0 },
  rocker: [0, 0],
  bogie: [0, 0],
  wheels: [0, 0, 0, 0, 0, 0],
  pan: 0,
  tilt: 0,
  arm: [0, 140, -140, -45, 0],
  gripper: 24,
  drilling: false,
  carousel: 0,
  samples: 0,
  hga: [Math.PI, 0.7],
};

const D = Math.PI / 180;
type V = [number, number, number];

interface Slot {
  part: string;
  group: THREE.Group;
  offset: THREE.Vector3;
  /** Patlatılmış görünümde açılma sırası (0-1): dıştaki parça önce açılır */
  order: number;
}

/** Rover'ın eklemli üç boyutlu modeli. Aynı sınıf laboratuvarda, dijital ikizde ve kamera görüntülerinde kullanılır. Kurulmadan önce `printed()` beklenir. */
export class RoverRig {
  readonly root = new THREE.Group();
  readonly body = new THREE.Group();
  readonly parts = new Map<string, THREE.Mesh[]>();
  /** Kamera ve sensörlerin bakış eksenleri: yerel +x ileri */
  readonly eyes: Record<"mast" | "front" | "arm" | "lidar", THREE.Object3D>;
  private overlays = new Map<string, THREE.Mesh[]>();
  private slots: Slot[] = [];
  private pose = new THREE.Group();
  private j: Record<string, THREE.Group> = {};
  private wheels: THREE.Group[] = [];
  private fills: THREE.Object3D[] = [];
  private spin = 0;
  private euler = new THREE.Euler(0, 0, 0, "ZYX");
  private view = { hidden: new Set<string>(), selected: null as string | null, hovered: null as string | null, ghost: new Set<string>(), focus: new Set<string>() };

  constructor({ shadows = true, pickable = false, detail = 1 } = {}) {
    this.root.rotation.x = -Math.PI / 2; // ROS (z yukarı) → three.js (y yukarı)
    this.root.add(this.pose);
    this.body.position.z = -PIVOT_Z;
    this.pose.add(this.body);

    const put = (parent: THREE.Object3D, part: string, geo: GeoName | GeoName[], offset: V = [0, 0, 0], order = 0, pos: V = [0, 0, 0]) => {
      const g = new THREE.Group();
      g.position.set(...pos);
      parent.add(g);
      if (offset.some(Boolean)) {
        const inner = new THREE.Group();
        g.add(inner);
        this.slots.push({ part, group: inner, offset: new THREE.Vector3(...offset), order });
        this.fill(inner, part, geo, shadows, pickable, detail);
        return inner;
      }
      this.fill(g, part, geo, shadows, pickable, detail);
      return g;
    };
    /** pos: üst eklemin eksenine göre */
    const joint = (parent: THREE.Object3D, name: string, pos: V) => {
      const g = new THREE.Group();
      g.position.set(...pos);
      parent.add(g);
      this.j[name] = g;
      return g;
    };
    const eye = (parent: THREE.Object3D, pos: V, ry = 0) => {
      const o = new THREE.Object3D();
      o.position.set(...pos);
      o.rotation.y = ry;
      parent.add(o);
      return o;
    };
    const b = this.body;

    put(b, "sasi", "chassis");
    put(b, "govde", "panelL", [0, 0.3, 0], 0.1);
    put(b, "govde", "panelR", [0, -0.3, 0], 0.1);
    const front = put(b, "govde", "frontPanel", [0.2, 0, 0], 0.1);
    const rear = put(b, "govde", "rearPanel", [-0.2, 0, 0], 0.1);
    const cam = put(front, "on_kamera", "frontCamera", [0.09, 0, 0.02], 0.35);
    put(front, "aydinlatma", "lights", [0.09, 0, 0], 0.35);
    put(front, "ultrasonik", "sonarFront", [0.09, 0, -0.03], 0.35);
    put(rear, "ultrasonik", "sonarRear", [-0.09, 0, 0], 0.35);

    put(b, "batarya", "battery", [-0.03, 0, 0.055], 0.5);
    put(b, "guc_dagitim", "power", [-0.02, 0, 0.125], 0.5);
    put(b, "ana_bilgisayar", "computer", [0.03, 0.02, 0.15], 0.5);
    put(b, "motor_kontrol", "controllers", [0, 0.03, 0.095], 0.5);
    put(b, "motor_suruculer", "drivers", [0.02, -0.03, 0.085], 0.5);
    put(b, "imu", "imu", [0, 0, 0.06], 0.5);

    // Süspansiyon
    for (const [k, s] of [["L", 1], ["R", -1]] as const) {
      const side = s > 0 ? "sol" : "sag";
      const rj = joint(b, `rocker${k}`, [0, 0, PIVOT_Z]);
      const r = put(rj, `rocker_${side}`, `rocker${k}`, [0, s * 0.42, 0], 0);
      const bj = joint(r, `bogie${k}`, [G.bogie_pivot.x, 0, G.bogie_pivot.z - PIVOT_Z]);
      const bg = put(bj, `bogie_${side}`, `bogie${k}`, [0, s * 0.13, -0.02], 0.25);
      WHEELS.filter((w) => w.side === s).forEach((w) => {
        const hub: Hub = w.x > 0.1 ? "front" : w.x < -0.1 ? "rear" : "middle";
        const isFront = hub === "front";
        const [x, y, z] = hubAt(hub, s);
        const m = put(isFront ? r : bg, `motor_${w.id}`, `motor${({ front: "Front", middle: "Middle", rear: "Rear" } as const)[hub]}${k}`, [0, s * (isFront ? 0.15 : 0.06), 0], 0.35, isFront ? [x, y, z - PIVOT_Z] : [x - G.bogie_pivot.x, y, z - G.bogie_pivot.z]);
        const spin = new THREE.Group();
        m.add(spin);
        this.wheels[WHEELS.indexOf(w)] = spin;
        put(spin, `tekerlek_${w.id}`, `wheel${k}`, [0, s * 0.17, 0], 0.45);
      });
    }

    // Güverte ve üstündekiler birlikte yükselir
    const top = put(b, "guverte", "deck", [0, 0, 0.36], 0.05);
    put(top, "kablo_demeti", "harness", [0, 0, 0.035], 0.4);
    const db = put(top, "diferansiyel", "differentialBase", [0, 0, 0.09], 0.4);
    put(top, "diferansiyel", "differentialUnder", [0, 0, -0.05], 0.4);
    const dj = joint(db, "diff", jointAt("diferansiyel"));
    put(dj, "diferansiyel", "differential");
    for (const k of ["L", "R"]) put(joint(db, `tie${k}`, [0, 0, 0]), "diferansiyel", "diffLink");

    const mast = put(top, "direk", "mast", [0, 0, 0.1], 0.3);
    put(joint(mast, "panGear", jointAt("direk_disli")), "direk", "mastGear");
    const pan = joint(mast, "pan", jointAt("direk"));
    const yoke = put(pan, "kamera_kafasi", "mastYoke", [0, 0, 0.1], 0.5);
    const tilt = joint(yoke, "tilt", [0, 0, G.mast.head_z - G.mast.pan_z]);
    put(tilt, "kamera_kafasi", "head");

    const lb = put(top, "lidar", "lidarBase", [0, 0, 0.16], 0.3);
    const lh = joint(lb, "lidar", [G.lidar.x, G.lidar.y, G.lidar.z]);
    put(lh, "lidar", "lidarHead");

    put(top, "gnss", "gnss", [0, -0.06, 0.1], 0.35);
    put(top, "telsiz", "whip", [-0.05, -0.06, 0.12], 0.35);
    put(top, "acil_stop", "estop", [-0.09, 0, 0.1], 0.35);
    const hb = put(top, "hga", "hgaBase", [-0.02, 0.06, 0.16], 0.35);
    const hp = joint(hb, "hgaPan", [G.hga.x, G.hga.y, HGA_Z]);
    put(hp, "hga", "hgaYoke");
    const ht = joint(hp, "hgaTilt", [0, 0, HGA_ELEV]);
    put(ht, "hga", "hgaDish");

    const cb = put(top, "karusel", "carouselBase", [0, 0, 0.13], 0.35);
    put(joint(cb, "carouselGear", jointAt("karusel_disli")), "karusel", "carouselGear");
    const cj = joint(cb, "carousel", jointAt("karusel"));
    put(cj, "karusel", "carousel");
    for (let i = 0; i < 6; i++) {
      const a = (i * Math.PI) / 3;
      this.fills.push(put(cj, "karusel", "tubeFill", [0, 0, 0], 0, [TUBE_R * Math.cos(a), TUBE_R * Math.sin(a), 0]));
    }

    // Kol: her halka bir öncekinin ucuna bağlıdır
    const ab = put(top, "kol_omuz", "armBase", [0.03, 0.05, 0.1], 0.3);
    const j1 = joint(ab, "j1", jointAt("taban"));
    const s1 = put(j1, "kol_omuz", "armShoulder");
    const j2 = joint(s1, "j2", [0, 0, LINKS.shoulder_height]);
    const u = put(j2, "kol_ust", "armUpper", [0.07, 0, 0], 0.5);
    const j3 = joint(u, "j3", [LINKS.upper, 0, 0]);
    const f = put(j3, "kol_on", "armFore", [0.07, 0, 0], 0.55);
    const j4 = joint(f, "j4", [LINKS.fore, 0, 0]);
    const w = put(j4, "kol_tutucu", "armWrist", [0.06, 0, 0], 0.6);
    const j5 = joint(w, "j5", [0, 0, 0]);
    put(j5, "kol_tutucu", "gripper");
    for (const [k, s] of [["1", 1], ["2", -1]] as const) {
      const side = new THREE.Group();
      side.scale.y = s;
      j5.add(side);
      put(joint(side, `gear${k}`, [...CLAW.a, 0]), "kol_tutucu", "clawGear");
      put(joint(side, `link${k}`, [...CLAW.b, 0.0045]), "kol_tutucu", "clawLink");
      put(joint(side, `finger${k}`, [0, 0, 0]), "kol_tutucu", "finger");
    }
    const drill = put(j5, "matkap", "drillBody", [0.02, 0.05, -0.03], 0.7);
    const bit = joint(drill, "bit", [...DRILL]);
    put(bit, "matkap", "drillBit");
    const ac = put(j5, "kol_kamera", "armCamera", [0.02, 0, 0.05], 0.7);

    this.eyes = {
      mast: eye(tilt, [G.stereo.forward, G.stereo.baseline / 2, 0.001]),
      front: eye(cam, [G.front_camera.x + 0.016, 0, G.front_camera.z], -G.front_camera.tilt_deg * D),
      arm: eye(ac, [G.arm_camera.x, 0, G.arm_camera.z]),
      lidar: eye(lh, [0, 0, 0]),
    };
    this.update(REST, 0);
    this.explode(0);
  }

  private fill(g: THREE.Group, part: string, geo: GeoName | GeoName[], shadows: boolean, pickable: boolean, detail: number) {
    const mats = materials();
    for (const name of Array.isArray(geo) ? geo : [geo])
      for (const { mat, geo: geom } of geometry(name, detail)) {
        const mesh = new THREE.Mesh(geom, mats[mat]);
        mesh.castShadow = shadows && mat !== "decal";
        mesh.receiveShadow = shadows;
        mesh.userData = { part, material: mats[mat] };
        mesh.name = `${part}:${mat}`;
        if (pickable) {
          geom.boundsTree ??= new MeshBVH(geom);
          mesh.raycast = acceleratedRaycast;
        } else mesh.raycast = () => undefined;
        g.add(mesh);
        (this.parts.get(part) ?? this.parts.set(part, []).get(part)!).push(mesh);
        if (pickable && mat !== "decal") {
          const o = new THREE.Mesh(geom, highlight.hover);
          o.visible = false;
          o.raycast = () => undefined;
          o.renderOrder = 5;
          g.add(o);
          (this.overlays.get(part) ?? this.overlays.set(part, []).get(part)!).push(o);
        }
      }
  }

  update(s: Joints, dt: number) {
    const { x, y, z, yaw, pitch, roll } = s.pose;
    this.pose.position.set(x, y, z + PIVOT_Z);
    this.pose.quaternion.setFromEuler(this.euler.set(roll, -pitch, yaw, "ZYX"));
    const j = this.j;
    j.rockerL.rotation.y = -s.rocker[0];
    j.rockerR.rotation.y = -s.rocker[1];
    j.bogieL.rotation.y = -s.bogie[0];
    j.bogieR.rotation.y = -s.bogie[1];
    // Diferansiyel çubuğu iki rocker'ı zıt yönde birbirine bağlar. Kuvveti dikmelere yatay mafsallı çubuklar taşır.
    const { horn, differential_arm: arm, differential_x: dx } = G.suspension;
    const psi = Math.asin(THREE.MathUtils.clamp((Math.sin((s.rocker[0] - s.rocker[1]) / 2) * horn) / arm, -0.9, 0.9));
    j.diff.rotation.z = psi;
    for (const [k, i, side] of [["tieL", 0, 1], ["tieR", 1, -1]] as const) {
      const r = s.rocker[i];
      const from: V = [dx - side * arm * Math.sin(psi), side * arm * Math.cos(psi), EYE_Z];
      const to: V = [-horn * Math.sin(r), side * EYE_Y, PIVOT_Z + horn * Math.cos(r)];
      const [ex, ey, ez] = [to[0] - from[0], to[1] - from[1], to[2] - from[2]];
      j[k].position.set(...from);
      j[k].rotation.set(0, -Math.atan2(ez, Math.hypot(ex, ey)), Math.atan2(ey, ex), "ZYX");
    }
    this.wheels.forEach((w, i) => (w.rotation.y = s.wheels[i] ?? 0));
    j.pan.rotation.z = s.pan * D;
    // Servo dişlisi 48, dönen göbeğin dişlisi 24 dişlidir: servo yarım açıyla ve ters yöne döner
    j.panGear.rotation.z = -j.pan.rotation.z / 2;
    j.tilt.rotation.y = -s.tilt * D;
    j.j1.rotation.z = s.arm[0] * D;
    j.j2.rotation.y = -s.arm[1] * D;
    j.j3.rotation.y = -s.arm[2] * D;
    j.j4.rotation.y = -s.arm[3] * D;
    j.j5.rotation.x = s.arm[4] * D;
    // Paralel kollu pençe: parmak açıklığı kol açısını belirler
    const open = s.gripper / 2000;
    const swing = Math.asin(THREE.MathUtils.clamp((open - CLAW.y0) / CLAW.len, -1, 1));
    const shut = Math.asin(-CLAW.y0 / CLAW.len);
    for (const k of ["1", "2"]) {
      j[`gear${k}`].rotation.z = j[`link${k}`].rotation.z = swing;
      j[`finger${k}`].position.set(CLAW.len * (Math.cos(swing) - Math.cos(shut)), open, 0);
    }
    j.carousel.rotation.z = s.carousel;
    j.carouselGear.rotation.z = -s.carousel / 2;
    j.hgaPan.rotation.z = s.hga[0];
    j.hgaTilt.rotation.y = -s.hga[1];
    this.spin += dt;
    j.lidar.rotation.z = this.spin * 22;
    if (s.drilling) j.bit.rotation.x = this.spin * 60;
    this.fills.forEach((f, i) => (f.visible = i < s.samples));
  }

  /** 0 toplu, 1 tamamen açık. Parçalar dıştan içe sırayla ayrılır. "only" verilirse yalnız o parçalar oynar. */
  explode(t: number, only?: ReadonlySet<string>) {
    for (const { part, group, offset, order } of this.slots) {
      const k = only && !only.has(part) ? 0 : THREE.MathUtils.clamp((t * 1.6 - order * 0.6) / 1, 0, 1);
      group.position.copy(offset).multiplyScalar(k * k * (3 - 2 * k));
    }
  }

  show({ hidden, selected, hovered, ghost, focus }: Partial<RoverRig["view"]>) {
    const v = this.view;
    if (hidden) v.hidden = hidden;
    if (selected !== undefined) v.selected = selected;
    if (hovered !== undefined) v.hovered = hovered;
    if (ghost) v.ghost = ghost;
    if (focus) v.focus = focus;
    for (const [id, meshes] of this.parts) {
      const off = v.hidden.has(id);
      const ghosted = v.ghost.has(id);
      for (const m of meshes) {
        m.visible = !off;
        m.material = ghosted ? xray : (m.userData.material as THREE.Material);
        m.castShadow = !ghosted;
      }
    }
    for (const [id, meshes] of this.overlays) {
      const mode = v.hidden.has(id) ? null : id === v.selected ? "select" : id === v.hovered ? "hover" : v.focus.has(id) && !v.ghost.has(id) ? "focus" : null;
      for (const m of meshes) {
        m.visible = mode !== null;
        if (mode) m.material = highlight[mode];
      }
    }
  }

  /** Parçanın dünya eksenindeki sınır kutusu */
  bounds(part: string, target = new THREE.Box3()) {
    target.makeEmpty();
    const b = new THREE.Box3();
    this.root.updateWorldMatrix(true, true);
    for (const m of this.parts.get(part) ?? []) {
      m.geometry.boundingBox ?? m.geometry.computeBoundingBox();
      target.union(b.copy(m.geometry.boundingBox!).applyMatrix4(m.matrixWorld));
    }
    return target;
  }

  triangles() {
    let n = 0;
    for (const list of this.parts.values()) for (const m of list) n += m.geometry.attributes.position.count / 3;
    return n;
  }
}
