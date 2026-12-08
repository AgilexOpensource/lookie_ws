#!/usr/bin/env python3
"""第 3 步: 把同步后的 episode 目录打包成 data.hdf5。

数据集命名沿用 data_to_hdf5.py (camera/color/<name>、arm/jointStatePosition/<name> ...)，
所有数据集第 0 维都是同步后的帧序号 N:

  size                                  标量 N
  timestamp               (N,) float64  各传感器该帧时间的最小值 (秒)
  timestampNs             (N,) int64    同上，纳秒
  camera/color/<name>     (N,) 字符串   图片相对 episode 目录的路径；--embed 时为 (N,) 变长 uint8 (JPEG 字节)
  camera/depth/<name>     (N,) 字符串   同上，PNG/RVL；--embed 时为文件原始字节
  arm/jointStatePosition|Velocity|Effort/<name>  (N, J) float64
  arm/jointNames/<name>   (J,) 字符串
  imu/9axisOrientation/<name>         (N, 4) x y z w
  imu/9axisAngularVelocity/<name>     (N, 3)
  imu/9axisLinearAcceleration/<name>  (N, 3)
  robotBase/odomPose/<name>           (N, 7) x y z qx qy qz qw
  robotBase/odomTwist/<name>          (N, 6) vx vy vz wx wy wz
  robotBase/vel/<name>                (N, 3) linear.x linear.y angular.z (仅配置了 velocity 时)
  sourceTimestamp/<name>  (N,) int64    该传感器被选中那条消息自己的时间戳 (纳秒)，用来检查同步质量

bag 里没有 camera_info，所以没有相机内参/外参数据集。

默认输出到 <episode目录>/data.hdf5。图片默认只存路径 (和 data_to_hdf5.py 的 useIndex 一致)，
hdf5 要连同 episode 目录一起拷贝；想要单文件自包含用 --embed。

用法:
  python3 lookie_data_to_hdf5.py /path/to/lookie_data
  python3 lookie_data_to_hdf5.py /path/to/lookie_data -e 0 --embed -o /data/episode0.hdf5
"""
import argparse
import json
import os
import time

import h5py
import numpy as np

import lookie_common as lc


def _load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def _vec(d, keys):
    return [d[k] for k in keys]


def _write_strings(root, key, values):
    root.create_dataset(key, data=np.array(values, dtype=object), dtype=h5py.string_dtype(encoding="utf-8"))


def _write_blobs(root, key, paths):
    dt = h5py.vlen_dtype(np.dtype("uint8"))
    ds = root.create_dataset(key, shape=(len(paths),), dtype=dt)
    for i, p in enumerate(paths):
        with open(p, "rb") as f:
            ds[i] = np.frombuffer(f.read(), dtype=np.uint8)


