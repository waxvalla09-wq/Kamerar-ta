import * as THREE from "three";

const TAN = Math.tan(THREE.MathUtils.degToRad(16)); // Studio kamerasının yarı görüş açısı

/**
 * Bütün noktalar alana sığacak bakış. dir: hedeften kameraya doğru yön.
 * Her nokta için "bu uzaklıkta kenara değer" koşulu çözülür, dört kenarın en sıkısı uzaklığı ve merkezi verir.
 */
export function frame(points: THREE.Vector3[], dir: THREE.Vector3, aspect: number, fill: [number, number] = [0.92, 0.8], near = 0.45) {
  const right = new THREE.Vector3(0, 1, 0).cross(dir).normalize();
  const up = dir.clone().cross(right);
  const [tx, ty] = [TAN * aspect * fill[0], TAN * fill[1]];
  const edge = { r: -Infinity, l: -Infinity, u: -Infinity, d: -Infinity };
  for (const c of points) {
    const [x, y, z] = [c.dot(right), c.dot(up), c.dot(dir)];
    edge.r = Math.max(edge.r, z + x / tx);
    edge.l = Math.max(edge.l, z - x / tx);
    edge.u = Math.max(edge.u, z + y / ty);
    edge.d = Math.max(edge.d, z - y / ty);
  }
  const plane = Math.max((edge.r + edge.l) / 2, (edge.u + edge.d) / 2);
  const mid = right.multiplyScalar((tx * (edge.r - edge.l)) / 2).addScaledVector(up, (ty * (edge.u - edge.d)) / 2);
  const depth = points.reduce((n, c) => n + c.dot(dir), 0) / points.length;
  mid.addScaledVector(dir, depth);
  return { eye: mid.clone().addScaledVector(dir, Math.max(plane - depth, near)), mid };
}

export const corners = ({ min, max }: THREE.Box3) => Array.from({ length: 8 }, (_, i) => new THREE.Vector3(i & 1 ? max.x : min.x, i & 2 ? max.y : min.y, i & 4 ? max.z : min.z));
