"""Haritalama. Çalışan rover'a ya da simülasyona eklenir.

    ros2 launch igdir_bringup slam.launch.py                 rover hizmeti açıkken
    ros2 launch igdir_bringup slam.launch.py sim:=true       sim.launch.py açıkken
    ros2 run nav2_map_server map_saver_cli -f ~/harita       haritayı kaydeder
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, EmitEvent, RegisterEventHandler
from launch.events import matches_action
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import LifecycleNode
from launch_ros.event_handlers import OnStateTransition
from launch_ros.events.lifecycle import ChangeState
from launch_ros.parameter_descriptions import ParameterValue
from lifecycle_msgs.msg import Transition


def generate_launch_description() -> LaunchDescription:
    params = str(Path(get_package_share_directory("igdir_bringup")) / "config" / "slam.yaml")
    clock = {"use_sim_time": ParameterValue(LaunchConfiguration("sim"), value_type=bool)}
    slam = LifecycleNode(package="slam_toolbox", executable="async_slam_toolbox_node", name="slam_toolbox", namespace="", output="screen", parameters=[params, {"use_lifecycle_manager": False}, clock])

    def change(transition: int) -> EmitEvent:
        return EmitEvent(event=ChangeState(lifecycle_node_matcher=matches_action(slam), transition_id=transition))

    return LaunchDescription([
        DeclareLaunchArgument("sim", default_value="false", choices=["true", "false"], description="Gazebo saatiyle çalış"),
        # Olay, düğüm açılmadan önce tanımlanmalıdır
        RegisterEventHandler(OnStateTransition(target_lifecycle_node=slam, start_state="configuring", goal_state="inactive", entities=[change(Transition.TRANSITION_ACTIVATE)])),
        slam,
        change(Transition.TRANSITION_CONFIGURE),
    ])
