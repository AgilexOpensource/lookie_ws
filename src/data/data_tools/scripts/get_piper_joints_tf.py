#!/usr/bin/env python3
# -*-coding:utf8-*-
# 本节点是录包工具，对图像进行压缩并发布以及tf的计算。
Version = "0.1.0"

from matplotlib.colors import NoNorm
import rclpy
import rclpy.executors
from rclpy.node import Node
from sensor_msgs.msg import Image, CompressedImage
from cv_bridge import CvBridge
import cv2
import numpy as np
import std_msgs
from std_msgs.msg import Header

from sensor_msgs.msg import JointState
from geometry_msgs.msg import Pose, PoseStamped, Quaternion

import std_msgs.msg
import tf_transformations
from tf2_ros import TransformBroadcaster
from geometry_msgs.msg import TransformStamped

class PiperInfo(Node):
    def __init__(self):
        super().__init__("get_piper_joints_tf_node")
        
        self.declare_parameter('publish_end_pose_tf', False)
        self.declare_parameter('use_topic_stamp', False)    # True
        self.publish_end_pose_tf = self.get_parameter('publish_end_pose_tf').get_parameter_value().bool_value
        self.use_topic_stamp = self.get_parameter('use_topic_stamp').get_parameter_value().bool_value
        self.get_logger().info(f"publish_end_pose_tf: {self.publish_end_pose_tf}")
        self.get_logger().info(f"use_topic_stamp is: {self.use_topic_stamp}")

        self.tf_broadcaster = TransformBroadcaster(self)

        self.left_end_pose_sub = self.right_end_pose_sub = None
        if self.publish_end_pose_tf:
            if (self.use_topic_stamp):
                self.left_end_pose_sub = self.create_subscription(PoseStamped, "/puppet/end_pose_left", self.left_end_pose_stamp_callback, 1000)
                self.right_end_pose_sub = self.create_subscription(PoseStamped, "/puppet/end_pose_right", self.right_end_pose_stamp_callback, 1000)
            else:
                self.left_end_pose_sub = self.create_subscription(Pose, "/piper_left_ctrl_node/end_pose", self.left_end_pose_callback, 1000)
                self.right_end_pose_sub = self.create_subscription(Pose, "/piper_right_ctrl_node/end_pose", self.right_end_pose_callback, 1000)
        self.left_joints_sub = self.create_subscription(JointState, "/puppet/joint_left", self.left_joints_callback, 1000)
        self.right_joints_sub = self.create_subscription(JointState, "/puppet/joint_right", self.right_joints_callback, 1000)

    def left_end_pose_stamp_callback(self, msg=PoseStamped()):
        self.transform_pose_and_publish(msg.pose, msg.header.stamp, "left_base", "left_end_effector")

    def right_end_pose_stamp_callback(self, msg=PoseStamped()):
        self.transform_pose_and_publish(msg.pose, msg.header.stamp, "right_base", "right_end_effector")

    def left_end_pose_callback(self, msg=Pose()):
        self.transform_pose_and_publish(msg, self.get_clock().now().to_msg(), "left_base", "left_end_effector")

    def right_end_pose_callback(self, msg=Pose()):
        self.transform_pose_and_publish(msg, self.get_clock().now().to_msg(), "right_base", "right_end_effector")

    def left_joints_callback(self, msg=JointState()):
        self.publish_joints_transform(msg, "left")

    def right_joints_callback(self, msg=JointState()):
        self.publish_joints_transform(msg, "right")

    def transform_pose_and_publish(self, pose=Pose(), stamp=std_msgs.msg.Header.stamp, frame_id="", child_frame_id=""):
        transform = TransformStamped()
        transform.header.stamp = stamp
        transform.header.frame_id = frame_id
        transform.child_frame_id = child_frame_id
        transform.transform.translation.x = pose.position.x
        transform.transform.translation.y = pose.position.y
        transform.transform.translation.z = pose.position.z
        transform.transform.rotation = pose.orientation
        self.tf_broadcaster.sendTransform(transform)

    # joint_base -> joint0_link  [Yaw]-1.5707963    z 0.123
    # joint0_link -> joint1_link -[Pitch]   roll 1.5707963 yaw -1.5707963
    # joint1_link -> joint2_link [Yaw]+0.101    x 0.284 y 0.029
    # joint2_link -> joint3_link [Pitch]    roll -1.5707963 yaw 1.383 x -0.242 y 0.069
    # joint3_link -> joint4_link -[Pitch]   roll 1.5707963
    # joint4_link -> joint5_link -[Pitch]   roll 1.5707963 yaw 3.1415926 y 0.091


    # joint_base -> joint0_link  [Yaw]    z 0.123
    # joint0_link -> joint1_link -[Pitch]-0.1359   roll 1.5707963 yaw 3.1415926
    # joint1_link -> joint2_link [Yaw]-1.7939    x 0.28503
    # joint2_link -> joint3_link -[Pitch]    roll 1.5707963 x -0.021984 y -0.25075
    # joint3_link -> joint4_link [Pitch]   roll -1.5707963
    # joint4_link -> joint5_link -[Pitch]   roll 1.5707963  y -0.091

    def publish_joints_transform(self, msg=JointState(), joint_name="left"):
        # msg.position[0]=msg.position[1]=msg.position[2]=msg.position[3]=msg.position[4]=msg.position[5]=0
        self.create_transform_and_publish(yaw=msg.position[0] , z=0.123, stamp=msg.header.stamp,
                                          frame_id=joint_name+"_base", child_frame_id=joint_name+"_joint0_link")
        
        self.create_transform_and_publish(pitch=-msg.position[1]-0.1359, roll=1.5707963, yaw=3.1415926, stamp=msg.header.stamp,
                                          frame_id=joint_name+"_joint0_link", child_frame_id=joint_name+"_joint1_link")
        
        self.create_transform_and_publish(yaw=msg.position[2]-1.7939, x=0.28503, stamp=msg.header.stamp, 
                                          frame_id=joint_name+"_joint1_link", child_frame_id=joint_name+"_joint2_link")
        
        self.create_transform_and_publish(pitch=-msg.position[3], roll=1.5707963, x=-0.02198, y=-0.25075, stamp=msg.header.stamp,
                                          frame_id=joint_name+"_joint2_link", child_frame_id=joint_name+"_joint3_link")
        
        self.create_transform_and_publish(pitch=msg.position[4], roll=-1.5707963, stamp=msg.header.stamp, 
                                          frame_id=joint_name+"_joint3_link", child_frame_id=joint_name+"_joint4_link")
        
        self.create_transform_and_publish(pitch=-msg.position[5], roll=1.5707963, y=-0.091, stamp=msg.header.stamp,
                                          frame_id=joint_name+"_joint4_link", child_frame_id=joint_name+"_joint5_link")
                                                                         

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

if __name__=="__main__":
    main()
