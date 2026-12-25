"""Gazebo'daki rover. Donanımla aynı düğümler çalışır, yalnız sensör ve motorlar simülasyondan gelir.

    ros2 launch igdir_bringup sim.launch.py                    deneme alanı, Gazebo penceresiyle
    ros2 launch igdir_bringup sim.launch.py dunya:=mars        üretilen Mars arazisi
    ros2 launch igdir_bringup sim.launch.py pencere:=false     penceresiz

Haritalama, navigasyon ve görev dosyaları bu çalışırken `sim:=true` ile eklenir.
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def include(package: str, name: str, **args) -> IncludeLaunchDescription:
    path = Path(get_package_share_directory(package)) / "launch" / name
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(str(path)), launch_arguments=args.items())


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription([
        DeclareLaunchArgument("dunya", default_value="saha", choices=["saha", "mars"], description="Gazebo dünyası"),
        DeclareLaunchArgument("pencere", default_value="true", choices=["true", "false"], description="Gazebo penceresi açılsın mı"),
        DeclareLaunchArgument("kopru", default_value="true", choices=["true", "false"], description="Platform için rosbridge açılsın mı"),
        DeclareLaunchArgument("port", default_value="9090", description="rosbridge portu"),
        # Simülasyondaki rover ağdaki gerçek rover'la karışmasın
        SetEnvironmentVariable("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST"),
        include("igdir_gazebo", "world.launch.py", dunya=LaunchConfiguration("dunya"), pencere=LaunchConfiguration("pencere")),
        include("igdir_bringup", "rover.launch.py", kaynak="gazebo", kopru=LaunchConfiguration("kopru"), port=LaunchConfiguration("port")),
    ])
