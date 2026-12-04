import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2
import numpy as np
import os
import threading
from std_srvs.srv import Trigger

class FisheyeCalibrationNode(Node):
    def __init__(self):
        super().__init__('fisheye_calibration_node')

        self.bridge = CvBridge()
        self.latest_image = None
        self.lock = threading.Lock()

        # 订阅图像话题
        self.subscription = self.create_subscription(
            Image,
            '/camera_rgb/color/image_raw',
            self.image_callback,
            10)

        # 新增：发布角点检测图像
        self.corners_pub = self.create_publisher(Image, '/detected_corners', 10)

        # 棋盘格参数
        self.board_size = (9, 6)  # 内角点数量
        self.square_size = 0.03   # 每个方格的实际尺寸（单位：米）
        self.save_dir = "calibration_images"
        os.makedirs(self.save_dir, exist_ok=True)

        # 存储标定数据
        self.objpoints = []  # 3D 点
        self.imgpoints = []  # 2D 点
        self.image_shape = None

        self.get_logger().info("开始采集标定图像。请通过服务触发保存图像或标定。")

        # 创建服务：保存图像
        self.save_image_srv = self.create_service(
            Trigger,
            '/save_image',
            self.save_image_callback)

        # 创建服务：运行标定
        self.calibrate_srv = self.create_service(
            Trigger,
            '/run_calibration',
            self.run_calibration_callback)

    def image_callback(self, msg):
        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")
            with self.lock:
                print(111)
                self.latest_image = cv_image
                self.image_shape = cv_image.shape[:2]
        except Exception as e:
            self.get_logger().error(f"图像转换失败: {str(e)}")
            return

        # 实时检测角点并发布
        self.detect_and_publish_corners(cv_image)

    def detect_and_publish_corners(self, img):
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        ret, corners = cv2.findChessboardCorners(gray, self.board_size, None)
        print(ret)
        if ret:
            # 绘制角点
            output_img = cv2.drawChessboardCorners(img, self.board_size, corners, ret)
        else:
            output_img = img  # 如果未检测到角点，原图输出

        # 发布角点标记图像
        try:
            img_msg = self.bridge.cv2_to_imgmsg(output_img, "bgr8")
            self.corners_pub.publish(img_msg)
        except Exception as e:
            self.get_logger().error(f"图像发布失败: {str(e)}")

    def save_image_callback(self, request, response):
        try:
            with self.lock:
                if self.latest_image is None:
                    response.success = False
                    response.message = "未收到图像，请稍后再试。"
                    return response
                img = self.latest_image.copy()
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                ret, corners = cv2.findChessboardCorners(gray, self.board_size, None)

            if ret:
                objp = np.zeros((self.board_size[0] * self.board_size[1], 3), np.float32)
                objp[:, :2] = np.mgrid[0:self.board_size[0], 0:self.board_size[1]].T.reshape(-1, 2) * self.square_size

                self.objpoints.append(objp)
                self.imgpoints.append(corners)

                filename = os.path.join(self.save_dir, f'calib_{len(self.objpoints)}.png')
                cv2.imwrite(filename, img)
                self.get_logger().info(f"图像已保存: {filename}")
                response.success = True
                response.message = "图像已保存。"
            else:
                self.get_logger().warn("未检测到角点，请重新摆放标定板。")
                response.success = False
                response.message = "未检测到角点，请重新摆放标定板。"

        except Exception as e:
            self.get_logger().error(f"保存图像失败: {str(e)}")
            response.success = False
            response.message = str(e)

        return response

    def run_calibration_callback(self, request, response):
        try:
            if len(self.objpoints) < 5:
                self.get_logger().error("至少需要 5 张有效图像进行标定。")
                response.success = False
                response.message = "至少需要 5 张有效图像进行标定。"
                return response

            K = np.zeros((3, 3))
            D = np.zeros((4, 1))
            rvecs = []
            tvecs = []

            flags = cv2.fisheye.CALIB_RECOMPUTE_EXTRINSIC + cv2.fisheye.CALIB_CHECK_COND + cv2.fisheye.CALIB_FIX_SKEW

            rms, K, D, rvecs, tvecs = cv2.fisheye.calibrate(
                self.objpoints, self.imgpoints, self.image_shape[::-1], K, D, rvecs, tvecs, flags
            )

            self.get_logger().info(f"标定完成，RMS: {rms:.4f}")
            self.get_logger().info(f"内参矩阵 K:\n{K}")
            self.get_logger().info(f"畸变系数 D:\n{D}")

            # 保存结果
            np.save("K.npy", K)
            np.save("D.npy", D)
            self.get_logger().info("标定参数已保存为 K.npy 和 D.npy")

            response.success = True
            response.message = "标定已完成。"

        except Exception as e:
            self.get_logger().error(f"标定失败: {str(e)}")
            response.success = False
            response.message = str(e)

        return response


def main(args=None):
    rclpy.init()
    node = FisheyeCalibrationNode()
    rclpy.spin(node)
    rclpy.shutdown()


if __name__ == '__main__':
    main()