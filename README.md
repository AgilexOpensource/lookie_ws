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

pip does not replace a git dependency when only its pinned commit changes and the package version stays the same; `pip install -r` reports it as already satisfied. After a lock file moves a git package (`xr_media`, `pyAgxArm`, `agx_motor_sdk`) to a new commit, reinstall that package, for example `pip3 install --force-reinstall --no-deps "xr_media @ git+https://github.com/AgilexOpensource/xr_media.git@<commit>"`, then restart the nodes that use it.

Navigation needs host packages that rosdep does not install (Livox-SDK2, ROBIN), see [agx_3dnav_opensource dependencies](https://github.com/AgilexOpensource/agx_3dnav_opensource/blob/main/docs/DEPENDENCIES.md).

On the robot, raise the kernel UDP receive buffer cap once after the first build. Without it, `xr_media_node` drops most frames of raw image topics it receives with Best Effort over UDP. Root is needed, so the build does not do it:

```bash
sudo cp install/xr_media_ros/share/xr_media_ros/config/60-xr-media-udp.conf /etc/sysctl.d/
sudo sysctl --system                                    # check: sysctl net.core.rmem_max prints 31104000
```

See [xr_media_ros Fast DDS image transport](src/teleop/xr_media_ros/docs/GUIDE.md#advanced-fast-dds-image-transport).

## Layout

```text
lookie_ws/
├── requirements.txt       Python SDKs installed with pip; requirements.lock.txt pins versions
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
