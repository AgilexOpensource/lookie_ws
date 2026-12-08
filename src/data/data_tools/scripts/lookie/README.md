# lookie 数据转换

把 lookie 录制的 mcap 转成 ARIO 文件，再转成 hdf5，并查看内容。

流程: `mcap` → **ARIO 文件** (`episodeN/`) → 时间同步 (`sync.txt`) → `data.hdf5`

"ARIO 文件"指 `data_tools` 里 ARIO 数据集采用的目录格式: 每个传感器一个目录，每条消息一个以时间戳命名的文件。

## 准备

- 第 1 步需要 ROS2 环境 (用到 `rosbag2_py`)，不需要 `mcap` 命令行工具。
- Python 依赖: `numpy`、`PyYAML`、`opencv-python`、`h5py` (`pip install h5py`)。

以下命令都在本目录下运行。`BAG` 是 shell 变量，需要你自己设置，指向要转换的那一次录制的目录，
文档里后面的命令都用 `$BAG` 引用它:

```
<录制数据目录>/
└── 111_1/                    <- 这个目录就是 BAG
    ├── 111_1_0.mcap
    ├── 111_1_0_info.json
    └── metadata.yaml
```

```bash
source /opt/ros/humble/setup.bash
cd <工作空间>/src/data/data_tools/scripts/lookie
BAG=<录制数据目录>/111_1     # 换成你自己的路径，等号两边不能有空格
echo "$BAG"; ls "$BAG"       # 检查一下，应该能看到 .mcap 文件
```

注意: 每打开一个新终端都要重新设置 `BAG`；也可以不设变量，把后面命令里的 `"$BAG"` 直接换成路径。

## 1. mcap 转 ARIO 文件

```bash
python3 mcap_to_lookie_data.py "$BAG"                        # 输出到 $BAG/lookie_data/episode0/
python3 mcap_to_lookie_data.py "$BAG" -o "$BAG/ario"         # 指定输出目录
python3 mcap_to_lookie_data.py "$BAG" --max-seconds 5        # 只转开头 5 秒，先试一下
python3 mcap_to_lookie_data.py "$BAG" --overwrite            # 目录已存在时删除重做
```

`$BAG` 也可以是单个 `.mcap` 文件，或含多个 bag 子目录的任务目录 (每个子目录一个 episode)。

生成的目录 (文件名是消息的时间戳 `秒.纳秒`):

```
episode0/
├── meta.json                       传感器清单，后续同步/打包靠它
├── camera/color/head_color/*.jpg   (另有 fisheye/left/right/torso_color)
├── camera/depth/head_depth/*.png   (另有 left/right/torso_depth，16 位 PNG)
├── arm/jointState/body_joint/*.json
├── imu/9axis/{head_imu,chassis_imu}/*.json
└── robotBase/odometry/chassis_odom/*.json
```

深度图默认解码成 16 位 PNG；加 `--depth-format rvl` 则保持 RVL 压缩原样。

## 2. ARIO 文件转 hdf5

参数是含 `episodeN/` 的目录，默认就是 `$BAG/lookie_data` (第 1 步用了 `-o` 就换成那个目录)。

```bash
python3 lookie_data_sync.py "$BAG/lookie_data"        # 同步，生成各传感器的 sync.txt
python3 lookie_data_to_hdf5.py "$BAG/lookie_data"     # 打包，生成 episodeN/data.hdf5
```

- 两条命令都可加 `-e 0` 只处理 `episode0`。
- 同步丢帧多时: `lookie_data_sync.py ... --time-diff-limit 0.04` (秒，默认 0.03)。
- `lookie_data_to_hdf5.py ... --embed` 把图片字节直接写进 hdf5，单文件自包含，但体积很大。

## 一键转换 (1 + 2)

```bash
python3 lookie_convert.py "$BAG"
```

输出在 `$BAG/lookie_data/episode0/data.hdf5`。支持第 1、2 步的上述参数:
`-o`、`--max-seconds`、`--overwrite`、`--depth-format`、`--time-diff-limit`、`--embed`。

## 查看 hdf5

```bash
H5="$BAG/lookie_data/episode0/data.hdf5"

python3 lookie_hdf5_info.py "$H5"                       # 概览: 帧数、数据集、关节、IMU、同步偏差
python3 lookie_hdf5_info.py "$H5" --frame 100           # 打印第 100 帧所有传感器的值
python3 lookie_hdf5_info.py "$H5" --save-frame 100 --out frame100   # 导出该帧图片
python3 lookie_hdf5_info.py "$H5" --dataset arm/jointStatePosition/body_joint --head 5
```

也可以直接用 h5py:

```python
import h5py
with h5py.File("data.hdf5", "r") as f:
    pos = f["arm/jointStatePosition/body_joint"][:]   # (N, 22)
    ts = f["timestamp"][:]                             # (N,) 秒
```

## hdf5 内容

所有数据集第 0 维是同步后的帧序号 N，命名沿用 `data_to_hdf5.py`:

| 数据集 | 形状 | 说明 |
|---|---|---|
| `size` / `timestamp` / `timestampNs` | 标量 / (N,) | 帧数 / 帧时间 |
| `camera/color/<name>`、`camera/depth/<name>` | (N,) | 图片相对路径；`--embed` 时为图片字节 |
| `arm/jointStatePosition\|Velocity\|Effort/<name>` | (N, 22) | 关节数据；关节名见 `arm/jointNames/<name>` |
| `imu/9axisOrientation\|AngularVelocity\|LinearAcceleration/<name>` | (N, 4\|3\|3) | 姿态 xyzw、角速度、线加速度 |
| `robotBase/odomPose/<name>` / `odomTwist/<name>` | (N, 7) / (N, 6) | 里程计位姿 / 速度 |
| `sourceTimestamp/<name>` | (N,) | 各传感器自己的时间戳，用来检查同步质量 |

图片默认只存路径，hdf5 要和 `episodeN/` 目录放在一起使用。

## 配置与限制

- 传感器和话题在 `lookie_params.yaml` 里改；bag 中不存在的话题只告警并跳过。
- bag 里没有 `camera_info`，所以没有相机内参。
- `rvl_codec.py` 可单独把一帧 RVL 数据解码成 PNG: `python3 rvl_codec.py in.rvl out.png`。
