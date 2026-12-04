# rosboard

Web dashboard for the robot: 3D model view, parameter and service panels, data collection calls. This package only ships a **prebuilt PyInstaller binary** (`bin/startup`); its source is not in this workspace, so everything here is packaging and configuration.

## Prerequisites

Put the prebuilt binary at `bin/startup` and make it executable. It is not tracked by git (`.gitignore`), and the build stops with `Copy the prebuilt binary to rosboard/bin/startup before building` while it is missing:

```bash
cp <prebuilt>/startup src/platform/rosboard/bin/startup
chmod +x src/platform/rosboard/bin/startup
```

## Build without `--symlink-install`

`startup` resolves every model file under `LOOKIE_DESCRIPTION_PREFIX` and refuses symbolic links that escape that root, so a symlink install breaks it in two ways:

- `ValueError: Resource symlink escapes modelRoot` — every file under `share/lookie_description` links back into `src/`, and the check compares real paths.
- `ros2 run rosboard startup` reports no executable — `install/rosboard/lib/rosboard/startup` is a symlink to the source file, whose execute bit is not carried over.

Build with plain `colcon build`. If you keep `--symlink-install` for iteration, also run `chmod +x bin/startup` and rebuild the description without the flag; that hybrid tree runs:

```bash
colcon build --symlink-install
colcon build --packages-select lookie_description
```

## Run

```bash
ros2 run rosboard startup        # same binary as launch/rosboard.launch.py
```

It reads `~/.rosboard.yaml`; [config/.rosboard.yaml](config/.rosboard.yaml) is the template. Three environment variables must be set before starting (see `~/robot_config.bash` in the delivery guide):

| Variable | Value |
| --- | --- |
| `LOOKIE_MODEL` | model profile key, e.g. `lookie__pf-lookie_trio_r01__ee-agx_gripper_r01` |
| `LOOKIE_DESCRIPTION_PREFIX` | `$(ros2 pkg prefix lookie_description)/share` |
| `AGX_ROSBOARD_PREFIX` | `ros2 pkg prefix --share rosboard` |

[config/robo_profiles.yaml](config/robo_profiles.yaml) maps each `LOOKIE_MODEL` to its model and channel set, [config/ros_services.yaml](config/ros_services.yaml) defines the service buttons. The dashboard serves on `0.0.0.0:8888`.

`modelRoot` is the share directory that *contains* the description package directory, not the package directory itself: the URDF references `package://lookie_description/urdf/meshes/x.glb` and the browser asks for `/models/lookie_description/urdf/meshes/x.glb`, which rosboard opens as `<modelRoot>/lookie_description/urdf/meshes/x.glb`. Point it one level too deep and the page loads with every mesh returning 404, so the 3D view stays empty.
