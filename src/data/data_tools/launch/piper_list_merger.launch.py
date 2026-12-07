#!/usr/bin/env python3

from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    # 声明启动参数
    piper1_topic_arg = DeclareLaunchArgument(
        'piper1_topic',
        default_value='/master/joint_left',
        description='左主臂'
    )
    
    piper2_topic_arg = DeclareLaunchArgument(
        'piper2_topic',
        default_value='/master/joint_right',
        description='右主臂'
    )
    
    piper3_topic_arg = DeclareLaunchArgument(
        'piper3_topic',
        default_value='/puppet/joint_left',
        description='左从臂'
    )
    
    piper4_topic_arg = DeclareLaunchArgument(
        'piper4_topic',
        default_value='/puppet/joint_right',
        description='右从臂'
    )
    
    output_topic_arg = DeclareLaunchArgument(
        'output_topic',
        default_value='/piper_list',
        description='合并后的PiperList消息输出话题名称'
    )
    
    sync_timeout_arg = DeclareLaunchArgument(
        'sync_timeout',
        default_value='0.1',
        description='时间同步超时时间（秒）'
    )
    
    # 创建PiperListMerger节点
    piper_list_merger_node = Node(
        package='data_tools',
        executable='data_tools_piper_list_merger',
        name='piper_list_merger',
        output='screen',
        parameters=[{
            'piper1_topic': LaunchConfiguration('piper1_topic'),
            'piper2_topic': LaunchConfiguration('piper2_topic'),
            'piper3_topic': LaunchConfiguration('piper3_topic'),
            'piper4_topic': LaunchConfiguration('piper4_topic'),
            'output_topic': LaunchConfiguration('output_topic'),
            'sync_timeout': LaunchConfiguration('sync_timeout'),
        }],
        remappings=[
            # 可以在这里添加话题重映射
        ]
    )
    
    return LaunchDescription([
        piper1_topic_arg,
        piper2_topic_arg,
        piper3_topic_arg,
        piper4_topic_arg,
        output_topic_arg,
        sync_timeout_arg,
        piper_list_merger_node,
    ])
