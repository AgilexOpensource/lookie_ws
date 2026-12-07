
from tkinter.tix import Tree

from sympy import true
from launch import LaunchDescription
# from launch_ros.actions import Node, IncludeLaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch.actions import IncludeLaunchDescription
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
import os

def generate_launch_description():
    return LaunchDescription([
        Node(
            package='data_tools', 
            executable='get_piper_joints_tf.py', 
            name="get_piper_joints_tf_node",
            output='screen',
            parameters=[{
                'publish_end_pose_tf': True,
                'use_topic_stamp': True,
            }],
        ),

        Node(
            package='data_tools', 
            executable='get_gripper_link_tf.py', 
            name="get_gripper_link_tf_node",
            output='screen',
            parameters=[{
                'use_topic_stamp': True,
                'align_urdf': False,
            }],
        ),
        Node(
            package='data_tools', 
            executable='check_camera_tf.py', 
            name="check_camera_tf_left_node",
            output='screen',
            parameters=[{
                'camera_locate': "left",
                'camera_locate_name': "l",
                'use_compress_name': False,
            }],
        ),
        Node(
            package='data_tools', 
            executable='check_camera_tf.py', 
            name="check_camera_tf_front_node",
            output='screen',
            parameters=[{
                'camera_locate': "front",
                'camera_locate_name': "f",
                'use_compress_name': False,
            }],
        ),
        Node(
            package='data_tools', 
            executable='check_camera_tf.py', 
            name="check_camera_tf_right_node",
            output='screen',
            parameters=[{
                'camera_locate': "right",
                'camera_locate_name': "r",
                'use_compress_name': False,
            }],
        ),
        Node(
            package='data_tools', 
            executable='check_camera_tf.py', 
            name="check_camera_tf_front_left_node",
            output='screen',
            parameters=[{
                'camera_locate': "front_left",
                'camera_locate_name': "fl",
                'use_compress_name': False,
            }],
        ),
    ])

