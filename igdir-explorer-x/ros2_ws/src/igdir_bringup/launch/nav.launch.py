"""Kayıtlı haritada navigasyon. Çalışan rover'a ya da simülasyona eklenir.

    ros2 launch igdir_bringup nav.launch.py map:=$HOME/harita.yaml
    ros2 launch igdir_bringup nav.launch.py map:=$HOME/harita.yaml sim:=true

Rover, haritalamanın başladığı işaretin üstünde ve aynı yöne bakarken açılmalıdır.
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchContext, LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import ComposableNodeContainer, Node
from launch_ros.descriptions import ComposableNode

RAW = [("cmd_vel", "cmd_vel_nav")]
NODES = [
    ("nav2_map_server", "nav2_map_server::MapServer", "map_server", []),
    ("nav2_amcl", "nav2_amcl::AmclNode", "amcl", []),
    ("nav2_controller", "nav2_controller::ControllerServer", "controller_server", RAW),
    ("nav2_planner", "nav2_planner::PlannerServer", "planner_server", []),
    ("nav2_behaviors", "behavior_server::BehaviorServer", "behavior_server", RAW),
    ("nav2_bt_navigator", "nav2_bt_navigator::BtNavigator", "bt_navigator", []),
    ("nav2_velocity_smoother", "nav2_velocity_smoother::VelocitySmoother", "velocity_smoother", RAW),
    ("nav2_collision_monitor", "nav2_collision_monitor::CollisionMonitor", "collision_monitor", []),
]


def start(context: LaunchContext) -> list:
    share = Path(get_package_share_directory("igdir_bringup")) / "config"
    params = str(share / "nav2.yaml")
    map_file = Path(LaunchConfiguration("map").perform(context)).expanduser()
    if not map_file.is_file():
        raise FileNotFoundError(f"Harita bulunamadı: {map_file}. Önce slam.launch.py ile harita çıkarıp kaydedin.")
    clock = {"use_sim_time": LaunchConfiguration("sim").perform(context) == "true"}

    def part(package: str, plugin: str, name: str, remap: list) -> ComposableNode:
        own = {"map_server": {"yaml_filename": str(map_file)}, "bt_navigator": {"default_nav_to_pose_bt_xml": str(share / "navigate.xml")}}
        return ComposableNode(package=package, plugin=plugin, name=name, remappings=remap, parameters=[params, clock, own.get(name, {})])

    manager = ComposableNode(
        package="nav2_lifecycle_manager", plugin="nav2_lifecycle_manager::LifecycleManager", name="nav_yonetici",
        parameters=[{"autostart": True, "bond_timeout": 10.0, "node_names": [name for *_, name, _ in NODES]}, clock],
    )
    return [
        # Hepsi tek süreçte çalışır: bellek ve işlemci kazandırır, açılışta düğümlerin birbirini geç bulması sorununu önler
        ComposableNodeContainer(
            package="rclcpp_components", executable="component_container_isolated", name="navigasyon", namespace="", output="screen",
            parameters=[params, clock], composable_node_descriptions=[*(part(*n) for n in NODES), manager],
        ),
        # Stereo tarama yalnız kameranın baktığı yönü görür, direk öne ve aşağı çevrilir
        Node(package="igdir_vision", executable="look", output="screen", parameters=[{"donus": 0.0, "egim": -20.0}]),
    ]


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription([
        DeclareLaunchArgument("map", description="Harita dosyası (.yaml)"),
        DeclareLaunchArgument("sim", default_value="false", choices=["true", "false"], description="Gazebo saatiyle çalış"),
        OpaqueFunction(function=start),
    ])
