# lookie_nav_bringup

在 Lookie 上运行 [agx_3dnav_opensource](../../navigation/agx_3dnav_opensource) 导航栈：按机型给出
外参、车体轮廓、Nav2 参数与整机的速度输出话题，再 include `agx_3dnav_bringup` 的同名 launch。

| 本包提供 | 内容 |
| --- | --- |
| `config/platforms.yaml` | 每个平台的命名空间、外参、车体轮廓、Nav2 参数文件、速度上限 |
| 雷达网络 | 主机与雷达 IP 由 `agx_3dnav_bringup` 启动时自动发现，不按平台配置 |
| 平台识别 | 从 `$LOOKIE_MODEL` 的机型目录名推出（`pf-lookie_neo_*` / `pf-lookie_trio_*`），与 lookie_ros 一致；`platform:=` 可覆盖 |
| 速度输出 | Nav2 的 `/cmd_vel` 由 `cmd_vel_bridge` 限幅后转发到 `/<ns>/navigation/cmd_vel`（整机 twist_mux 的导航源） |
| `bridge_robot_model:=true` | 把导航的 `base_footprint` 接到项目 URDF 的 `<ns>/base_footprint` |

## 使用

先按导航仓库的 [docs/DEPENDENCIES.md](../../navigation/agx_3dnav_opensource/docs/DEPENDENCIES.md) 装好依赖，在工作空间根目录构建：

```bash
colcon build --symlink-install --packages-up-to lookie_nav_bringup \
  --cmake-args -DCMAKE_BUILD_TYPE=Release
```

本包只启动导航，机器人本体需另行启动：`lookie.launch.py`、`kstone.launch.py`、`teleop.launch.py`。
不经整机、直接接底盘驱动时，改用 `agx_3dnav_bringup` 加底盘驱动包。

参数与 `agx_3dnav_bringup` 的同名 launch 相同，外参、速度话题等同名参数在命令行上优先；
另加 `platform:=`、`namespace:=`。整机按 `namespace:=lookie` 启动时，导航也要传同样的值：

```bash
ros2 launch lookie_nav_bringup mapping.launch.py namespace:=lookie   # 建图
src/navigation/agx_3dnav_opensource/scripts/save_map.sh   # 建图完成后保存
ros2 launch lookie_nav_bringup nav.launch.py namespace:=lookie       # 导航
```

开机后在 RViz 用 **2D Pose Estimate** 给初值，`/localization/valid` 变为 true 后
Nav2 自动启动。

`nav.launch.py` 也可以拆开分阶段启动：

```bash
ros2 launch lookie_nav_bringup lio.launch.py mode:=nav namespace:=lookie
ros2 launch agx_3dnav_bringup relocalization.launch.py      # 与机型无关
ros2 launch lookie_nav_bringup nav2.launch.py rviz:=true namespace:=lookie
```

导航仓库的 `scripts/nav.sh`、`mapping.sh` 加 `NAV_BRINGUP=lookie_nav_bringup NAV_ARGS=namespace:=lookie` 即按本包启动，
各阶段分 gnome-terminal 标签页，便于调试。

## 坐标系：两棵 TF 树并存

导航栈的 FAST-LIO 进程内扫描与 `lio_interface` 把帧名写死为 `odom / base_footprint / base_link /
livox_frame`，无法加 `<ns>/` 前缀；Lookie 的 URDF 用 `<ns>/` 前缀。因此两棵树并存：

```mermaid
graph TD
  map -->|map→odom 重定位| odom
  odom -->|FAST-LIO| base_footprint
  base_footprint -->|static z| base_link
  base_link -->|static xyz| livox_frame

  subgraph 项目 URDF 树
    ns_odom["&lt;ns&gt;/odom"] -->|底盘驱动| ns_bf["&lt;ns&gt;/base_footprint"]
    ns_bf --> ns_cbl["&lt;ns&gt;/chassis_base_link"]
    ns_cbl --> ns_livox["&lt;ns&gt;/livox_frame"]
  end
```

两棵树默认不相连，`robot_state_publisher` 与 FAST-LIO 各自发布，不会冲突。只有确认底盘**不**发布
`<ns>/odom→<ns>/base_footprint` 时才用 `bridge_robot_model:=true`，否则该 frame 会有两个父节点。

## 外参

数值取自 `lookie_description` 的 URDF（`base_footprint→chassis_base_link`、`chassis_base_link→livox_frame`）：

| 平台 | `base_footprint→base_link` z | `base_link→livox_frame` xyz |
| --- | --- | --- |
| trio | 0.19795 | (0.186, 0, 0.016) |
| neo | 0.035 | (0.234, 0, 0.156) |

## 话题与命名空间

| 导航内部 | 项目侧 | 处理方式 |
| --- | --- | --- |
| `/cmd_vel` | `/<ns>/navigation/cmd_vel` | `cmd_vel_bridge` 中继 + 限幅 + 超时零速 |
| `/odom`、`/scan`、`/registered_scan` | — | 导航自己产生，不用底盘里程计 |

`<ns>` 取 `platforms.yaml` 的 `namespace`，`namespace:=` 可覆盖（与 `lookie_bringup` 的
`namespace` 同义）。

## 新增平台

1. `config/platforms.yaml` 增加条目。
2. 外参从 `lookie_description/urdf/<型号>.urdf` 抄。
3. 无需改 launch。

## 检查

```bash
ros2 topic echo --once /lookie/driver/chassis/odom --field pose.pose.position   # 底盘在线
ros2 launch lookie_nav_bringup lio.launch.py mode:=nav namespace:=lookie
ros2 run tf2_ros tf2_echo odom livox_frame
ros2 topic pub --once /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.1}}"   # Nav2 起来后
ros2 topic echo /lookie/navigation/cmd_vel
```

