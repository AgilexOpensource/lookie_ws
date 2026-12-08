#!/usr/bin/env python3
"""第 1 步: lookie 的 mcap -> 原始数据目录 (episodeN/)。

目录布局沿用 data_tools 的约定，每条消息一个以时间戳命名的文件:
  episodeN/
    meta.json                         本脚本生成，记录传感器清单，后两步靠它工作
    camera/color/<name>/<sec.ns>.jpg  JPEG 原样保存
    camera/depth/<name>/<sec.ns>.png  RVL 解码后的 16 位 PNG (--depth-format rvl 则存 .rvl)
    arm/jointState/<name>/<sec.ns>.json
    imu/9axis/<name>/<sec.ns>.json
    robotBase/odometry/<name>/<sec.ns>.json
  文件名用消息 header.stamp (没有 header 或为 0 时用 bag 记录时间)。

输入可以是:
  * 单个 .mcap 文件
  * 含若干 .mcap 的目录 (如 111_1/，多个分片按序号合并成一个 episode)
  * 含多个 bag 子目录的任务目录 (每个子目录一个 episode)

需要 source ROS2 环境 (用到 rosbag2_py)，不依赖 mcap 命令行工具。

用法:
  python3 mcap_to_lookie_data.py /path/to/111_1
  python3 mcap_to_lookie_data.py /path/to/111_1 -o /data/out --max-seconds 5
"""
import argparse
import collections
import json
import multiprocessing
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import lookie_common as lc
import rvl_codec

JPEG_MAGIC = b"\xff\xd8"


# ---------------------------------------------------------------- 输入发现
def _mcaps_in(directory):
    files = [f for f in os.listdir(directory) if f.endswith(".mcap")]
    return [os.path.join(directory, f) for f in sorted(files, key=lc.natural_key)]


def find_episodes(input_path):
    """返回 [(名称, [mcap 文件, ...]), ...]。"""
    input_path = os.path.abspath(input_path)
    if os.path.isfile(input_path):
        if not input_path.endswith(".mcap"):
            raise ValueError(f"{input_path} 不是 .mcap 文件")
        return [(os.path.splitext(os.path.basename(input_path))[0], [input_path])]
    if not os.path.isdir(input_path):
        raise FileNotFoundError(input_path)

    direct = _mcaps_in(input_path)
    if direct:
        return [(os.path.basename(input_path), direct)]

    episodes = []
    for root, dirs, _ in os.walk(input_path):
        dirs.sort(key=lc.natural_key)
        files = _mcaps_in(root)
        if files:
            episodes.append((os.path.basename(root), files))
            dirs[:] = []  # 不再深入
    return episodes


# ---------------------------------------------------------------- 消息 -> 内容
def _stamp_ns(msg, bag_ns):
    header = getattr(msg, "header", None)
    if header is not None:
        ns = lc.stamp_to_ns(header.stamp.sec, header.stamp.nanosec)
        if ns > 0:
            return ns
    return bag_ns


def _xyz(v):
    return {"x": v.x, "y": v.y, "z": v.z}


def _xyzw(q):
    return {"x": q.x, "y": q.y, "z": q.z, "w": q.w}


def message_to_dict(kind, msg):
    if kind == "joint":
        return {
            "name": list(msg.name),
            "position": list(msg.position),
            "velocity": list(msg.velocity),
            "effort": list(msg.effort),
        }
    if kind == "imu":
        return {
            "orientation": _xyzw(msg.orientation),
            "angular_velocity": _xyz(msg.angular_velocity),
            "linear_acceleration": _xyz(msg.linear_acceleration),
        }
    if kind == "odom":
        return {
            "frame_id": msg.header.frame_id,
            "child_frame_id": msg.child_frame_id,
            "pose": {"position": _xyz(msg.pose.pose.position), "orientation": _xyzw(msg.pose.pose.orientation)},
            "twist": {"linear": _xyz(msg.twist.twist.linear), "angular": _xyz(msg.twist.twist.angular)},
        }
    if kind == "vel":
        twist = msg.twist if hasattr(msg, "twist") else msg
        return {"linear": _xyz(twist.linear), "angular": _xyz(twist.angular)}
    raise ValueError(kind)


# ---------------------------------------------------------------- 转换
class StreamState:
    def __init__(self, stream, ext):
        self.stream = stream
        self.ext = ext
        self.count = 0
        self.skipped = 0
        self.duplicates = 0
        self.first_ns = None
        self.last_ns = None
        self.msg_type = None
        self.joint_names = None
        self.seen = set()
        self.warned = set()


