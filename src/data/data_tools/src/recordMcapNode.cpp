
#include <iostream>
#include <fstream>
#include <filesystem>
#include <map>
#include <vector>
#include <string>
#include <mutex>
#include <thread>
#include <chrono>
#include <iomanip>
#include <atomic>

#include <yaml-cpp/yaml.h>
#include "rclcpp/rclcpp.hpp"
#include "rclcpp/serialization.hpp"
#include "rclcpp/executors/static_single_threaded_executor.hpp"

#include "rosbag2_cpp/writer.hpp"
#include "rosbag2_storage/storage_options.hpp"
#include "rosbag2_cpp/converter_options.hpp"
#include "ament_index_cpp/get_package_share_directory.hpp"
#include "ament_index_cpp/get_package_prefix.hpp"

#include "data_msgs/msg/capture_status.hpp"
#include "data_msgs/srv/capture_service.hpp"
#include "data_msgs/srv/record_audio.hpp"

#include "std_msgs/msg/header.hpp"
#include <sensor_msgs/msg/compressed_image.hpp>
#include <sensor_msgs/msg/camera_info.hpp>
#include <realsense2_camera_msgs/msg/metadata.hpp>
#include <sensor_msgs/msg/joint_state.hpp>
#include <geometry_msgs/msg/pose_stamped.hpp>
#include <data_msgs/msg/gripper.hpp>
#include <sensor_msgs/msg/imu.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <tf2_msgs/msg/tf_message.hpp>
#include <data_msgs/msg/speech_annotation.hpp>

namespace fs = std::filesystem;
using namespace std;

static const string VERSION = "0.0.3.2";
/*
    0.0.3.2: 解决异常结束录包时任务id不增加的问题;
    0.0.3.1: 补充了使用话题时间的功能 (但为了兼容不带时间戳的话题, 默认不开启);
    0.0.3: 解决了调用服务开启录包崩溃问题; 补充了录音功能;
    0.0.2.2: 测试结果：从单核80%占用率下降到10%;
*/

static std::map<string, string> TYPE_MAP = {
    {"camera_color", "sensor_msgs/msg/CompressedImage"},
    {"camera_color_info", "sensor_msgs/msg/CameraInfo"},
    {"camera_color_metadata", "realsense2_camera_msgs/msg/Metadata"},
    {"camera_depth", "sensor_msgs/msg/CompressedImage"},
    {"camera_depth_info", "sensor_msgs/msg/CameraInfo"},
    {"camera_depth_metadata", "realsense2_camera_msgs/msg/Metadata"},
    {"arm", "sensor_msgs/msg/JointState"},
    {"localization", "geometry_msgs/msg/PoseStamped"},
    {"gripper", "data_msgs/msg/Gripper"},
    {"imu", "sensor_msgs/msg/Imu"},
    {"robotBase", "nav_msgs/msg/Odometry"},
    {"transform", "tf2_msgs/msg/TFMessage"},
    {"transform_tf", "tf2_msgs/msg/TFMessage"},
    {"transform_tf_static", "tf2_msgs/msg/TFMessage"},
    {"audio", "data_msgs/msg/SpeechAnnotation"}};

struct MessageWithHeader {
    std_msgs::msg::Header header;
};

class CountInfo {
public:
    void add_count_and_time(double timestamp) {
        std::lock_guard<std::mutex> lock(mtx_);
        if (timestamp != last_time_) {
            count_++;
            if (!init_time_) {
                start_time_ = timestamp;
                init_time_ = true;
            }
            last_time_ = timestamp;
        }
    }

    int get_count() {
        std::lock_guard<std::mutex> lock(mtx_);
        return count_;
    }

    double count_frequency(double start, double end) {
        std::lock_guard<std::mutex> lock(mtx_);
        if (init_time_ && (end - start != 0)) {
            return static_cast<double>(count_) / (end - start);
        }
        return 0.0;
    }

private:
    bool init_time_ = false;
    int count_ = 0;
    double start_time_ = 0.0;
    double last_time_ = 0.0;
    std::mutex mtx_;
};

struct TopicContext {
    string name;
    string ros_type;
    int check_hz;
    bool received = false;
    std::shared_ptr<CountInfo> counter;
};

struct CachedMsg {
    std::shared_ptr<rclcpp::SerializedMessage> msg;
    string topic_name;
    string type_name;
    rclcpp::Time stamp;
};

