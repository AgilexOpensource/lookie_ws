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

#include <algorithm>
#include <cctype>
#include <memory>
#include <regex>
#include <stdexcept>
#include <string>

#include <data_msgs/msg/piper_list.hpp>
#include <message_filters/subscriber.h>
#include <message_filters/sync_policies/approximate_time.h>
#include <message_filters/time_synchronizer.h>
#include <rclcpp/rclcpp.hpp>
#include <sensor_msgs/msg/joint_state.hpp>

/**
 * @brief 关节状态处理器类
 *
 * 封装关节名称修改、位置处理等逻辑，提供灵活的配置和错误处理
 */
class JointStateProcessor {
public:
  /**
   * @brief 关节处理配置结构
   */
  struct ProcessingConfig {
    std::string topic_prefix;         // 话题前缀
    bool renumber_joints = false;     // 是否重新编号关节
    bool add_gripper_joint = false;   // 是否添加夹爪关节
    int gripper_source_joint = -1;    // 夹爪关节源索引（-1表示最后一个）
    double gripper_multiplier = -1.0; // 夹爪位置乘数
    std::string gripper_joint_name = "joint8"; // 夹爪关节名称

    // 验证配置的有效性
    bool isValid() const {
      return !topic_prefix.empty() &&
             (!add_gripper_joint || !gripper_joint_name.empty());
    }
    ProcessingConfig() = default;
    ProcessingConfig(const ProcessingConfig &config) = default;
    ProcessingConfig &operator=(const ProcessingConfig &config) = default;
    ProcessingConfig(ProcessingConfig &&config) = default;
    ProcessingConfig &operator=(ProcessingConfig &&config) = default;
  };

  /**
   * @brief 构造函数
   * @param config 处理配置
   * @param logger ROS2日志器
   */
  JointStateProcessor(const ProcessingConfig &config, rclcpp::Logger logger)
      : config_(config), logger_(logger) {
    if (!config_.isValid()) {
      throw std::invalid_argument("无效的处理器配置");
    }

    RCLCPP_DEBUG(logger_, "关节状态处理器已创建，前缀: %s",
                 config_.topic_prefix.c_str());
  }

  /**
   * @brief 处理关节状态消息
   * @param input_msg 输入的关节状态消息
   * @return 处理后的关节状态消息
   */
  sensor_msgs::msg::JointState
  process(const sensor_msgs::msg::JointState &input_msg) {
    if (input_msg.name.empty()) {
      RCLCPP_WARN(logger_, "输入消息的关节名称为空");
      return input_msg;
    }

    sensor_msgs::msg::JointState output_msg = input_msg;

    try {
      // 1. 处理关节名称
      processJointNames(output_msg);

      // 2. 添加夹爪关节（如果需要）
      if (config_.add_gripper_joint) {
        addGripperJoint(output_msg);
      }

      // 3. 验证处理结果
      validateJointState(output_msg);

    } catch (const std::exception &e) {
      RCLCPP_ERROR(logger_, "处理关节状态时出错: %s", e.what());
      return input_msg; // 返回原始消息
    }

    return output_msg;
  }

private:
  ProcessingConfig config_;
  rclcpp::Logger logger_;

  /**
   * @brief 处理关节名称
   */
  void processJointNames(sensor_msgs::msg::JointState &msg) {
    for (size_t i = 0; i < msg.name.size(); ++i) {
      std::string &joint_name = msg.name[i];

      // 重新编号关节（如果需要）
      if (config_.renumber_joints) {
        renumberJoint(joint_name, i + 1);
      }

      // 添加话题前缀
      joint_name = config_.topic_prefix + "/" + joint_name;

      RCLCPP_DEBUG(logger_, "处理关节名称: 索引=%zu, 名称=%s", i,
                   joint_name.c_str());
    }
  }

  /**
   * @brief 重新编号关节
   * @param joint_name 关节名称引用
   * @param new_number 新的编号
   */
  void renumberJoint(std::string &joint_name, int new_number) {
    try {
      // 使用正则表达式查找和替换数字
      std::regex number_regex(R"(\d+)");
      joint_name = std::regex_replace(joint_name, number_regex,
                                      std::to_string(new_number));
    } catch (const std::regex_error &e) {
      RCLCPP_WARN(logger_, "正则表达式处理失败，使用简单替换: %s", e.what());
      // 降级到简单的字符串查找替换
      fallbackRenumberJoint(joint_name, new_number);
    }
  }

