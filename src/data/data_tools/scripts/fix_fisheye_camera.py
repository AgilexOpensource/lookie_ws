import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2
import numpy as np

class FisheyeUndistortNode(Node):
    def __init__(self):
        super().__init__('fisheye_undistort_node')
        
        # 初始化cv_bridge
        self.bridge = CvBridge()
        
        # 创建订阅者
        self.subscription = self.create_subscription(
            Image,
            '/camera_rgb/color/image_raw',
            self.image_callback,
            10)
        
        # 创建发布者
        self.publisher_ = self.create_publisher(
            Image,
            '/camera_rgb/color/image_raw/fix',
            10)
        
        # 相机参数（需要根据实际情况调整）
        self.camera_matrix = np.array([
            [615.42, 0.0, 324.11],
            [0.0, 615.42, 242.21],
            [0.0, 0.0, 1.0]
        ])  # 内参矩阵
        
        self.dist_coeffs = np.array([0.31, -0.93, 0.01, -0.01])  # 畸变系数
        
        # 目标图像尺寸（可选）
        self.new_camera_matrix = self.camera_matrix.copy()
        
    def image_callback(self, msg):
        try:
            # 将ROS图像消息转换为OpenCV图像
            cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")
            
            # 执行鱼眼去畸变
            undistorted_img = cv2.fisheye.undistortImage(
                cv_image,
                self.camera_matrix,
                self.dist_coeffs,
                Knew=self.new_camera_matrix
            )
            
            # 将结果转换为ROS图像消息
            undistorted_msg = self.bridge.cv2_to_imgmsg(undistorted_img, "bgr8")
            
            # 复制原始消息头信息
            undistorted_msg.header = msg.header
            undistorted_msg.header.frame_id = "camera_color_optical_frame"  # 根据实际情况修改
            
            # 发布矫正后的图像
            self.publisher_.publish(undistorted_msg)
            
        except Exception as e:
            self.get_logger().error(f"图像处理错误: {str(e)}")

def main():
    rclpy.init()
    node = FisheyeUndistortNode()
    rclpy.spin(node)
    rclpy.shutdown()

if __name__ == '__main__':
    main()
















# import rclpy
# from rclpy.node import Node
# import rclpy.subscription
# from sensor_msgs.msg import Image, CameraInfo
# from cv_bridge import CvBridge
# import cv2
# import numpy as np
# from message_filters import Subscriber, TimeSynchronizer

# class FisheyeDistortionCorrection(Node):
#     def __init__(self):
#         super().__init__('fisheye_distortion_correction')
        
#         # 初始化 CvBridge
#         self.bridge = CvBridge()

#         # 创建订阅者
#         self.image_sub = self.create_subscription(Image, '/camera_rgb/color/image_raw', self.callback, 10)
#         # self.image_sub = Subscriber(Image, '/camera_rgb/color/image_raw', self.callback, 10)
#         # self.camera_info_sub = Subscriber(self, CameraInfo, '/camera_rgb/color/camera_info')

#         # 创建同步器，确保图像和相机信息一起到达
#         # self.ts = TimeSynchronizer([self.image_sub, self.camera_info_sub], 10)
#         # self.ts.registerCallback(self.callback)

#         # 创建发布者
#         self.image_pub = self.create_publisher(Image, '/camera_rgb/color/image_raw/fix', 10)

#     def callback(self, img_msg):
#         print(111)
#         # 使用 CvBridge 转换 ROS 图像消息为 OpenCV 图像
#         try:
#             img = self.bridge.imgmsg_to_cv2(img_msg, "bgr8")
#         except Exception as e:
#             self.get_logger().error(f"Failed to convert image: {e}")
#             return

#         # 获取相机内参
#         tk = [607.3050537109375, 0, 317.48760986328125,
#               0, 607.23968505859375, 245.16635131835938,
#               0, 0, 1]
#         td = [ 0, 0, 0, 0, 0 ]
#         K = np.array(tk).reshape(3, 3)
#         D = np.array(td)


#         # 获取图像的尺寸
#         h, w = img.shape[:2]

#         # 计算矫正地图
#         new_K, _ = cv2.getOptimalNewCameraMatrix(K, D, (w, h), 1, (w, h))

#         # 矫正畸变
#         map1, map2 = cv2.initUndistortRectifyMap(K, D, None, new_K, (w, h), 5)
#         rectified_img = cv2.remap(img, map1, map2, interpolation=cv2.INTER_LINEAR)

#         # 将修正后的图像发布到新话题
#         try:
#             rectified_img_msg = self.bridge.cv2_to_imgmsg(rectified_img, "bgr8")
#             self.image_pub.publish(rectified_img_msg)
#         except Exception as e:
#             self.get_logger().error(f"Failed to publish rectified image: {e}")

# def main(args=None):
#     rclpy.init(args=args)
#     node = FisheyeDistortionCorrection()
#     rclpy.spin(node)
#     rclpy.shutdown()

# if __name__ == '__main__':
#     main()
