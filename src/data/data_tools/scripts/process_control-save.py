#! /usr/bin/env python3.6
#-*- encoding:UTF-8 -*
VERSION="ros2-20250515-1"

import os
import time
import subprocess
import shutil
import signal
import sys
import re

import rclpy
from rclpy.node import Node

USER=""
HOME=""
LAUNCH_LOG_NAME="launch.log"
HEART_LOG_NAME="heart.log"
LOG_DIR=""
PROCESS_LOG_DIR=""
ROBOT_CONFIG={}
ROBOT_CONFIG_DES={}
ROBOT_CONFIG_KEY_LIST=list(ROBOT_CONFIG.keys())

DEFAULT_ID_TYPE = {
    'CLOSE_ALL': "close_all"
}

EXTEND_ID_TYPE = {}

ID_TYPE = DEFAULT_ID_TYPE.copy()
ID_TYPE.update(EXTEND_ID_TYPE)

OP_TYPE = {
    'START': "start",
    'STOP': "stop",
    'RESTART': "restart",
    'ENABLE': "enable",
    'DISABLE': "disable"
}

LAUNCH_STATUS = {
    'KILL': -15,
    'EXIT': 0,
    'SLEEP': 1,
    'NOT_EXIST': 2,
    'RUN': None
}

def static_vars(**kwargs):
    def decorate(func):
        for k in kwargs:
            setattr(func, k, kwargs[k])
        return func
    return decorate

def bool2int2string(data):
    return str(int(data))

def bool2string(data):
    if data:
        return "true"
    else:
        return "false"

def string2bool(data):
    return data == "true" or data == "True"

def rename_file(file_from, file_to):
    stat = os.stat(file_from)
    os.rename(file_from, file_to)
    os.utime(file_to, (stat.st_atime, stat.st_mtime))

def write_log(path, message):
    try:
        fo = open(path, "a")
        fo.write(message +"\n")
        fo.close()
    except IOError:
        pass

def write_launch_log(message):
    write_log(LOG_DIR+"/"+LAUNCH_LOG_NAME, message)
    write_log(PROCESS_LOG_DIR+"/"+LAUNCH_LOG_NAME, message)

def write_heart_log(message):
    write_log(LOG_DIR+"/"+HEART_LOG_NAME, message)
    write_log(PROCESS_LOG_DIR+"/"+HEART_LOG_NAME, message)

def write_launch_log_and_print(message):
    write_launch_log(message)
    print(message)

def process_launch_result(success=True, message=""):
    write_launch_log_and_print("[" + str(success) + "] " + message + "\n")
    return inputResponse(success, message)

class Rate:
    def __init__(self, rate):
        self.sleep_time = 1.0/rate
        self.start_time = time.time()

    def sleep(self):
        if (self.start_time+self.sleep_time > time.time()):
            # print(time.time(), self.start_time+self.sleep_time-time.time())
            time.sleep(self.start_time+self.sleep_time-time.time())
            self.start_time += self.sleep_time
        else:
            self.start_time = time.time()