  /**
   * @brief 降级的重新编号方法（不使用正则表达式）
   */
  void fallbackRenumberJoint(std::string &joint_name, int new_number) {
    size_t pos = joint_name.find_first_of("0123456789");
    if (pos != std::string::npos) {
      size_t end_pos = pos;
      while (end_pos < joint_name.size() && std::isdigit(joint_name[end_pos])) {
        ++end_pos;
      }
      joint_name.replace(pos, end_pos - pos, std::to_string(new_number));
    }
  }

  /**
   * @brief 添加夹爪关节
   */
  void addGripperJoint(sensor_msgs::msg::JointState &msg) {
    if (msg.position.empty()) {
      RCLCPP_WARN(logger_, "无法添加夹爪关节：位置数据为空");
      return;
    }

    // 确定源关节索引
    int source_index = config_.gripper_source_joint;
    if (source_index < 0) {
      source_index = static_cast<int>(msg.position.size()) - 1;
    }

    if (source_index >= static_cast<int>(msg.position.size()) ||
        source_index < 0) {
      RCLCPP_WARN(logger_, "无效的夹爪源关节索引: %d (总共%zu个关节)",
                  source_index, msg.position.size());
      return;
    }

    // 添加夹爪位置
    double gripper_position =
        msg.position[source_index] * config_.gripper_multiplier;
    msg.position.push_back(gripper_position);

    // 添加夹爪名称
    std::string gripper_name =
        config_.topic_prefix + "/" + config_.gripper_joint_name;
    msg.name.push_back(gripper_name);

    // 添加速度和力矩（如果存在）
    if (!msg.velocity.empty() &&
        msg.velocity.size() > static_cast<size_t>(source_index)) {
      msg.velocity.push_back(msg.velocity[source_index] *
                             config_.gripper_multiplier);
    }

    if (!msg.effort.empty() &&
        msg.effort.size() > static_cast<size_t>(source_index)) {
      msg.effort.push_back(msg.effort[source_index] *
                           config_.gripper_multiplier);
    }

    RCLCPP_DEBUG(logger_, "添加夹爪关节: %s, 位置=%.3f (源关节索引=%d)",
                 gripper_name.c_str(), gripper_position, source_index);
  }

  /**
   * @brief 验证关节状态数据的一致性
   */
  void validateJointState(const sensor_msgs::msg::JointState &msg) {
    size_t name_size = msg.name.size();
    size_t pos_size = msg.position.size();
    size_t vel_size = msg.velocity.size();
    size_t eff_size = msg.effort.size();

    if (pos_size != name_size) {
      RCLCPP_WARN(logger_, "关节名称数量(%zu)与位置数量(%zu)不匹配", name_size,
                  pos_size);
    }

    if (!msg.velocity.empty() && vel_size != name_size) {
      RCLCPP_WARN(logger_, "关节名称数量(%zu)与速度数量(%zu)不匹配", name_size,
                  vel_size);
    }

    if (!msg.effort.empty() && eff_size != name_size) {
      RCLCPP_WARN(logger_, "关节名称数量(%zu)与力矩数量(%zu)不匹配", name_size,
                  eff_size);
    }
  }
};

/**
 * @brief 优化的Piper列表合并器
 *
 * 使用封装的关节状态处理器来处理各个机械臂的关节状态数据
 */
class PiperListMerger : public rclcpp::Node {
public:
  PiperListMerger() : Node("piper_list_merger") {
    // 声明参数
    declareParameters();

    // 获取参数
    loadParameters();

    // 初始化关节状态处理器
    initializeProcessors();

    // 创建发布器
    publisher_ =
        this->create_publisher<data_msgs::msg::PiperList>(output_topic_, 10);

    // 创建订阅器（使用message_filters进行时间同步）
    piper1_sub_.subscribe(this, piper1_topic_);
    piper2_sub_.subscribe(this, piper2_topic_);
    piper3_sub_.subscribe(this, piper3_topic_);
    piper4_sub_.subscribe(this, piper4_topic_);

    // 创建时间同步器（近似时间同步策略）
    sync_ = std::make_shared<message_filters::Synchronizer<SyncPolicy>>(
        SyncPolicy(10), piper1_sub_, piper2_sub_, piper3_sub_, piper4_sub_);

    // 设置同步回调函数
    sync_->registerCallback(std::bind(
        &PiperListMerger::syncCallback, this, std::placeholders::_1,
        std::placeholders::_2, std::placeholders::_3, std::placeholders::_4));

    logInitializationInfo();
  }

private:
  // 定义同步策略类型
  typedef message_filters::sync_policies::ApproximateTime<
      sensor_msgs::msg::JointState, sensor_msgs::msg::JointState,
      sensor_msgs::msg::JointState, sensor_msgs::msg::JointState>
      SyncPolicy;

