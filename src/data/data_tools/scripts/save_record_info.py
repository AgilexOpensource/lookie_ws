import subprocess
import json
import os
import re
from datetime import datetime
import pytz

def run_command(command):
    """运行命令并返回输出"""
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise Exception(f"Command failed: {result.stderr}")
    return result.stdout

def parse_bag_info(output):
    """解析 ros2 bag info 的输出"""
    info = {}
    lines = output.splitlines()
    
    # 提取基本信息
    for line in lines:
        if "Files:" in line:
            info["files"] = line.split(":")[1].strip().split("/")[-1]
        elif "Bag size:" in line:
            info["bag_size"] = line.split(":")[1].strip()
        elif "Storage id:" in line:
            info["storage_id"] = line.split(":")[1].strip()
        elif "Duration:" in line:
            info["duration"] = float(line.split(":")[1].strip().replace('s', ''))
        elif "Start:" in line:
            start_time_str, start_timestamp = parse_time_str(line)
            # print(f"start_time_str: {start_time_str}, start_timestamp: {start_timestamp}")
            if start_time_str is not None and start_timestamp is not None:
                info["start_time"] =  start_time_str
                info["start_timestamp"] =  start_timestamp
            else:
                start_time_str, start_timestamp = line.split("(")
                info["start_time"] = start_time_str.split(":")[1].strip()
                info["start_timestamp"] = float(start_timestamp.replace(')', '').strip())
        elif "End:" in line:
            end_time_str, end_timestamp = parse_time_str(line)
            # print(f"end_time_str: {end_time_str}, end_timestamp: {end_timestamp}")
            if end_time_str is not None and end_timestamp is not None:
                info["end_time"] =  end_time_str
                info["end_timestamp"] =  end_timestamp
            else:
                end_time_str, end_timestamp = line.split("(")
                info["end_time"] = end_time_str.split(":")[1].strip()
                info["end_timestamp"] = float(end_timestamp.replace(')', '').strip())
        elif "Messages:" in line:
            info["messages"] = int(line.split(":")[1].strip())
    
    # 提取话题信息
    topics = []
    for line in lines:
        if "Topic:" in line:
            topic_parts = line.split("|")
            topic = {
                "topic": topic_parts[0].split(":")[1].strip(),
                "type": topic_parts[1].split(":")[1].strip(),
                "count": int(topic_parts[2].split(":")[1].strip()),
                "serialization_format": topic_parts[3].split(":")[1].strip()
            }
            topics.append(topic)
    
    info["topics"] = topics
    return { 'data_info': info}

def calculate_framerate(info):
    """计算每个话题的帧率"""
    for topic in info["topics"]:
        if info["duration"] > 0:
            topic["framerate"] = topic["count"] / info["duration"]
        else:
            topic["framerate"] = 0.0

def convert_datetime_format(datetime_str):
    """将日期时间字符串转换为ISO 8601格式"""
    try:
        # 分离日期时间和微秒部分
        base_time = datetime_str.split('.')[0]
        microseconds = datetime_str.split('.')[1]
        
        # 解析基本时间部分
        dt = datetime.strptime(base_time, "%b %d %Y %H:%M:%S")
        # 添加微秒（只取前6位用于datetime对象）
        dt = dt.replace(microsecond=int(microseconds[:6]))
        
        # 设置为东八区
        tz = pytz.timezone('Asia/Shanghai')
        dt = tz.localize(dt)
        
        # 转换为ISO 8601格式，保留9位微秒
        formatted_time = dt.strftime("%Y-%m-%d %H:%M:%S")
        return f"{formatted_time}.{microseconds}"
    except Exception as e:
        print(f"Error converting datetime: {e}")
        return datetime_str

def parse_time_str(time_str):
    """解析开始时间"""
    # print(f"time_str: {time_str}")
    # 使用正则表达式提取日期和时间，同时匹配Start和End
    pattern = r"(?:Start|End):\s+(?P<datetime>\w{3}\s+\d{1,2}\s+\d{4}\s+\d{2}:\d{2}:\d{2}\.\d+)\s+\((?P<timestamp>\d+\.\d+)\)"
    match = re.search(pattern, time_str)
    if match:
        datetime_str = match.group('datetime')
        # 保持时间戳为字符串以保留完整精度
        timestamp_str = match.group('timestamp')
        # 转换日期时间格式
        formatted_datetime = convert_datetime_format(datetime_str)
        return formatted_datetime, timestamp_str
    else:
        return None, None

def save_to_json(data, filename):
    """将数据保存到 JSON 文件"""
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def save_record_info(file_path, task_info):
    # 运行 ros2 bag info 命令
    if not os.path.exists(file_path):
        return False, "Recording directory does not exist"
    
    try:
    # command = ["ros2", "bag", "info", file_path]
        command = ["mcap", "info", file_path]
        output = run_command(command)
        info = parse_mcap_info(output)
        if info is None:
            return False, "Failed to parse ros2 bag info"
    except Exception as error:
        if str(error).find("No such file or directory: 'mcap'") != -1:
            command.clear()
            command = ["ros2", "bag", "info", file_path]
            output = run_command(command)
            if output is None:
                return False, "Failed to run ros2 bag info command"
            info = parse_bag_info(output)
            # 计算帧率
            calculate_framerate(info['data_info'])
    
    info['task_info'] = task_info
    
    file_dir = os.path.dirname(file_path)
    file_name = os.path.basename(file_path)
    base_name = os.path.splitext(file_name)[0]
    json_path = os.path.join(file_dir, base_name + "_info.json")
    
    save_to_json(info, json_path)
    print(f"Bag information saved to {json_path}")
    if int(info['data_info']['messages']) < 1:
        return False, "Bag is empty"
    return True, "Bag is normal"