class RecordMcapNode : public rclcpp::Node {
public:
    ~RecordMcapNode() {
        stop_record_mcap(false);
    }

    RecordMcapNode() : Node("record_mcap") {
        callback_group_ = this->create_callback_group(rclcpp::CallbackGroupType::Reentrant);

        this->declare_parameter("paramsFile", "");
        string pkg_path = "";
        try {
            pkg_path = ament_index_cpp::get_package_share_directory("data_tools") + "/config/data_params.yaml";
        } catch (...) {}
        string param_val = this->get_parameter("paramsFile").as_string();
        // Previous order ignored paramsFile whenever the installed config existed:
        // if (fs::exists(pkg_path)) {
        //     params_file_ = pkg_path;
        // } else if (!param_val.empty() && fs::exists(param_val)) {
        //     params_file_ = param_val;
        // } else {
        //     params_file_ = "/home/agilex/.data_params.yaml";
        // }
        // Honor an explicit existing file; preserve the legacy default fallback paths.
        if (!param_val.empty() && fs::exists(param_val)) {
            params_file_ = param_val;
        } else if (fs::exists(pkg_path)) {
            params_file_ = pkg_path;
        } else {
            params_file_ = "/home/agilex/.data_params.yaml";
        }

        this->declare_parameter("episodeIndex", 0);
        this->declare_parameter("datasetDir", "/home/agilex/data-ario");
        this->declare_parameter("hz", 20);
        this->declare_parameter("timeout", 2);
        this->declare_parameter("useService", false);
        this->declare_parameter("useTopicStamp", false);
        this->declare_parameter("useAudio", false);
        this->declare_parameter("subCompress", true);

        episode_index_ = this->get_parameter("episodeIndex").as_int();
        dataset_dir_ = this->get_parameter("datasetDir").as_string();
        hz_ = this->get_parameter("hz").as_int();
        timeout_ = this->get_parameter("timeout").as_int();
        use_service_ = this->get_parameter("useService").as_bool();
        use_topic_stamp_ = this->get_parameter("useTopicStamp").as_bool();
        use_audio_ = this->get_parameter("useAudio").as_bool();
        sub_compress_ = this->get_parameter("subCompress").as_bool();

        RCLCPP_INFO(this->get_logger(), "Version: %s", VERSION.c_str());
        RCLCPP_INFO(this->get_logger(), "episodeIndex: %d", episode_index_);
        RCLCPP_INFO(this->get_logger(), "datasetDir: %s", dataset_dir_.c_str());
        RCLCPP_INFO(this->get_logger(), "paramsFile: %s", params_file_.c_str());
        RCLCPP_INFO(this->get_logger(), "hz: %d", hz_);
        RCLCPP_INFO(this->get_logger(), "timeout: %d", timeout_);
        RCLCPP_INFO(this->get_logger(), "useService: %s", use_service_ ? "True" : "False");
        RCLCPP_INFO(this->get_logger(), "useTopicStamp: %s", use_topic_stamp_ ? "True" : "False");
        RCLCPP_INFO(this->get_logger(), "useAudio: %s", use_audio_ ? "True" : "False");
        RCLCPP_INFO(this->get_logger(), "subCompress: %s", sub_compress_ ? "True" : "False");

        auto qos = rclcpp::QoS(10).transient_local();
        capture_status_pub_ = this->create_publisher<data_msgs::msg::CaptureStatus>("/data_capture/status", qos);

        if (use_service_) {
            capture_srv_ = this->create_service<data_msgs::srv::CaptureService>(
                "/data_tools_dataCapture/capture_service",
                std::bind(&RecordMcapNode::handle_capture_service, this, std::placeholders::_1, std::placeholders::_2));
            if (use_audio_) {
                record_audio_cli_ = this->create_client<data_msgs::srv::RecordAudio>("/record_audio");
            }
            cout << "param 'useService' is true, wait for start signal.\n" << endl;
        } else {
            start_record_mcap();
        }
    }

private:
    void handle_capture_service(const std::shared_ptr<data_msgs::srv::CaptureService::Request> req,
                               std::shared_ptr<data_msgs::srv::CaptureService::Response> res) {
        task_id_ = req->task_id;
        task_name_ = req->task_name;
        task_descriptions_ = req->task_descriptions;

        if (req->start) {
            task_id_ = req->task_id;
            if (thread_run_.load()) {
                stop_record_mcap(false);
                std::this_thread::sleep_for(std::chrono::milliseconds(1000));
            }
            if (!req->dataset_dir.empty()) {
                dataset_dir_ = req->dataset_dir;
            }
            if (req->episode_index != -1) {
                episode_index_ = req->episode_index;
            }

            cout << "start capture progress.\n====================" << endl;
            RCLCPP_INFO(this->get_logger(), "episodeIndex: %d", episode_index_);
            RCLCPP_INFO(this->get_logger(), "datasetDir: %s", dataset_dir_.c_str());
            RCLCPP_INFO(this->get_logger(), "taskName: %s", task_name_.c_str());

            start_record_mcap();
            if (use_audio_) {
                cout << "call record audio'''''''''''" << endl;
                auto req = std::make_shared<data_msgs::srv::RecordAudio::Request>();
                req->start = true;
                record_audio_cli_->async_send_request(req);
            }

            res->success = true;
            res->message = "start capture progress success.";
        } else {
            if (thread_run_.load()) {
                auto [stop_res, stop_msg] = stop_record_mcap(req->instructions == "abnormal");
                if (use_audio_) {
                    cout << "stop record audio" << endl;
                    auto req = std::make_shared<data_msgs::srv::RecordAudio::Request>();
                    req->start = false;
                    req->task_name = task_name_;
                    req->dataset_dir = dataset_dir_;
                    record_audio_cli_->async_send_request(req);
                }
                cout << "--------------------\n\nwait for start signal.\n" << endl;
                res->success = stop_res;
                res->message = stop_msg;
            } else {
                res->success = false;
                res->message = "capture progress isn't running";
            }
        }
    }

