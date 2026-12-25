"""Gazebo ile ROS arasındaki köprünün konu listesi. Simülasyonun kendi konuları ROS tarafında /gz altında durur."""

from __future__ import annotations

from igdir.core.spec import SPEC, WHEEL_NAMES

SERVOS = [j["joint"] for j in SPEC["servos"]["joints"] if j["id"] != "tutucu"] + ["parmak_sol", "parmak_sag"]


def topics() -> list[dict]:
    def up(ros: str, gz: str, kind: str, gz_kind: str, lazy: bool = False) -> dict:
        return {"ros_topic_name": ros, "gz_topic_name": gz, "ros_type_name": kind, "gz_type_name": f"gz.msgs.{gz_kind}", "direction": "GZ_TO_ROS", "lazy": lazy}

    def down(ros: str, gz: str) -> dict:
        return {"ros_topic_name": ros, "gz_topic_name": gz, "ros_type_name": "std_msgs/msg/Float64", "gz_type_name": "gz.msgs.Double", "direction": "ROS_TO_GZ"}

    scan, image = "sensor_msgs/msg/LaserScan", "sensor_msgs/msg/Image"
    return [
        up("/clock", "/clock", "rosgraph_msgs/msg/Clock", "Clock"),
        up("/scan_raw", "/igdir/lidar", scan, "LaserScan"),
        up("/gz/imu", "/igdir/imu", "sensor_msgs/msg/Imu", "IMU"),
        up("/gz/gnss", "/igdir/gnss", "sensor_msgs/msg/NavSatFix", "NavSat"),
        up("/gz/eklemler", "/igdir/eklemler", "sensor_msgs/msg/JointState", "Model"),
        up("/gz/gercek_konum", "/igdir/gercek_konum", "nav_msgs/msg/Odometry", "Odometry"),
        # Görüntüler yalnız izleyen varken üretilir
        up("/gz/kamera_on", "/igdir/kamera_on", image, "Image", True),
        up("/gz/kamera_kol", "/igdir/kamera_kol", image, "Image", True),
        up("/gz/derinlik/renk", "/igdir/derinlik/image", image, "Image", True),
        up("/gz/derinlik/derinlik", "/igdir/derinlik/depth_image", image, "Image", True),
        up("/gz/derinlik/bilgi", "/igdir/derinlik/camera_info", "sensor_msgs/msg/CameraInfo", "CameraInfo", True),
        *[up(f"/gz/ultrasonik_{n}", f"/igdir/ultrasonik_{n}", scan, "LaserScan") for n in SPEC["geometry"]["ultrasonic"]],
        *[down(f"/gz/teker/{w}", f"/igdir/teker/{w}") for w in WHEEL_NAMES],
        *[down(f"/gz/servo/{j}", f"/igdir/servo/{j}") for j in SERVOS],
    ]


def services(world: str) -> list[str]:
    """Taşı kolla birlikte taşımak için kullanılan Gazebo hizmetleri."""
    return [f"/world/{world}/set_pose@ros_gz_interfaces/srv/SetEntityPose", f"/world/{world}/remove@ros_gz_interfaces/srv/DeleteEntity"]