def convert_episode(mcap_files, episode_dir, streams, depth_format="png", jobs=4, max_seconds=None):
    import rosbag2_py
    from rclpy.serialization import deserialize_message
    from rosidl_runtime_py.utilities import get_message

    states = {}
    for s in streams:
        ext = {"color": "jpg", "depth": depth_format}.get(s["kind"], "json")
        states[s["topic"]] = StreamState(s, ext)

    # 先统计总消息数，用于进度显示
    total = 0
    for f in mcap_files:
        try:
            total += rosbag2_py.Info().read_metadata(f, "mcap").message_count
        except Exception:
            total = 0
            break

    pool = None
    if jobs > 1:
        pool = ProcessPoolExecutor(max_workers=jobs, mp_context=multiprocessing.get_context("spawn"))
    pending = collections.deque()
    depth_failures = collections.Counter()
    depth_fail_note = {}

    def drain(limit):
        while len(pending) > limit:
            fut, topic = pending.popleft()
            ok, note = fut.result()
            if not ok:
                depth_failures[topic] += 1
                depth_fail_note.setdefault(topic, note)

    msg_classes = {}
    topic_types = {}
    processed = 0
    first_bag_ns = None
    start_time = time.time()
    stop = False

    try:
        for path in mcap_files:
            if stop:
                break
            reader = rosbag2_py.SequentialReader()
            reader.open(rosbag2_py.StorageOptions(uri=path, storage_id="mcap"), rosbag2_py.ConverterOptions("", ""))
            types = {t.name: t.type for t in reader.get_all_topics_and_types()}
            wanted = [t for t in states if t in types]
            if not wanted:
                continue
            reader.set_filter(rosbag2_py.StorageFilter(topics=wanted))
            for topic in wanted:
                topic_types[topic] = types[topic]
                states[topic].msg_type = types[topic]
                if topic not in msg_classes:
                    msg_classes[topic] = get_message(types[topic])

            while reader.has_next():
                topic, raw, bag_ns = reader.read_next()
                if first_bag_ns is None:
                    first_bag_ns = bag_ns
                if max_seconds is not None and (bag_ns - first_bag_ns) > max_seconds * 1e9:
                    stop = True
                    break

                processed += 1
                if processed % 500 == 0:
                    if total:
                        sys.stdout.write(f"\r  [{processed * 100 // total:3d}%] {processed}/{total}")
                    else:
                        sys.stdout.write(f"\r  {processed} 条消息")
                    sys.stdout.flush()

                st = states[topic]
                kind = st.stream["kind"]
                msg = deserialize_message(raw, msg_classes[topic])
                ns = _stamp_ns(msg, bag_ns)
                if ns in st.seen:
                    st.duplicates += 1
                    continue

                out_dir = os.path.join(episode_dir, st.stream["dir"])
                os.makedirs(out_dir, exist_ok=True)
                file_path = os.path.join(out_dir, f"{lc.ns_to_stem(ns)}.{st.ext}")

                if kind == "color":
                    data = bytes(msg.data)
                    if not data.startswith(JPEG_MAGIC):
                        st.skipped += 1
                        if "fmt" not in st.warned:
                            st.warned.add("fmt")
                            lc.warn(f"{topic}: 不是 JPEG 数据 (format={msg.format!r})，已跳过")
                        continue
                    with open(file_path, "wb") as f:
                        f.write(data)
                elif kind == "depth":
                    data = bytes(msg.data)
                    if pool is not None:
                        pending.append((pool.submit(rvl_codec.depth_to_file, file_path, data, msg.format, depth_format), topic))
                        drain(jobs * 4)
                    else:
                        ok, note = rvl_codec.depth_to_file(file_path, data, msg.format, depth_format)
                        if not ok:
                            depth_failures[topic] += 1
                            depth_fail_note.setdefault(topic, note)
                else:
                    if kind == "joint" and st.joint_names is None:
                        st.joint_names = list(msg.name)
                    with open(file_path, "w") as f:
                        json.dump(message_to_dict(kind, msg), f, separators=(",", ":"))

                st.seen.add(ns)
                st.count += 1
                if st.first_ns is None or ns < st.first_ns:
                    st.first_ns = ns
                if st.last_ns is None or ns > st.last_ns:
                    st.last_ns = ns
        drain(0)
    finally:
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)
    print(f"\r  完成，共处理 {processed} 条消息，用时 {time.time() - start_time:.1f}s" + " " * 20)

    # 深度解码失败的帧文件不存在或不完整，后面同步会找不到它们，这里只做提示
    for topic, n in depth_failures.items():
        lc.warn(f"{topic}: {n} 帧深度图处理失败 ({depth_fail_note[topic]})，这些帧已被丢弃")
    for topic, n in depth_failures.items():
        states[topic].count -= n
        states[topic].skipped += n
    # 失败帧可能留下空文件，清掉
    for st in states.values():
        if st.stream["kind"] == "depth" and st.count != 0:
            d = os.path.join(episode_dir, st.stream["dir"])
            for fn in os.listdir(d):
                p = os.path.join(d, fn)
                if os.path.getsize(p) == 0:
                    os.remove(p)

    # 汇总
    streams_meta = []
    print(f"  {'传感器':<34}{'帧数':>8}{'平均Hz':>9}  话题")
    for topic, st in states.items():
        s = st.stream
        if st.count == 0:
            lc.warn(f"话题 {topic} 没有可用数据，已跳过 ({s['dir']})")
            continue
        span = (st.last_ns - st.first_ns) / 1e9
        hz = (st.count - 1) / span if span > 0 else 0.0
        extra = f" (跳过 {st.skipped}, 重复 {st.duplicates})" if st.skipped or st.duplicates else ""
        print(f"  {s['dir']:<34}{st.count:>8}{hz:>9.1f}  {topic}{extra}")
        entry = dict(s)
        entry.update({
            "ext": st.ext,
            "type": st.msg_type,
            "count": st.count,
            "first_ns": st.first_ns,
            "last_ns": st.last_ns,
        })
        if st.joint_names is not None:
            entry["joint_names"] = st.joint_names
        streams_meta.append(entry)

    if not streams_meta:
        raise RuntimeError("没有转出任何数据，请检查 --params 里的话题是否与 bag 一致")

    meta = {
        "source_files": [os.path.abspath(f) for f in mcap_files],
        "bag_start_ns": first_bag_ns,
        "depth_format": depth_format,
        "max_seconds": max_seconds,
        "streams": streams_meta,
    }
    with open(os.path.join(episode_dir, lc.META_FILE), "w") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    return meta


