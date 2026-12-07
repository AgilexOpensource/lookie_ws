### 注册launch_control的扩展子进程参数配置文件。	--- 实时生效

## 可以在~/auto_launch.sh中配置程序自动启动需要的扩展子进程。

# 参数 1: 注册的扩展子进程id		(必填)
# 参数 2: 扩展子进程运行的命令		(必填)
# 参数 3: 是否保存扩展子进程输出日志	(可不填，默认 true)
# 参数 4: 日志是否叠加存储		(可不填，默认 false, 参数3为 'false' 时本参数值为false)

"open_piper", `ros2 launch piper start_two_piper.launch.py`
"open_camera", `ros2 launch realsense2_camera multi_camera_launch.py`
"compress_camera", `ros2 launch data_tools run_compress_camera.launch.py`
"record_mcap", `ros2 run data_tools record_mcap.py --ros-args -p useService:=true`
"tf", `ros2 launch data_tools tf_launch.py`
