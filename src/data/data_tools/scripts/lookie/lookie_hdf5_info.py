#!/usr/bin/env python3
"""查看 lookie 的 data.hdf5 里有什么。

用法:
  python3 lookie_hdf5_info.py data.hdf5                    # 概览: 帧数/时长/所有数据集/各传感器统计
  python3 lookie_hdf5_info.py data.hdf5 --frame 100        # 打印第 100 帧所有传感器的值
  python3 lookie_hdf5_info.py data.hdf5 --save-frame 100 --out /tmp/f100
                                                           # 把第 100 帧的彩色/深度图导出成文件
  python3 lookie_hdf5_info.py data.hdf5 --dataset arm/jointStatePosition/body_joint --head 5
                                                           # 打印某个数据集的前 5 行
"""
import argparse
import os

import h5py
import numpy as np


def _text(v):
    return v.decode("utf-8") if isinstance(v, bytes) else str(v)


def _is_blob(dtype):
    """变长 uint8 (--embed 的图片字节)。注意 check_vlen_dtype 对变长字符串也有返回值。"""
    return h5py.check_vlen_dtype(dtype) is not None and not h5py.check_string_dtype(dtype)


def _is_image(key):
    return key.startswith("camera/color/") or key.startswith("camera/depth/")


def _fmt_arr(arr, limit=8):
    arr = np.asarray(arr)
    with np.printoptions(precision=4, suppress=True, threshold=limit, edgeitems=3, linewidth=120):
        return str(arr)


def overview(f, path):
    size = int(f["size"][()])
    print(f"文件: {path} ({os.path.getsize(path) / 1e6:.1f} MB)")
    for k, v in f.attrs.items():
        text = _text(v)
        print(f"  attr {k}: {text if len(text) < 160 else text[:157] + '...'}")
    ts = f["timestamp"][:]
    dur = ts[-1] - ts[0] if size > 1 else 0.0
    print(f"\n帧数: {size}   时长: {dur:.2f}s   平均帧率: {(size - 1) / dur if dur > 0 else 0:.2f} Hz")
    print(f"起止时间戳: {ts[0]:.6f} ~ {ts[-1]:.6f}")

    print("\n数据集:")
    print(f"  {'名称':<58}{'形状':<18}类型")

    def visit(name, obj):
        if isinstance(obj, h5py.Dataset):
            dtype = "string" if h5py.check_string_dtype(obj.dtype) else \
                ("bytes(vlen uint8)" if _is_blob(obj.dtype) else str(obj.dtype))
            print(f"  {name:<58}{str(obj.shape):<18}{dtype}")

    f.visititems(visit)

    # 同步质量: 各传感器自身时间戳与帧时间的偏差
    if "sourceTimestamp" in f:
        print("\n同步偏差 (传感器自身时间 - 帧时间, ms):")
        base = f["timestampNs"][:]
        for name, ds in f["sourceTimestamp"].items():
            diff = (ds[:] - base) / 1e6
            print(f"  {name:<20} 平均 {diff.mean():6.2f}   最大 {diff.max():6.2f}")

    if "arm/jointNames" in f:
        print("\n关节:")
        for name, ds in f["arm/jointNames"].items():
            joints = [_text(x) for x in ds[:]]
            pos = f[f"arm/jointStatePosition/{name}"][:]
            print(f"  [{name}] {len(joints)} 个")
            print(f"  {'关节':<18}{'首帧':>10}{'末帧':>10}{'最小':>10}{'最大':>10}")
            for i, j in enumerate(joints):
                print(f"  {j:<18}{pos[0, i]:>10.4f}{pos[-1, i]:>10.4f}{np.nanmin(pos[:, i]):>10.4f}{np.nanmax(pos[:, i]):>10.4f}")

    if "imu" in f:
        print("\nIMU:")
        for name in f["imu/9axisAngularVelocity"]:
            gyro = f[f"imu/9axisAngularVelocity/{name}"][:]
            acc = f[f"imu/9axisLinearAcceleration/{name}"][:]
            print(f"  [{name}] 角速度均值 {_fmt_arr(gyro.mean(0))} rad/s   加速度均值 {_fmt_arr(acc.mean(0))} m/s^2 "
                  f"(模长 {np.linalg.norm(acc, axis=1).mean():.3f})")

    if "robotBase/odomPose" in f:
        print("\n里程计:")
        for name, ds in f["robotBase/odomPose"].items():
            p = ds[:, :3]
            path = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
            print(f"  [{name}] 起点 {_fmt_arr(p[0])}  终点 {_fmt_arr(p[-1])}  同步帧内位移累计 {path:.3f} m")


