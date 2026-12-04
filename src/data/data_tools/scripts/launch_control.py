#! /usr/bin/env python3.10
#-*- encoding:UTF-8 -*
VERSION="ros2-20250516-1"

import rclpy
from rclpy.node import Node
from data_msgs.msg import LaunchStatus
from data_msgs.srv import LaunchNode
from data_msgs.srv._launch_node import LaunchNode_Request as launchNodeRequest
from data_msgs.srv._launch_node import LaunchNode_Response as launchNodeResponse
from data_msgs.srv import SetEmpty
from data_msgs.srv._set_empty import SetEmpty_Response as setEmptyResponse

import os
import time
import subprocess
import shutil
import signal
import sys
import re
import copy
import threading
import psutil

LAUNCH_LOG_NAME="launch.log"
HEART_LOG_NAME="heart.log"
ROBOT_CONFIG_NAME="robot_config.bash"
EXTEND_LAUNCH_CONFIG_NAME="extend_launch.sh"
AUTO_LAUNCH_CONFIG_NAME="auto_launch.sh"
LOG_DIR=""
PROCESS_LOG_DIR=""

OP_TYPE = {
    'START': "start",
    'STOP': "stop",
    'RESTART': "restart"
}

LAUNCH_STATUS = {
    'KILL': -15,
    'EXIT': 0,
    'SLEEP': 1,
    'NOT_EXIST': 2,
    'RUN': None
}

def bool2int2string(data):
    return str(int(data))

def bool2string(data):
    return "true" if data else "false"

def string2bool(data):
    return data == "true" or data == "True"

def rename_file(file_from, file_to):
    stat = os.stat(file_from)
    os.rename(file_from, file_to)
    os.utime(file_to, (stat.st_atime, stat.st_mtime))

def write_log(path, message):
    try:
        fo = open(path, "a")
        fo.write(f"{message}\n")
        fo.close()
    except IOError:
        pass

def write_launch_log(message):
    write_log(os.path.join(LOG_DIR, LAUNCH_LOG_NAME), message)
    write_log(os.path.join(PROCESS_LOG_DIR, LAUNCH_LOG_NAME), message)

def write_launch_log_and_print(message):
    write_launch_log(message)
    print(message)

def process_launch_result(success=True, message=""):
    write_launch_log_and_print(f"[{success}] {message}\n")
    return launchNodeResponse(success, message)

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

def is_new_command(cmd1_list=[""], cmd2_list=[""]):
    if len(cmd2_list) == 0:
        return False
    elif len(cmd1_list) != len(cmd2_list):
        return True
    else:
        return cmd1_list != cmd2_list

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

class ConfigInfo:
    def __init__(self):
        self.config_exist = True
        self.last_config_time = 0

class LaunchProcess:
    def __init__(self, log_name="default", cmd_raw=None,
                 enable_output=True, multi_log_mode=False, re_init=False):
        self.cmd_raw = self.cmd = cmd_raw
        self.args = None
        self.log_name = log_name
        self.stdout_log_path = self.errout_log_path = None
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
            # else:
            #     self.stdout_log_path = "/dev/null"
            #     self.errout_log_path = PROCESS_LOG_DIR+"/"+self.log_name+"-stderr.log"
            if self.multi_log_mode:
                if self.log_num > 0:
                    rename_file(self.stdout_log_path, self.stdout_log_path+"."+str(self.log_num))
                    rename_file(self.errout_log_path, self.errout_log_path+"."+str(self.log_num))
                self.log_num += 1
            if self.stdout_log_path != None:
                self.stdoutput_fp = open(self.stdout_log_path, "w+")
            if self.errout_log_path != None:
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

        parent_process = psutil.Process(self.child.pid)
        child_children = parent_process.children(recursive=True)
        print(self.log_name)
        for process in child_children:
            # print(process.pid)
            if self.log_name != "open_piper":
                # print(f"kill {self.child.pid}")
                process.terminate()
            else:
                # print(f"kill -9 {self.child.pid}")
                run_shell_command(f"kill -9 {process.pid}")

        self.child.terminate()
        self.reset()
        self.child.wait()
        return True

    def start(self):
        if self.is_not_run():
            self.launch()

    def stop(self):
        if self.is_run():
            self.shutdown()