    void topic_callback(std::shared_ptr<rclcpp::SerializedMessage> msg, int idx) {
        TopicContext& ctx = topic_contexts_[idx];
        rclcpp::Time cur_stamp = this->now();
        rclcpp::Time stamp = cur_stamp;

        if (use_topic_stamp_) {
            if (ctx.name == "/tf") {
                tf2_msgs::msg::TFMessage tf_msg;
                rclcpp::Serialization<tf2_msgs::msg::TFMessage> serialization;
                serialization.deserialize_message(msg.get(), &tf_msg);
                stamp = tf_msg.transforms[0].header.stamp;
            } else if (ctx.name != "/tf_static") {
                std_msgs::msg::Header header;
                rclcpp::Serialization<std_msgs::msg::Header> serialization;
                serialization.deserialize_message(msg.get(), &header);
                stamp = header.stamp;
            }
        }

        if (!all_topics_ready_) {
            std::lock_guard<std::mutex> lock(sync_mtx_);
            if (!ctx.received) {
                ctx.received = true;
                received_count_++;
                if (received_count_ == static_cast<int>(topic_contexts_.size())) {
                    all_topics_ready_ = true;
                    for (auto& c : lock_msg_cache_) {
                        write_to_bag(c.msg, c.topic_name, c.type_name, c.stamp);
                    }
                    lock_msg_cache_.clear();
                }
            }
            if (ctx.name == "/tf_static") {
                lock_msg_cache_.push_back({msg, ctx.name, ctx.ros_type, this->now()});
            }
            if (all_topics_ready_) {
                write_to_bag(msg, ctx.name, ctx.ros_type, stamp);
            }
            return;
        }
        write_to_bag(msg, ctx.name, ctx.ros_type, stamp);
    }

    void write_to_bag(std::shared_ptr<rclcpp::SerializedMessage> msg, string t_name, string type, rclcpp::Time stamp) {
        double ts = stamp.seconds();
        for (auto& ctx : topic_contexts_) {
            if (ctx.name == t_name) {
                ctx.counter->add_count_and_time(ts);
                break;
            }
        }
        if (topic_start_time_ == 0) {
            topic_start_time_ = ts;
        }
        topic_last_time_ = ts;

        if (writer_) {
            std::lock_guard<std::mutex> lock(writer_mtx_);
            writer_->write(msg, t_name, type, stamp);
        }
    }

    void start_record_mcap() {
        all_topics_ready_ = false;
        topic_start_time_ = 0;
        topic_last_time_ = 0;
        lock_msg_cache_.clear();
        init_mcap_writer();
        init_topics_from_yaml();
        thread_run_.store(true);
        process_thread_ = std::thread(&RecordMcapNode::process_loop, this);
    }

