# lookie_ws

[English](README.md)

Lookie 整机 ROS 2 Humble 工作空间。本仓库只保存集成层代码和仓库清单，其余仓库由 [vcstool](https://github.com/dirk-thomas/vcstool) 按 `repos/` 中的清单拉取。

## 快速开始

```bash
git clone https://github.com/AgilexOpensource/lookie_ws.git && cd lookie_ws
vcs import --recursive src < repos/lookie.repos        # 开发：跟踪各仓库分支
# vcs import --recursive src < repos/lookie.lock.repos # 复现：锁定到发布版本
rosdep install --from-paths src --ignore-src -r -y
colcon build
```

## 目录结构

```text
lookie_ws/
├── repos/                 vcstool 清单
│   ├── lookie.repos       开发用，跟踪分支
│   └── lookie.lock.repos  发布用，精确版本（自动生成）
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

目录来源：`.gitignore` 末尾列出的路径由 vcstool 管理，各自是独立的 git 仓库；其余目录属于本仓库。

## 命名规则

- 分类目录：单个小写英文单词、单数，不加 `ros2` 后缀；最多两层。
- 仓库目录名与远程仓库名一致；包目录名与 `package.xml` 中的 `<name>` 一致。

## 日常操作

```bash
vcs status src                                              # 各仓库分支与修改状态
vcs diff src                                                # 各仓库未提交修改
vcs pull src                                                # 更新到各分支最新
vcs export --exact-with-tags src > repos/lookie.lock.repos  # 发布前锁定版本
```

- 修改 vcstool 管理的仓库：进入该目录按其自身流程提交、推送。
- 修改本仓库内容：在根目录正常提交。
- 锁定版本前确认各仓库提交已推送（`vcs status src` 无 ahead）。
- `repos/*.repos` 中不写注释：锁定文件由 `vcs export` 整体重新生成，注释会被覆盖，说明统一写在 README。
- 新增仓库：在 `repos/lookie.repos` 增加条目，并在 `.gitignore` 末尾加对应路径。提交前用 `git add -A -n` 确认没有嵌套仓库被加入。

## VS Code

用 VS Code 打开根目录下的 `lookie_ws.code-workspace`（**File → Open Workspace from File**，标题栏显示 `lookie_ws (Workspace)` 即生效）。源代码管理面板会自动列出本仓库、工作空间内 4 层以内的全部 git 仓库及其子模块（跳过 `build`、`install`、`log`），新增仓库无需改配置；超过 4 层时调大 `git.repositoryScanMaxDepth`。
