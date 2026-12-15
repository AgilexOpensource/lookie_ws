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

导航还需要 rosdep 装不到的主机侧依赖（Livox-SDK2、ROBIN），见 [agx_3dnav_opensource 依赖](https://github.com/AgilexOpensource/agx_3dnav_opensource/blob/main/docs/DEPENDENCIES.md)。

整机首次编译后需提高一次内核 UDP 接收缓冲上限。不装时，`xr_media_node` 经 UDP 以 Best Effort 接收的原始图像话题会丢掉大部分帧。该步骤需要 root，编译不会代做：

```bash
sudo cp install/xr_media_ros/share/xr_media_ros/config/60-xr-media-udp.conf /etc/sysctl.d/
sudo sysctl --system                                    # 检查：sysctl net.core.rmem_max 输出 31104000
```

见 [xr_media_ros Fast DDS 图像传输](src/teleop/xr_media_ros/docs/GUIDE.zh-CN.md#进阶fast-dds-图像传输)。

## 更新已有工作空间

把已有的工作空间（如实机上的）更新到新的发布版本：

```bash
cd lookie_ws
git pull --ff-only                                      # 或：git fetch --tags && git checkout <tag>
vcs import --recursive src < repos/lookie.lock.repos
vcs import --recursive tools < repos/tools.lock.repos
vcs export --exact-with-tags src | diff - repos/lookie.lock.repos     # 无输出即 src 与锁定一致
vcs export --exact-with-tags tools | diff - repos/tools.lock.repos
grep '@ git+' src/robot/lookie_ros/requirements.lock.txt > /tmp/git-reqs.txt
pip3 install --force-reinstall --no-deps -r /tmp/git-reqs.txt
colcon build
python3 src/robot/lookie_ros/scripts/check_install.py   # 各功能包应为 OK
```

`vcs import` 会对已有仓库执行 fetch 并切到锁定版本。有未提交修改的仓库会报错并保持原样，提交或 stash 后重新执行。要跟踪开发分支时改用 `repos/lookie.repos`。

git 依赖（`xr_media`、`pyAgxArm`、`agx_motor_sdk`）只改了锁定的 commit、版本号没变时，pip 不会替换已安装的包，`pip install -r` 会直接提示已满足。上面的 `grep` 只强制重装 git 依赖。不要对整个锁文件加 `--force-reinstall`：它还会把较新的 `numpy` 和 `setuptools` 装进 `~/.local`，覆盖 ROS 2 Humble 使用的系统版本。编译 `agx_motor_sdk` 时要通过 GitHub API 获取协议库，匿名请求达到限流时，先设置 `AGX_MOTOR_SDK_GITHUB_TOKEN`。

更新删除了包或网格时，先删除 `build/` 和 `install/` 再 `colcon build`，否则旧文件会留在 `install/` 中。`check_install.py` 把 install 与源码不一致的包标为 STALE，通常是该包没有重新编译。完成后重启节点。

## 目录结构

```text
lookie_ws/
├── requirements.txt       pip 安装的 Python SDK；requirements.lock.txt 为锁定版本
├── scripts/               维护脚本，如 make_release.py（见贡献指南）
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
