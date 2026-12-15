# lookie_ws

[中文](README.zh-CN.md)

ROS 2 Humble workspace for the Lookie robots. The repositories listed in `repos/` are pulled into place by [vcstool](https://github.com/dirk-thomas/vcstool).

## Quick start

```bash
git clone https://github.com/AgilexOpensource/lookie_ws.git && cd lookie_ws
vcs import --recursive src < repos/lookie.repos          # development: follow each repository's branch
vcs import --recursive tools < repos/tools.repos        # host tools
# vcs import --recursive src < repos/lookie.lock.repos   # reproduce: exact release versions
# vcs import --recursive tools < repos/tools.lock.repos
rosdep install --from-paths src --ignore-src -r -y \
  --skip-keys "warehouse_ros_mongo xr_media"
pip3 install -r requirements.txt                        # Python SDKs
# pip3 install -r requirements.lock.txt                # reproduce: exact versions
colcon build                                            # robot runs, delivery
# colcon build --symlink-install                        # development only: rosboard will not start
```

Build without `--symlink-install` for anything you run on the robot or deliver. `rosboard` rejects model files that are symbolic links resolving outside `LOOKIE_DESCRIPTION_PREFIX`; under a symlink install everything in `share/lookie_description` points back into `src/`, so it exits at startup with `ValueError: Resource symlink escapes modelRoot`. The same mode also links `lib/rosboard/startup` to a source file that lacks the execute bit, and `ros2 run rosboard startup` reports no executable. See [rosboard](src/platform/rosboard-ros2/README.md).

Navigation needs host packages that rosdep does not install (Livox-SDK2, ROBIN), see [agx_3dnav_opensource dependencies](https://github.com/AgilexOpensource/agx_3dnav_opensource/blob/main/docs/DEPENDENCIES.md).

On the robot, raise the kernel UDP receive buffer cap once after the first build. Without it, `xr_media_node` drops most frames of raw image topics it receives with Best Effort over UDP. Root is needed, so the build does not do it:

```bash
sudo cp install/xr_media_ros/share/xr_media_ros/config/60-xr-media-udp.conf /etc/sysctl.d/
sudo sysctl --system                                    # check: sysctl net.core.rmem_max prints 31104000
```

See [xr_media_ros Fast DDS image transport](src/teleop/xr_media_ros/docs/GUIDE.md#advanced-fast-dds-image-transport).

## Update an existing workspace

To move a workspace, such as the one on the robot, to a newer release:

```bash
cd lookie_ws
git pull --ff-only                                      # or: git fetch --tags && git checkout <tag>
vcs import --recursive src < repos/lookie.lock.repos
vcs import --recursive tools < repos/tools.lock.repos
vcs export --exact-with-tags src | diff - repos/lookie.lock.repos     # no output: src matches the lock
vcs export --exact-with-tags tools | diff - repos/tools.lock.repos
grep '@ git+' src/robot/lookie_ros/requirements.lock.txt > /tmp/git-reqs.txt
pip3 install --force-reinstall --no-deps -r /tmp/git-reqs.txt
colcon build
python3 src/robot/lookie_ros/scripts/check_install.py   # every package should be OK
```

`vcs import` fetches each existing repository and checks out its pinned version. A repository with uncommitted changes is reported and left as it is; commit or stash the changes and run it again. Use `repos/lookie.repos` instead to follow the development branches.

pip does not replace a git dependency (`xr_media`, `pyAgxArm`, `agx_motor_sdk`) when only its pinned commit changes and the package version stays the same; `pip install -r` reports it as already satisfied. The `grep` above force-reinstalls just the git dependencies. Do not add `--force-reinstall` to the whole lock file: it would also install newer `numpy` and `setuptools` into `~/.local`, shadowing the system versions that ROS 2 Humble uses. Building `agx_motor_sdk` reads its protocol libraries from the GitHub API; if the anonymous rate limit is reached, set `AGX_MOTOR_SDK_GITHUB_TOKEN` first.

Remove `build/` and `install/` before `colcon build` when the update removes packages or meshes, otherwise the old files stay in `install/`. `check_install.py` marks a package STALE when its install differs from the source, which usually means it was not rebuilt. Restart the nodes afterwards.

## Layout

```text
lookie_ws/
├── requirements.txt       Python SDKs installed with pip; requirements.lock.txt pins versions
├── scripts/               maintainer scripts, e.g. make_release.py (see CONTRIBUTING)
├── repos/                 vcstool lists
│   ├── lookie.repos       ROS package repositories, development, follows branches, imported into src/
│   ├── lookie.lock.repos  same, release, exact versions (generated)
│   ├── tools.repos        host tool repositories, imported into tools/
│   └── tools.lock.repos   same, exact versions (generated)
├── tools/                 host maintenance scripts, not ROS packages
└── src/
    ├── robot/             robot integration (model specific)
    ├── description/       robot models and model generators
    ├── control/           control algorithms
    ├── navigation/        navigation
    ├── teleop/            teleoperation
    ├── drivers/           hardware drivers
    │   ├── actuator/      joint actuators: head, lift, fold
    │   ├── arm/           arms
    │   ├── camera/        camera drivers, management and compression
    │   ├── chassis/       chassis
    │   └── imu/           IMU
    ├── platform/          system platform (process manager, web dashboard)
    └── data/              data collection
```

## VS Code

Open `lookie_ws.code-workspace` at the root in VS Code (**File → Open Workspace from File**; the title bar then shows `lookie_ws (Workspace)`). The Source Control view lists every git repository in the workspace, together with their submodules.

## Contributing

See the [contributing guide](CONTRIBUTING.md).
