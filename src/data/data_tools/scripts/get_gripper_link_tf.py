#!/usr/bin/env python3
# -*-coding:utf8-*-
# 本节点是录包工具，对图像进行压缩并发布以及tf的计算。
Version = "0.1.0"

import rclpy
from rclpy.node import Node
import std_msgs

from sensor_msgs.msg import JointState
from geometry_msgs.msg import Pose, PoseStamped, Quaternion, Vector3Stamped

import std_msgs.msg
import tf_transformations
from tf2_ros import TransformBroadcaster
from geometry_msgs.msg import TransformStamped

import functools


class PiperInfo(Node):
    def __init__(self):
        super().__init__("get_piper_link_tf_node")
        
        # self.declare_parameter('use_sim_time', True)
        self.declare_parameter('use_topic_stamp', False)    # True
        self.declare_parameter('gripper_length', 0.14)
        self.declare_parameter('align_urdf', False)
        self.use_topic_stamp = self.get_parameter('use_topic_stamp').get_parameter_value().bool_value
        self.gripper_length = self.get_parameter('gripper_length').get_parameter_value().double_value
        self.align_urdf = self.get_parameter('align_urdf').get_parameter_value().bool_value
        self.get_logger().info(f"use_topic_stamp: {self.use_topic_stamp}")
        self.get_logger().info(f"align_urdf: {self.align_urdf}")

        self.tf_broadcaster = TransformBroadcaster(self)

        self.left_joints_sub = self.create_subscription(JointState, "/puppet/joint_left", functools.partial(self.publish_joints_transform, joint_name="left"), 1000)
        self.right_joints_sub = self.create_subscription(JointState, "/puppet/joint_right", functools.partial(self.publish_joints_transform, joint_name="right"), 1000)
        self.aruco_position_sub = self.create_subscription(Vector3Stamped, "/aruco_single/position", self.publish_aruco_transform, 1000)
        self.aruco_position_sub = self.create_subscription(PoseStamped, "/aruco_single/pose", self.publish_aruco_pose_transform, 1000)

    def left_joints_callback(self, msg: JointState, joint_name):
        print(joint_name)
        # self.publish_joints_transform(msg, "left")

    def right_joints_callback(self, msg: JointState, joint_name):
        print(joint_name)
        self.publish_joints_transform(msg, "right")

    def publish_aruco_transform(self, msg: Vector3Stamped):
        self.create_transform_and_publish(x=msg.vector.x, y=msg.vector.y, z=msg.vector.z, stamp=msg.header.stamp,
                                          frame_id="camera_link", child_frame_id="aruco_link")
        
    def publish_aruco_pose_transform(self, msg: PoseStamped):
        transform = TransformStamped()
        transform.header.stamp = msg.header.stamp
        if not self.use_topic_stamp:
            transform.header.stamp = self.get_clock().now().to_msg()
        transform.header.frame_id = "camera_link"
        transform.child_frame_id = "aruco_link"
        transform.transform.translation.x = msg.pose.position.x
        transform.transform.translation.y = msg.pose.position.y
        transform.transform.translation.z = msg.pose.position.z
        transform.transform.rotation.x = msg.pose.orientation.x
        transform.transform.rotation.y = msg.pose.orientation.y
        transform.transform.rotation.z = msg.pose.orientation.z
        transform.transform.rotation.w = msg.pose.orientation.w

        self.tf_broadcaster.sendTransform(transform)


    # - Translation: [0.000, 0.019, 0.135]
    # - Rotation: in Quaternion [0.000, 0.707, -0.707, -0.000]
    # - Rotation: in RPY (radian) [-1.571, 0.000, 3.142]

    # joint5_link -> joint6_link [y]   roll 1.5707963  yaw 3.1415926   z 0.135
    # joint5_link -> joint7_link -[y]   roll 1.5707963  yaw 0  z 0.135
    def publish_joints_transform(self, msg=JointState(), joint_name="left"):
        if not self.align_urdf:
            self.create_transform_and_publish(y=msg.position[6]/2, roll=1.5707963, yaw=3.1415926, z=self.gripper_length, stamp=msg.header.stamp,
                                            frame_id=f"{joint_name}_joint5_link", child_frame_id=joint_name+"_joint7_link")	# _end_effector
            self.create_transform_and_publish(y=-msg.position[6]/2, roll=1.5707963, yaw=0, z=self.gripper_length, stamp=msg.header.stamp,
                                            frame_id=f"{joint_name}_joint5_link", child_frame_id=joint_name+"_joint6_link")
        else:
            self.create_transform_and_publish(y=-msg.position[6]/2, roll=1.5707963, yaw=3.1415926, z=self.gripper_length, stamp=msg.header.stamp,
                                            frame_id=f"{joint_name}_joint5_link", child_frame_id=joint_name+"_joint6_link")	# _end_effector
            self.create_transform_and_publish(y=msg.position[6]/2, roll=-1.5707963, yaw=3.1415926, z=self.gripper_length, stamp=msg.header.stamp,
                                            frame_id=f"{joint_name}_joint5_link", child_frame_id=joint_name+"_joint7_link")


    def create_transform_and_publish(self, x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0, stamp=std_msgs.msg.Header.stamp, frame_id="", child_frame_id=""):
        transform = TransformStamped()
        transform.header.stamp = stamp
        if not self.use_topic_stamp:
            transform.header.stamp = self.get_clock().now().to_msg()
        transform.header.frame_id = frame_id
        transform.child_frame_id = child_frame_id
        transform.transform.translation.x = x
        transform.transform.translation.y = y
        transform.transform.translation.z = z
        quat = tf_transformations.quaternion_from_euler(roll, pitch, yaw)
        transform.transform.rotation = Quaternion(x=quat[0], y=quat[1], z=quat[2], w=quat[3])
        self.tf_broadcaster.sendTransform(transform)

def main(args=None):
    print("version: %s" % Version)
    rclpy.init(args=args)

    piper_info_node = PiperInfo()

    try:
        rclpy.spin(piper_info_node)
    except KeyboardInterrupt:
        pass    
    finally:
        piper_info_node.destroy_node()

        if rclpy.ok():
            rclpy.shutdown()

print(__name__)
if __name__=="__main__":
    main()
