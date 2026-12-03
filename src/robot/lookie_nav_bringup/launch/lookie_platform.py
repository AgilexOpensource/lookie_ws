"""Lookie 机型到 agx_3dnav_bringup 机器人参数的映射。

本包的 launch 只做一件事：按 $LOOKIE_MODEL（或 platform:=）查 config/platforms.yaml，
算出外参、车体轮廓、Nav2 参数与整机的速度输出话题，再 include agx_3dnav_bringup 的同名 launch。
命令行上的其他参数（mode:=、map:=、rviz:= 等）原样对被 include 的 launch 生效。
"""

import os

import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

PACKAGE_NAME = 'lookie_nav_bringup'
NAV_PACKAGE = 'agx_3dnav_bringup'


def share_path(*parts):
    return os.path.join(get_package_share_directory(PACKAGE_NAME), *parts)


def load_platforms():
    with open(share_path('config', 'platforms.yaml'), encoding='utf-8') as stream:
        return yaml.safe_load(stream)


def platform_from_model(platforms):
    """从 $LOOKIE_MODEL 的机型目录名推出平台，与 lookie_ros 的约定一致。"""
    model = os.environ.get('LOOKIE_MODEL', '').strip()
    choices = ', '.join(sorted(platforms))
    if not model:
        raise RuntimeError(
            f'未设置 LOOKIE_MODEL（可选平台：{choices}）；见 lookie_bringup README，或显式传 platform:=')
    for name in platforms:
        if f'pf-lookie_{name}_' in model:
            return name
    raise RuntimeError(f'无法从 LOOKIE_MODEL={model!r} 判断平台（可选：{choices}）；或显式传 platform:=')


def platform_profile(context):
    platforms = load_platforms()
    name = LaunchConfiguration('platform').perform(context).strip() or platform_from_model(platforms)
    if name not in platforms:
        raise RuntimeError(f'未知平台 {name!r}，可选值：{", ".join(sorted(platforms))}')
    profile = dict(platforms[name])
    namespace = LaunchConfiguration('namespace').perform(context).strip().strip('/')
    profile['namespace'] = namespace or str(profile.get('namespace') or name).strip('/')
    return profile


def robot_arguments(context, profile):
    """agx_3dnav_bringup 的机器人参数，速度发到 /<ns>/navigation/cmd_vel；命令行上的同名参数优先。"""
    x, y, z = profile['lidar_xyz']
    arguments = {
        'base_link_height': str(profile['base_link_height']),
        'lidar_x': str(x),
        'lidar_y': str(y),
        'lidar_z': str(z),
        'footprint': str(profile['footprint']),
        'nav2_params_file': profile['nav2_params_file'],
        'cmd_vel_topic': f"/{profile['namespace']}/navigation/cmd_vel",
        'max_linear_velocity': str(profile['max_linear_velocity']),
        'max_angular_velocity': str(profile['max_angular_velocity']),
    }
    for name in arguments:
        if context.launch_configurations.get(name, '').strip():
            arguments[name] = context.launch_configurations[name].strip()
    return arguments


def include_nav(launch_file, arguments):
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(
            get_package_share_directory(NAV_PACKAGE), 'launch', launch_file)),
        launch_arguments=arguments.items(),
    )


def bridge_robot_model(profile):
    """把导航的 base_footprint 静态挂到项目 URDF 的 <ns>/base_footprint。

    仅在底盘不发布 <ns>/odom -> <ns>/base_footprint 时使用，否则该 frame 会有两个父节点。
    """
    return Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='static_tf_bridge_robot_model',
        arguments=[
            '--frame-id', 'base_footprint',
            '--child-frame-id', f"{profile['namespace']}/base_footprint",
        ],
        output='screen',
    )


def as_bool(value):
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


def wrap(launch_file, bridge=False):
    """生成一个包装 agx_3dnav_bringup/<launch_file> 的 LaunchDescription。"""

    def setup(context, *args, **kwargs):
        profile = platform_profile(context)
        actions = []
        if bridge and as_bool(LaunchConfiguration('bridge_robot_model').perform(context)):
            actions.append(bridge_robot_model(profile))
        actions.append(include_nav(launch_file, robot_arguments(context, profile)))
        return actions

    arguments = [
        DeclareLaunchArgument(
            'platform', default_value='',
            description='config/platforms.yaml 的条目（neo / trio），空值按 $LOOKIE_MODEL 推出。'),
        DeclareLaunchArgument(
            'namespace', default_value='',
            description='项目侧命名空间（与 lookie_bringup 的 namespace 同义），空值取平台默认；'
                        '决定速度输出话题与 bridge_robot_model 的 frame 前缀。'),
    ]
    if bridge:
        arguments.append(DeclareLaunchArgument(
            'bridge_robot_model', default_value='false',
            description='把导航 base_footprint 接到项目 URDF 的 <ns>/base_footprint。'))
    return LaunchDescription([*arguments, OpaqueFunction(function=setup)])