    void init_mcap_writer() {
        string t_name = task_name_.empty() ? "None" : task_name_;
        mcap_path_ = dataset_dir_ + "/" + t_name + "_" + std::to_string(episode_index_);
        cout << "save mcap to '" << mcap_path_ << "'" << endl;
        if (fs::exists(mcap_path_)) {
            fs::remove_all(mcap_path_);
        }
        std::lock_guard<std::mutex> lock(writer_mtx_);
        writer_ = std::make_unique<rosbag2_cpp::Writer>();
        rosbag2_storage::StorageOptions so;
        so.uri = mcap_path_;
        so.storage_id = "mcap";
        rosbag2_cpp::ConverterOptions co;
        co.input_serialization_format = "cdr";
        co.output_serialization_format = "cdr";
        writer_->open(so, co);
    }

    void init_topics_from_yaml() {
        // Reload suffixes for each episode instead of retaining a previous config.
        compress_suffixes_.clear();
        if (!fs::exists(params_file_)) {
            return;
        }
        YAML::Node config = YAML::LoadFile(params_file_);
        YAML::Node data_info = get_node_recursive(config, "dataInfo");
        if (!data_info) {
            return;
        }

        topic_contexts_.clear();
        received_count_ = 0;

        for (auto const& group : data_info) {
            string key1 = group.first.as<string>();
            YAML::Node value1 = group.second;
            for (auto const& instance : value1) {
                string key2 = instance.first.as<string>();
                YAML::Node value2 = instance.second;
                int chz = value2["checkFrameRate"] ? value2["checkFrameRate"].as<int>() : hz_;
                string s_type_base = (value1.size() > 1) ? (key1 + "_" + key2) : key1;

                // Previously compressSuffix was ignored. It is optional and affects only image subscriptions.
                if (s_type_base == "camera_color" || s_type_base == "camera_depth") {
                    YAML::Node suffix_config = value2["compressSuffix"];
                    if (suffix_config && !suffix_config.IsNull()) {
                        if (!suffix_config.IsMap()) {
                            throw YAML::RepresentationException(suffix_config.Mark(), "compressSuffix must be a topic-to-suffix mapping");
                        }
                        if (value2["topics"]) {
                            for (auto const& topic : value2["topics"]) {
                                string topic_name = topic.as<string>();
                                YAML::Node suffix_node = suffix_config[topic_name];
                                if (suffix_node && !suffix_node.IsNull()) {
                                    string suffix = suffix_node.as<string>();
                                    auto first = suffix.find_first_not_of(" /\t\r\n");
                                    auto last = suffix.find_last_not_of(" /\t\r\n");
                                    compress_suffixes_[topic_name] = first == string::npos
                                        ? "compressed" : suffix.substr(first, last - first + 1);
                                }
                            }
                        }
                    }
                }

                auto process_topics = [&](const string& y_key, const string& suffix) {
                    if (value2[y_key]) {
                        for (auto const& t : value2[y_key]) {
                            create_sub(t.as<string>(), s_type_base + suffix, chz);
                        }
                    }
                };
                process_topics("topics", "");
                process_topics("configTopics", "_info");
                process_topics("metadataTopics", "_metadata");
            }
        }
    }

    YAML::Node get_node_recursive(const YAML::Node& node, const string& target) {
        if (node[target]) {
            return node[target];
        }
        if (node.IsMap()) {
            for (auto it = node.begin(); it != node.end(); ++it) {
                YAML::Node res = get_node_recursive(it->second, target);
                if (res) {
                    return res;
                }
            }
        }
        return YAML::Node();
    }

