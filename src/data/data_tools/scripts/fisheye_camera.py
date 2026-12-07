#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, CameraInfo
from cv_bridge import CvBridge, CvBridgeError
import cv2
import os
import threading 
from tf2_ros import TransformBroadcaster
from geometry_msgs.msg import TransformStamped


class RosOperator(Node):
    def __init__(self): 
        super().__init__('camera_fisheye')
        self.cap = None
        self.camera_port = None
        self.camera_hz = None
        self.camera_height = None
        self.camera_width = None
        self.bridge = None
        self.camera_color_publisher = None
        self.camera_config_publisher = None
        self.camera_frame_id = None
        self.tf_broadcaster = None
        self.init_ros()

    def init_ros(self):
        self.declare_parameter('camera_port', 6)
        self.declare_parameter('camera_fps', 30)
        self.declare_parameter('camera_height', 480)
        self.declare_parameter('camera_width', 640)
        self.declare_parameter('camera_frame_id', "camera_rgb")
        self.camera_port = self.get_parameter('camera_port').get_parameter_value().integer_value
        self.camera_hz = int(self.get_parameter('camera_fps').get_parameter_value().integer_value)
        self.camera_height = int(self.get_parameter('camera_height').get_parameter_value().integer_value)
        self.camera_width = int(self.get_parameter('camera_width').get_parameter_value().integer_value)
        self.camera_frame_id = self.get_parameter('camera_frame_id').get_parameter_value().string_value
        self.bridge = CvBridge()
        self.camera_color_publisher = self.create_publisher(Image, '/camera_rgb/color/image_raw', 10)
        self.camera_config_publisher = self.create_publisher(CameraInfo, '/camera_rgb/color/camera_info', 10)
        self.tf_broadcaster = TransformBroadcaster(self)

    def init_camera(self):
        symlink_path = '/dev/video' + str(self.camera_port)
        # target_path = os.readlink(symlink_path)
        # target_path = int(target_path[5:])
        # if target_path % 2 == 1:
        #     self.camera_port = target_path - 1
        print("self.camera_port:", self.camera_port)
        self.cap = cv2.VideoCapture(int(self.camera_port))
        self.fourcc = cv2.VideoWriter_fourcc(*'MJPG')
        self.cap.set(cv2.CAP_PROP_FOURCC, self.fourcc)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.camera_width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.camera_height)
        self.cap.set(cv2.CAP_PROP_FPS, self.camera_hz)
        if self.cap.isOpened():
            return True
        else:
            return False
    
    def run(self):
        rate = self.create_rate(self.camera_hz)
        while self.cap.isOpened() and rclpy.ok():
            ret, frame = self.cap.read()
            self.publish_camera_color(frame)
            rate.sleep()

    def publish_camera_color(self, color):
        img = self.bridge.cv2_to_imgmsg(color, "bgr8")
        img.header.frame_id = "camera"
        img.header.stamp = self.get_clock().now().to_msg()
        img.header.frame_id = self.camera_frame_id + "_color"
        self.camera_color_publisher.publish(img)
        camera_info = CameraInfo()
        camera_info.header.frame_id = self.camera_frame_id + "_color"
        camera_info.header.stamp = self.get_clock().now().to_msg()
        self.camera_config_publisher.publish(camera_info)
        t = TransformStamped()
        t.header.stamp = self.get_clock().now().to_msg()
        t.header.frame_id = self.camera_frame_id
        t.child_frame_id = self.camera_frame_id + "_color"
        t.transform.translation.x = 0.0
        t.transform.translation.y = 0.0
        t.transform.translation.z = 0.0
        t.transform.rotation.x = 0.0
        t.transform.rotation.y = 0.0
        t.transform.rotation.z = 0.0
        t.transform.rotation.w = 1.0
        self.tf_broadcaster.sendTransform(t)


def main():
    rclpy.init()
    ros_operator = RosOperator()
    if ros_operator.init_camera():
        print("camera opened")
        thread = threading.Thread(target=ros_operator.run)
        thread.start()
        rclpy.spin(ros_operator)
    else:
        print("camera error")
    rclpy.shutdown()


if __name__ == '__main__':
    main()