def convert(input_path, output_dir=None, params=None, depth_format="png", jobs=4,
            max_seconds=None, overwrite=False, start_index=0):
    """转换 input_path 下的全部 episode，返回 (输出根目录, [episode 目录])。"""
    episodes = find_episodes(input_path)
    if not episodes:
        raise RuntimeError(f"{input_path} 下没有找到 .mcap 文件")

    if output_dir is None:
        base = input_path if os.path.isdir(input_path) else os.path.dirname(os.path.abspath(input_path))
        output_dir = os.path.join(base, "lookie_data")
    output_dir = os.path.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    streams, _ = lc.load_params(params or lc.default_params_path())
    print(f"输入: {input_path}\n输出: {output_dir}\n共 {len(episodes)} 个 episode，{len(streams)} 路传感器")

    result = []
    mapping = {}
    for i, (name, files) in enumerate(episodes):
        index = start_index + i
        episode_dir = os.path.join(output_dir, f"episode{index}")
        print(f"\n>>> episode{index} <- {name} ({len(files)} 个 mcap)")
        if os.path.exists(episode_dir):
            if overwrite:
                shutil.rmtree(episode_dir)
            else:
                print(f"  {episode_dir} 已存在，跳过 (加 --overwrite 覆盖)")
                result.append(episode_dir)
                continue
        os.makedirs(episode_dir)
        try:
            convert_episode(files, episode_dir, streams, depth_format, jobs, max_seconds)
        except BaseException:
            shutil.rmtree(episode_dir, ignore_errors=True)  # 不留半成品目录
            raise
        mapping[f"episode{index}"] = [os.path.abspath(f) for f in files]
        result.append(episode_dir)

    if mapping:
        map_path = os.path.join(output_dir, "episodes.json")
        old = {}
        if os.path.exists(map_path):
            with open(map_path, "r") as f:
                old = json.load(f)
        old.update(mapping)
        with open(map_path, "w") as f:
            json.dump(old, f, indent=2, ensure_ascii=False)
    return output_dir, result


def add_convert_arguments(parser):
    parser.add_argument("--params", default=lc.default_params_path(), help="传感器/话题配置 yaml (默认 lookie_params.yaml)")
    parser.add_argument("--depth-format", choices=["png", "rvl"], default="png",
                        help="深度图保存格式: png=解码成16位PNG(默认), rvl=保持压缩原样")
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1), help="深度图解码并行进程数")
    parser.add_argument("--max-seconds", type=float, default=None, help="只转换开头的 N 秒 (调试用)")
    parser.add_argument("--overwrite", action="store_true", help="episode 目录已存在时删除重做")
    parser.add_argument("--start-index", type=int, default=0, help="episode 起始编号")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", help=".mcap 文件，或含 mcap 的目录")
    parser.add_argument("-o", "--output", default=None, help="输出根目录 (默认 <输入目录>/lookie_data)")
    add_convert_arguments(parser)
    args = parser.parse_args()
    out, eps = convert(args.input, args.output, args.params, args.depth_format, args.jobs,
                       args.max_seconds, args.overwrite, args.start_index)
    print(f"\n输出目录: {out}")
    for e in eps:
        print(f"  {e}")


if __name__ == "__main__":
    main()
