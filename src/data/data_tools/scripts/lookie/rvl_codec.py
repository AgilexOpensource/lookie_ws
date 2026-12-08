#!/usr/bin/env python3
"""RVL 深度图解码 (numpy 向量化实现)。

与 camera-compress-image-transport 的 rvl_codec.hpp / depth_rvl_compress_subscriber.cpp 对应:
  数据 = [uint32 width][uint32 height] + RVL 字流 (uint32 小端)
  RVL 字流 = 重复的 [连续 0 的个数][连续非 0 的个数][非 0 像素的 zigzag 差分]，
             每个数用 3bit 一组的变长编码 (每个半字节最高位表示后面还有)，
             差分的"前一个值"跨越零段保持不变。
"""
import os
import struct

import numpy as np

_MAX_DIM = 16384
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def rvl_decode(data):
    """解码 RVL 压缩的 16UC1 深度图，返回 (height, width) 的 uint16 数组。"""
    if len(data) < 8:
        raise ValueError("RVL 数据太短")
    width, height = struct.unpack_from("<II", data, 0)
    if width == 0 or height == 0 or width > _MAX_DIM or height > _MAX_DIM:
        raise ValueError(f"RVL 图像尺寸非法 {width}x{height}")
    npix = width * height

    body = memoryview(data)[8:]
    words = np.frombuffer(body[: len(body) // 4 * 4], dtype="<u4")
    if words.size == 0:
        raise ValueError("RVL 数据为空")

    # 每个 32 位字拆成 8 个半字节，高位在前
    shifts = np.arange(28, -4, -4, dtype=np.uint32)
    nib = ((words[:, None] >> shifts[None, :]) & 0xF).astype(np.uint8).ravel()

    # 半字节最高位为 0 表示一个数到此结束
    ends = np.flatnonzero(nib < 8)
    if ends.size == 0:
        raise ValueError("RVL 数据损坏: 没有结束标记")
    nib = nib[: ends[-1] + 1]
    starts = np.empty_like(ends)
    starts[0] = 0
    starts[1:] = ends[:-1] + 1
    lengths = ends - starts + 1
    k = np.arange(nib.size, dtype=np.int64) - np.repeat(starts, lengths)
    k = np.minimum(k, 20)
    contrib = (nib & 7).astype(np.uint64) << (3 * k).astype(np.uint64)
    vals = np.add.reduceat(contrib, starts)  # 所有"数"，按流顺序

    # 只有 [零段长度][非零段长度] 需要顺序解析，其余按掩码批量处理
    n_tok = vals.size
    mask_nz = np.zeros(npix, dtype=bool)
    is_delta = np.zeros(n_tok, dtype=bool)
    t = 0
    pos = 0
    while pos < npix:
        if t + 1 >= n_tok:
            raise ValueError("RVL 数据损坏: 提前结束")
        zeros = int(vals[t])
        nonzeros = int(vals[t + 1])
        if zeros + nonzeros > npix - pos:
            raise ValueError("RVL 数据损坏: 像素数超出")
        pos += zeros
        if nonzeros:
            if t + 2 + nonzeros > n_tok:
                raise ValueError("RVL 数据损坏: 差分数据不足")
            mask_nz[pos:pos + nonzeros] = True
            is_delta[t + 2:t + 2 + nonzeros] = True
        pos += nonzeros
        t += 2 + nonzeros

    positive = vals[is_delta].astype(np.int64)
    delta = (positive >> 1) ^ -(positive & 1)
    values = np.cumsum(delta) & 0xFFFF

    out = np.zeros(npix, dtype=np.uint16)
    out[mask_nz] = values.astype(np.uint16)
    return out.reshape(height, width)


def depth_to_file(path, data, fmt, out_format="png"):
    """把一条深度消息写成文件 (给进程池用)。返回 (是否成功, 说明)。

    out_format:
      png  解码成 16 位 PNG (RVL 和 compressedDepth 都支持)
      rvl  原样保存 RVL 字流 (只支持 RVL 输入)
    """
    import cv2

    fmt_l = fmt.lower()
    try:
        if "rvl" in fmt_l:
            if out_format == "rvl":
                with open(path, "wb") as f:
                    f.write(data)
                return True, ""
            depth = rvl_decode(data)
            ok = cv2.imwrite(path, depth, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            return (True, "") if ok else (False, "cv2.imwrite 失败")
        if "compresseddepth" in fmt_l and out_format == "png":
            # compressed_depth_image_transport: 12 字节头 + PNG
            png = data[12:]
            if not png.startswith(_PNG_MAGIC):
                return False, "compressedDepth 数据不是 PNG"
            with open(path, "wb") as f:
                f.write(png)
            return True, ""
        return False, f"不支持的深度格式 {fmt!r} (输出 {out_format})"
    except Exception as exc:  # 单帧失败不应中断整个转换
        return False, f"{type(exc).__name__}: {exc}"


if __name__ == "__main__":
    import argparse

    import cv2

    parser = argparse.ArgumentParser(description="把 RVL 数据文件 (含 8 字节宽高头) 解码成 16 位 PNG")
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    with open(args.input, "rb") as f:
        img = rvl_decode(f.read())
    cv2.imwrite(args.output, img)
    nz = img[img > 0]
    print(f"{os.path.basename(args.output)}: {img.shape[1]}x{img.shape[0]} "
          f"有效像素 {nz.size / img.size:.1%} 范围 {nz.min() if nz.size else 0}~{nz.max() if nz.size else 0}")
