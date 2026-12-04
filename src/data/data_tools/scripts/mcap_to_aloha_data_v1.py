#! /usr/bin/env python3.10
from genericpath import isdir
import json
from math import fabs
from sqlite3 import Time
import os
from glob import glob
from tkinter import image_names

import geometry_msgs
import geometry_msgs.msg
import rclpy
from rosbag2_py import SequentialWriter, StorageOptions, ConverterOptions, TopicMetadata
import numpy as np
from rclpy.serialization import deserialize_message, serialize_message
from rosidl_runtime_py.utilities import get_message
import rosbag2_py
import time
import sys
import tf_transformations
from tf2_msgs.msg import TFMessage
from geometry_msgs.msg import Pose, PoseStamped, Quaternion
from builtin_interfaces.msg import Time
import threading
from multiprocessing import Value, Lock

tt_lock = threading.Lock()

ENABLE_MULTI_PROCESS=True
ENABLE_MULTI_PROCESS=False

CUR_DIR=""
CAR_NUM=2
CAR_NAME_DICT = {
    1: "wang,luo",
    2: "zhang"
}
FIX_START_DATE="2025-01-11 00:00:00"
CAR1_DATE_LINE="2025-03-18 09:00:00"
CAR2_DATE_LINE="2025-03-11 12:30:00"
FIX_START_TIMESTAMP = CAR1_TIMESTAMP = CAR2_TIMESTAMP = 0
CAR_TIMESTAMP_DICT = {}

LOG_DIR="log"
SUCCESS_LOG_NAME="success.txt"
NOT_FIX_LOG_NAME="not_fix.txt"
ERROR_LOG_NAME="error.txt"
SKIP_LOG_NAME="skip.txt"
PROCESS_TOTAL_NUM = Value('i', 0)
PROCESS_SUCCESS_NUM = Value('i', 0)
PROCESS_ERROR_NUM = Value('i', 0)
PROCESS_SKIP_NUM = Value('i', 0)
write_log_lock = Lock()


def show_process():
    local_success = PROCESS_SUCCESS_NUM.value
    local_error = PROCESS_ERROR_NUM.value
    local_skip = PROCESS_SKIP_NUM.value
    local_count = local_success + local_error + local_skip
    total_count = PROCESS_TOTAL_NUM.value
    print('[%3d%%] progress ( %d / %d ) - success(%d), error(%d), skip(%d)\n' % 
              (int(local_count/total_count*100), local_count, total_count, local_success, local_error, local_skip))

def add_success_num():
    with PROCESS_SUCCESS_NUM.get_lock():
        PROCESS_SUCCESS_NUM.value += 1
    show_process()

def add_error_num():
    with PROCESS_ERROR_NUM.get_lock():
        PROCESS_ERROR_NUM.value += 1
    show_process()

