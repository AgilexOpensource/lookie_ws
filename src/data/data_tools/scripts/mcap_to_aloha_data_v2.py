#! /usr/bin/env python3.10
from fileinput import filename
import json
from sqlite3 import Time
import os
from glob import glob

from rosbag2_py import SequentialWriter, StorageOptions, ConverterOptions, TopicMetadata
import numpy as np
from rclpy.serialization import deserialize_message, serialize_message
from rosidl_runtime_py.utilities import get_message
import rosbag2_py
import time
import sys
import tf_transformations
from builtin_interfaces.msg import Time
import threading
from multiprocessing import Value, Lock


def ros_time_to_nsec(time_data) -> int:
    time_sec = int(time_data.sec)
    time_nsec = int(time_data.nanosec)
    return int(time_sec*1e9+time_nsec)

def ros_time_to_sec_str(timestamp) -> str:
    return f"{timestamp.sec}.{int(round(timestamp.nanosec/1000))}"

def nsec_to_ros_time(timestamp_nsec: int):
    time_sec = int(timestamp_nsec / 1e9)
    return Time(sec=int(time_sec), nanosec=int(timestamp_nsec-time_sec*1e9))

def nsec_to_timestamp(timestamp_nsec: int):
    return timestamp_nsec / 1e9

def date_to_timestamp(time_str: str):
    return int(time.mktime(time.strptime(time_str, "%Y-%m-%d %H:%M:%S")))

def timestamp_to_nsec(timestamp: int):
    return int(timestamp * 1e9)

def run_shell_command(cmd="", enable_error_output=True):
    if not enable_error_output:
        cmd += " 2> /dev/null"
    return os.popen(cmd).read()

def get_mcap_msg_num(mcap_file):
    return int(run_shell_command("mcap info " + mcap_file + " | grep -w ^messages").split()[1])

def get_meta_file_info(meta_file):
    if not os.path.exists(meta_file):
        return 0, 0, 0
    else:
        data = run_shell_command("head " + meta_file + " | grep -Ew \"nanoseconds|nanoseconds_since_epoch|message_count\" | awk '{print $2}'")
        return nsec_to_timestamp(int(data.split()[0])), nsec_to_timestamp(int(data.split()[1])), data.split()[2]

def create_directory(dir_path):
    if not os.path.isdir(dir_path):
        os.makedirs(dir_path, exist_ok=True)

