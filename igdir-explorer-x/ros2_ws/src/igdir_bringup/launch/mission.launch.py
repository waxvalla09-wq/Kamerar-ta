"""Tam görev: navigasyon, algılama ve MERAK-5. Çalışan rover'a ya da simülasyona eklenir.

    ros2 launch igdir_bringup mission.launch.py map:=$HOME/harita.yaml
    ros2 launch igdir_bringup mission.launch.py map:=$HOME/harita.yaml sim:=true

Görev, platformun Canlı operasyon sayfasından ya da /mission/command konusundan başlatılır.
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description() -> LaunchDescription:
    here = Path(get_package_share_directory("igdir_bringup")) / "launch"
    return LaunchDescription([
        DeclareLaunchArgument("map", description="Harita dosyası (.yaml)"),
        DeclareLaunchArgument("sim", default_value="false", choices=["true", "false"], description="Gazebo saatiyle çalış"),
        IncludeLaunchDescription(PythonLaunchDescriptionSource(str(here / "nav.launch.py")), launch_arguments={"map": LaunchConfiguration("map"), "sim": LaunchConfiguration("sim")}.items()),
        Node(package="igdir_vision", executable="detector", output="screen"),
        Node(package="igdir_merak5", executable="mission", output="screen"),
    ])
