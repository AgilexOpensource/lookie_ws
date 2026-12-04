#! /usr/bin/env python3.10
import rclpy
from rclpy.node import Node

from tf2_msgs.msg import TFMessage
from rclpy.qos import QoSProfile, QoSDurabilityPolicy


class RecordMcapNode(Node):
    def __init__(self):
        super().__init__("record_mcap")
        qos_profile = QoSProfile(depth=10)
        print(qos_profile)
        qos_profile.durability = QoSDurabilityPolicy.TRANSIENT_LOCAL
        print(qos_profile)
        tf_static_sub = self.create_subscription(TFMessage, "/tf_static", self.topic_callback, qos_profile)

    def topic_callback(self, msg):
        stamp = msg.transforms[0].header.stamp
        timestamp = stamp.sec + stamp.nanosec / 1e9
        print(timestamp)

def main(args=None):
    rclpy.init(args=args)
    # print(111)
    node = RecordMcapNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == "__main__":
    main()