def print_frame(f, idx):
    size = int(f["size"][()])
    if not 0 <= idx < size:
        raise SystemExit(f"帧号 {idx} 超出范围 [0, {size - 1}]")
    print(f"第 {idx} / {size - 1} 帧  timestamp={f['timestamp'][idx]:.6f}\n")

    def visit(name, obj):
        if not isinstance(obj, h5py.Dataset) or obj.shape == () or name in ("timestamp", "timestampNs"):
            return
        if obj.shape[0] != size:
            return
        if _is_image(name):
            v = obj[idx]
            desc = f"<{len(v)} 字节>" if _is_blob(obj.dtype) else _text(v)
            print(f"{name}: {desc}")
        else:
            print(f"{name}: {_fmt_arr(obj[idx])}")

    f.visititems(visit)


def save_frame(f, idx, out_dir, base_dir):
    import cv2

    os.makedirs(out_dir, exist_ok=True)
    for kind in ("color", "depth"):
        if f"camera/{kind}" not in f:
            continue
        for name, ds in f[f"camera/{kind}"].items():
            v = ds[idx]
            if _is_blob(ds.dtype):
                raw = np.asarray(v, dtype=np.uint8).tobytes()
                ext = "jpg" if kind == "color" else "png"
            else:
                rel = _text(v)
                src = os.path.join(base_dir, rel)
                if not os.path.exists(src):
                    print(f"  找不到 {src} (hdf5 只存了路径，需要和 episode 目录放在一起)")
                    continue
                ext = rel.rsplit(".", 1)[-1]
                with open(src, "rb") as fh:
                    raw = fh.read()
            dst = os.path.join(out_dir, f"{name}_{idx}.{ext}")
            with open(dst, "wb") as fh:
                fh.write(raw)
            print(f"  {dst}")
            if kind == "depth" and ext == "png":
                depth = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
                valid = depth[depth > 0]
                hi = float(np.percentile(valid, 98)) if valid.size else 1.0
                vis = cv2.applyColorMap(np.clip(depth.astype(np.float32) / hi * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_JET)
                vis[depth == 0] = 0
                vis_path = os.path.join(out_dir, f"{name}_{idx}_vis.jpg")
                cv2.imwrite(vis_path, vis)
                print(f"  {vis_path} (伪彩色预览，0=无效)")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("hdf5")
    parser.add_argument("--frame", type=int, default=None, help="打印指定帧的所有数据")
    parser.add_argument("--save-frame", type=int, default=None, help="导出指定帧的图片")
    parser.add_argument("--out", default="lookie_frame", help="--save-frame 的输出目录")
    parser.add_argument("--dataset", default=None, help="打印指定数据集")
    parser.add_argument("--head", type=int, default=5, help="--dataset 打印的行数")
    parser.add_argument("--episode-dir", default=None, help="图片路径的根目录，默认为 hdf5 所在目录")
    args = parser.parse_args()

    with h5py.File(args.hdf5, "r") as f:
        if args.frame is not None:
            print_frame(f, args.frame)
        elif args.save_frame is not None:
            print(f"导出第 {args.save_frame} 帧:")
            save_frame(f, args.save_frame, args.out, args.episode_dir or os.path.dirname(os.path.abspath(args.hdf5)))
        elif args.dataset is not None:
            ds = f[args.dataset]
            print(f"{args.dataset} shape={ds.shape} dtype={ds.dtype}")
            if ds.shape == ():
                print(ds[()])
            else:
                for i in range(min(args.head, ds.shape[0])):
                    v = ds[i]
                    print(f"[{i}] " + (f"<{len(v)} 字节>" if _is_blob(ds.dtype) else
                                      (_text(v) if h5py.check_string_dtype(ds.dtype) else _fmt_arr(v))))
        else:
            overview(f, args.hdf5)


if __name__ == "__main__":
    main()
