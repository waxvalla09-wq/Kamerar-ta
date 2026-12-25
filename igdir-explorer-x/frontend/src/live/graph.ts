/** ROS 2 düğümleri ve aralarındaki konular. Kaynak: ros2_ws altındaki paketler ve igdir_bringup başlatma dosyaları. */

export interface RosNode {
  id: string;
  name: string;
  pkg: string;
  col: 0 | 1 | 2 | 3 | 4;
  row: number;
  text: string;
  file?: string;
}

const W = "ros2_ws/src";
export const NODES: RosNode[] = [
  { id: "esp", col: 0, row: 0, name: "ESP32 kartları", pkg: "sol ve sağ, USB seri", text: "Motor hız denetimi, tekerlek sayıcıları, IMU, GNSS, ultrasonikler, servolar ve gerilim ölçümü kartlarda yapılır. Bağlantı 921600 baud, komut kesilirse kart yarım saniyede motorları durdurur.", file: "firmware/igdir_esp32" },
  { id: "c1", col: 0, row: 1.1, name: "RPLIDAR C1", pkg: "USB seri", text: "Çevreyi saniyede yaklaşık 10 kez 360° tarar." },
  { id: "cam1", col: 0, row: 2.2, name: "Ön kamera", pkg: "USB", text: "Geniş açılı sürüş kamerası." },
  { id: "cam2", col: 0, row: 3.3, name: "Direk kamerası", pkg: "USB, stereo", text: "İki gözlü kamera. Yakın engelleri ve yerdeki taşları görür." },
  { id: "cam3", col: 0, row: 4.4, name: "Kol kamerası", pkg: "USB", text: "Tutucunun yanındaki yakın çekim kamerası." },

  { id: "base", col: 1, row: 0, name: "igdir_base", pkg: "igdir_base", text: "Kartlarla konuşur, ölçümleri yayınlar ve hız komutlarını hakemden geçirir: operatör her zaman otonomdan önce gelir, eğim ve acil durdurma sınırları burada uygulanır.", file: `${W}/igdir_base/igdir_base/base.py` },
  { id: "lidar", col: 1, row: 1.1, name: "rplidar + süzgeç", pkg: "rplidar_ros, laser_filters", text: "Ham taramayı alır, direğin ve kolun gölgesini ayıklar.", file: `${W}/igdir_bringup/config/scan_filter.yaml` },
  { id: "on", col: 1, row: 2.2, name: "on_kamera", pkg: "igdir_vision", text: "Kameranın JPEG karelerini yeniden sıkıştırmadan yayınlar.", file: `${W}/igdir_vision/igdir_vision/camera.py` },
  { id: "stereo", col: 1, row: 3.3, name: "stereo", pkg: "igdir_vision", text: "İki gözden derinlik hesaplar. LiDAR'ın göremediği alçak engelleri tarama olarak verir, yerdeki taşların yerini bulur.", file: `${W}/igdir_vision/igdir_vision/stereo.py` },
  { id: "kol", col: 1, row: 4.4, name: "kol_kamerasi", pkg: "igdir_vision", text: "Kol kamerasının görüntüsünü yayınlar.", file: `${W}/igdir_vision/igdir_vision/camera.py` },

  { id: "ekf", col: 2, row: 0, name: "ekf", pkg: "robot_localization", text: "Tekerlek odometrisi ile IMU'yu birleştirir.", file: `${W}/igdir_bringup/config/ekf.yaml` },
  { id: "slam", col: 2, row: 0.92, name: "slam_toolbox", pkg: "slam_toolbox", text: "Harita çıkarır ya da kayıtlı haritada rover'ın yerini bulur.", file: `${W}/igdir_bringup/config/slam.yaml` },
  { id: "nav", col: 2, row: 1.84, name: "Nav2", pkg: "nav2_*", text: "Yol planlar, yolu izler, çarpışma öncesi yavaşlatıp durdurur.", file: `${W}/igdir_bringup/config/nav2.yaml` },
  { id: "det", col: 2, row: 2.76, name: "detector", pkg: "igdir_vision", text: "Ön kamera görüntüsünde kaya ve numune taşı arar.", file: `${W}/igdir_vision/igdir_vision/detector.py` },
  { id: "merak", col: 2, row: 3.68, name: "merak5", pkg: "igdir_merak5", text: "Görevi yürütür: hedef seçer, sürüşü ve numune almayı yönetir, kararını gerekçesiyle yayınlar.", file: `${W}/igdir_merak5/igdir_merak5/mission.py` },
  { id: "arm", col: 2, row: 4.6, name: "arm", pkg: "igdir_arm", text: "Numune alma eylemi: kolun adımları, tutucu, matkap ve tüp seçimi.", file: `${W}/igdir_arm/igdir_arm/arm.py` },

  { id: "bridge", col: 3, row: 2.2, name: "rosbridge", pkg: "rosbridge_server", text: "ROS 2 konularını WebSocket üzerinden platforma açar. Parolası yoktur, rover'ın kapalı ağında kalmalıdır.", file: `${W}/igdir_bringup/launch/rover.launch.py` },
  { id: "app", col: 4, row: 2.2, name: "Bu platform", pkg: "FastAPI, tarayıcı", text: "Gelen konuları ekrandaki değerlere çevirir. Oturum, hareket izni ve komut denetimi burada yapılır.", file: "backend/igdir/server/bridge/rosbridge.py" },
];