class LaunchProcess:
    def __init__(self, log_name="default", cmd_raw=None,
                 enable_output=True, multi_log_mode=False, re_init=False):
        self.cmd_raw = self.cmd = cmd_raw
        self.args = None
        self.log_name = log_name
        self.stdout_log_path = self.stdout_log_path = None
        self.stdoutput_fp = self.erroutput_fp = None
        self.exist = False
        self.load = False
        self.file_name = ''
        self.run = False
        self.enable_output = enable_output
        self.multi_log_mode = enable_output and multi_log_mode
        if not re_init:
            self.log_num = 0

    def __del__(self):
        if self.is_run() or self.run:
            try:
                self.shutdown()
                write_launch_log_and_print(" - close " + self.log_name)
            except Exception as e:
                print(e)

    def update_full_cmd(self):
        self.cmd = self.cmd_raw + self.args

    def set_cmd_raw(self, cmd):
        self.cmd_raw = cmd
        self.update_full_cmd()

    def get_cmd_raw(self):
        return self.cmd_raw

    def set_enable_output(self, data):
        self.enable_output = data

    def get_enable_output(self):
        return self.enable_output

    def set_multi_log_mode(self, data):
        self.multi_log_mode = data

    def get_multi_log_mode(self):
        return self.multi_log_mode

    def set_args(self, args):
        self.args = args
        self.update_full_cmd()

    def add_args(self, args):
        self.args += args
        self.update_full_cmd()

    def change_launch_config(self, log_name="default", cmd_raw=None, enable_output=True, multi_log_mode=False):
        self.__init__(log_name, cmd_raw, enable_output, multi_log_mode, True)

    def get_launch_config(self):
        config = self.log_name + ", " \
                + str(self.get_cmd_raw()) + ", " \
                + bool2string(self.get_enable_output()) + ", " \
                + bool2string(self.get_multi_log_mode())
        return config

    def set_file_name(self, arg):
        self.file_name = arg

    def get_file_name(self):
        return self.file_name

    def get_stdout(self):
        if self.exist:
            fp = open(self.stdout_log_path,"r")
            data = fp.read()
            fp.close()
            return data
        else:
            return self.log_name+ " doesn't exist."

    def get_errout(self):
        if self.exist:
            if self.enable_output:
                fp = open(self.errout_log_path,"r")
                data = fp.read()
                fp.close()
                return data
            else:
                return self.log_name + "is null"
        else:
            return self.log_name + " doesn't exist."

    def launch(self):
        if self.is_not_run() and not self.load:
            self.load = True
            if self.enable_output:
                self.stdout_log_path = PROCESS_LOG_DIR+"/"+self.log_name+"-stdout.log"
                self.errout_log_path = PROCESS_LOG_DIR+"/"+self.log_name+"-stderr.log"
            else:
                self.stdout_log_path = "/dev/null"
                self.errout_log_path = PROCESS_LOG_DIR+"/"+self.log_name+"-stderr.log"
            if self.multi_log_mode:
                if self.log_num > 0:
                    rename_file(self.stdout_log_path, self.stdout_log_path+"."+str(self.log_num))
                    rename_file(self.errout_log_path, self.errout_log_path+"."+str(self.log_num))
                self.log_num += 1
            self.stdoutput_fp = open(self.stdout_log_path, "w+")
            self.erroutput_fp = open(self.errout_log_path, "w+")
            self.child = subprocess.Popen(self.cmd, stdin=None, stdout=self.stdoutput_fp, stderr=self.erroutput_fp, universal_newlines=True)
            self.exist = True
            self.run = True
            self.load = False
            return True
        else:
            return False

    def status(self):
        if self.exist:
            return self.child.poll()
        else:
            return LAUNCH_STATUS["NOT_EXIST"]

    def is_run(self):
        return self.status() == LAUNCH_STATUS["RUN"]

    def is_not_run(self):
        return self.status() != LAUNCH_STATUS["RUN"]

    def error(self):
        return self.is_not_run() and self.run

    def reset(self):
        self.load = False
        self.run = False
        if self.stdoutput_fp != None:
            self.stdoutput_fp.close()
        if self.erroutput_fp != None:
            self.erroutput_fp.close()

    def shutdown(self):
        self.child.terminate()
        self.reset()
        self.child.wait()
        return True

# _00_RECORD_BAG_3D_LAUNCH = LaunchProcess(DEFAULT_ID_TYPE["RECORD_DATA"], ["roslaunch", "start", "00_record_bag_3d.launch"])
EXTEND_LAUNCH_DICT = {}
ENV_INFO_DICT = {}
ENV_CTRL_ENABLE_DICT = {}
ENV_CTRL_DISABLE_DICT = {}
BIND_ENV_ID_TYPE = {}

PROCESS_STATUS_PUB = None
LAUNCH_MESSAGE = ""
LAST_CONFIT_TIME = "0.0"

def get_format_date_now(format = "[%Y-%m-%d %H:%M:%S] "):
    return time.strftime(format, time.localtime())

def get_environment_value(name="", default=None):
    if name in os.environ:
        return os.environ[name]
    else:
        return default

def run_shell_command(cmd="", enable_error_output=True):
    if not enable_error_output:
        cmd += " 2> /dev/null"
    return os.popen(cmd).read()

def run_shell_command_in_child_process(cmd):
    return subprocess.Popen(cmd, stdout=subprocess.PIPE).communicate()

def get_file_size(path):
    if os.path.exists(path):
        return int(run_shell_command("du -sb " + path).split()[0])
    else:
        print("cannot get '%s' size: No such file or directory" % path)
        return 0

def is_auto_launch_env_true(cmd=""):
    return int(run_shell_command(cmd)) == 1

def remove_multiple_chars(data="", chars_to_remove=""):
    for char in chars_to_remove:
        data = data.replace(char, '')
    return data

def delete_excess_space(data=""):
    return re.sub('\s+', ' ', remove_multiple_chars(data, '"[]`').strip())

def fill_space(data="", num=79, delete_space=True):
    if len(data) > num or delete_space:
        data = data.replace(" ", "")
    if len(data) < num:
        return data + " " * (num-len(data))
    else:
        return data

def fill_title(title="", num=79, char="="):
    if len(title) > num:
        return title
    fill_len_total = num - len(title)
    fill_len_left = int(fill_len_total/2)
    fill_len_right = fill_len_total - fill_len_left
    return fill_space(char*fill_len_left + title + char*fill_len_right, num, False) + "\n"