    void create_sub(string t_name, string s_type, int chz) {
        if (TYPE_MAP.find(s_type) == TYPE_MAP.end()) {
            return;
        }
        string ros_type = TYPE_MAP.at(s_type);
        string sub_topic = t_name;

        if (sub_compress_ && (s_type == "camera_color" || s_type == "camera_depth")) {
            // Previous behavior: sub_topic += "/compressed";
            // Missing/null/empty entries keep /compressed for backward compatibility.
            auto suffix = compress_suffixes_.find(t_name);
            sub_topic += "/" + (suffix == compress_suffixes_.end() ? "compressed" : suffix->second);
            RCLCPP_INFO(this->get_logger(), "Image subscription: %s -> MCAP: %s", sub_topic.c_str(), t_name.c_str());
        }

        rosbag2_storage::TopicMetadata meta;
        meta.name = t_name;
        meta.type = ros_type;
        meta.serialization_format = "cdr";
        if (t_name == "/tf_static") {
            meta.offered_qos_profiles = "- history: 1\n  depth: 10\n  reliability: 1\n  durability: 1\n  deadline:\n    sec: 0\n    nsec: 0\n  lifespan:\n    sec: 0\n    nsec: 0\n  liveliness: 1\n  liveliness_lease_duration:\n    sec: 0\n    nsec: 0\n  avoid_ros_namespace_conventions: false";
        }
        writer_->create_topic(meta);

        TopicContext ctx;
        ctx.name = t_name;
        ctx.ros_type = ros_type;
        ctx.check_hz = chz;
        ctx.counter = std::make_shared<CountInfo>();
        int idx = topic_contexts_.size();
        topic_contexts_.push_back(ctx);

        auto qos = rclcpp::QoS(100);
        if (t_name == "/tf_static") {
            qos.transient_local().reliable();
        } else {
            qos.best_effort().durability_volatile();
        }

        // auto options = rclcpp::SubscriptionOptions();
        // options.callback_group = callback_group_;
        subs_.push_back(this->create_generic_subscription(sub_topic, ros_type, qos,
            [this, idx](std::shared_ptr<rclcpp::SerializedMessage> msg) {
                this->topic_callback(msg, idx);
            // },options));
            }));
    }

    std::pair<bool, string> stop_record_mcap(bool abnormal) {
        if (!thread_run_.load()) {
            return {false, ""};
        }

        thread_run_.store(false);
        subs_.clear();
        if (process_thread_.joinable()) {
            process_thread_.join();
        }

        string mcap_file = mcap_path_ + "/" + fs::path(mcap_path_).filename().string() + "_0.mcap";
        if (writer_) {
            std::lock_guard<std::mutex> lock(writer_mtx_);
            writer_.reset();
        }

        cout << "---\n" << mcap_file << " info:\n" << endl;
        system(("mcap info '" + mcap_file + "'").c_str());

        if (abnormal) {
            fs::path ab_dir = fs::path(dataset_dir_) / "abnormal";
            fs::create_directories(ab_dir);
            fs::rename(mcap_path_, ab_dir / fs::path(mcap_path_).filename());
            // 直接返回true
            return {true, "abnormal stop"};
        }

        try {
            string pkg_prefix = ament_index_cpp::get_package_prefix("data_tools");
            string script_dir = pkg_prefix + "/lib/data_tools";
            string py_cmd = "export PYTHONPATH=$PYTHONPATH:" + script_dir +
                                 " && python3 -c \"from save_record_info import save_record_info; "
                                 "save_record_info('" + mcap_file + "', {'episode':" + std::to_string(episode_index_) +
                                 ", 'task_id':'" + task_id_ + "', 'task_name':'" + task_name_ +
                                 "', 'file_name':'" + fs::path(mcap_file).filename().string() + "'})\"";
            int ret = system(py_cmd.c_str());
            if (ret != 0) {
                RCLCPP_ERROR(this->get_logger(), "Python script failed: %d", ret);
            }
        } catch (...) {}

        return {true, "normal stop"};
    }