def build_hdf5(episode_dir, out_path=None, embed=False):
    meta = lc.load_meta(episode_dir)
    streams = meta["streams"]
    out_path = out_path or os.path.join(episode_dir, lc.HDF5_FILE)

    names = {s["dir"]: lc.read_sync_names(episode_dir, s) for s in streams}
    sizes = {len(v) for v in names.values()}
    if len(sizes) != 1:
        raise RuntimeError(f"各传感器同步帧数不一致: { {k: len(v) for k, v in names.items()} }，请重新运行同步")
    size = sizes.pop()
    if size == 0:
        raise RuntimeError("同步结果为空 (0 帧)，无法生成 hdf5")

    source_ns = {}
    for s in streams:
        source_ns[s["dir"]] = np.array([lc.stem_to_ns(lc.line_to_stem(x)) for x in names[s["dir"]]], dtype=np.int64)
    timestamp_ns = np.min(np.stack(list(source_ns.values())), axis=0)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    tmp_path = out_path + ".tmp"
    start = time.time()
    with h5py.File(tmp_path, "w") as root:
        root.attrs["format"] = "lookie_hdf5_v1"
        root.attrs["episode"] = os.path.basename(os.path.abspath(episode_dir))
        root.attrs["embedded_images"] = bool(embed)
        root.attrs["created"] = time.strftime("%Y-%m-%d %H:%M:%S")
        root.attrs["source_files"] = json.dumps(meta.get("source_files", []))
        sync_info = os.path.join(episode_dir, lc.SYNC_INFO_FILE)
        if os.path.exists(sync_info):
            root.attrs["sync_info"] = json.dumps(_load_json(sync_info))

        root.create_dataset("size", data=size)
        root.create_dataset("timestampNs", data=timestamp_ns)
        root.create_dataset("timestamp", data=timestamp_ns / 1e9)

        for s in streams:
            kind, name, d = s["kind"], s["name"], s["dir"]
            files = names[d]
            root.create_dataset(f"sourceTimestamp/{name}", data=source_ns[d])
            paths = [os.path.join(episode_dir, d, f) for f in files]

            if kind in ("color", "depth"):
                key = f"camera/{kind}/{name}"
                if embed:
                    _write_blobs(root, key, paths)
                else:
                    _write_strings(root, key, [os.path.join(d, f) for f in files])
                continue

            records = [_load_json(p) for p in paths]
            if kind == "joint":
                joint_names = s.get("joint_names") or records[0].get("name", [])
                num = len(joint_names) or len(records[0]["position"])
                for field, label in (("position", "Position"), ("velocity", "Velocity"), ("effort", "Effort")):
                    arr = np.full((size, num), np.nan, dtype=np.float64)
                    for i, r in enumerate(records):
                        v = r.get(field) or []
                        if len(v) == num:
                            arr[i] = v
                    root.create_dataset(f"arm/jointState{label}/{name}", data=arr)
                _write_strings(root, f"arm/jointNames/{name}", joint_names)
            elif kind == "imu":
                root.create_dataset(f"imu/9axisOrientation/{name}", data=np.array(
                    [_vec(r["orientation"], "xyzw") for r in records], dtype=np.float64))
                root.create_dataset(f"imu/9axisAngularVelocity/{name}", data=np.array(
                    [_vec(r["angular_velocity"], "xyz") for r in records], dtype=np.float64))
                root.create_dataset(f"imu/9axisLinearAcceleration/{name}", data=np.array(
                    [_vec(r["linear_acceleration"], "xyz") for r in records], dtype=np.float64))
            elif kind == "odom":
                root.create_dataset(f"robotBase/odomPose/{name}", data=np.array(
                    [_vec(r["pose"]["position"], "xyz") + _vec(r["pose"]["orientation"], "xyzw") for r in records],
                    dtype=np.float64))
                root.create_dataset(f"robotBase/odomTwist/{name}", data=np.array(
                    [_vec(r["twist"]["linear"], "xyz") + _vec(r["twist"]["angular"], "xyz") for r in records],
                    dtype=np.float64))
            elif kind == "vel":
                root.create_dataset(f"robotBase/vel/{name}", data=np.array(
                    [[r["linear"]["x"], r["linear"]["y"], r["angular"]["z"]] for r in records], dtype=np.float64))
            else:
                raise ValueError(f"未知传感器类型 {kind}")
    os.replace(tmp_path, out_path)
    return out_path, size, time.time() - start


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("datasetDir", help="含 episodeN 目录的数据集目录")
    parser.add_argument("-e", "--episodeIndex", type=int, default=-1, help="episode 编号，-1 表示全部")
    parser.add_argument("--embed", action="store_true", help="把 JPEG/PNG 字节直接写进 hdf5 (文件会很大，但自包含)")
    parser.add_argument("-o", "--output", default=None,
                        help="输出文件 (仅处理单个 episode 时可用)；多个 episode 时作为输出目录，生成 episodeN.hdf5")
    args = parser.parse_args()

    episodes = lc.episode_dirs(args.datasetDir, args.episodeIndex)
    if not episodes:
        raise SystemExit(f"{args.datasetDir} 下没有 episodeN 目录")
    for ep in episodes:
        out = None
        if args.output:
            if len(episodes) == 1:
                out = args.output
            else:
                out = os.path.join(args.output, os.path.basename(ep) + ".hdf5")
        path, size, cost = build_hdf5(ep, out, args.embed)
        print(f"{os.path.basename(ep)}: {size} 帧 -> {path} ({os.path.getsize(path) / 1e6:.1f} MB, {cost:.1f}s)")


if __name__ == "__main__":
    main()