def create_dir(dir=""):
    if dir == "" or dir == "/":
        exit(-1)
    if not os.path.exists(dir) or not os.path.isdir(dir):
        try:
            if os.path.exists(dir):
                os.remove(dir)
            os.makedirs(dir)
        except IOError:
            print("cannot create directory: " + dir)
            exit(-2)

def get_gnss_launch_flag(id_type):
    return id_type == ID_TYPE["MAP_3D"] or \
            id_type == ID_TYPE["MAP_2D"] or \
            id_type == ID_TYPE["NAVIGATION"] or \
            id_type == ID_TYPE["FOLLOW_LINE"] or \
            id_type == ID_TYPE["RECORD_AND_MAP"] or \
            id_type == ID_TYPE["SET_MAP"] or \
            id_type == ID_TYPE["SET_PCD"]

def write_error_log(data):
    file_time = time.strftime("%Y-%m-%d", time.localtime())
    error_log_name = "error-"+file_time+".log"

    try:
        fo = open(LOG_DIR+"/"+error_log_name, "a")
        fo.write("\n"+LAUNCH_MESSAGE+"\n"+data)
        fo.close()
        fo = open(PROCESS_LOG_DIR+"/"+error_log_name, "a")
        fo.write("\n"+LAUNCH_MESSAGE+"\n"+data)
        fo.close()
    except IOError:
        return -1
    return 0

def get_launch_error():
    error_code = "-1"
    message = ''
    error_message = ''
    # if _00_RECORD_BAG_3D_LAUNCH.error():
    #     error_code = "00"
    #     message = "录制数据包程序异常结束 "
    #     error_message = _00_RECORD_BAG_3D_LAUNCH.get_errout()
    #     _00_RECORD_BAG_3D_LAUNCH.reset()
    if error_code != "-1":
        code = write_error_log(error_message)
        if code == 0:
            pass
            # message += "已收集错误信息。"
        else:
            message += "无法收集错误信息 ("+ str(code) +")"
        # rospy.logerr("%s", message)
        print("\n"+error_message)
        # rospy.logerr("%s", error_message)
    return error_code

def publish_slam_status():
    launch_error_code = get_launch_error()
    if launch_error_code != "-1":
        print("get error: [%s]" % launch_error_code)
    pass

def close_all_launch():
    pass

def delete_all_launch():
    global EXTEND_LAUNCH_DICT
    del  EXTEND_LAUNCH_DICT

def check_all_auto_launch_env_info(log_time=None):
    if log_time == None:
        log_time = get_format_date_now()
    for launch_id in ENV_CTRL_ENABLE_DICT:
        if launch_id not in EXTEND_LAUNCH_DICT:
            continue
        flag = is_auto_launch_env_true(ENV_CTRL_ENABLE_DICT[launch_id])
        if flag and EXTEND_LAUNCH_DICT[launch_id].is_not_run():
            write_launch_log_and_print(log_time + "[+] start " + launch_id + "\n")
            EXTEND_LAUNCH_DICT[launch_id].launch()
        elif not flag and EXTEND_LAUNCH_DICT[launch_id].is_run():
            write_launch_log_and_print(log_time + "[-] close " + launch_id + "\n")
            EXTEND_LAUNCH_DICT[launch_id].shutdown()

def check_config_info(check_auto_launch_flag=False):
    log_time = get_format_date_now()
    if check_auto_launch_flag:
        check_all_auto_launch_env_info(log_time)
    # check_config_and_set_to_rosparam(log_time, "enable_odom_filter")
    # for id in BIND_ROSPARAM_DICT:
    #     check_config_data_and_set_to_rosparam(id)

