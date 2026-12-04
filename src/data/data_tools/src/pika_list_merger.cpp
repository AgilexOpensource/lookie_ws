/**
 * @file piper_list_merger_clean.cpp
 * @brief 重构和优化后的Piper列表合并器
 *
 * 主要改进：
 * 1. 封装关节处理逻辑到独立的处理器类
 * 2. 配置驱动的处理策略
 * 3. 完整的错误处理和验证
 * 4. 消除代码重复，提高可维护性
 */

#include <cctype>
#include <memory>
#include <string>

#include <rclcpp/rclcpp.hpp>

#include <data_msgs/msg/gripper.hpp>
#include <data_msgs/msg/pika_list.hpp>
#include <geometry_msgs/msg/pose_stamped.hpp>

#include <message_filters/subscriber.h>
#include <message_filters/sync_policies/approximate_time.h>
#include <message_filters/time_synchronizer.h>

/**
 * @brief 优化的Piper列表合并器
 *
 * 使用封装的关节状态处理器来处理各个机械臂的关节状态数据
 */
class PikaListMerger : public rclcpp::Node {
public:
  PikaListMerger() : Node("piper_list_merger") {
    // 声明参数
    declareParameters();

    // 获取参数
    loadParameters();

    // 初始化关节状态处理器
    // initializeProcessors();

    // 创建发布器
    publisher_ =
        this->create_publisher<data_msgs::msg::PikaList>(output_topic_, 10);

    // 创建订阅器（使用message_filters进行时间同步）
    pika_left_sub_.subscribe(this, pika_left_topic_);
    pika_right_sub_.subscribe(this, pika_right_topic_);
    gripper_left_sub_.subscribe(this, gripper_left_topic_);
    gripper_right_sub_.subscribe(this, gripper_right_topic_);

    // 创建时间同步器（近似时间同步策略）
    sync_ = std::make_shared<message_filters::Synchronizer<SyncPolicy>>(
        SyncPolicy(10), pika_left_sub_, pika_right_sub_, gripper_left_sub_,
        gripper_right_sub_);

    sync_->setMaxIntervalDuration(
        rclcpp::Duration::from_seconds(0.5)); // 设置为500ms

    // 设置同步回调函数
    sync_->registerCallback(std::bind(
        &PikaListMerger::syncCallback, this, std::placeholders::_1,
        std::placeholders::_2, std::placeholders::_3, std::placeholders::_4));

    logInitializationInfo();
  }

private:
  // 定义同步策略类型
  typedef message_filters::sync_policies::ApproximateTime<
      geometry_msgs::msg::PoseStamped, geometry_msgs::msg::PoseStamped,
      data_msgs::msg::Gripper, data_msgs::msg::Gripper>
      SyncPolicy;

  // 参数
  std::string pika_left_topic_, pika_right_topic_, gripper_left_topic_,
      gripper_right_topic_;
  std::string output_topic_;
  double sync_timeout_;

  // ROS2组件
  rclcpp::Publisher<data_msgs::msg::PikaList>::SharedPtr publisher_;
  message_filters::Subscriber<geometry_msgs::msg::PoseStamped> pika_left_sub_;
  message_filters::Subscriber<geometry_msgs::msg::PoseStamped> pika_right_sub_;
  message_filters::Subscriber<data_msgs::msg::Gripper> gripper_left_sub_;
  message_filters::Subscriber<data_msgs::msg::Gripper> gripper_right_sub_;
  std::shared_ptr<message_filters::Synchronizer<SyncPolicy>> sync_;

  /**
   * @brief 声明ROS2参数
   */
  void declareParameters() {
    this->declare_parameter("pika_left_topic", "");
    this->declare_parameter("pika_right_topic", "");
    this->declare_parameter("gripper_left_topic", "");
    this->declare_parameter("gripper_right_topic", "");
    this->declare_parameter("output_topic", "/pika_list");
    this->declare_parameter("sync_timeout", 0.1); // 100ms同步超时
  }

  /**
   * @brief 加载参数
   */
  void loadParameters() {
    pika_left_topic_ = this->get_parameter("pika_left_topic").as_string();
    pika_right_topic_ = this->get_parameter("pika_right_topic").as_string();
    gripper_left_topic_ = this->get_parameter("gripper_left_topic").as_string();
    gripper_right_topic_ =
        this->get_parameter("gripper_right_topic").as_string();
    output_topic_ = this->get_parameter("output_topic").as_string();
    sync_timeout_ = this->get_parameter("sync_timeout").as_double();
  }

  /**
   * @brief 初始化关节状态处理器
   */

  // void initializeProcessors() {}

  /**
   * @brief 记录初始化信息
   */
  void logInitializationInfo() {
    RCLCPP_INFO(this->get_logger(), "PiperListMerger节点已启动");
    RCLCPP_INFO(this->get_logger(), "订阅话题:");
    RCLCPP_INFO(this->get_logger(), "  - %s", pika_left_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - %s", pika_right_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - %s", gripper_left_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - %s", gripper_right_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "发布话题: %s", output_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "同步超时: %.3f秒", sync_timeout_);
  }

  /**
   * @brief 时间同步回调函数 - 重构后大大简化
   */
  void syncCallback(
      const geometry_msgs::msg::PoseStamped::ConstSharedPtr &pika_left_msg,
      const geometry_msgs::msg::PoseStamped::ConstSharedPtr &pika_right_msg,
      const data_msgs::msg::Gripper::ConstSharedPtr &gripper_left_msg,
      const data_msgs::msg::Gripper::ConstSharedPtr &gripper_right_msg) {
    try {
      // 创建PiperList消息
      auto pika_list_msg = std::make_unique<data_msgs::msg::PikaList>();

      // 设置头部信息（使用最新的时间戳）
      pika_list_msg->header.stamp = this->now();
      pika_list_msg->header.frame_id = "pika_list_frame";

      // 添加到PiperList消息
      if (pika_left_msg)
        pika_list_msg->pika_pose.push_back(*pika_left_msg);

      if (pika_right_msg)
        pika_list_msg->pika_pose.push_back(*pika_right_msg);

      if (gripper_left_msg)
        pika_list_msg->gripper_pose.push_back(*gripper_left_msg);

      if (gripper_right_msg)
        pika_list_msg->gripper_pose.push_back(*gripper_right_msg);

      // 简化的调试信息
      RCLCPP_DEBUG(this->get_logger(),
                   "已发布合并的PiperList消息，包含%zu个pika数据, %zu 夹爪数据",
                   pika_list_msg->pika_pose.size(),
                   pika_list_msg->gripper_pose.size());

      // 发布合并后的消息
      publisher_->publish(std::move(pika_list_msg));

    } catch (const std::exception &e) {
      RCLCPP_ERROR(this->get_logger(), "处理关节状态消息时出错: %s", e.what());
      // 程序继续运行，不会因为单次错误而崩溃
    }
  }
};

int main(int argc, char **argv) {
  rclcpp::init(argc, argv);

  try {
    auto node = std::make_shared<PikaListMerger>();
    RCLCPP_INFO(node->get_logger(), "节点启动成功，开始处理数据...");
    rclcpp::spin(node);
  } catch (const std::exception &e) {
    RCLCPP_ERROR(rclcpp::get_logger("piper_list_merger"), "节点运行出错: %s",
                 e.what());
    return 1;
  }

  rclcpp::shutdown();
  return 0;
}
