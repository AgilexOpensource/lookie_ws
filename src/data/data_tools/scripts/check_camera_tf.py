#!/usr/bin/env python3
# -*-coding:utf8-*-
from math import fabs

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, CompressedImage, CameraInfo
import tf2_ros
from cv_bridge import CvBridge
import numpy as np
import cv2
import cv2.aruco as aruco
import tf_transformations
import math

class TfStruct():
    def __init__(self, transform, num=1, draw_line=False, locate="left"):
        self.transform = transform
        self.num = num
        self.draw_line = draw_line
        self.locate = locate

class TfOverlayNode(Node):
    def __init__(self):
        super().__init__('check_camera_tf')

        self.bridge = CvBridge()
        self.declare_parameter('camera_locate', "left")
        self.declare_parameter('camera_locate_name', "l")
        self.declare_parameter('use_compress_name', True)
        self.camera_locate = self.get_parameter('camera_locate').get_parameter_value().string_value
        self.camera_locate_name = self.get_parameter('camera_locate_name').get_parameter_value().string_value
        self.use_compress_name = self.get_parameter('use_compress_name').get_parameter_value().bool_value
        self.get_logger().info(f"camera_locate: {self.camera_locate}")
        self.get_logger().info(f"camera_locate_name: {self.camera_locate_name}")
        self.get_logger().info(f"use_compress_name: {self.use_compress_name}")

        if self.camera_locate != "front" and self.camera_locate != "front_left":
            self.camera_frame = f"camera_{self.camera_locate}_wrist"
        else:
            self.camera_frame = f"camera_{self.camera_locate}"
        image_topic_name = f'/camera_{self.camera_locate_name}/color/image_raw'
        if self.use_compress_name:
            image_topic_name += "/compressed"
        self.image_sub = self.create_subscription(CompressedImage, image_topic_name, self.image_callback, 1)
        self.camera_info_sub = self.create_subscription(CameraInfo, f'/camera_{self.camera_locate_name}/color/camera_info', self.camera_info_callback, 30)
        self.image_pub = self.create_publisher( Image, f'/camera_{self.camera_locate_name}/color/image_with_tf', 10)

        self.tf_buffer = tf2_ros.Buffer() #cache_time=rclpy.time.Duration(seconds=10)
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.image = None
        self.camera_info = None
        self.latest_msg_header = None

    def camera_info_callback(self, msg):
        self.camera_info = msg

    def image_callback(self, msg: CompressedImage):
        if self.latest_msg_header != None:
            if fabs(msg.header.stamp.sec-self.latest_msg_header.stamp.sec) > 3:
                self.tf_buffer.clear()
        self.latest_msg_header = msg.header

        np_arr = np.frombuffer(msg.data, dtype=np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR) 
        self.image = img
        # self.image = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        self.process_image()

    def process_image(self):
        if self.image is None  or self.camera_info is None:
            print(f"process_image: {self.image is None}, {self.camera_info is None}")
            return

        image_with_overlay = self.image.copy()
        transform = None
        transform_list = []
        try:
            # left gripper
            transform = self.tf_buffer.lookup_transform(f'{self.camera_frame}', f'left_joint7_link', self.latest_msg_header.stamp)
            transform_list.append(TfStruct(transform, 1))
            transform = self.tf_buffer.lookup_transform(f'{self.camera_frame}', f'left_joint6_link', self.latest_msg_header.stamp)
            transform_list.append(TfStruct(transform, 2, True))
        except tf2_ros.TransformException as ex:
            # self.get_logger().warn(f"Transform failed: {ex}")
            pass

        try:
            # right gripper
            transform = self.tf_buffer.lookup_transform(f'{self.camera_frame}', f'right_joint7_link', self.latest_msg_header.stamp)
            transform_list.append(TfStruct(transform, 1, locate="right"))
            transform = self.tf_buffer.lookup_transform(f'{self.camera_frame}', f'right_joint6_link', self.latest_msg_header.stamp)
            transform_list.append(TfStruct(transform, 2, True, locate="right"))
        except tf2_ros.TransformException as ex:
            # self.get_logger().warn(f"Transform failed: {ex}")
            pass

        try:
            # left joints
            for i in range(5, -1, -1):
                transform = self.tf_buffer.lookup_transform(f'{self.camera_frame}', f'left_joint{i}_link', self.latest_msg_header.stamp)
                transform_list.append(TfStruct(transform, 3))
        except tf2_ros.TransformException as ex:
            # self.get_logger().warn(f"Transform failed: {ex}")
            pass

        try:
            # right joints
            for i in range(5, -1, -1):
                transform = self.tf_buffer.lookup_transform(f'{self.camera_frame}', f'right_joint{i}_link', self.latest_msg_header.stamp)
                transform_list.append(TfStruct(transform, 3))
        except tf2_ros.TransformException as ex:
            # self.get_logger().warn(f"Transform failed: {ex}")
            pass

        # try:
        #     # aruco pose
        #     transform = self.tf_buffer.lookup_transform(f'camera_link', "aruco_link", rclpy.time.Time())
        #     transform_list.append(TfStruct(transform, 3))
        # except tf2_ros.TransformException as ex:
        #     pass

        for data in transform_list:
            self.draw_camera_to_base_tf(image_with_overlay, data.transform, data.num, data.draw_line, data.locate)
        self.publish_image_with_tf(image_with_overlay)
        # self.tf_buffer.clear()

    def draw_camera_to_base_tf(self, image, transform, num=1, draw_line=False, locate="left"):
        trans = transform.transform
        tx = trans.translation.x
        ty = trans.translation.y
        tz = trans.translation.z
        orientation_list = [trans.rotation.x, trans.rotation.y, trans.rotation.z, trans.rotation.w]
        rotation_matrix = tf_transformations.quaternion_matrix(orientation_list)[:3, :3]
        camera_matrix = np.array(self.camera_info.k).reshape(3, 3)
        dist_coeffs = np.array(self.camera_info.d)
        rvec,_ = cv2.Rodrigues(rotation_matrix)
        tvec = np.array([tx, ty, tz], dtype=np.float32).reshape(3, 1)

        axis_length = 0.02
        if tz > 0:
            k = self.camera_info.k
            tx_pixel = int(round(tx * k[0] / tz + k[2]))
            ty_pixel = int(round(ty * k[4] / tz + k[5]))
            width, height = self.image.shape[1], self.image.shape[0]
            if tx_pixel < 0 or tx_pixel > width or \
                ty_pixel < 0 or ty_pixel > height:
                # print(f"[{tx_pixel}, {ty_pixel}] out of range ({width}, {height})")
                self.enable_draw = False
                return

            if num == 1:
                # cv2.drawMarker(image, (tx_pixel, ty_pixel), (0, 0, 255), cv2.MARKER_CROSS, 20, 2)
                aruco.drawAxis(image, camera_matrix, dist_coeffs, rvec, tvec, axis_length)
                cv2.putText(image, f"{locate}_left", (tx_pixel - 15, ty_pixel + 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2)
            elif num == 2:
                # cv2.drawMarker(image, (tx_pixel, ty_pixel), (0, 255, 0), cv2.MARKER_CROSS, 20, 2)
                aruco.drawAxis(image, camera_matrix, dist_coeffs, rvec, tvec, axis_length)
                cv2.putText(image, f"{locate}_right", (tx_pixel - 18, ty_pixel + 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 0), 2)
            elif num == 3:
                cv2.drawMarker(image, (tx_pixel, ty_pixel), (255, 255, 0), cv2.MARKER_CROSS, 20, 2)
                # cv2.circle(image, (x_pixel, y_pixel), 10, (0, 255, 0), 1)

            draw_line = False
            if draw_line and self.enable_draw:
                cv2.line(image, (self.last_tx_pixel, self.last_ty_pixel), (tx_pixel, ty_pixel),
                         (0, 200, 255), 2)
                tx1 = self.last_transform.transform.translation.x
                ty1 = self.last_transform.transform.translation.y
                tz1 = self.last_transform.transform.translation.z
                txp = int((self.last_tx_pixel + tx_pixel) / 2)
                typ = int((self.last_ty_pixel + ty_pixel) / 2)
                distance = math.sqrt((tx1 - tx)**2 + (ty1 - ty)**2 + (tz1 - tz)**2)
                distance_str = f"{distance:.3f}m"
                cv2.putText(image, f"{distance:.3f}m", (txp - 18, typ + 40), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 200, 255), 1)

            self.enable_draw = True
            self.last_transform = transform
            self.last_tx_pixel = tx_pixel
            self.last_ty_pixel = ty_pixel

    def publish_image_with_tf(self, image):
        if self.latest_msg_header is None:
            return

        img_msg = self.bridge.cv2_to_imgmsg(image, encoding='bgr8')
        img_msg.header = self.latest_msg_header
        img_msg.header.frame_id = self.camera_frame
        self.image_pub.publish(img_msg)

def main(args=None):
    rclpy.init(args=args)
    node = TfOverlayNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == '__main__':
    main()