# robot_config.bash
@static_vars(config_exist=True)
def load_robot_config(check_config_info_flag=False, check_auto_launch_flag=False):
    global LAST_CONFIT_TIME
    file_name = HOME+"/robot_config.bash"
    if not os.path.exists(file_name):
        if load_robot_config.config_exist:
            print("can't find "+file_name)
            load_robot_config.config_exist = False
        return
    elif not load_robot_config.config_exist:
        print("find " +file_name)
        load_robot_config.config_exist = True
    if LAST_CONFIT_TIME == os.stat(file_name).st_mtime:
        return
    else:
        print("*** load robot config ***")
        LAST_CONFIT_TIME = os.stat(file_name).st_mtime

    data = ""
    try:
        fo = open(file_name, "r")
        data = fo.read()
        fo.close()
    except IOError:
        print("open robot config fail")
        return
    data_list = data.split("\n")
    first_log = True
    for i in range(0, len(data_list)):
        if len(data_list[i])>0 and data_list[i][0]!='#':
            # 获取配置的相关解析
            des_list = data_list[i].split(" #")
            if len(des_list) == 2:
                robot_config_description = " #"+des_list[1]
            else:
                robot_config_description = ""
            # 去除字符串末端空格
            while len(des_list[0]) == des_list[0].rfind(" ")+1:
                des_list[0] = des_list[0][0:len(des_list[0])-1]
            line = des_list[0][des_list[0].rfind(" ")+1:]
            line_list = line.split("=")
            if len(line_list) == 2:
                line_list[1] = line_list[1].replace('"', '')
                update_flag = line_list[0] not in ROBOT_CONFIG
                if line_list[0] in ROBOT_CONFIG and line_list[1] != ROBOT_CONFIG[line_list[0]]:
                    update_flag = True
                    if first_log:
                        first_log = False
                        write_launch_log_and_print(get_format_date_now())
                    write_launch_log_and_print(" ~ $%s: '%s' --> '%s'" % (line_list[0], ROBOT_CONFIG[line_list[0]], line_list[1]))
                ROBOT_CONFIG[line_list[0]] = line_list[1]
                ROBOT_CONFIG_DES[line_list[0]] = robot_config_description
                os.environ[line_list[0]] = line_list[1]
                # if update_flag:
                #     update_bind_rosparam_info(line_list[0])
    # if not first_log:
    write_launch_log_and_print("")
    # print()

    if (check_config_info_flag):
        check_config_info(check_auto_launch_flag)

def save_robot_config(save_des=False):
    global ROBOT_CONFIG_KEY_LIST, LAST_CONFIT_TIME
    ROBOT_CONFIG_KEY_LIST = list(ROBOT_CONFIG.keys())
    file_name = HOME+"/robot_config.bash"
    try:
        fo = open(file_name, "w")
    except IOError:
        print("can't save "+file_name)
        return
    fo.write("#! /bin/bash\n")
    for i in range(0, len(ROBOT_CONFIG_KEY_LIST)):
        if ROBOT_CONFIG_KEY_LIST[i] in os.environ:
            if save_des:
                fo.write("export %s=%s%s\n" % (ROBOT_CONFIG_KEY_LIST[i], ROBOT_CONFIG[ROBOT_CONFIG_KEY_LIST[i]], ROBOT_CONFIG_DES[ROBOT_CONFIG_KEY_LIST[i]]))
            else:
                fo.write("export %s=%s\n" % (ROBOT_CONFIG_KEY_LIST[i], ROBOT_CONFIG[ROBOT_CONFIG_KEY_LIST[i]]))
    fo.close()
    LAST_CONFIT_TIME = os.stat(file_name).st_mtime

# extend_launch.sh
def is_new_command(cmd1_list=[""], cmd2_list=[""]):
    if len(cmd2_list) == 0:
        return False
    elif len(cmd1_list) != len(cmd2_list):
        return True
    else:
        return cmd1_list != cmd2_list

def add_extend_id(id_type=""):
    if len(id_type) == 0:
        return False
    elif id_type not in EXTEND_ID_TYPE:
        EXTEND_ID_TYPE[id_type.upper()] = id_type.lower()
        ID_TYPE.update(EXTEND_ID_TYPE)
    return True

def analyze_extend_launch_info(data_list=[""]):
    for i in range(len(data_list)):
        data_list[i] = delete_excess_space(data_list[i])

    id = data_list[0]
    cmd_list = str(data_list[1]).split(" ")
    enable_output = True
    if len(data_list) > 2:
        enable_output = string2bool(data_list[2])
    multi_log_mode = False
    if len(data_list) > 3:
        multi_log_mode = enable_output and string2bool(data_list[3])

    if add_extend_id(id):
        if id not in EXTEND_LAUNCH_DICT:
            EXTEND_LAUNCH_DICT[id] = LaunchProcess(id, cmd_list, enable_output, multi_log_mode)
            # print("add: %s" % EXTEND_LAUNCH_DICT[id].get_launch_config())
        else:
            flag1 = is_new_command(EXTEND_LAUNCH_DICT[id].get_cmd_raw(), cmd_list)
            flag2 = EXTEND_LAUNCH_DICT[id].get_enable_output() != enable_output
            flag3 = EXTEND_LAUNCH_DICT[id].get_multi_log_mode() != multi_log_mode
            if flag1 or flag2 or flag3:
                msg = "change from: " + EXTEND_LAUNCH_DICT[id].get_launch_config() + "\n" + bool2int2string(flag1) + bool2int2string(flag2 )+ bool2int2string(flag3)
                run_flag = EXTEND_LAUNCH_DICT[id].is_run()
                if run_flag:
                    EXTEND_LAUNCH_DICT[id].shutdown()
                EXTEND_LAUNCH_DICT[id].change_launch_config(id, cmd_list, enable_output, multi_log_mode)
                msg += "      to: " + EXTEND_LAUNCH_DICT[id].get_launch_config()
                if run_flag:
                    EXTEND_LAUNCH_DICT[id].launch()
                    write_launch_log_and_print(get_format_date_now() + "[~] restart " + id + " \n")
                # print(msg)

