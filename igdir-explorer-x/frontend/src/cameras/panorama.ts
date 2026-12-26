import * as THREE from "three";
import { useTelemetry } from "@/stores/telemetry";
import { shared } from "./FeedRenderer";
import { useFeeds } from "./feeds";
import { SensorPass } from "./sensor";

const wait = () => new Promise((r) => requestAnimationFrame(r));

/** Sayfa yeni açıldıysa sahne ve rover modeli daha yüklenmemiştir */
async function ready(signal?: AbortSignal, limit = 60_000) {
  for (const end = performance.now() + limit; ; await new Promise((r) => setTimeout(r, 150))) {
    signal?.throwIfAborted();
    const { gl, scene, stage } = shared;
    if (gl && scene && stage?.rig) return { gl, scene, stage, rig: stage.rig };
    if (performance.now() > end) throw new Error("3B sahne yüklenemedi. Sayfayı yenileyip yeniden deneyin.");
  }
}

/**
 * Direk kamerasının yerinden 360° silindirik panorama üretir.
 * Dar dikey dilimler ayrı ayrı çizilip yan yana eklenir; dilimler ince olduğu için eklem yeri görünmez.
 */
export async function capturePanorama(onProgress: (p: number) => void, { height = 640, vertical = 58, slices = 72, signal }: { height?: number; vertical?: number; slices?: number; signal?: AbortSignal } = {}): Promise<HTMLCanvasElement> {
  const { gl, scene, stage, rig } = await ready(signal);
  const RAD = Math.PI / 180;
  const f = height / 2 / Math.tan((vertical / 2) * RAD);
  const sliceW = Math.round((Math.PI * 2 * f) / slices);
  const out = document.createElement("canvas");
  out.width = sliceW * slices;
  out.height = height;
  const ctx = out.getContext("2d")!;
  const eye = new THREE.Vector3();
  rig.eyes.mast.updateWorldMatrix(true, false);
  eye.setFromMatrixPosition(rig.eyes.mast.matrixWorld);
  const yaw = stage.joints.pose.yaw;
  const cam = new THREE.PerspectiveCamera();
  const pass = new SensorPass(4);
  const { exposure } = useFeeds.getState();
  const night = useTelemetry.getState().rover?.night;
  shared.busy = true;
  try {
    for (let i = 0; i < slices; i++) {
      // Orta dilim rover'ın önüne bakar, sola gidildikçe açı artar
      const a = yaw + Math.PI - ((i + 0.5) / slices) * Math.PI * 2;
      cam.position.copy(eye);
      cam.up.set(0, 1, 0);
      cam.near = 0.12;
      cam.far = 1800;
      cam.aspect = sliceW / height;
      cam.fov = vertical;
      cam.updateProjectionMatrix();
      cam.lookAt(eye.x + Math.cos(a), eye.y, eye.z - Math.sin(a));
      cam.updateMatrixWorld();
      gl.shadowMap.needsUpdate = i === 0;
      // SensorPass kenar payı kadar içeri okur: kamera açısı aynı oranda büyütülür
      cam.projectionMatrix.elements[0] /= 1.06;
      cam.projectionMatrix.elements[5] /= 1.06;
      cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
      pass.draw(gl, scene, cam, sliceW, height, { k: 0, lens: false, exposure, gain: night ? 1.9 : 1, noise: 0 });
      ctx.drawImage(gl.domElement, 0, gl.domElement.height - height, sliceW, height, i * sliceW, 0, sliceW, height);
      if (i % 4 === 3) {
        onProgress((i + 1) / slices);
        await wait();
        signal?.throwIfAborted();
      }
    }
  } finally {
    shared.busy = false;
    pass.dispose();
  }
  // Yön cetveli ve kaynak damgası
  ctx.fillStyle = "rgba(4,7,12,.78)";
  ctx.fillRect(0, height - 30, out.width, 30);
  ctx.font = '500 15px "Inter Variable", sans-serif';
  ctx.textBaseline = "middle";
  ctx.textAlign = "center";
  for (let d = 0; d < 360; d += 15) {
    const rel = (((90 - d) * RAD - yaw + Math.PI * 5) % (Math.PI * 2)) - Math.PI;
    const x = ((Math.PI - rel) / (Math.PI * 2)) * out.width;
    const name = { 0: "K", 90: "D", 180: "G", 270: "B" }[d];
    ctx.fillStyle = name ? "#3fe0cf" : "#a3b6c5";
    ctx.fillText(name ?? `${d}°`, x, height - 14);
    ctx.fillRect(x - 0.5, height - 30, 1, 5);
  }
  ctx.textAlign = "left";
  ctx.font = '600 16px "Inter Variable", sans-serif';
  const p = stage.joints.pose;
  const text = `SIMULATION   Panoramik kamera   x ${p.x.toFixed(1)} m, y ${p.y.toFixed(1)} m   ${new Date().toLocaleString("tr-TR")}`;
  ctx.fillStyle = "rgba(4,7,12,.72)";
  ctx.fillRect(12, 12, ctx.measureText(text).width + 20, 28);
  ctx.fillStyle = "#f5b84b";
  ctx.fillText(text, 22, 27);
  return out;
}