def add_skip_num():
    with PROCESS_SKIP_NUM.get_lock():
        PROCESS_SKIP_NUM.value += 1
    show_process()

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
def compress_depth(input_mcap_file, image_topic_list, output_dir):    
    global FIX_START_TIMESTAMP, CAR1_TIMESTAMP, CAR2_TIMESTAMP
    print("---")
    print(f"输入文件为 {input_mcap_file}")
    parent_path = os.path.dirname(input_mcap_file)
    parent_dir = os.path.basename(parent_path)

    relative_path = os.path.relpath(parent_path, output_dir)
    output_mcap_file = os.path.join(output_dir, 'fix_tf', relative_path)
    msg_num = get_mcap_msg_num(input_mcap_file)

    # 打开输入的 MCAP 文件
    storage_options_input = StorageOptions(uri=input_mcap_file, storage_id="mcap")

    reader = rosbag2_py.SequentialReader()
    reader.open(storage_options_input, ConverterOptions("", ""))
    topic_types = reader.get_all_topics_and_types()
    # print(topic_types)

    # return
    create_directory("camera/color/left")
    create_directory("camera/color/front")
    create_directory("camera/color/right")
    create_directory("camera/depth/left")
    create_directory("camera/depth/front")
    create_directory("camera/depth/right")
    create_directory("localization/pose/puppetLeft")
    create_directory("localization/pose/puppetRight")
    create_directory("arm/jointState/masterLeft")
    create_directory("arm/jointState/masterRight")
    create_directory("arm/jointState/puppetLeft")
    create_directory("arm/jointState/puppetRight")

    storage_options_output = StorageOptions(uri=output_mcap_file, storage_id="mcap")
    
    for topic_metadata in reader.get_all_topics_and_types():
        # print(topic_metadata)
        pass
        # print(type(topic_metadata))
        print(topic_metadata.name)
        # print(topic_metadata.name, topic_metadata.type, topic_metadata.serialization_format, topic_metadata.offered_qos_profiles)

    total_count = 0
    while reader.has_next():
        total_count += 1
        sys.stdout.write('\r[%3d%%] progress ( %d / %d )' % (int(total_count/msg_num*100), total_count, msg_num))
        sys.stdout.flush()

        topic, data, timestamp = reader.read_next()

        # joint state
        if topic == "/master/joint_left":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/JointState"))
            joint_state_dict = {
                "effort" : msg.effort.tolist(),
                "position" : msg.position.tolist(),
                "velocity" : msg.velocity.tolist(),
            }
            file_timestamp = ros_time_to_sec_str(msg.header.stamp)
            with open(f"./arm/jointState/masterLeft/{file_timestamp}.json", 'w+') as json_file:
                json.dump(joint_state_dict, json_file, indent="\t")
        elif topic == "/master/joint_right":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/JointState"))
            joint_state_dict = {
                "effort" : msg.effort.tolist(),
                "position" : msg.position.tolist(),
                "velocity" : msg.velocity.tolist(),
            }
            file_timestamp = ros_time_to_sec_str(msg.header.stamp)
            with open(f"./arm/jointState/masterRight/{file_timestamp}.json", 'w+') as json_file:
                json.dump(joint_state_dict, json_file, indent="\t")
        elif topic == "/puppet/joint_left":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/JointState"))
            joint_state_dict = {
                "effort" : msg.effort.tolist(),
                "position" : msg.position.tolist(),
                "velocity" : msg.velocity.tolist(),
            }
            file_timestamp = ros_time_to_sec_str(msg.header.stamp)
            with open(f"./arm/jointState/puppetLeft/{file_timestamp}.json", 'w+') as json_file:
                json.dump(joint_state_dict, json_file, indent="\t")
        elif topic == "/puppet/joint_left":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/JointState"))
            joint_state_dict = {
                "effort" : msg.effort.tolist(),
                "position" : msg.position.tolist(),
                "velocity" : msg.velocity.tolist(),
            }
            file_timestamp = ros_time_to_sec_str(msg.header.stamp)
            with open(f"./arm/jointState/puppetRight/{file_timestamp}.json", 'w+') as json_file:
                json.dump(joint_state_dict, json_file, indent="\t")

        # end pose
        elif topic == "/puppet/end_pose_left":
            msg = deserialize_message(data, get_message("geometry_msgs/msg/PoseStamped"))
            position = msg.pose.position
            orientation = msg.pose.orientation
            orientation_list = [orientation.x, orientation.y, orientation.z, orientation.w]
            rpy_list = tf_transformations.euler_from_quaternion(orientation_list)
            file_timestamp = ros_time_to_sec_str(msg.header.stamp)
            pose_dict = {
                "pitch" : rpy_list[1],
                "roll" : rpy_list[0],
                "x" : position.x,
                "y" : position.y,
                "yaw" : rpy_list[2],
                "z" : position.z,
            }
            with open(f"./localization/pose/puppetLeft/{file_timestamp}.json", 'w+') as json_file:
                json.dump(pose_dict, json_file, indent="\t")
        elif topic == "/puppet/end_pose_right":
            msg = deserialize_message(data, get_message("geometry_msgs/msg/PoseStamped"))
            position = msg.pose.position
            orientation = msg.pose.orientation
            rpy_list = tf_transformations.euler_from_quaternion([orientation.x, orientation.y, orientation.z, orientation.w])
            file_timestamp = ros_time_to_sec_str(msg.header.stamp)
            pose_dict = {
                "pitch" : rpy_list[1],
                "roll" : rpy_list[0],
                "x" : position.x,
                "y" : position.y,
                "yaw" : rpy_list[2],
                "z" : position.z,
            }
            with open(f"./localization/pose/puppetRight/{file_timestamp}.json", 'w+') as json_file:
                json.dump(pose_dict, json_file, indent="\t")

        # camera color
        elif topic == "/camera_l/color/image_rect_raw":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/CompressedImage"))
            msg_time = msg.header.stamp
            file_timestamp = f"{msg_time.sec}.{int(round(msg_time.nanosec/1000))}"
            with open(f'./camera/color/left/{file_timestamp}.jpg', 'wb') as f:
                f.write(msg.data)
        elif topic == "/camera_f/color/image_rect_raw":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/CompressedImage"))
            msg_time = msg.header.stamp
            file_timestamp = f"{msg_time.sec}.{int(round(msg_time.nanosec/1000))}"
            with open(f'./camera/color/front/{file_timestamp}.jpg', 'wb') as f:
                f.write(msg.data)
        elif topic == "/camera_r/color/image_rect_raw":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/CompressedImage"))
            msg_time = msg.header.stamp
            file_timestamp = f"{msg_time.sec}.{int(round(msg_time.nanosec/1000))}"
            with open(f'./camera/color/right/{file_timestamp}.jpg', 'wb') as f:
                f.write(msg.data)

        # camera depth
        elif topic == "/camera_l/aligned_depth_to_color/image_raw":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/CompressedImage"))
            msg_time = msg.header.stamp
            file_timestamp = f"{msg_time.sec}.{int(round(msg_time.nanosec/1000))}"
            with open(f'./camera/depth/left/{file_timestamp}.png', 'wb') as f:
                f.write(msg.data)
        elif topic == "/camera_f/aligned_depth_to_color/image_raw":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/CompressedImage"))
            msg_time = msg.header.stamp
            file_timestamp = f"{msg_time.sec}.{int(round(msg_time.nanosec/1000))}"
            with open(f'./camera/depth/front/{file_timestamp}.png', 'wb') as f:
                f.write(msg.data)
        elif topic == "/camera_r/aligned_depth_to_color/image_raw":
            msg = deserialize_message(data, get_message("sensor_msgs/msg/CompressedImage"))
            msg_time = msg.header.stamp
            file_timestamp = f"{msg_time.sec}.{int(round(msg_time.nanosec/1000))}"
            with open(f'./camera/depth/right/{file_timestamp}.png', 'wb') as f:
                f.write(msg.data)