@static_vars(config_exist=True, last_config_time=0)
def load_extend_launch_config():
    file_name = HOME+"/extend_launch.sh"
    if not os.path.exists(file_name):
        if load_extend_launch_config.config_exist:
            print("can't find "+file_name)
            load_extend_launch_config.config_exist = False
        return
    elif not load_extend_launch_config.config_exist:
        print("find " +file_name)
        load_extend_launch_config.config_exist = True
    if load_extend_launch_config.last_config_time == os.stat(file_name).st_mtime:
        return
    else:
        print("*** load extend launch config ***\n")
        load_extend_launch_config.last_config_time = os.stat(file_name).st_mtime

    data = ""
    try:
        fo = open(file_name, "r")
        data = fo.read()
        fo.close()
    except IOError:
        print("open extend launch config fail")
        return
    data_list = data.split("\n")
    for i in range(len(data_list)):
        line = data_list[i]
        pos = line.find('#')
        if (pos >= 0):
            line = line[0: pos]
        line_list = line.split(',')
        if (len(line_list) < 2):
            continue
        analyze_extend_launch_info(line_list)

# auto_launch.sh
def get_data_range_type(data=""):
    if len(data) == 0:
        return 0        # invalid
    elif data.find('~') >= 0 and data.find('|') >= 0:
        return 3        # invalid
    elif data.find('~') >= 0 and data.find('|') < 0:
        return 2        # false range
    else:
        return 1        # true range

def analyze_auto_launch_info(data_list=[""]):
    for i in range(len(data_list)):
        data_list[i] = delete_excess_space(data_list[i])
    file_name = data_list[0]
    id_type = data_list[1]
    op_type = data_list[2]
    if len(data_list) == 5 and data_list[3] != "":
        # if id_type not in EXTEND_LAUNCH_DICT:
        #     return
        env_name = data_list[3]
        env_value_range = value_range = str(data_list[4])
        range_type = get_data_range_type(env_value_range)
        env_value_range = env_value_range.replace("~", "|")
        env_value_range = env_value_range.lstrip("|")
        command_head = "echo $" + env_name + " | grep -Ew"
        command_end = " '" + env_value_range + "' | wc -l"
        if range_type == 1:
            ENV_CTRL_ENABLE_DICT[id_type] = command_head + command_end
            ENV_INFO_DICT[id_type] = ["$" + env_name, value_range]
        elif range_type == 2:
            ENV_CTRL_ENABLE_DICT[id_type] = command_head + "v" + command_end
            ENV_INFO_DICT[id_type] = ["$" + env_name, value_range]
        else:
            pass
    elif op_type != "":
        pass
        # handle_launch(inputRequest(file_name, id_type, op_type))

def load_auto_launch_config():
    file_name = HOME+"/auto_launch.sh"
    print("*** load auto launch config ***\n")
    data = ""
    try:
        fo = open(file_name, "r")
        data = fo.read()
        fo.close()
    except IOError:
        print("open auto launch config fail")
        return
    data_list = data.split("\n")
    for i in range(len(data_list)):
        line = data_list[i]
        pos = line.find('#')
        if (pos >= 0):
            line = line[0: pos]
        line_list = line.split(',')
        if (len(line_list) < 3):
            continue
        analyze_auto_launch_info(line_list)


def update_heart_log():
    log_message = get_format_date_now()
    write_heart_log(log_message)

