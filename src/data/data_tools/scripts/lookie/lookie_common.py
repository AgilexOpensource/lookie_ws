#!/usr/bin/env python3
"""lookie 转换脚本共用的配置、时间戳和目录工具。"""
import json
import os
import re
import sys

import yaml

# (分组, 子类) -> 数据种类
SUPPORTED = {
    ("camera", "color"): "color",
    ("camera", "depth"): "depth",
    ("arm", "jointState"): "joint",
    ("imu", "9axis"): "imu",
    ("robotBase", "odometry"): "odom",
    ("robotBase", "velocity"): "vel",
}

META_FILE = "meta.json"
SYNC_INFO_FILE = "sync_info.json"
HDF5_FILE = "data.hdf5"


def default_params_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "lookie_params.yaml")


def warn(msg):
    print(f"[Warn] {msg}", file=sys.stderr)


# ---------------------------------------------------------------- 配置
def _find_key(data, key):
    if isinstance(data, dict):
        if key in data:
            return data[key]
        for value in data.values():
            found = _find_key(value, key)
            if found is not None:
                return found
    return None


def load_params(path):
    """返回 (streams, timeDiffLimit)。streams 是 dict 列表: kind/name/topic/dir。"""
    with open(path, "r") as f:
        cfg = yaml.safe_load(f)
    info = _find_key(cfg, "dataInfo")
    if not isinstance(info, dict):
        raise ValueError(f"{path} 里找不到 dataInfo")
    limit = _find_key(cfg, "timeDiffLimit")

    streams = []
    seen_topics = {}
    for group, subs in info.items():
        if not isinstance(subs, dict):
            continue
        for sub, item in subs.items():
            kind = SUPPORTED.get((group, sub))
            if kind is None:
                warn(f"不支持的传感器类型 {group}/{sub}，已忽略")
                continue
            names = list(item.get("names") or [])
            topics = list(item.get("topics") or [])
            if len(names) != len(topics):
                raise ValueError(f"{group}/{sub}: names({len(names)}) 与 topics({len(topics)}) 数量不一致")
            for name, topic in zip(names, topics):
                if topic in seen_topics:
                    raise ValueError(f"话题 {topic} 重复出现在 {seen_topics[topic]} 与 {group}/{sub}/{name}")
                seen_topics[topic] = f"{group}/{sub}/{name}"
                streams.append({
                    "kind": kind,
                    "name": name,
                    "topic": topic,
                    "dir": f"{group}/{sub}/{name}",
                })
    return streams, (float(limit) if limit is not None else None)


# ---------------------------------------------------------------- 时间戳
def stamp_to_ns(sec, nanosec):
    return int(sec) * 1_000_000_000 + int(nanosec)


def ns_to_stem(ns):
    """纳秒 -> 文件名主干 '1796645711.041794000' (与工程里 sync.txt 的 秒.小数 格式兼容)。"""
    return f"{ns // 1_000_000_000}.{ns % 1_000_000_000:09d}"


def stem_to_ns(stem):
    """文件名主干 -> 纳秒。同时兼容 6 位小数 (std::to_string) 的旧文件名。"""
    sec, _, frac = stem.partition(".")
    frac = (frac + "000000000")[:9]
    return int(sec) * 1_000_000_000 + int(frac)


def line_to_stem(line):
    """sync.txt 的一行 '1796645711.041794000.jpg' -> 主干。"""
    line = line.strip()
    return line[:line.rfind(".")]


# ---------------------------------------------------------------- 目录
def natural_key(text):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", text)]


def episode_dirs(dataset_dir, index=-1):
    """返回 dataset_dir 下的 episodeN 目录 (按 N 排序)。index != -1 时只返回指定的一个。"""
    if index != -1:
        path = os.path.join(dataset_dir, f"episode{index}")
        if not os.path.isdir(path):
            raise FileNotFoundError(path)
        return [path]
    result = []
    for name in os.listdir(dataset_dir):
        full = os.path.join(dataset_dir, name)
        if re.fullmatch(r"episode\d+", name) and os.path.isdir(full):
            result.append(full)
    return sorted(result, key=natural_key)


def load_meta(episode_dir):
    path = os.path.join(episode_dir, META_FILE)
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} 不存在，请先运行 mcap_to_lookie_data.py")
    with open(path, "r") as f:
        return json.load(f)


def read_sync_names(episode_dir, stream):
    """读取某个传感器的 sync.txt，返回文件名列表。"""
    path = os.path.join(episode_dir, stream["dir"], "sync.txt")
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} 不存在，请先运行 lookie_data_sync.py")
    with open(path, "r") as f:
        return [line.strip() for line in f if line.strip()]
