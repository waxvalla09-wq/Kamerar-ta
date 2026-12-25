"""Gazebo'yu açar, rover'ı yerleştirir, ROS köprüsünü kurar. Doğrudan değil `sim.launch.py` ile kullanılır."""

import os
from pathlib import Path

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchContext, LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction, SetEnvironmentVariable, Shutdown
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

from igdir.robot import urdf
from igdir_gazebo import worlds
from igdir_gazebo.bridge import services, topics


def start(context: LaunchContext) -> list:
    name = LaunchConfiguration("dunya").perform(context)
    out = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "igdir" / "gazebo"
    out.mkdir(parents=True, exist_ok=True)
    sdf, model, bridge = out / f"{name}.sdf", out / "rover.urdf", out / "kopru.yaml"
    sdf.write_text(worlds.saha() if name == "saha" else worlds.mars(out))
    model.write_text(urdf.build(sim=True))
    bridge.write_text(yaml.safe_dump(topics()))
    height = worlds.start_height(name)

    # Ağların adresi (package://igdir_description/...) Gazebo'da bu klasörün altında aranır
    share = str(Path(get_package_share_directory("igdir_description")).parent)
    paths = os.pathsep.join(p for p in (share, os.environ.get("GZ_SIM_RESOURCE_PATH", "")) if p)
    window = [] if LaunchConfiguration("pencere").perform(context) == "true" else ["-s", "--headless-rendering"]
    return [
        SetEnvironmentVariable("GZ_SIM_RESOURCE_PATH", paths),
        ExecuteProcess(cmd=["gz", "sim", "-r", *window, str(sdf)], output="screen", on_exit=Shutdown()),
        Node(package="ros_gz_sim", executable="create", output="screen", arguments=["-world", name, "-file", str(model), "-name", "rover", "-z", f"{height + 0.03:.3f}"]),
        Node(package="ros_gz_bridge", executable="parameter_bridge", name="gz_koprusu", output="screen", parameters=[{"config_file": str(bridge), "use_sim_time": True}]),
        Node(package="ros_gz_bridge", executable="parameter_bridge", name="gz_hizmetleri", output="screen", arguments=services(name)),
        Node(package="igdir_gazebo", executable="stones", output="screen", parameters=[{"dunya": name}]),
    ]


def generate_launch_description() -> LaunchDescription:
    return LaunchDescription([
        DeclareLaunchArgument("dunya", default_value="saha", choices=["saha", "mars"]),
        DeclareLaunchArgument("pencere", default_value="true", choices=["true", "false"]),
        OpaqueFunction(function=start),
    ])
