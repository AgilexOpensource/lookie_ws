"""Launch the chassis IMU (CAN) and the head IMU (serial) under their own namespaces.

Each IMU owns a root-level namespace (`/imu_chassis`, `/imu_head`) so consumers can
subscribe to a fixed sensor topic that does not move with the robot namespace. The driver
launch files do not expose a namespace argument, so both nodes are started directly here
with a bringup-owned parameter file. Run with no arguments to start both.
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

# Keeps the driver node names intact so parameter roots stay predictable.
CHASSIS_NAMESPACE = "imu_chassis"
HEAD_NAMESPACE = "imu_head"


def _default_params(name):
    return os.path.join(get_package_share_directory("imu_bringup"), "config", name)


def generate_launch_description():
    chassis_namespace = LaunchConfiguration("chassis_namespace")
    head_namespace = LaunchConfiguration("head_namespace")
    chassis = LaunchConfiguration("chassis")
    head = LaunchConfiguration("head")
    chassis_params = LaunchConfiguration("chassis_params")
    head_params = LaunchConfiguration("head_params")

    declared_args = [
        DeclareLaunchArgument(
            "chassis_namespace",
            default_value=CHASSIS_NAMESPACE,
            description="Namespace of the chassis IMU topics, e.g. imu_chassis/*.",
        ),
        DeclareLaunchArgument(
            "head_namespace",
            default_value=HEAD_NAMESPACE,
            description="Namespace of the head IMU topics, e.g. imu_head/*.",
        ),
        DeclareLaunchArgument(
            "chassis", default_value="true", description="Start the chassis IMU on CAN."
        ),
        DeclareLaunchArgument(
            "head", default_value="true", description="Start the head IMU on the serial port."
        ),
        DeclareLaunchArgument(
            "chassis_params",
            default_value=_default_params("chassis_imu.yaml"),
            description="Parameter file for the chassis IMU.",
        ),
        DeclareLaunchArgument(
            "head_params",
            default_value=_default_params("head_imu.yaml"),
            description="Parameter file for the head IMU.",
        ),
    ]

    chassis_node = Node(
        package="hi04_ros",
        executable="hi04_node",
        name="hi04_node",
        namespace=chassis_namespace,
        parameters=[chassis_params],
        output="screen",
        condition=IfCondition(chassis),
    )

    head_node = Node(
        package="hipnuc_imu",
        executable="talker",
        name="IMU_publisher",
        namespace=head_namespace,
        parameters=[head_params],
        output="screen",
        emulate_tty=True,
        condition=IfCondition(head),
    )

    return LaunchDescription(declared_args + [chassis_node, head_node])
