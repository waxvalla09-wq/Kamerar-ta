import * as THREE from "three";
import { G } from "@/lib/spec";
import { cloneJoints, REST } from "@/three/rover/joints";
import { shared } from "./FeedRenderer";
import type { Detection } from "./feeds";
import { aim, lensK, SensorPass } from "./sensor";
import { truthBoxes } from "./truth";

export interface SampleView {
  x: number;
  y: number;
  yaw: number;
  camera: "front" | "mast";
  /** Yukarı artı (derece) */
  tilt: number;
  pan: number;
  hfov: number;
  width: number;
  exposure: number;
  noise: number;
  haze: number;
  night: boolean;
}

const RAD = Math.PI / 180;
let pass: SensorPass | null = null;

/** Rover'ı arazinin istenen noktasına koyup etiketli tek kare üretir. Algılayıcı eğitimi ve ölçümü için kullanılır. */
export function renderSample(v: SampleView): { canvas: HTMLCanvasElement; truth: Detection[]; pitch: number } {
  const { gl, scene, stage, world } = shared;
  if (!gl || !scene || !world || !stage?.rig) throw new Error("Sahne hazır değil.");
  pass ??= new SensorPass(4);
  const h = Math.round((v.width * 9) / 16);
  const at = (f: number, l: number) => world.height(v.x + Math.cos(v.yaw) * f - Math.sin(v.yaw) * l, v.y + Math.sin(v.yaw) * f + Math.cos(v.yaw) * l);
  const j = cloneJoints(REST);
  // Gövde, tekerlerin bastığı zeminin eğimine uyar
  Object.assign(j.pose, { x: v.x, y: v.y, z: (at(0.36, 0.31) + at(0.36, -0.31) + at(-0.36, 0.31) + at(-0.36, -0.31)) / 4, yaw: v.yaw });
  j.pose.pitch = Math.atan((at(0.36, 0) - at(-0.36, 0)) / 0.72);
  j.pose.roll = Math.atan((at(0, 0.31) - at(0, -0.31)) / 0.62);
  j.pan = v.camera === "mast" ? v.pan : 0;
  j.tilt = v.camera === "mast" ? v.tilt : 0;
  stage.rig.update(j, 0);
  const cam = new THREE.PerspectiveCamera();
  aim(cam, stage.rig.eyes[v.camera], v.hfov, 16 / 9, v.camera === "front" ? (v.tilt - G.front_camera.tilt_deg) * RAD : 0);

  // Gölge alanı bakılan yere taşınır
  let sun: THREE.DirectionalLight | null = null;
  scene.traverse((o) => {
    if (o instanceof THREE.DirectionalLight) sun = o;
  });
  const l = sun as THREE.DirectionalLight | null;
  if (l) {
    const dir = l.position.clone().sub(l.target.position);
    l.target.position.set(v.x, j.pose.z, -v.y);
    l.position.copy(l.target.position).add(dir);
    l.target.updateMatrixWorld();
    l.updateMatrixWorld();
  }
  gl.shadowMap.needsUpdate = true;
  const k = lensK(v.hfov, true);
  pass.draw(gl, scene, cam, v.width, h, { k, lens: true, noise: v.noise, exposure: v.exposure, gain: v.night ? 1.9 : 1 });
  const canvas = document.createElement("canvas");
  canvas.width = v.width;
  canvas.height = h;
  canvas.getContext("2d")!.drawImage(gl.domElement, 0, gl.domElement.height - h, v.width, h, 0, 0, v.width, h);
  const fwd = cam.getWorldDirection(new THREE.Vector3());
  return { canvas, truth: truthBoxes(world, cam, k, j, null, h, v.haze, v.night), pitch: Math.asin(fwd.y) / RAD - j.pose.pitch / RAD };
}
