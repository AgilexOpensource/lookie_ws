# lookie_ws

[English](README.md)

Lookie 整机 ROS 2 Humble 工作空间。`repos/` 中列出的仓库由 [vcstool](https://github.com/dirk-thomas/vcstool) 拉取到对应目录。

## 快速开始

```bash
git clone https://github.com/AgilexOpensource/lookie_ws.git && cd lookie_ws
vcs import --recursive src < repos/lookie.repos          # 开发：跟踪各仓库分支
vcs import --recursive tools < repos/tools.repos        # 主机工具
# vcs import --recursive src < repos/lookie.lock.repos   # 复现：锁定到发布版本
# vcs import --recursive tools < repos/tools.lock.repos
rosdep install --from-paths src --ignore-src -r -y \
  --skip-keys "warehouse_ros_mongo xr_media"
pip3 install -r requirements.txt                        # Python SDK
# pip3 install -r requirements.lock.txt                # 复现：锁定版本
colcon build                                            # 整机运行、交付
# colcon build --symlink-install                        # 仅开发：rosboard 无法启动
```

整机运行和交付用不带 `--symlink-install` 的编译。`rosboard` 会校验模型文件不得是逃出 `LOOKIE_DESCRIPTION_PREFIX` 的符号链接，符号链接安装下 `share/lookie_description` 全部指回 `src/`，启动即 `ValueError: Resource symlink escapes modelRoot`；同一模式下 `lib/rosboard/startup` 也链接到未置执行位的源文件，`ros2 run rosboard startup` 报找不到可执行文件。细节见 [rosboard](src/platform/rosboard-ros2/README.md)。

git 依赖只改了锁定的 commit、版本号没变时，pip 不会替换已安装的包，`pip install -r` 会直接提示已满足。锁文件把 git 包（`xr_media`、`pyAgxArm`、`agx_motor_sdk`）改到新 commit 后，需要单独重装该包，例如 `pip3 install --force-reinstall --no-deps "xr_media @ git+https://github.com/AgilexOpensource/xr_media.git@<commit>"`，然后重启用到它的节点。

导航还需要 rosdep 装不到的主机侧依赖（Livox-SDK2、ROBIN），见 [agx_3dnav_opensource 依赖](https://github.com/AgilexOpensource/agx_3dnav_opensource/blob/main/docs/DEPENDENCIES.md)。

整机首次编译后需提高一次内核 UDP 接收缓冲上限。不装时，`xr_media_node` 经 UDP 以 Best Effort 接收的原始图像话题会丢掉大部分帧。该步骤需要 root，编译不会代做：

```bash
sudo cp install/xr_media_ros/share/xr_media_ros/config/60-xr-media-udp.conf /etc/sysctl.d/
sudo sysctl --system                                    # 检查：sysctl net.core.rmem_max 输出 31104000
```

见 [xr_media_ros Fast DDS 图像传输](src/teleop/xr_media_ros/docs/GUIDE.zh-CN.md#进阶fast-dds-图像传输)。

## 目录结构

```text
lookie_ws/
├── requirements.txt       pip 安装的 Python SDK；requirements.lock.txt 为锁定版本
├── repos/                 vcstool 清单
│   ├── lookie.repos       ROS 包仓库，开发用，跟踪分支，导入到 src/
│   ├── lookie.lock.repos  同上，发布用，精确版本（自动生成）
│   ├── tools.repos        主机工具仓库，导入到 tools/
│   └── tools.lock.repos   同上，精确版本（自动生成）
├── tools/                 主机运维脚本，非 ROS 包
└── src/
    ├── robot/             整机集成（与机型相关）
    ├── description/       机器人模型及模型生成工具
    ├── control/           控制算法
    ├── navigation/        导航
    ├── teleop/            遥操作
    ├── drivers/           硬件驱动
    │   ├── actuator/      头部、升降、折叠等关节执行器
    │   ├── arm/           机械臂
    │   ├── camera/        相机驱动、管理与压缩
    │   ├── chassis/       底盘
    │   └── imu/           IMU
    ├── platform/          系统平台（进程管理、Web 面板）
    └── data/              数据采集
```

## VS Code

用 VS Code 打开根目录下的 `lookie_ws.code-workspace`（**File → Open Workspace from File**，标题栏显示 `lookie_ws (Workspace)` 即生效）。源代码管理面板会自动列出工作空间内的全部 git 仓库及其子模块。

## 贡献

请参考 [贡献指南](CONTRIBUTING.zh-CN.md)。
