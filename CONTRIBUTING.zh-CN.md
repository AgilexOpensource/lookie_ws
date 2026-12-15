# 贡献指南

[English](CONTRIBUTING.md)

## 代码放在哪里

- 与本工作空间耦合：随本仓库提交即可，建议（非强制）放到 `src/robot/` 下。例如 `src/robot/imu_bringup`，用本机型的 CAN 接口名与串口启动两路 IMU。
- 可被其他项目复用：使用独立仓库，并加入清单（见下文）。例如 `src/drivers/camera/realsense-ros`，RealSense 相机驱动，被众多机器人使用。

代码可以先随本仓库开发，可复用后再拆为独立仓库（见[拆分为独立仓库](#拆分为独立仓库)）。

## 新增仓库

1. 按内容在对应清单中增加条目：
   - `repos/lookie.repos`：ROS 包，键为 `src/` 下的路径，如 `drivers/chassis/lookie_neo_base`。
   - `repos/tools.repos`：主机工具，键为 `tools/` 下的路径。

   ```yaml
   drivers/chassis/lookie_neo_base:
     type: git
     url: https://github.com/AgilexOpensource/lookie_neo_base.git
     version: main
   ```

   放在已有分类目录下，目录名与远程仓库名一致。`repos/*.repos` 中不写注释。
2. 在 `.gitignore` 末尾加对应路径，如 `/src/drivers/chassis/lookie_neo_base/`。
3. 目标目录中如有 `.gitkeep` 占位文件，先删除；vcstool 不能克隆到非空目录。
4. 导入并编译：

   ```bash
   vcs import --recursive src < repos/lookie.repos
   vcs import --recursive tools < repos/tools.repos
   colcon build
   ```

5. 更新锁定文件（见下文）后提交。提交前运行 `git add -A -n`，确认列表中没有 vcstool 管理仓库内的文件。

## 拆分为独立仓库

1. 创建仓库并推送代码。如需保留其提交历史：

   ```bash
   git subtree split --prefix=<path> -b <name>
   git push https://github.com/<owner>/<name>.git <name>:main
   git branch -D <name>
   ```

2. 用 `git rm -r <path>` 从本仓库移除。
3. 按[新增仓库](#新增仓库)在原路径加入新仓库。

## 新增 Python 依赖

rosdep 能解析的依赖在 `package.xml` 中声明。需用 pip 安装的 Python SDK，加到 `requirements.txt`，锁定版本加到 `requirements.lock.txt`；也可用 `-r <路径>` 引用仓库自带的文件，如 `-r src/robot/lookie_ros/requirements.txt`。

## 更新锁定文件

先确认各仓库的提交都已推送（`vcs status src tools` 无 ahead），然后：

```bash
vcs export --exact-with-tags src > repos/lookie.lock.repos
vcs export --exact-with-tags tools > repos/tools.lock.repos
```

## 发布

1. 从被锁定的仓库往上逐级推送：先推送有改动的仓库；`lookie_ros` 自带的 `lookie.lock.repos` 或 `requirements.lock.txt` 锁定了它们时，用 `lookie_ros` 的 `scripts/lock_repos.py`、`scripts/lock_python.py` 更新后推送 `lookie_ros`；最后按[更新锁定文件](#更新锁定文件)更新本仓库并推送。提交信息沿用已有风格，不加 `Co-authored-by` 等署名行。
2. 在推送后的最终 commit 上打 tag 并推送：

   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

   已正式发布的 tag 不再移动。发布后发现问题时，修正后发下一个补丁版本。
3. 生成发布文件，默认写到 `../release/vX.Y.Z/`：

   ```bash
   scripts/make_release.py vX.Y.Z
   ```

   脚本先检查：tag 指向 HEAD，HEAD 已推送，各仓库干净且处于锁定版本，`src/platform/rosboard-ros2/bin/startup` 存在。随后按锁定版本生成 `lookie_ws-vX.Y.Z.tar.gz`：只含源码，每个仓库和子模块只保留锁定的那一个提交的浅 `.git`，不含 `build/`、`install/`、`log/` 和 `__pycache__`。同时输出 `startup`、`SHA256SUMS`；`RELEASE_NOTES.md` 不存在时生成骨架。
4. 用英文填写 `RELEASE_NOTES.md`。章节固定为 Summary、Changes since、Assets、Getting started、Upgrading from、Pinned repositories，只填注释标出的部分，填完删除注释：
   - Changes：按模块分组，组标题写明仓库和版本，如 **IMU** (`hi04_can_ros2` `266b1ac`)；按代码改动描述行为。
   - Upgrading：只写本版需要的步骤，如需重装的 git 包、需重新编译的包、是否要删除 `build/` 和 `install/`、需重启的节点。
5. 在 GitHub 新建 Release：选该 tag，标题 `lookie_ws vX.Y.Z`，正文用 `RELEASE_NOTES.md`，上传 tar.gz、`startup` 和 `SHA256SUMS`。