export interface Link {
  from: string;
  to: string;
  /** Donanım hatlarında konu yoktur, bağlantı türü yazılır */
  topics: string[];
  command?: boolean;
}

const SONAR = ["on_sol", "on_sag", "arka_sol", "arka_sag"].map((n) => `/ultrasonic/${n}`);
const NAV_STATUS = "/navigate_to_pose/_action/status";

export const LINKS: Link[] = [
  { from: "esp", to: "base", topics: [] },
  { from: "c1", to: "lidar", topics: [] },
  { from: "cam1", to: "on", topics: [] },
  { from: "cam2", to: "stereo", topics: [] },
  { from: "cam3", to: "kol", topics: [] },

  { from: "base", to: "ekf", topics: ["/odom", "/imu/data"] },
  { from: "base", to: "nav", topics: SONAR },
  { from: "base", to: "merak", topics: ["/battery_state", "/battery/used_wh", "/estop", "/robot/source", "/autonomy/interrupted"] },
  { from: "base", to: "arm", topics: ["/joint_states", "/estop"] },
  { from: "base", to: "stereo", topics: ["/arm/folded"] },
  { from: "lidar", to: "slam", topics: ["/scan"] },
  { from: "lidar", to: "nav", topics: ["/scan"] },
  { from: "on", to: "det", topics: ["/camera/image_raw/compressed"] },
  { from: "stereo", to: "nav", topics: ["/stereo/scan"] },
  { from: "stereo", to: "merak", topics: ["/stones"] },
  { from: "ekf", to: "slam", topics: ["/tf"] },
  { from: "ekf", to: "nav", topics: ["/odometry/filtered"] },
  { from: "slam", to: "nav", topics: ["/map"] },
  { from: "slam", to: "merak", topics: ["/map"] },

  { from: "nav", to: "base", topics: ["/cmd_vel_auto"], command: true },
  { from: "merak", to: "nav", topics: ["/navigate_to_pose", "/cmd_vel_nav"], command: true },
  { from: "merak", to: "arm", topics: ["/collect_sample"], command: true },
  { from: "merak", to: "base", topics: ["/mast/command"], command: true },
  { from: "arm", to: "base", topics: ["/arm/command", "/drill"], command: true },

  { from: "base", to: "bridge", topics: ["/robot/pose", "/joint_states", "/imu/data", "/battery_state", "/battery/used_wh", "/motors/current", "/system/stats", "/fix", ...SONAR, "/estop", "/robot/source", "/diagnostics", "/events"] },
  { from: "lidar", to: "bridge", topics: ["/scan"] },
  { from: "ekf", to: "bridge", topics: ["/odometry/filtered"] },
  { from: "slam", to: "bridge", topics: ["/map"] },
  { from: "nav", to: "bridge", topics: ["/plan", NAV_STATUS] },
  { from: "det", to: "bridge", topics: ["/detections"] },
  { from: "stereo", to: "bridge", topics: ["/stones"] },
  { from: "merak", to: "bridge", topics: ["/mission/status", "/merak5/decision", "/mission/record", "/events"] },
  { from: "bridge", to: "app", topics: ["Bütün konular"] },

  { from: "bridge", to: "base", topics: ["/cmd_vel", "/operator/link", "/estop_request", "/arm/command", "/mast/command", "/light"], command: true },
  { from: "bridge", to: "nav", topics: ["/goal_pose"], command: true },
  { from: "bridge", to: "merak", topics: ["/mission/command"], command: true },
];

/** Konuyu yayınlayan düğümün adı */
export const publisherOf = (topic: string) => {
  if (topic === "/tf_static") return "robot_state_publisher";
  if (topic === "/motors/temperature") return "yok (sıcaklık sensörü takılırsa)";
  const l = LINKS.find((l) => !l.command && l.topics.includes(topic));
  return NODES.find((n) => n.id === l?.from)?.name ?? "—";
};
/** Platformun yazdığı komutu dinleyen düğüm */
export const listenerOf = (topic: string) => NODES.find((n) => n.id === LINKS.find((l) => l.from === "bridge" && l.command && l.topics.includes(topic))?.to)?.name ?? "—";

export const COMMAND_TEXT: Record<string, string> = {
  "/cmd_vel": "Klavye ve kumanda kolu. 0,5 saniye yenilenmezse rover durur.",
  "/operator/link": "Hareket izni açıkken saniyede bir gider. Kesilirse rover otonom sürüşü 5 saniyede durdurur.",
  "/goal_pose": "Haritadan verilen hedef.",
  "/estop_request": "Acil durdurma. Hareket izninden bağımsızdır.",
  "/arm/command": "Kolun eklem açıları ve tutucu.",
  "/mast/command": "Kamera direğinin yönü.",
  "/light": "LED far.",
  "/mission/command": "Görevi başlat, duraklat, sürdür, bitir.",
};