  // 参数
  std::string piper1_topic_, piper2_topic_, piper3_topic_, piper4_topic_;
  std::string output_topic_;
  double sync_timeout_;
  std::string piper1_left_topic_, piper2_right_topic_, piper3_left_topic_,
      piper4_right_topic_;

  // 关节状态处理器
  std::unique_ptr<JointStateProcessor> piper1_processor_;
  std::unique_ptr<JointStateProcessor> piper2_processor_;
  std::unique_ptr<JointStateProcessor> piper3_processor_;
  std::unique_ptr<JointStateProcessor> piper4_processor_;

  // ROS2组件
  rclcpp::Publisher<data_msgs::msg::PiperList>::SharedPtr publisher_;
  message_filters::Subscriber<sensor_msgs::msg::JointState> piper1_sub_;
  message_filters::Subscriber<sensor_msgs::msg::JointState> piper2_sub_;
  message_filters::Subscriber<sensor_msgs::msg::JointState> piper3_sub_;
  message_filters::Subscriber<sensor_msgs::msg::JointState> piper4_sub_;
  std::shared_ptr<message_filters::Synchronizer<SyncPolicy>> sync_;

  /**
   * @brief 声明ROS2参数
   */
  void declareParameters() {
    this->declare_parameter("piper1_topic", "/piper1/joint_states");
    this->declare_parameter("piper2_topic", "/piper2/joint_states");
    this->declare_parameter("piper3_topic", "/piper3/joint_states");
    this->declare_parameter("piper4_topic", "/piper4/joint_states");
    this->declare_parameter("output_topic", "/piper_list");
    this->declare_parameter("sync_timeout", 0.1); // 100ms同步超时
  }

  /**
   * @brief 加载参数
   */
  void loadParameters() {
    piper1_topic_ = this->get_parameter("piper1_topic").as_string();
    piper2_topic_ = this->get_parameter("piper2_topic").as_string();
    piper3_topic_ = this->get_parameter("piper3_topic").as_string();
    piper4_topic_ = this->get_parameter("piper4_topic").as_string();
    output_topic_ = this->get_parameter("output_topic").as_string();
    sync_timeout_ = this->get_parameter("sync_timeout").as_double();

    // 处理话题前缀
    piper1_left_topic_ = removeJointSuffix(piper1_topic_);
    piper2_right_topic_ = removeJointSuffix(piper2_topic_);
    piper3_left_topic_ = removeJointSuffix(piper3_topic_);
    piper4_right_topic_ = removeJointSuffix(piper4_topic_);
  }

  /**
   * @brief 移除话题名中的"joint_states"后缀
   */
  std::string removeJointSuffix(const std::string &topic) {
    std::string result = topic;
    size_t pos = result.find("joint_");
    if (pos != std::string::npos) {
      result.erase(pos, 6); // 删除 "joint_" 共6个字符
    }
    return result;
  }

  /**
   * @brief 初始化关节状态处理器
   */
  void initializeProcessors() {
    try {
      // Piper1 配置（左臂，需要重新编号和添加夹爪）
      JointStateProcessor::ProcessingConfig piper1_config;
      piper1_config.topic_prefix = piper1_left_topic_;
      piper1_config.renumber_joints = true;
      piper1_config.add_gripper_joint = true;
      piper1_config.gripper_source_joint = 6; // 第7个关节（索引6）
      piper1_config.gripper_multiplier = -1.0;
      piper1_config.gripper_joint_name = "joint8";
      piper1_processor_ = std::make_unique<JointStateProcessor>(
          piper1_config, this->get_logger());

      // Piper2 配置（右臂，只需要添加前缀）
      JointStateProcessor::ProcessingConfig piper2_config = piper1_config;
      piper2_config.topic_prefix = piper2_right_topic_;
      piper2_processor_ = std::make_unique<JointStateProcessor>(
          piper2_config, this->get_logger());

      // Piper3 配置（左臂，只需要添加前缀）
      JointStateProcessor::ProcessingConfig piper3_config = piper1_config;
      piper3_config.topic_prefix = piper3_left_topic_;
      piper3_processor_ = std::make_unique<JointStateProcessor>(
          piper3_config, this->get_logger());

      // Piper4 配置（右臂，只需要添加前缀）
      JointStateProcessor::ProcessingConfig piper4_config = piper1_config;
      piper4_config.topic_prefix = piper4_right_topic_;
      piper4_processor_ = std::make_unique<JointStateProcessor>(
          piper4_config, this->get_logger());

      RCLCPP_INFO(this->get_logger(), "关节状态处理器初始化完成");

    } catch (const std::exception &e) {
      RCLCPP_ERROR(this->get_logger(), "初始化处理器失败: %s", e.what());
      throw;
    }
  }