# @jit(nopython=True)
def process_mcap_to_aloha_data(input_mcap_file, output_dir):    
    global FIX_START_TIMESTAMP, CAR1_TIMESTAMP, CAR2_TIMESTAMP
    parent_path = os.path.dirname(input_mcap_file)
    parent_dir = os.path.basename(parent_path)
    output_dir_head = f"aloha/{parent_dir}/"
    print("---")
    print(f"输入文件为 {input_mcap_file}")
    print(f"输出文件夹为 {output_dir_head}")

    msg_num = get_mcap_msg_num(input_mcap_file)

    # 打开输入的 MCAP 文件
    storage_options_input = StorageOptions(uri=input_mcap_file, storage_id="mcap")
    reader = rosbag2_py.SequentialReader()
    reader.open(storage_options_input, ConverterOptions("", ""))
    topic_types_dict = {t.name: t.type for t in reader.get_all_topics_and_types()}

    # 这部分需要加载yaml获取
    save_topic_dirs = {
        "/camera_l/color/image_rect_raw": "camera/color/left",
        "/camera_f/color/image_rect_raw": "camera/color/front",
        "/camera_r/color/image_rect_raw": "camera/color/right",
        "/camera_l/aligned_depth_to_color/image_raw": "camera/depth/left",
        "/camera_f/aligned_depth_to_color/image_raw": "camera/depth/front",
        "/camera_r/aligned_depth_to_color/image_raw": "camera/depth/right",
        "/master/joint_left": "arm/jointState/masterLeft",
        "/master/joint_right": "arm/jointState/masterRight",
        "/puppet/joint_left": "arm/jointState/puppetLeft",
        "/puppet/joint_right": "arm/jointState/puppetRight",
        "/puppet/end_pose_left": "localization/pose/puppetLeft",
        "/puppet/end_pose_right": "localization/pose/puppetRight",
    }
    sensor_topic_dict = {
        "camera_color" : ['/camera_l/color/image_rect_raw',
                          '/camera_f/color/image_rect_raw',
                          '/camera_r/color/image_rect_raw',],
        "camera_depth" : ['/camera_l/aligned_depth_to_color/image_raw',
                          '/camera_f/aligned_depth_to_color/image_raw',
                          '/camera_r/aligned_depth_to_color/image_raw'],
        "arm" : ['/master/joint_left',
                 '/master/joint_right',
                 '/puppet/joint_left',
                 '/puppet/joint_right'],
        "localization" : ['/puppet/end_pose_left',
                          '/puppet/end_pose_right'],
    }

    print("\n话题信息如下：")
    for sensor_type, topic_list in sensor_topic_dict.items():
        print(f"--- [{sensor_type}] ---")
        for topic in topic_list:
            topic_dir = save_topic_dirs[topic]
            create_directory(f"{output_dir_head}{topic_dir}")
            if topic in topic_types_dict:
                print(f"{topic}\t[{topic_dir}]\t: {topic_types_dict[topic]}")
            else:
                print(f"{topic}\t[{topic_dir}]\t: (not found)")
        print()

    # 生成aloha数据
    total_count = 0
    fail_topics = []
    while reader.has_next():
        total_count += 1
        sys.stdout.write('\r[%3d%%] progress ( %d / %d )' % (int(total_count/msg_num*100), total_count, msg_num))
        sys.stdout.flush()

        topic, data, timestamp = reader.read_next()
        # camera color
        if topic in sensor_topic_dict["camera_color"]:
            msg = deserialize_message(data, get_message(topic_types_dict[topic]))
            filename = ros_time_to_sec_str(msg.header.stamp)
            with open(f'{output_dir_head}{save_topic_dirs[topic]}/{filename}.jpg', 'wb') as f:
                f.write(msg.data)
        # camera depth
        elif topic in sensor_topic_dict["camera_depth"]:
            msg = deserialize_message(data, get_message(topic_types_dict[topic]))
            filename = ros_time_to_sec_str(msg.header.stamp)
            with open(f'{output_dir_head}{save_topic_dirs[topic]}/{filename}.png', 'wb') as f:
                f.write(msg.data)
        # arm
        elif topic in sensor_topic_dict["arm"]:
            msg = deserialize_message(data, get_message(topic_types_dict[topic]))
            filename = ros_time_to_sec_str(msg.header.stamp)
            joint_state_dict = {
                "effort" : msg.effort.tolist(),
                "position" : msg.position.tolist(),
                "velocity" : msg.velocity.tolist(),
            }
            with open(f"{output_dir_head}{save_topic_dirs[topic]}/{filename}.json", 'w+') as json_file:
                json.dump(joint_state_dict, json_file, indent="\t")
        # localization
        elif topic in sensor_topic_dict["localization"]:
            msg = deserialize_message(data, get_message(topic_types_dict[topic]))
            filename = ros_time_to_sec_str(msg.header.stamp)
            position = msg.pose.position
            orientation = msg.pose.orientation
            orientation_list = [orientation.x, orientation.y, orientation.z, orientation.w]
            rpy_list = tf_transformations.euler_from_quaternion(orientation_list)
            pose_dict = {
                "pitch" : rpy_list[1],
                "roll" : rpy_list[0],
                "x" : position.x,
                "y" : position.y,
                "yaw" : rpy_list[2],
                "z" : position.z,
            }
            with open(f"{output_dir_head}{save_topic_dirs[topic]}/{filename}.json", 'w+') as json_file:
                json.dump(pose_dict, json_file, indent="\t")
        # can't process
        elif topic not in fail_topics:
            fail_topics.append(topic)
    print()
    if len(fail_topics) != 0:
        print("\n[Warn] can't generate aloha data from:")
        print("--------------------------------------------")
        for topic in fail_topics:
            print(f"  * {topic}")
        print("--------------------------------------------")

def get_mcap_files(in_dir="/media/agilex/T7/ttt"):
    print("in_dir: %s" % in_dir)

    # current_directory = os.getcwd()
    exclude_dirs = ['fix_tf', ".Trash-1000", "compress", 'not_fix_tf']

    file_list = []
    for root, dirs, files in os.walk(in_dir):
        dirs[:] = [d for d in dirs if d not in exclude_dirs]
        
        for file in files:
            if file.endswith('.mcap'):
                file_path = os.path.join(root, file)
                file_list.append(file_path)
    return file_list


def process_file(file):
    process_mcap_to_aloha_data(
        input_mcap_file=file,
        output_dir=CUR_DIR
    )

def remove_file(file):
    if os.path.exists(file):
        os.remove(file)

def main():
    global CUR_DIR
    CUR_DIR = os.getcwd()
    files = get_mcap_files(CUR_DIR)


    for file in files:
        process_file(file)

if __name__ == "__main__":
    main()