def handle_launch(req_raw):
    req = inputRequest(req_raw.file_name, req_raw.id_type, req_raw.op_type)
    if len(req.file_name) != 0:
        file_name = req.file_name
    else:
        file_name = "default"
    file_name = file_name.replace('\\', '')
    file_name = file_name.replace(' ', '\ ')

    # 默认file_name都为无后缀的，如传进来的为001.bag、001.pcd、001_extract_point_pose.bag等都为001，具体后缀在launch添加
    global LAUNCH_MESSAGE
    data_time = time.strftime("[%Y-%m-%d %H:%M:%S]", time.localtime())
    LAUNCH_MESSAGE = " ["+req.file_name+"] ["+req.id_type+"] ["+req.op_type+"] "
    LAUNCH_MESSAGE = data_time + LAUNCH_MESSAGE
    write_launch_log_and_print(LAUNCH_MESSAGE)
    if req.id_type == ID_TYPE["NAVIGATION"]:
        req.id_type = ID_TYPE["FOLLOW_LINE"]

    res = inputResponse()
    res.success = True
    res.message = "Todo"
    res_dw = {'success': True, 'message': None}
    # 获取参数
    load_robot_config()

    # 其他的节点
    if req.id_type in EXTEND_LAUNCH_DICT:
        if req.op_type == OP_TYPE['ENABLE']:
            if req.id_type in ENV_INFO_DICT:
                if req.id_type in ENV_CTRL_DISABLE_DICT:
                    ENV_CTRL_ENABLE_DICT[req.id_type] = ENV_CTRL_DISABLE_DICT[req.id_type]
                    ENV_CTRL_DISABLE_DICT.pop(req.id_type)
                    res.success = True
                    res.message = "Todo1"
                else:
                    res.success = False
                    res.message = "Fail2"
            else:
                res.success = False
                res.message = "Todo4"
        elif req.op_type == OP_TYPE["DISABLE"]:
            if req.id_type in ENV_INFO_DICT:
                if req.id_type in ENV_CTRL_ENABLE_DICT:
                    ENV_CTRL_DISABLE_DICT[req.id_type] = ENV_CTRL_ENABLE_DICT[req.id_type]
                    ENV_CTRL_ENABLE_DICT.pop(req.id_type)
                    res.success = True
                    res.message = "Todo1"
                else:
                    res.success = False
                    res.message = "Fail2"
            else:
                res.success = False
                res.message = "Todo4"
        elif req.id_type in ENV_CTRL_ENABLE_DICT:
            if req.op_type == OP_TYPE['START'] or \
              req.op_type == OP_TYPE['STOP']:
                res.success = False
                res.message = "Fail1"
            elif req.op_type == OP_TYPE['RESTART']:
                if EXTEND_LAUNCH_DICT[req.id_type].is_run():
                    EXTEND_LAUNCH_DICT[req.id_type].shutdown()
                    EXTEND_LAUNCH_DICT[req.id_type].launch()
                    res.success = True
                    res.message = "Todo1"
                else:
                    res.success = False
                    res.message = "Fail1"
            else:
                res.success = False
                res.message = "Todo4"
        else:
            if req.op_type == OP_TYPE['START']:
                if EXTEND_LAUNCH_DICT[req.id_type].is_not_run():
                    EXTEND_LAUNCH_DICT[req.id_type].launch()
                    res.success = True
                    res.message = "Todo1"
                else:
                    res.success = False
                    res.message = "Todo3"
            elif req.op_type == OP_TYPE['STOP']:
                if EXTEND_LAUNCH_DICT[req.id_type].is_run():
                        EXTEND_LAUNCH_DICT[req.id_type].shutdown()
                        res.success = True
                        res.message = "Todo1"
                else:
                        res.success = False
                        res.message = "Todo2"
            elif req.op_type == OP_TYPE['RESTART']:
                if EXTEND_LAUNCH_DICT[req.id_type].is_run():
                    EXTEND_LAUNCH_DICT[req.id_type].shutdown()
                EXTEND_LAUNCH_DICT[req.id_type].launch()
                res.success = True
                res.message = "Todo1"
            else:
                res.success = False
                res.message = "Todo4"
    # 关闭所有
    elif req.id_type == ID_TYPE["CLOSE_ALL"]:
        if req.op_type == OP_TYPE['START']:
            close_all_launch()
            res.success = True
            res.message = "Todo1"
        else:
            res.success = False
            res.message = "Todo4"
    # 没有此功能
    else:
        res.success = False
        res.message = "no '" + req.id_type + "' function."
    # 更新消息内容
    if res.message == "Todo1":
        res.message = req.op_type + " '" + req.id_type + "' success."
    elif res.message == "Todo2":
        res.message = "'" + req.id_type + "' process isn't running."
    elif res.message == "Todo3":
        res.message = "another '" + req.id_type + "' process is running."
    elif res.message == "Todo4":
        res.message = "'" + req.id_type + "' process doesn't have '" + req.op_type + "' operation."
    elif res.message == "Fail1":
        res.message = "'" + req.id_type + "' is controlled by " + ENV_INFO_DICT[req.id_type][0]
    elif res.message == "Fail2":
        res.message = "'" + req.id_type + "' is already '" + req.op_type + "'"

    # publish_slam_status()
    return process_launch_result(res.success, res.message)