  /**
   * @brief 记录初始化信息
   */
  void logInitializationInfo() {
    RCLCPP_INFO(this->get_logger(), "PiperListMerger节点已启动");
    RCLCPP_INFO(this->get_logger(), "订阅话题:");
    RCLCPP_INFO(this->get_logger(), "  - %s", piper1_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - %s", piper2_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - %s", piper3_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - %s", piper4_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "发布话题: %s", output_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "同步超时: %.3f秒", sync_timeout_);
    RCLCPP_INFO(this->get_logger(), "话题前缀配置:");
    RCLCPP_INFO(this->get_logger(), "  - piper1 (左臂): %s [重新编号+夹爪]",
                piper1_left_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - piper2 (右臂): %s [仅前缀]",
                piper2_right_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - piper3 (左臂): %s [仅前缀]",
                piper3_left_topic_.c_str());
    RCLCPP_INFO(this->get_logger(), "  - piper4 (右臂): %s [仅前缀]",
                piper4_right_topic_.c_str());
  }

  /**
   * @brief 时间同步回调函数 - 重构后大大简化
   */
  void
  syncCallback(const sensor_msgs::msg::JointState::ConstSharedPtr &piper1,
               const sensor_msgs::msg::JointState::ConstSharedPtr &piper2,
               const sensor_msgs::msg::JointState::ConstSharedPtr &piper3,
               const sensor_msgs::msg::JointState::ConstSharedPtr &piper4) {
    try {
      // 创建PiperList消息
      auto piper_list_msg = std::make_unique<data_msgs::msg::PiperList>();

      // 设置头部信息（使用最新的时间戳）
      piper_list_msg->header.stamp = this->now();
      piper_list_msg->header.frame_id = "piper_list_frame";

      RCLCPP_DEBUG(this->get_logger(),
                   "处理关节状态消息，输入关节数量: piper1=%zu, piper2=%zu, "
                   "piper3=%zu, piper4=%zu",
                   piper1->name.size(), piper2->name.size(),
                   piper3->name.size(), piper4->name.size());

      // 使用处理器处理各个关节状态消息 - 核心简化逻辑
      sensor_msgs::msg::JointState processed_piper1 =
          piper1_processor_->process(*piper1);
      sensor_msgs::msg::JointState processed_piper2 =
          piper2_processor_->process(*piper2);
      sensor_msgs::msg::JointState processed_piper3 =
          piper3_processor_->process(*piper3);
      sensor_msgs::msg::JointState processed_piper4 =
          piper4_processor_->process(*piper4);

      RCLCPP_DEBUG(
          this->get_logger(),
          "处理后关节数量: piper1=%zu, piper2=%zu, piper3=%zu, piper4=%zu",
          processed_piper1.name.size(), processed_piper2.name.size(),
          processed_piper3.name.size(), processed_piper4.name.size());

      // 添加到PiperList消息
      piper_list_msg->piper_list.push_back(std::move(processed_piper1));
      piper_list_msg->piper_list.push_back(std::move(processed_piper2));
      piper_list_msg->piper_list.push_back(std::move(processed_piper3));
      piper_list_msg->piper_list.push_back(std::move(processed_piper4));

      // 发布合并后的消息
      publisher_->publish(std::move(piper_list_msg));

      // 简化的调试信息
      RCLCPP_DEBUG(this->get_logger(),
                   "已发布合并的PiperList消息，包含%zu个机械臂数据",
                   piper_list_msg->piper_list.size());

    } catch (const std::exception &e) {
      RCLCPP_ERROR(this->get_logger(), "处理关节状态消息时出错: %s", e.what());
      // 程序继续运行，不会因为单次错误而崩溃
    }
  }
};

int main(int argc, char **argv) {
  rclcpp::init(argc, argv);

  try {
    auto node = std::make_shared<PiperListMerger>();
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