class LaunchControlRosNode(Node):
    def __del__(self):
        del self.extend_launch_dict

    def __init__(self):
        super().__init__("launch_control_node")
        self.user = self.home = ""
        self.robot_config_info = ConfigInfo()
        self.extend_launch_config_info = ConfigInfo()
        self.default_id_type = {'CLOSE_ALL': "close_all"}
        self.extend_id_type = {}
        self.extend_launch_dict = {}
        self.info_dict = {}
        self.robot_config_dict = {}
        self.robot_config_description_dict = {}
        self.id_type = copy.deepcopy(self.default_id_type)
        self.id_type.update(self.extend_id_type)
        self.robot_config_key_list = list(self.robot_config_dict.keys())

        self.init_home_env()
        self.init_log()
        self.init_ros()
        self.load_config()
        self.thread = threading.Thread(target=self.process)
        self.thread.start()

    def init_ros(self):
        self.launch_status_pub = self.create_publisher(LaunchStatus, "/launch_status" , 10)
        self.launch_node_srv = self.create_service(LaunchNode, '/launch_control', self.handle_launch)
        self.get_extend_launch_info_srv = self.create_service(SetEmpty, '/get_extend_launch_info', self.handle_get_extend_launch_info) 
        self.get_extend_launch_run_id_srv = self.create_service(SetEmpty, '/get_extend_launch_run_id', self.handle_get_extend_launch_run_id) 
        self.get_all_info_srv = self.create_service(SetEmpty, '/get_all_info', self.handle_get_all_info) 

    def init_home_env(self):
        # user
        if "user" in os.environ:
            self.user = os.environ['user']
        elif "USER" in os.environ and os.environ['USER'] != "root":
            self.user = os.environ['USER']
        else:
            self.user = "agilex"
        os.environ['user'] = os.environ['USER'] = self.user
        # home
        if "home" in os.environ:
            self.home = os.environ['home']
        elif "HOME" in os.environ and os.environ['HOME'] != "/root":
            self.home = os.environ['HOME']
        else:
            self.home = "/home/agilex"
        os.environ['home'] = os.environ['HOME'] = self.home

    def init_log(self):
        start_time = time.localtime()
        start_time_sec = int(time.mktime(start_time))

        ## create log directory and remove old/large log
        global LOG_DIR, PROCESS_LOG_DIR
        LOG_DIR = os.path.join(self.home, ".agilex/log")
        run_shell_command(f"chown -R 1000:1000 {LOG_DIR}", False)
        process_log_dir_name = time.strftime("%Y-%m-%d_%H-%M-%S", start_time)
        PROCESS_LOG_DIR = os.path.join(LOG_DIR, process_log_dir_name)
        print(f"log_dir: {PROCESS_LOG_DIR}")
        create_dir(LOG_DIR)
        create_dir(PROCESS_LOG_DIR)
        latest_path = os.path.join(LOG_DIR, "latest")
        if os.path.islink(latest_path):
            os.remove(latest_path)
        run_shell_command("ln -s '" + PROCESS_LOG_DIR + "' " + latest_path)
        launch_log_path = LOG_DIR+"/"+LAUNCH_LOG_NAME
        if os.path.exists(launch_log_path):
            if get_file_size(launch_log_path) > 100*1024*1024:
                os.remove(launch_log_path)
                print("remove %s" % launch_log_path)
        files = os.listdir(LOG_DIR)
        launch_log_message = time.strftime("\n[%Y-%m-%d %H:%M:%S] ", start_time) + "-------- start --------\n" + \
                            " * version: [" + VERSION + "]\n"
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

    def load_config(self):
        self.load_robot_config()
        print(self.robot_config_dict, "\n")
        self.load_extend_launch_config()
        self.load_auto_launch_config()

    def load_robot_config(self):
        file_name = os.path.join(self.home, ROBOT_CONFIG_NAME)
        if not os.path.exists(file_name):
            if self.robot_config_info.config_exist:
                print("can't find "+file_name)
                self.robot_config_info.config_exist = False
            return
        elif not self.robot_config_info.config_exist:
            print("find " +file_name)
            self.robot_config_info.config_exist = True
        if self.robot_config_info.last_config_time == os.stat(file_name).st_mtime:
            return
        else:
            print("*** load robot config ***")
            self.robot_config_info.last_config_time = os.stat(file_name).st_mtime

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
                    if line_list[0] in self.robot_config_dict and line_list[1] != self.robot_config_dict[line_list[0]]:
                        if first_log:
                            first_log = False
                            write_launch_log_and_print(get_format_date_now())
                        write_launch_log_and_print(" ~ $%s: '%s' --> '%s'" % (line_list[0], self.robot_config_dict[line_list[0]], line_list[1]))
                    self.robot_config_dict[line_list[0]] = line_list[1]
                    self.robot_config_description_dict[line_list[0]] = robot_config_description
                    os.environ[line_list[0]] = line_list[1]
        write_launch_log_and_print("")

    def load_extend_launch_config(self):
        file_name = os.path.join(self.home, EXTEND_LAUNCH_CONFIG_NAME)
        if not os.path.exists(file_name):
            if self.extend_launch_config_info.config_exist:
                print("can't find "+file_name)
                self.extend_launch_config_info.config_exist = False
            return
        elif not self.extend_launch_config_info.config_exist:
            print("find " +file_name)
            self.extend_launch_config_info.config_exist = True
        if self.extend_launch_config_info.last_config_time == os.stat(file_name).st_mtime:
            return
        else:
            print("*** load extend launch config ***\n")
            self.extend_launch_config_info.last_config_time = os.stat(file_name).st_mtime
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
            # analyze extend launch info
            for j in range(len(line_list)):
                line_list[j] = delete_excess_space(line_list[j])
            id = line_list[0]
            cmd_list = str(line_list[1]).split(" ")
            enable_output = True
            if len(line_list) > 2:
                enable_output = string2bool(line_list[2])
            multi_log_mode = False
            if len(line_list) > 3:
                multi_log_mode = enable_output and string2bool(data_list[3])

            if self.add_extend_id(id):
                if id not in self.extend_launch_dict:
                    self.extend_launch_dict[id] = LaunchProcess(id, cmd_list, enable_output, multi_log_mode)
                    # print("add: %s" % EXTEND_LAUNCH_DICT[id].get_launch_config())
                else:
                    flag1 = is_new_command(self.extend_launch_dict[id].get_cmd_raw(), cmd_list)
                    flag2 = self.extend_launch_dict[id].get_enable_output() != enable_output
                    flag3 = self.extend_launch_dict[id].get_multi_log_mode() != multi_log_mode
                    if flag1 or flag2 or flag3:
                        msg = "change from: " + self.extend_launch_dict[id].get_launch_config() + "\n" + bool2int2string(flag1) + bool2int2string(flag2 )+ bool2int2string(flag3)
                        run_flag = self.extend_launch_dict[id].is_run()
                        if run_flag:
                            self.extend_launch_dict[id].shutdown()
                        self.extend_launch_dict[id].change_launch_config(id, cmd_list, enable_output, multi_log_mode)
                        msg += "      to: " + self.extend_launch_dict[id].get_launch_config()
                        if run_flag:
                            self.extend_launch_dict[id].launch()
                            write_launch_log_and_print(get_format_date_now() + "[~] restart " + id + " \n")

    def load_auto_launch_config(self):
        file_name = os.path.join(self.home, AUTO_LAUNCH_CONFIG_NAME)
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
            if (len(line_list) < 2):
                continue
            # analyze auto launch info
            for j in range(len(line_list)):
                line_list[j] = delete_excess_space(line_list[j])
            id_type = line_list[0]
            op_type = line_list[1]
            if op_type != "":
                self.send_launch_command(id_type, op_type)

    def add_extend_id(self, id_type=""):
        if len(id_type) == 0:
            return False
        elif id_type not in self.extend_id_type:
            self.extend_id_type[id_type.upper()] = id_type.lower()
            self.id_type.update(self.extend_id_type)
        return True

    def get_extend_launch_info_message(self, res_dw={'success': True, 'message': ""}):
        title = " extend launch info "
        res_dw['message'] += fill_title(title, 77)
        for key in self.extend_launch_dict:
            res_dw['message'] += "* "+fill_space(str(self.extend_launch_dict[key].get_launch_config()), 75, False)+"\n"

    def get_extend_launch_run_id_message(self, res_dw={'success': True, 'message': ""}):
        title = " extend launch run id "
        res_dw['message'] += fill_title(title, 77)
        for key in self.extend_launch_dict:
            if (self.extend_launch_dict[key].is_run()):
                res_dw['success'] = True
                res_dw['message'] += "* '" + fill_space(key+"'", 74, False) + "\n"

    def handle_get_extend_launch_info(self, req, res: setEmptyResponse):
        res_dw = {'success': True, 'message': " " * 79 + "\n"}
        self.get_extend_launch_info_message(res_dw)
        res.success, res.message = res_dw['success'], res_dw['message']
        res.message += "-" * 77 + "\n"
        return res

    def handle_get_extend_launch_run_id(self, req, res: setEmptyResponse):
        res_dw = {'success': False, 'message': " " * 79 + "\n"}
        self.get_extend_launch_run_id_message(res_dw)
        res.success, res.message = res_dw['success'], res_dw['message']
        res.message += "-" * 77 + "\n"
        return res

    def handle_get_all_info(self, req, res: setEmptyResponse):
        res_dw = {'success': True, 'message': " " * 79 + "\n"}
        self.get_extend_launch_info_message(res_dw)
        self.get_extend_launch_run_id_message(res_dw)
        res.success, res.message = True, res_dw['message']
        res.message += "-" * 77 + "\n"
        return res

    def send_launch_command(self, id_type="", op_type=""):
        req = launchNodeRequest()
        req.launch_id, req.launch_op = id_type, op_type
        self.handle_launch(req, launchNodeResponse())

    def handle_launch(self, req: launchNodeRequest, res: launchNodeResponse):
        data_time = time.strftime("[%Y-%m-%d %H:%M:%S]", time.localtime())
        self.launch_message = f"{data_time} [{req.launch_id}] [{req.launch_op}]"
        write_launch_log_and_print(self.launch_message)
        self.load_robot_config()

        if req.launch_id in self.extend_launch_dict:
            if req.launch_op == OP_TYPE["START"]:
                if self.extend_launch_dict[req.launch_id].is_not_run():
                    self.extend_launch_dict[req.launch_id].launch()
                    res.success = True
                    res.message = "Todo1"
                else:
                    res.success = False
                    res.message = "Todo3"
            elif req.launch_op == OP_TYPE["STOP"]:
                if self.extend_launch_dict[req.launch_id].is_run(): #or True:
                    self.extend_launch_dict[req.launch_id].shutdown()
                    res.success = True
                    res.message = "Todo1"
                else:
                    res.success = False
                    res.message = "Todo2"
            elif req.launch_op == OP_TYPE["RESTART"]:
                self.extend_launch_dict[req.launch_id].stop()
                time.sleep(3)
                self.extend_launch_dict[req.launch_id].launch()
                res.success = True
                res.message = "Todo1"
            else:
                res.success = False
                res.message = "Todo4"
            
        elif req.launch_id == self.id_type["CLOSE_ALL"]:
            if req.launch_op == OP_TYPE['START']:
                for id in self.extend_launch_dict.keys():
                    self.extend_launch_dict[id].stop()
                res.success = True
                res.message = "Todo1"
            else:
                res.success = False
                res.message = "Todo4"
        else:
            res.success = False
            res.message = f"no '{req.launch_id}' function"

        if res.message == "Todo1":
            res.message = f"{req.launch_op} '{req.launch_id}' success."
        elif res.message == "Todo2":
            res.message = f"'{req.launch_id}' process isn't running."
        elif res.message == "Todo3":
            res.message = f"another '{req.launch_id}' process is running."
        elif res.message == "Todo4":
            res.message = f"'{req.launch_id}' process doesn't have '{req.launch_op}' operation."

        write_launch_log_and_print(f"[{res.success}] {res.message}\n")
        self.publish_status()
        return res

    def check_launch_error(self):
        data_time = time.strftime("[%Y-%m-%d %H:%M:%S]", time.localtime())
        dead_launch_id_msg = ""
        for key in self.extend_launch_dict.keys():
            if self.extend_launch_dict[key].error():
                dead_launch_id_msg += f" - {key}\n"
                self.extend_launch_dict[key].reset()
        if dead_launch_id_msg != "":
            write_launch_log_and_print(f"{data_time} error launch id:\n{dead_launch_id_msg}")

    def publish_status(self):
        msg = LaunchStatus()
        for id in self.extend_launch_dict.keys():
            msg.launch_id_list.append(id)
            msg.launch_status.append(self.extend_launch_dict[id].is_run())
        self.launch_status_pub.publish(msg)

    def process(self):
        loop_rate = Rate(1)
        while rclpy.ok():
            loop_rate.sleep()
            if not rclpy.ok():
                return
            self.check_launch_error()
            self.publish_status()
            self.load_robot_config()
            self.load_extend_launch_config()

def main(args=None):
    rclpy.init(args=args)
    node = LaunchControlRosNode()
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
