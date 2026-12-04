# imu_bringup

Launches this robot's two IMUs with the wiring, frames and namespaces they actually use:

| Module | Driver package | Hardware path |
| --- | --- | --- |
| `chassis` | `hi04_ros` (`hi04_node`) | CAN `can_chassis_imu` |
| `head` | `hipnuc_imu` (`talker`, node `IMU_publisher`) | serial `/dev/head_imu` |

The driver packages keep their upstream defaults; everything machine specific lives in
`config/` here, so a new robot means a new bringup package, not a patched driver.

## Usage

```bash
ros2 launch imu_bringup imu.launch.py                  # both IMUs: /imu_chassis/*, /imu_head/*
ros2 launch imu_bringup imu.launch.py chassis:=false   # head IMU only
ros2 launch imu_bringup imu.launch.py head_namespace:=trio/imu_head   # prefix for multi-robot
```

Both nodes are started directly rather than through the driver launch files, because neither
driver launch exposes a `namespace` argument.

## Topics

Each IMU owns a root-level namespace, independent of the robot namespace:

| Module | Topics |
| --- | --- |
| `imu_chassis` | `/imu_chassis/imu`, `quaternion`, `euler_deg`, `acceleration_mg`, `angular_velocity_dps`, `pressure`, `inclinometer_deg` |
| `imu_head` | `/imu_head/imu`, `euler_deg`, `session_valid`, `yaw_reset_applied` (plus `magnetic` / `temperature` / `pressure` when enabled) |

## Prerequisites

- **Chassis IMU**: the CAN interface is renamed to `can_chassis_imu` by `tools/can_tools`
  (`can_bus.json`). Install it once with `tools/can_tools/install_can_tools.sh`; without it the
  interface is a bare `canN` and `hi04_node` cannot open the channel.
- **Head IMU**: `/dev/head_imu` comes from the udev rule in `hipnuc_imu/config/head_imu.rules`.
  Copy it to `/etc/udev/rules.d/` and reload udev, otherwise the node waits forever on the
  default port.

## Frames

- Chassis IMU publishes in `imu_link`, which `lookie_description` already defines.
- Head IMU publishes in `imu_head`. The URDF has no such link (the head chain is
  `head_base_link` → `head_link1` → `head_link2`), so head IMU data has no TF yet. Either add an
  `imu_head_link` to `lookie_description` with the real mounting offset, or change `frame_id`
  here once that link exists. `publish_tf` stays `false` on purpose: the robot state publisher
  owns the kinematic tree.
