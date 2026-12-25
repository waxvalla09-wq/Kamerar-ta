"""Rover'ın bütün donanım düğümleri.

    ros2 launch igdir_bringup rover.launch.py                    gerçek rover
    ros2 launch igdir_bringup rover.launch.py kaynak:=sanal      kart takılı değilken, bilgisayarda çalışan kart yazılımıyla

Gazebo için `sim.launch.py` kullanılır, bu dosyayı `kaynak:=gazebo` ile kendisi çağırır.
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchContext, LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

from igdir.robot import config, urdf


def start(context: LaunchContext) -> list[Node]:
    kind = LaunchConfiguration("kaynak").perform(context)
    sim, real = kind == "gazebo", kind == "donanim"
    share = Path(get_package_share_directory("igdir_bringup")) / "config"
    cfg = config.load()

    def node(package: str, executable: str, name: str | None = None, params: list | None = None, clock: bool = True, **kw) -> Node:
        """`clock` yanlışsa düğüm mesajların kendi zamanını kullanır. Simülasyon saatini dinlemek Python düğümünü boşuna yorar."""
        return Node(package=package, executable=executable, name=name, parameters=[*(params or []), {"use_sim_time": sim and clock}], output="screen", respawn=real, respawn_delay=2.0, **kw)

    out = [
        node("igdir_base", "base", params=[{"kaynak": kind}], clock=False),
        node("robot_state_publisher", "robot_state_publisher", params=[{"robot_description": urdf.build(cfg), "publish_frequency": 20.0}]),
        node("robot_localization", "ekf_node", "ekf", [str(share / "ekf.yaml")]),
        node("igdir_arm", "arm", clock=False),
    ]
    if real:
        # C1'in ayarları: 460800 baud ve Standard kip
        lidar = {"channel_type": "serial", "serial_port": cfg.lidar_port, "serial_baudrate": 460800, "frame_id": "lidar_link", "inverted": False, "angle_compensate": True, "scan_mode": "Standard"}
        out.append(node("rplidar_ros", "rplidar_node", "lidar", [lidar], remappings=[("scan", "/scan_raw")]))
    if kind != "sanal":
        out += [
            node("laser_filters", "scan_to_scan_filter_chain", "scan_filter", [str(share / "scan_filter.yaml")], remappings=[("scan", "/scan_raw"), ("scan_filtered", "/scan")]),
            node("igdir_vision", "camera", "on_kamera", [{"aygit": "/gz/kamera_on" if sim else cfg.camera_front, "konu": "/camera/image_raw/compressed"}], clock=False),
            node("igdir_vision", "stereo", params=[{"aygit": "gazebo" if sim else cfg.camera_mast}], clock=False),
        ]
        if cfg.camera_arm or sim:
            out.append(node("igdir_vision", "camera", "kol_kamerasi", [{"aygit": "/gz/kamera_kol" if sim else cfg.camera_arm, "konu": "/arm_camera/image_raw/compressed", "eksen": "kamera_kol_optik"}], clock=False))
    if LaunchConfiguration("kopru").perform(context) == "true":
        # Köprüde parola yoktur. Simülasyonda yalnız bu bilgisayar bağlanabilir, rover'da kapalı ağdaki platform
        out.append(node("rosbridge_server", "rosbridge_websocket", "rosbridge", [{"port": int(LaunchConfiguration("port").perform(context)), "address": "0.0.0.0" if real else "127.0.0.1"}], clock=False))
    return out


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription([
        DeclareLaunchArgument("kaynak", default_value="donanim", choices=["donanim", "sanal", "gazebo"], description="Rover nereden geliyor"),
        DeclareLaunchArgument("kopru", default_value="true", choices=["true", "false"], description="Platform için rosbridge açılsın mı"),
        DeclareLaunchArgument("port", default_value="9090", description="rosbridge portu"),
        OpaqueFunction(function=start),
    ])
