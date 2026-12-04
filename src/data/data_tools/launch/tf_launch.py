from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, LogInfo
from launch_ros.actions import Node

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


        # left_end_effector -> camera_left_wrist    左臂末端 -> 左腕部相机
        Node(package='tf2_ros', executable='static_transform_publisher', name='piper_left_end_to_camera_left', output='log',
            arguments=[
'--x', '-0.06821021653193031',
'--y', '0.00313649560496234',
'--z', '0.03992027821781295',
'--roll', '-0.5548721732124593',
'--pitch', '0.011315526508239072',
'--yaw', '-1.5555403238112706',
                       '--frame-id', 'left_end_effector',
                       '--child-frame-id', 'camera_left_wrist'],),

        #  right_end_effector -> camera_right_wrist    右臂末端 -> 右腕部相机
        Node(package='tf2_ros',executable='static_transform_publisher', name='piper_right_end_to_camera_right', output='log',
            arguments=[
'--x', '-0.06935405857905934',
'--y', '0.00046242079685783477',
'--z', '0.040669672451325994',
'--roll', '-0.5926778734989778',
'--pitch', '0.00788234467719585',
'--yaw', '-1.5544818874382005',
                       '--frame-id', 'right_end_effector',
                       '--child-frame-id', 'camera_right_wrist'],), 

        # left_base -> camera_front    左臂底座 -> 中右相机
        Node(package='tf2_ros', executable='static_transform_publisher', name='camera_center_base_to_camera_mid', output='log',
            arguments=[
'--x', '0.007863902667967493',
'--y', '-0.3158337945607913',
'--z', '0.5218528357951095',
'--roll', '-2.3384449415189446',
'--pitch', '0.024887193808259326',
'--yaw', '-1.5531070658067287',
                       '--frame-id', 'left_base',
                       '--child-frame-id', 'camera_front'],),

        # left_base -> camera_front_left   左臂底座 -> 中左相机
        Node(package='tf2_ros', executable='static_transform_publisher', name='camera_center_base_to_camera_mid2', output='log',
            arguments=[
'--x', '-0.009073983150492695',
'--y', '-0.2661585404909821',
'--z', '0.5170573750381424',
'--roll', '2.303888693939561',
'--pitch', '-0.00537384565670662',
'--yaw', '1.490476208664738',
		       '--frame-id', 'left_base',
                       '--child-frame-id', 'camera_front_left'],),

       # camera_front -> right_base    中右相机 -> 右臂底座
        Node(package='tf2_ros', executable='static_transform_publisher', name='camera_center_base_to_camera_mid', output='log',
            arguments=[
'--x', '0.31984593148001544',
'--y', '0.35418207617269887',
'--z', '0.3560544544713166',
'--roll', '-3.1412254012491094',
'--pitch', '-0.7787941267837901',
'--yaw', '-1.6537266623783795',
                       '--frame-id', 'camera_front',
                       '--child-frame-id', 'right_base'],),
        ])
