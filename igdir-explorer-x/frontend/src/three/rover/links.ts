import * as THREE from "three";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { mergeGeometries, mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { PIVOT_Z } from "@/lib/spec";
import type { MatName } from "./materials";
import { REST, RoverRig } from "./rig";

/** Dokulu malzemelerin ortalama rengi. ROS araçları dokusuz, düz renkli model alır. */
const FLAT: Partial<Record<MatName, string>> = {
  carbon: "#23282d", deck: "#3a4249", battery: "#2b4a6b", pcbPi: "#0d5b3a", pcbEsp: "#15191d", pcbDriver: "#17304f", pcbPower: "#1c2127", pcbSensor: "#33215c", antenna: "#b9a06a", hazard: "#8a6d1e",
};

/** Rover modelini URDF halkalarına ayırır ve her halkayı kendi ekseninde GLB olarak verir. `scripts/meshes.mjs` çağırır. */
export async function linkMeshes(detail: number): Promise<Record<string, ArrayBuffer>> {
  const rig = new RoverRig({ shadows: false, detail });
  rig.update({ ...REST, arm: [0, 0, 0, 0, 0], gripper: 0 }, 0);
  rig.body.updateWorldMatrix(true, true);
  const j = rig["j"];
  const wheels = rig["wheels"];
  const frames = new Map<THREE.Object3D, string>([
    [rig.body, "govde"], [j.rockerL, "rocker_sol"], [j.rockerR, "rocker_sag"], [j.bogieL, "bogie_sol"], [j.bogieR, "bogie_sag"], [wheels[0], "teker_sol"], [wheels[3], "teker_sag"],
    [j.pan, "direk_donus"], [j.tilt, "direk_egim"], [j.carousel, "karusel"], [j.j1, "kol_1"], [j.j2, "kol_2"], [j.j3, "kol_3"], [j.j4, "kol_4"], [j.j5, "kol_5"], [j.finger1, "parmak_sol"], [j.finger2, "parmak_sag"],
  ]);
  const toBody = rig.body.matrixWorld.clone().invert();
  const out: Record<string, ArrayBuffer> = {};
  for (const [frame, name] of frames) {
    const at = new THREE.Vector3().setFromMatrixPosition(toBody.clone().multiply(frame.matrixWorld));
    if (frame === rig.body) at.set(0, 0, PIVOT_Z);
    // Halka eksenleri gövdeyle aynı yöndedir; sağdaki tekerlerin aynalaması geometriye işlenir
    const local = new THREE.Matrix4().makeTranslation(-at.x, -at.y, -at.z).multiply(toBody);
    const groups = new Map<MatName, { src: THREE.MeshStandardMaterial; list: THREE.BufferGeometry[] }>();
    const walk = (o: THREE.Object3D) => {
      if (o !== frame && (frames.has(o) || wheels.includes(o as THREE.Group))) return;
      if (o instanceof THREE.Mesh && o.visible) {
        const mat = o.name.split(":")[1] as MatName;
        if (mat !== "decal") {
          const m = local.clone().multiply(o.matrixWorld);
          const g = (o.geometry as THREE.BufferGeometry).clone();
          g.boundsTree = undefined;
          g.deleteAttribute("uv");
          g.applyMatrix4(m);
          if (m.determinant() < 0) flip(g);
          (groups.get(mat) ?? groups.set(mat, { src: o.userData.material, list: [] }).get(mat)!).list.push(g);
        }
      }
      o.children.forEach(walk);
    };
    walk(frame);
    const scene = new THREE.Scene();
    scene.name = name;
    for (const [mat, { src, list }] of groups) {
      const flat = new THREE.MeshStandardMaterial({ name: mat, color: FLAT[mat] ?? src.color, metalness: Math.min(src.metalness, 0.6), roughness: Math.max(src.roughness, 0.3), emissive: src.emissive });
      scene.add(new THREE.Mesh(mergeVertices(mergeGeometries(list), 2e-5), flat));
    }
    out[name] = (await new GLTFExporter().parseAsync(scene, { binary: true })) as ArrayBuffer;
  }
  return out;
}

function flip(g: THREE.BufferGeometry) {
  for (const a of Object.values(g.attributes) as THREE.BufferAttribute[])
    for (let i = 0; i < a.count; i += 3)
      for (let c = 0; c < a.itemSize; c++) {
        const t = a.getComponent(i + 1, c);
        a.setComponent(i + 1, c, a.getComponent(i + 2, c));
        a.setComponent(i + 2, c, t);
      }
}
