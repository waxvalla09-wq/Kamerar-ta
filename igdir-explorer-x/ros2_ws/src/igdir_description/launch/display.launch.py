"""Rover modelini eklem sürgüleriyle RViz'de gösterir. Donanım ve simülasyon gerekmez.

    ros2 launch igdir_description display.launch.py
"""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node

from igdir.robot import urdf


def generate_launch_description() -> LaunchDescription:
    share = Path(get_package_share_directory("igdir_description"))
    return LaunchDescription([
        Node(package="robot_state_publisher", executable="robot_state_publisher", parameters=[{"robot_description": urdf.build()}]),
        Node(package="joint_state_publisher_gui", executable="joint_state_publisher_gui"),
        Node(package="rviz2", executable="rviz2", arguments=["-d", str(share / "rviz" / "model.rviz")]),
    ])