# #!/usr/bin/env python3
# import rclpy
# from rclpy.node import Node
# from sensor_msgs.msg import Image, CameraInfo
# from cv_bridge import CvBridge
# import cv2
# import os
# import tf2_ros
# from geometry_msgs.msg import TransformStamped
# from builtin_interfaces.msg import Time

# class RosOperator(Node):
#     def __init__(self):
#         super().__init__('camera_fisheye')
#         self.cap = None
#         self.camera_port = None
#         self.camera_hz = None
#         self.camera_height = None
#         self.camera_width = None
#         self.bridge = CvBridge()
#         self.camera_color_publisher = None
#         self.camera_config_publisher = None
#         self.camera_frame_id = None
#         self.init_ros()

#     def init_ros(self):
#         self.camera_port = self.get_parameter("camera_port").get_parameter_value().integer_value
#         self.camera_hz = self.get_parameter("camera_fps").get_parameter_value().integer_value
#         self.camera_height = self.get_parameter("camera_height").get_parameter_value().integer_value
#         self.camera_width = self.get_parameter("camera_width").get_parameter_value().integer_value
#         self.camera_frame_id = self.get_parameter("camera_frame_id").get_parameter_value().string_value
        
#         self.camera_color_publisher = self.create_publisher(Image, "/camera_rgb/color/image_raw", 10)
#         self.camera_config_publisher = self.create_publisher(CameraInfo, "/camera_rgb/color/camera_info", 10)
#         self.tf_broadcaster = tf2_ros.TransformBroadcaster(self)

#     def init_camera(self):
#         symlink_path = '/dev/video' + str(self.camera_port)
#         target_path = os.readlink(symlink_path)
#         target_path = int(target_path[5:])
#         if target_path % 2 == 1:
#             self.camera_port = target_path - 1
#         self.cap = cv2.VideoCapture(int(self.camera_port))
#         self.fourcc = cv2.VideoWriter_fourcc(*'MJPG')
#         self.cap.set(cv2.CAP_PROP_FOURCC, self.fourcc)
#         self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.camera_width)
#         self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.camera_height)
#         self.cap.set(cv2.CAP_PROP_FPS, self.camera_hz)
#         if self.cap.isOpened():
#             return True
#         else:
#             return False

#     def publish_camera_color(self, color):
#         img = self.bridge.cv2_to_imgmsg(color, "bgr8")
#         img.header.stamp = self.get_clock().now().to_msg()
#         img.header.frame_id = self.camera_frame_id + "_color"
#         self.camera_color_publisher.publish(img)

#         camera_info = CameraInfo()
#         camera_info.header.frame_id = self.camera_frame_id + "_color"
#         camera_info.header.stamp = self.get_clock().now().to_msg()
#         self.camera_config_publisher.publish(camera_info)

#         # 广播变换
#         translation = (0.0, 0.0, 0.0)
#         rotation = (0.0, 0.0, 0.0, 1.0)
#         t = TransformStamped()
#         t.header.stamp = self.get_clock().now().to_msg()
#         t.header.frame_id = self.camera_frame_id
#         t.child_frame_id = self.camera_frame_id + "_color"
#         t.transform.translation.x = translation[0]
#         t.transform.translation.y = translation[1]
#         t.transform.translation.z = translation[2]
#         t.transform.rotation.x = rotation[0]
#         t.transform.rotation.y = rotation[1]
#         t.transform.rotation.z = rotation[2]
#         t.transform.rotation.w = rotation[3]
        
#         self.tf_broadcaster.sendTransform(t)

#     def run(self):
#         timer_period = 1.0 / self.camera_hz  # 计算定时器周期
#         timer = self.create_timer(timer_period, self.timer_callback)

#     def timer_callback(self):
#         if self.cap.isOpened():
#             ret, frame = self.cap.read()
#             if ret:
#                 self.publish_camera_color(frame)

# def main(args=None):
#     rclpy.init(args=args)

#     ros_operator = RosOperator()

#     if ros_operator.init_camera():
#         print("camera opened")
#         ros_operator.run()
#     else:
#         print("camera error")

#     rclpy.spin(ros_operator)
#     ros_operator.cap.release()
#     rclpy.shutdown()

# if __name__ == '__main__':
#     main()
