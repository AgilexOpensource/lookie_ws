#!/usr/bin/env python3
"""第 2 步: 多传感器时间同步，在每个传感器目录下生成 sync.txt。

算法与 src/dataSync.cpp 一致 (纯 Python 实现，不需要编译/启动 ROS 节点):
  把所有传感器的所有消息按时间排序依次"到达"。每到一条，若每个传感器都已有数据，
  取各传感器最新一条时间的最小值作为基准帧时间 frameTime；在每个传感器尚未使用的
  数据里找离 frameTime 最近的一条，所有传感器的时间差都 <= timeDiffLimit 才输出一帧，
  并丢弃各传感器已用到的位置之前的数据。
  因此输出帧率约等于最慢传感器的帧率 (这里是 30Hz 的相机)。

用法:
  python3 lookie_data_sync.py /path/to/lookie_data              # 同步全部 episode
  python3 lookie_data_sync.py /path/to/lookie_data -e 0         # 只同步 episode0
  python3 lookie_data_sync.py /path/to/lookie_data --time-diff-limit 0.05
"""
import argparse
import bisect
import json
import os

import lookie_common as lc

DEFAULT_TIME_DIFF_LIMIT = 0.03


def _scan_times(episode_dir, stream):
    """读取传感器目录里的所有数据文件，返回升序的纳秒时间列表。"""
    directory = os.path.join(episode_dir, stream["dir"])
    suffix = "." + stream["ext"]
    times = []
    with os.scandir(directory) as it:
        for entry in it:
            name = entry.name
            if not name.endswith(suffix):
                continue
            try:
                times.append(lc.stem_to_ns(name[: -len(suffix)]))
            except ValueError:
                continue
    times.sort()
    return times


def _closest(times, frame_ns, lo, hi):
    """在 times[lo:hi] 里找离 frame_ns 最近的下标，时间差相同取较早的 (与 C++ 严格小于一致)。"""
    j = bisect.bisect_left(times, frame_ns, lo, hi)
    best = None
    best_diff = None
    if j - 1 >= lo:
        best, best_diff = j - 1, frame_ns - times[j - 1]
    if j < hi:
        diff = times[j] - frame_ns
        if best is None or diff < best_diff:
            best, best_diff = j, diff
    return best, best_diff


def sync_episode(episode_dir, time_diff_limit=DEFAULT_TIME_DIFF_LIMIT):
    meta = lc.load_meta(episode_dir)
    streams = meta["streams"]
    n = len(streams)
    limit_ns = int(round(time_diff_limit * 1e9))

    times = [_scan_times(episode_dir, s) for s in streams]
    for s, t in zip(streams, times):
        if not t:
            raise RuntimeError(f"{os.path.join(episode_dir, s['dir'])} 里没有 .{s['ext']} 数据文件")

    events = sorted((t, i) for i, ts in enumerate(times) for t in ts)

    start = [0] * n          # 各传感器尚未使用数据的起点
    end = [0] * n            # 各传感器已"到达"数据的终点
    picked = [[] for _ in range(n)]
    max_diff = 0

    for _, si in events:
        end[si] += 1
        if any(end[i] == start[i] for i in range(n)):
            continue
        frame_ns = min(times[i][end[i] - 1] for i in range(n))
        picks = []
        worst = 0
        for i in range(n):
            idx, diff = _closest(times[i], frame_ns, start[i], end[i])
            if diff > limit_ns:
                picks = None
                break
            picks.append(idx)
            worst = max(worst, diff)
        if picks is None:
            continue
        for i in range(n):
            picked[i].append(picks[i])
            start[i] = picks[i] + 1
        max_diff = max(max_diff, worst)

    frames = len(picked[0])
    for s, t, idxs in zip(streams, times, picked):
        path = os.path.join(episode_dir, s["dir"], "sync.txt")
        with open(path, "w") as f:
            for k in idxs:
                f.write(f"{lc.ns_to_stem(t[k])}.{s['ext']}\n")

    info = {"frames": frames, "time_diff_limit": time_diff_limit, "max_time_diff": max_diff / 1e9}
    if frames > 1:
        first = min(times[i][picked[i][0]] for i in range(n))
        last = max(times[i][picked[i][-1]] for i in range(n))
        info["duration"] = (last - first) / 1e9
        info["fps"] = (frames - 1) / info["duration"] if info["duration"] > 0 else 0.0
    with open(os.path.join(episode_dir, lc.SYNC_INFO_FILE), "w") as f:
        json.dump(info, f, indent=2)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("datasetDir", help="含 episodeN 目录的数据集目录")
    parser.add_argument("-e", "--episodeIndex", type=int, default=-1, help="episode 编号，-1 表示全部")
    parser.add_argument("--time-diff-limit", type=float, default=None,
                        help=f"最大时间差(秒)，默认取 lookie_params.yaml 的 timeDiffLimit，缺省 {DEFAULT_TIME_DIFF_LIMIT}")
    parser.add_argument("--params", default=lc.default_params_path())
    args = parser.parse_args()

    limit = args.time_diff_limit
    if limit is None:
        try:
            limit = lc.load_params(args.params)[1]
        except Exception:
            limit = None
    if limit is None:
        limit = DEFAULT_TIME_DIFF_LIMIT

    for ep in lc.episode_dirs(args.datasetDir, args.episodeIndex):
        info = sync_episode(ep, limit)
        print(f"{os.path.basename(ep)}: 同步 {info['frames']} 帧, 约 {info.get('fps', 0):.1f} Hz, "
              f"最大时间差 {info['max_time_diff'] * 1000:.1f} ms (限制 {limit * 1000:.0f} ms)")
        if info["frames"] == 0:
            lc.warn(f"{ep} 没有同步出任何帧，请检查各传感器时间戳是否同源，或加大 --time-diff-limit")


if __name__ == "__main__":
    main()
