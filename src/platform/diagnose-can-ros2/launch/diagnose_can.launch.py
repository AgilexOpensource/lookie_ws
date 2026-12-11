import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    default_config = os.path.join(
        get_package_share_directory("diagnose_can_ros2"),
        "config",
        "can_devices.yaml",
    )
    config = LaunchConfiguration("config")
    return LaunchDescription([
        DeclareLaunchArgument(
            "config",
            default_value=default_config,
            description="YAML file listing CAN interfaces, bitrate and min_fps",
        ),
        Node(
            package="diagnose_can_ros2",
            executable="diagnostic_can_devices_node.py",
            name="diagnostic_can_devices",
            output="screen",
            arguments=["--config", config],
        ),
    ])
