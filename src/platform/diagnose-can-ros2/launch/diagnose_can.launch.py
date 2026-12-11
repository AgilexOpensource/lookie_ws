import os

import launch_ros.actions
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration


configurable_parameters = [
    {
        "name": "config",
        "default": os.path.join(
            get_package_share_directory("diagnose_can_ros2"),
            "config",
            "can_devices.yaml",
        ),
        "description": "YAML file listing CAN interfaces, bitrate and min_fps",
    },
    {
        "name": "namespace",
        "default": "",
        "description": "Prefix added in front of diagnostics/can. Example: lookie -> /lookie/diagnostics/can",
    },
]


def declare_configurable_parameters(parameters):
    return [
        DeclareLaunchArgument(
            param["name"],
            default_value=param["default"],
            description=param["description"],
        )
        for param in parameters
    ]


def set_configurable_parameters(parameters):
    return dict([(param["name"], LaunchConfiguration(param["name"])) for param in parameters])


def launch_setup(context, params):
    node_params = {key: value for key, value in params.items() if key != "namespace"}
    return [
        launch_ros.actions.Node(
            package="diagnose_can_ros2",
            namespace=params["namespace"],
            name="diagnostic_can_devices",
            executable="diagnostic_can_devices_node.py",
            parameters=[node_params],
            output="screen",
            emulate_tty=True,
        )
    ]


def generate_launch_description():
    return LaunchDescription(declare_configurable_parameters(configurable_parameters) + [
        OpaqueFunction(function=launch_setup, kwargs={"params": set_configurable_parameters(configurable_parameters)})
    ])
