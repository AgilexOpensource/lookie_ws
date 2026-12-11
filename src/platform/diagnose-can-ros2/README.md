# CAN 设备诊断节点

ROS 2 Humble / Ubuntu 22.04 的 `ament_cmake` 包，包名 `diagnose_can_ros2`。源码在 [diagnose-can-ros2](diagnose-can-ros2)。

## 工作方式

- 用 `ip -details -json link show` 读取实际接口类型、UP 状态、CAN 控制器状态和配置波特率。
- 每个有效 CAN 接口独立启动一个持续运行的 `canbusload <接口>@<波特率>` 进程，不使用终端重绘或颜色选项。
- `canbusload` 每秒输出一次统计。取最近两个完整的一秒帧数的平均值作为帧率，单位为 frames/s，而不是把两秒帧数相加当作帧率。
- 每 **2 秒**发布一个 `diagnostic_msgs/msg/DiagnosticArray`。话题名固定为相对名 `diagnostics/can`，再叠上 launch 的 `namespace` 前缀。默认是 `/diagnostics/can`；`namespace:=lookie` 时是 `/lookie/diagnostics/can`。`status` 数组按 YAML 顺序包含所有配置接口，即使接口不存在也不会省略。
- `DiagnosticStatus.name` 和 `hardware_id` 均为对应的 CAN 接口名。
- `values` 包含预期/实际波特率、帧率下限、实测帧率、busload 百分比、采样数量及采样年龄等信息。
- 接口出现、恢复或重新创建后会自动重新采样；采样进程退出或超过 3.5 秒没有新样本会重启。节点退出时清理子进程。

状态规则：

- **OK (0)**：接口 UP，实际波特率等于配置值，最近两秒平均帧率 `>= min_fps`，且未处于已知异常 CAN 状态。
- **WARN (1)**：波特率正确但帧率不足，或者控制器处于 ERROR-WARNING / ERROR-PASSIVE。
- **ERROR (2)**：接口不存在、非物理 CAN、DOWN、波特率不符、BUS-OFF / STOPPED / SLEEPING，或者系统查询/采样进程失败。
- **STALE (3)**：尚未收集到两个完整样本，或最新样本超过 3.5 秒未更新。

注意：`canbusload` 显示的 `@500000` 是传入的统计参数，不能证明接口实际波特率正确。实际值以 `ip` 读取的控制器配置为准。节点只读，不设置接口、不修改波特率，也不主动发送 CAN 帧。busload 仅作为诊断信息，不作为 OK 判据。

帧率为整个接口的总帧率，包含 canbusload 能观测到的接收及本地发送回环帧，并非某个 CAN ID 的频率，也不能证明每个从设备都正常。此示例面向经典 CAN；不支持 vcan 或 CAN FD 数据相位波特率检查。

## YAML 配置

编辑 [diagnose-can-ros2/config/can_devices.yaml](diagnose-can-ros2/config/can_devices.yaml)：

```yaml
devices:
  - name: can_chassis_imu
    bitrate: 500000
    min_fps: 700
```

已提供全部六个接口。示例帧率下限分别为：IMU 700、底盘 200、右臂 2800、躯干 400、左臂 2700、头部 350 frames/s。这些值是根据给出的正常帧率留出余量的示例，不是硬件规格；请按不同工作模式的正常最低帧率调整。

`name`、`bitrate`、`min_fps` 必填；接口名不可重复。`min_fps` 为非负有限数值；设为 0 相当于不要求正帧率，但仍需要有效采样。配置只在启动时加载，修改后重新编译安装或用 launch 参数指向新文件，再重启节点。

## 构建与启动

安装依赖（由管理员执行）：

```bash
sudo apt-get install can-utils iproute2 python3-yaml ros-humble-diagnostic-msgs ros-humble-rclpy
```

在本目录作为工作空间构建：

```bash
source /opt/ros/humble/setup.bash
cd /home/agilex/develop/diagnostic_can_devices
colcon build --base-paths diagnose-can-ros2
source install/setup.bash
```

启动。默认话题是 `/diagnostics/can`：

```bash
ros2 launch diagnose_can_ros2 diagnose_can.launch.py
```

给话题加前缀，或换一份配置：

```bash
ros2 launch diagnose_can_ros2 diagnose_can.launch.py namespace:=lookie
ros2 launch diagnose_can_ros2 diagnose_can.launch.py namespace:=lookie config:=/path/to/can_devices.yaml
```

`namespace:=lookie` 时话题为 `/lookie/diagnostics/can`。

也可以直接运行节点。未传 `config` 参数时使用安装后的 `share/diagnose_can_ros2/config/can_devices.yaml`：

```bash
ros2 run diagnose_can_ros2 diagnostic_can_devices_node.py
ros2 run diagnose_can_ros2 diagnostic_can_devices_node.py --ros-args -r __ns:=/lookie
```

使用系统 Python 与已 source 的 Humble 环境，不要使用与 Humble Python 3.10 ABI 不兼容的虚拟环境。

另一个终端查看：

```bash
source /opt/ros/humble/setup.bash
ros2 topic echo /diagnostics/can
ros2 topic hz /diagnostics/can
```

期望发布频率约 **0.5 Hz**。启动后需要几秒收集样本，短暂 STALE 属于正常行为。