def get_task_name(show_error):
    # rospy.wait_for_service('task_name')
    task_name = ''
    if rospy.has_param("/run_task_name"):
        task_name = rospy.get_param("/run_task_name")
    rospy.set_param("/run_task_name", str(task_name))
    return str(task_name)


def handle_save_robot_config(req):
    save_robot_config(req.data)
    return SetBoolResponse(True, "save robot_config success.")

def handle_change_robot_config(req_raw):
    req = changeValueRequest(req_raw.name, req_raw.value)
    res = changeValueResponse()
    print("*** change config server ***")
    if req.name in os.environ:
        if req.value != os.environ[req.name]:
            write_launch_log_and_print(get_format_date_now() + "\n ~ $" + req.name + ": '" + os.environ[req.name] + "' ---> '" + req.value + "'\n")
            ROBOT_CONFIG[req.name] = req.value
            os.environ[req.name] = req.value
            # print("- %s: %s\n" % (req.name, req.value))
            save_robot_config(True)
        else:
            print()
        res.message = "true, set %s to %s ." % (req.name, req.value)
    else:
        print("- no config: '%s'\n" % req.name)
        res.message = "false, no config: %s ." % (req.name)
    return res

def handle_get_robot_config(req):
    res = getConfigValueResponse()
    res.success = True
    for name in ROBOT_CONFIG:
        config_value = configVaule()
        config_value.name = name
        config_value.value = ROBOT_CONFIG[name]
        res.data.append(config_value)
    return res

def handle_reload_robot_config(req):
    load_robot_config()
    if len(ROBOT_CONFIG) > 0:
        print(ROBOT_CONFIG)
    return []

def get_extend_launch_info_message(res_dw={'success': True, 'message': ""}):
    title = " extend launch info "
    res_dw['message'] += fill_title(title, 77)
    for key in EXTEND_LAUNCH_DICT:
        res_dw['message'] += "* "+fill_space(str(EXTEND_LAUNCH_DICT[key].get_launch_config()), 75, False)+"\n"

def get_extend_launch_run_id_message(res_dw={'success': True, 'message': ""}):
    title = " extend launch run id "
    res_dw['message'] += fill_title(title, 77)
    for key in EXTEND_LAUNCH_DICT:
        if (EXTEND_LAUNCH_DICT[key].is_run()):
            res_dw['success'] = True
            res_dw['message'] += "* '" + fill_space(key+"'", 74, False) + "\n"

def get_env_ctrl_info_message(res_dw={'success': True, 'message': ""}):
    title = " env ctrl info "
    res_dw['message'] += fill_title(title, 77)
    for key in ENV_INFO_DICT:
        if key not in EXTEND_LAUNCH_DICT:
            msg_head = "~ [invalid] '"
        elif key not in ENV_CTRL_ENABLE_DICT:
            msg_head = "~ [disable] '"
        else:
            msg_head = "* '"
        msg_data = key + "' ---> " + ENV_INFO_DICT[key][0] + " ---> " + ENV_INFO_DICT[key][1]
        res_dw['message'] += msg_head + fill_space(msg_data, 77-len(msg_head), False) + "\n"

def handle_get_extend_launch_info(req):
    res_dw = {'success': True, 'message': " " * 79 + "\n"}
    get_extend_launch_info_message(res_dw)
    res = setEmptyResponse(res_dw['success'], res_dw['message'])
    res.message += "-" * 77 + "\n"
    return res

def handle_get_extend_launch_run_id(req):
    res_dw = {'success': False, 'message': " " * 79 + "\n"}
    get_extend_launch_run_id_message(res_dw)
    res = setEmptyResponse(res_dw['success'], res_dw['message'])
    res.message += "-" * 77 + "\n"
    return res

def handle_get_env_ctrl_info(req):
    res_dw = {'success': len(ENV_INFO_DICT) > 0, 'message': " " * 79 + "\n"}
    get_env_ctrl_info_message(res_dw)
    res = setEmptyResponse(res_dw['success'], res_dw['message'])
    res.message += "-" * 77 + "\n"
    return res

def handle_get_bind_rosparam_info(req):
    res_dw = {'success': len(ENV_INFO_DICT) > 0, 'message': " " * 79 + "\n"}
    res = setEmptyResponse(res_dw['success'], res_dw['message'])
    res.message += "-" * 77 + "\n"
    return res

def handle_get_all_info(req):
    res_dw = {'success': True, 'message': " " * 79 + "\n"}
    get_extend_launch_info_message(res_dw)
    get_extend_launch_run_id_message(res_dw)
    get_env_ctrl_info_message(res_dw)
    res = setEmptyResponse(True, res_dw['message'])
    res.message += "-" * 77 + "\n"
    return res

