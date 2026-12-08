#!/usr/bin/env python3
"""lookie 一键转换: mcap -> episode 目录 -> 时间同步 -> data.hdf5。

等价于依次运行:
  mcap_to_lookie_data.py -> lookie_data_sync.py -> lookie_data_to_hdf5.py

需要先 source ROS2 环境 (第 1 步用到 rosbag2_py)。

用法:
  python3 lookie_convert.py /path/to/111_1
      -> /path/to/111_1/lookie_data/episode0/data.hdf5
  python3 lookie_convert.py /path/to/111_1 -o /data/out --embed
  python3 lookie_convert.py /path/to/task_dir          # task_dir 下每个 bag 子目录一个 episode
  python3 lookie_convert.py /path/to/111_1 --max-seconds 5 -o /tmp/test   # 先抽 5 秒试一下
转换后用 lookie_hdf5_info.py 查看 hdf5 内容。
"""
import argparse
import os

import lookie_common as lc
import lookie_data_sync
import lookie_data_to_hdf5
import mcap_to_lookie_data


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", help=".mcap 文件，或含 mcap 的目录")
    parser.add_argument("-o", "--output", default=None, help="输出根目录 (默认 <输入目录>/lookie_data)")
    mcap_to_lookie_data.add_convert_arguments(parser)
    parser.add_argument("--time-diff-limit", type=float, default=None,
                        help="同步最大时间差(秒)，默认取 lookie_params.yaml 的 timeDiffLimit")
    parser.add_argument("--embed", action="store_true", help="把图片字节直接写进 hdf5 (自包含，文件很大)")
    parser.add_argument("--skip-hdf5", action="store_true", help="只做到同步，不生成 hdf5")
    args = parser.parse_args()

    out, episodes = mcap_to_lookie_data.convert(
        args.input, args.output, args.params, args.depth_format, args.jobs,
        args.max_seconds, args.overwrite, args.start_index)

    limit = args.time_diff_limit
    if limit is None:
        limit = lc.load_params(args.params)[1] or lookie_data_sync.DEFAULT_TIME_DIFF_LIMIT

    results = []
    for ep in episodes:
        name = os.path.basename(ep)
        print(f"\n>>> {name}: 同步")
        info = lookie_data_sync.sync_episode(ep, limit)
        print(f"  同步 {info['frames']} 帧, 约 {info.get('fps', 0):.1f} Hz, "
              f"最大时间差 {info['max_time_diff'] * 1000:.1f} ms (限制 {limit * 1000:.0f} ms)")
        if info["frames"] == 0:
            lc.warn(f"{name} 没有同步出任何帧，已跳过 hdf5")
            continue
        if args.skip_hdf5:
            continue
        print(f">>> {name}: 生成 hdf5")
        path, size, cost = lookie_data_to_hdf5.build_hdf5(ep, None, args.embed)
        print(f"  {size} 帧 -> {path} ({os.path.getsize(path) / 1e6:.1f} MB, {cost:.1f}s)")
        results.append(path)

    print("\n全部完成。查看内容:")
    for p in results:
        print(f"  python3 {os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lookie_hdf5_info.py')} {p}")


if __name__ == "__main__":
    main()