    void process_loop() {
        int printed_lines = 0;
        while (rclcpp::ok() && thread_run_.load() && !all_topics_ready_) {
            for (int i = 0; i < printed_lines; ++i) {
                cout << "\033[F\033[K";
            }
            cout << "\n" << std::left << std::setw(60) << "Topic" << "Status" << endl;
            printed_lines = 2;
            {
                std::lock_guard<std::mutex> lock(sync_mtx_);
                for (auto& ctx : topic_contexts_) {
                    cout << std::left << std::setw(60) << ctx.name << (ctx.received ? "\033[1;32m[ok]\033[0m" : "\033[1;31m[not]\033[0m") << endl;
                    printed_lines++;
                }
            }
            auto status = data_msgs::msg::CaptureStatus();
            status.wait = true;
            capture_status_pub_->publish(status);
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        }

        rclcpp::WallRate loop_rate(1.0);
        double start_time_sec = this->now().seconds();

        if (thread_run_.load()) {
            for (int i = 0; i < printed_lines; ++i) {
                cout << "\033[F\033[K";
            }
            printed_lines = 0;
            auto status = data_msgs::msg::CaptureStatus();
            status.wait = false;
            capture_status_pub_->publish(status);
            std::this_thread::sleep_for(std::chrono::milliseconds(400));
        }

        std::map<string, int> last_topic_count_dict;
        std::map<string, double> topic_last_up_time_dict;

        for (const auto& ctx : topic_contexts_) {
            last_topic_count_dict[ctx.name] = ctx.counter->get_count();
        }


        while (rclcpp::ok() && thread_run_.load()) {
            for (int i = 0; i < printed_lines; ++i) {
                cout << "\033[F\033[K";
            }

            auto status_msg = data_msgs::msg::CaptureStatus();
            double cur_time_sec = this->now().seconds();

            cout << "--- " << static_cast<int>(cur_time_sec - start_time_sec) << " ---" << endl;
            printed_lines = 1;

            for (auto& ctx : topic_contexts_) {
                int cur_count = ctx.counter->get_count();
                int last_count = last_topic_count_dict[ctx.name];
                int count_in_sec = cur_count - last_count;
                double cur_frequency = ctx.counter->count_frequency(topic_start_time_, topic_last_time_);

                cout << std::left << std::setw(0) << ctx.name << ": " << count_in_sec << " / " << cur_count
                          << " (" << std::fixed << std::setprecision(2) << cur_frequency << "HZ)";

                if (topic_last_up_time_dict.find(ctx.name) == topic_last_up_time_dict.end()) {
                    topic_last_up_time_dict[ctx.name] = cur_time_sec;
                }

                int check_hz = ctx.check_hz;
                if (count_in_sec < check_hz || cur_frequency < static_cast<double>(check_hz)) {
                    if (cur_time_sec - topic_last_up_time_dict[ctx.name] > timeout_) {
                        cout << " < (" << check_hz << "HZ) --- \033[1;33m[check]\033[0m" << endl;
                        status_msg.fail = true;
                        status_msg.error_topics.push_back(ctx.name);
                    } else {
                        cout << endl;
                    }
                } else {
                    cout << endl;
                    topic_last_up_time_dict[ctx.name] = cur_time_sec;
                }
                printed_lines++;

                status_msg.topics.push_back(ctx.name);
                status_msg.frequencies.push_back(cur_frequency);
                status_msg.count_in_seconds.push_back(count_in_sec);
                last_topic_count_dict[ctx.name] = cur_count;
            }
            capture_status_pub_->publish(status_msg);
            loop_rate.sleep();
        }
    }

    std::atomic<bool> thread_run_{false};
    bool all_topics_ready_ = false;
    int received_count_ = 0;
    std::mutex sync_mtx_, writer_mtx_;
    int episode_index_, hz_, timeout_;
    string dataset_dir_, params_file_, task_name_, mcap_path_, task_descriptions_, task_id_;
    bool use_service_, use_topic_stamp_, use_audio_, sub_compress_;
    std::unique_ptr<rosbag2_cpp::Writer> writer_;
    std::vector<std::shared_ptr<rclcpp::GenericSubscription>> subs_;
    std::vector<TopicContext> topic_contexts_;
    std::map<string, string> compress_suffixes_;
    std::vector<CachedMsg> lock_msg_cache_;
    double topic_start_time_ = 0, topic_last_time_ = 0, start_time_ = 0;
    rclcpp::Publisher<data_msgs::msg::CaptureStatus>::SharedPtr capture_status_pub_;
    rclcpp::Service<data_msgs::srv::CaptureService>::SharedPtr capture_srv_;
    rclcpp::Client<data_msgs::srv::RecordAudio>::SharedPtr record_audio_cli_;
    std::thread process_thread_;

    rclcpp::CallbackGroup::SharedPtr callback_group_;
};

int main(int argc, char** argv) {

    rclcpp::init(argc, argv);
    auto node = std::make_shared<RecordMcapNode>();
    rclcpp::executors::SingleThreadedExecutor executor;
    // rclcpp::executors::MultiThreadedExecutor executor(rclcpp::ExecutorOptions(), 0);
    executor.add_node(node);
    executor.spin();

    rclcpp::shutdown();
    return 0;
}