@static_vars(exit=False)
def signal_handler(signum, frame):
    print(f"exit: {signum}")
    if not signal_handler.exit:
        signal_handler.exit = True
        try:
            write_launch_log(">>> exit {" + str(int(signum)) + "}")
            delete_all_launch()
            write_launch_log(get_format_date_now() + "~~~~~~~~ stop ~~~~~~~~\n")
            sys.exit(signum)
        except Exception as e:
            pass

class ProcessControlRosNode(Node):
    def __init__(self):
        super().__init__("process_control_node")

def main(args=None):
    start_time = time.localtime()
    start_time_sec = int(time.mktime(start_time))
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # 初始化
    rclpy.init(args=args)
    node = ProcessControlRosNode()

    # 获取用户名
    global USER
    if "user" in os.environ:
        USER = os.environ['user']
    elif "USER" in os.environ and os.environ['USER'] != "root":
        USER = os.environ['USER']
    else:
        USER = "agilex"
    os.environ['user'] = os.environ['USER'] = USER
    # 获取用户目录
    global HOME
    if "home" in os.environ:
        HOME = os.environ['home']
    elif "HOME" in os.environ and os.environ['HOME'] != "/root":
            HOME = os.environ['HOME']
    else:
        HOME = "/home/agilex"
    os.environ['home'] = os.environ['HOME'] = HOME

    load_robot_config()
    if len(ROBOT_CONFIG) > 0:
        print(ROBOT_CONFIG, "\n")

    enable_new_log = string2bool(get_environment_value("enable_new_log", "true"))
    # 检查日志文件目录
    global LOG_DIR, PROCESS_LOG_DIR, LAUNCH_LOG_NAME
    LOG_DIR = HOME+"/.agilex/log"
    run_shell_command("chown -R 1000:1000 " + LOG_DIR, False)
    rename_log = ""
    log_dir_name = time.strftime("%Y-%m-%d_%H-%M-%S", start_time)
    process_log_dir_name = "temp/" + log_dir_name
    if enable_new_log:
        # rename_log = run_shell_command("rosrun start rename_log_dir")
        process_log_dir_name = log_dir_name
    PROCESS_LOG_DIR = LOG_DIR + "/" + process_log_dir_name
    latest_path = LOG_DIR + "/latest"
    print("log_dir: " + PROCESS_LOG_DIR)
    create_dir(LOG_DIR)
    create_dir(PROCESS_LOG_DIR)

    if os.path.islink(latest_path):
        os.remove(latest_path)
    run_shell_command("ln -s '" + PROCESS_LOG_DIR + "' " + latest_path)

    launch_log_path = LOG_DIR+"/"+LAUNCH_LOG_NAME
    if os.path.exists(launch_log_path):
        if get_file_size(launch_log_path) > 100*1024*1024:
            os.remove(launch_log_path)
            print("remove %s" % launch_log_path)
    files = os.listdir(LOG_DIR)
    # run_id = rospy.get_param("/run_id", "none")
    launch_log_message = time.strftime("[%Y-%m-%d %H:%M:%S] ", start_time) + "-------- start --------\n" + \
                        " * version: [" + VERSION + "]\n"
    heart_log_message = launch_log_message
    if len(rename_log) > 0:
        launch_log_message += "\n" +rename_log

    launch_log_message_len = len(launch_log_message)
    time_level = 31*24*60*60
    size_level = 100*1024*1024
    for file in files:
        file_path = LOG_DIR + "/" + file
        if file_path == launch_log_path:
            continue
        file_time_sec = int(os.stat(file_path).st_mtime)
        if os.path.isfile(file_path):
            if start_time_sec - file_time_sec > time_level:
                message = "[too old] remove " + file_path
                launch_log_message += "\n" + message
                os.remove(file_path)
            elif get_file_size(file_path) > size_level:
                message = "[too large] remove " + file_path
                launch_log_message += "\n" + message
                os.remove(file_path)
        else:
            if start_time_sec - file_time_sec > time_level:
                shutil.rmtree(file_path, True)
                message = "[too old] remove directory: " + file_path
                launch_log_message += "\n" + message
    if launch_log_message_len != len(launch_log_message):
        launch_log_message += "\n"
    write_launch_log_and_print(launch_log_message)
    write_heart_log(heart_log_message)

    global PROCESS_STATUS_PUB

    load_extend_launch_config()
    load_auto_launch_config()

    loop_rate = Rate(1)
    while rclpy.ok():
        rclpy.spin_once(node)
        # publish_slam_status()
        update_heart_log()
        load_robot_config(True)
        load_extend_launch_config()
        check_all_auto_launch_env_info()
        loop_rate.sleep()
        
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()

if __name__ == "__main__":
    main()
    signal_handler(signal.SIGINT, None)