def get_mcap_files(in_dir="/media/agilex/T7/ttt"):
    print("in_dir: %s" % in_dir)
    files = glob(os.path.join(in_dir, "*/*.mcap"))   # 211
    files = [file for file in files if "discard" not in file in file] # 201

    return files

def get_mcap_files2(in_dir="/media/agilex/T7/ttt"):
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
    compress_depth(
        input_mcap_file=file,
        image_topic_list=image_topic_list,
        output_dir=CUR_DIR
    )

def remove_file(file):
    if os.path.exists(file):
        os.remove(file)

def main():
    global LOG_DIR
    local_time = time.localtime()
    # local_time_sec = int(time.mktime(local_time))
    log_dir_name = time.strftime("%Y-%m-%d_%H-%M-%S", local_time)
    LOG_DIR = LOG_DIR + "/" + log_dir_name
    if not os.path.exists(LOG_DIR) or not os.path.isdir(LOG_DIR):
        os.makedirs(LOG_DIR)
    remove_file(SUCCESS_LOG_NAME)
    remove_file(NOT_FIX_LOG_NAME)
    remove_file(ERROR_LOG_NAME)
    remove_file(SKIP_LOG_NAME)

    global FIX_START_TIMESTAMP, CAR1_TIMESTAMP, CAR2_TIMESTAMP, CAR_TIMESTAMP_DICT
    FIX_START_TIMESTAMP = date_to_timestamp(FIX_START_DATE)
    CAR1_TIMESTAMP = date_to_timestamp(CAR1_DATE_LINE)
    CAR2_TIMESTAMP = date_to_timestamp(CAR2_DATE_LINE)
    CAR_TIMESTAMP_DICT[1] = CAR1_TIMESTAMP
    CAR_TIMESTAMP_DICT[2] = CAR2_TIMESTAMP

    global CUR_DIR
    CUR_DIR = os.getcwd()
    files = get_mcap_files2(CUR_DIR)
    PROCESS_TOTAL_NUM.value = len(files)
    print("car: ", CAR_NAME_DICT[CAR_NUM])
    print("mcap files num: ", len(files))

    global image_topic_list
    image_topic_list = [
        "/tf",
        "/tf_static"
    ]
    print()

    # # 单进程压缩
    if not ENABLE_MULTI_PROCESS:
        for file in files:
            process_file(file)
    else:
        # 多进程压缩
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor() as executor:
            executor.map(process_file, files)

if __name__ == "__main__":
    main()