import re
def get_seconds(time_str):
    time_pattern = r'(?:(\d+)h)?(?:(\d+)m)?(\d+\.?\d*)s'
    time_match = re.search(time_pattern, time_str)
    time_in_seconds = 0
    if time_match:
                    hours = int(time_match.group(1)) if time_match.group(1) else 0
                    minutes = int(time_match.group(2)) if time_match.group(2) else 0
                    seconds = float(time_match.group(3))
                    time_in_seconds = hours*3600 + minutes * 60 + seconds
    return time_in_seconds

def parse_mcap_info(output):
    """解析 mcap info 的输出"""
    info = {}
    lines = output.splitlines()
    
    # 提取基本信息
    for line in lines:
        try:
            if "library:" in line:
                info["library"] = line.split(":")[1].strip()
            elif "profile:" in line:
                info["profile"] = line.split(":")[1].strip()
            elif "messages:" in line:
                value = line.split(":")[1].strip()
                info["messages"] = int(value) if value else 0
            elif "duration:" in line:
                info["duration"] = get_seconds(line)
            elif "start:" in line:
                start_parts = line.split("(")
                if len(start_parts) >= 2:
                    info["start_time"] = start_parts[0].replace(' ', '')[6:]
                    info["start_timestamp"] = float(start_parts[1].replace(')', '').strip())
            elif "end:" in line:
                end_parts = line.split("(")
                if len(end_parts) >= 2:
                    info["end_time"] = end_parts[0].replace(' ', '')[4:]
                    info["end_timestamp"] = float(end_parts[1].replace(')', '').strip())
            elif "channels:" in line and not line.startswith("        ("):
                value = line.split(":")[1].strip()
                info["channels"] = int(value) if value else 0
            elif "attachments:" in line:
                value = line.split(":")[1].strip()
                info["attachments"] = int(value) if value else 0
            elif "metadata:" in line:
                value = line.split(":")[1].strip()
                info["metadata"] = int(value) if value else 0
        except (ValueError, IndexError) as e:
            print(f"Warning: Error parsing line '{line}': {str(e)}")
            continue
    
    # 提取通道信息
    channels = []
    channel_pattern = r'^\s*\((\d+)\)\s+([^\s]+)\s+(\d+)\s+msgs(?:\s+\(([\d.]+)\s+Hz\))?\s+:\s+([^\s]+)\s+\[([^\]]+)\]'
    
    in_channels_section = False
    for line in lines:
        try:
            # 检查是否进入channels部分
            if "channels:" in line:
                in_channels_section = True
                continue
            
            # 如果不在channels部分，跳过
            if not in_channels_section:
                continue
                
            # 如果遇到空行或新的主要部分，退出channels部分
            if not line.strip() or (":" in line and not line.strip().startswith("(")):
                in_channels_section = False
                continue
            
            # 检查是否是通道信息行
            if re.match(r'^\s*\(\d+\)', line):
                match = re.match(channel_pattern, line)
                if match:
                    channel_num, topic, msg_count, frequency, msg_type, serialization = match.groups()
                    channel = {
                        "topic": topic,
                        "count": int(msg_count),
                        "frequency": float(frequency) if frequency else 0.0,
                        "type": msg_type,
                        "serialization_format": serialization
                    }
                    channels.append(channel)
        except (ValueError, IndexError) as e:
            print(f"Warning: Error parsing channel line '{line}': {str(e)}")
            continue
    
    info["topics"] = channels
    return { 'data_info': info }

'''
if __name__ == "__main__":
    mcap_file = '/home/agilex/episode0_0.mcap'
    command = ["ros2", "bag", "info", mcap_file]
    output = run_command(command)

    info = parse_bag_info(output)
    print('1111111',json.dumps(info,indent=4,ensure_ascii=False))
    

    try:
        mcap_file = '/home/agilex/data/dataset/test-11/abnormal/测试任务1_14/测试任务1_14_0.mcap'
        command = ["mcap", "info", mcap_file]
        output = run_command(command)
        # print(output)
        info = parse_mcap_info(output)
        # print('2222222',json.dumps(info,indent=4,ensure_ascii=False))
    except Exception as error:
        if str(error).find("No such file or directory: 'mcap'") != -1:
            print('bbb',error)
            command.clear()
            command = ["ros2", "bag", "info", mcap_file]
            output = run_command(command)
            info = parse_bag_info(output)
            print('1111111',json.dumps(info,indent=4,ensure_ascii=False))
        else:
            print('ccc',error)
    print(save_record_info('/home/agilex/data/dataset/test-11/abnormal/测试任务1_14/测试任务1_14_0.mcap',{}))
'''
