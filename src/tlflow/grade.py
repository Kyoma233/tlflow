#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
grade.py — 调色参数定义与预览算子。

四步各调一个量：阴影 / 高光 / 饱和度 / 去除薄雾。
每一步给一组候选值，界面上并排显示，选一个即可。
"""
import os
import sys
import json
import argparse

import numpy as np
from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None
FONT = r"C:\Windows\Fonts\msyh.ttc"

# 四步的顺序与候选值（按你的要求）
STEPS = [
    ("shadows", "阴影", [-20, -10, 0, 10, 20, 30, 40, 50, 60],
     "提亮暗部；负值压暗"),
    ("highlights", "高光", [-60, -50, -40, -30, -20, -10, 0, 10, 20],
     "压低过亮处；负得越多越暗"),
    ("saturation", "饱和度", [-10, -5, 0, 5, 10, 15, 25, 30, 35],
     "整体色彩浓淡"),
    ("dehaze", "去除薄雾", [-10, -5, 0, 5, 10, 15, 25, 30, 35],
     "去灰、增加通透感"),  # ACR 的 Dehaze 范围 0..100，负值表示加雾
]
DEFAULT = dict(shadows=0, highlights=0, saturation=0, dehaze=0)


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()


def luma(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def _box_blur(a, r):
    if r < 1:
        return a
    h, w = a.shape
    k = 2 * r + 1
    pad = np.pad(a, ((0, 0), (r, r)), mode="edge")
    cs = np.cumsum(pad, axis=1, dtype=np.float64)
    cs = np.concatenate([np.zeros((h, 1)), cs], axis=1)
    out = (cs[:, k:] - cs[:, :-k]) / k
    pad = np.pad(out, ((r, r), (0, 0)), mode="edge")
    cs = np.cumsum(pad, axis=0, dtype=np.float64)
    cs = np.concatenate([np.zeros((1, out.shape[1])), cs], axis=0)
    return ((cs[k:, :] - cs[:-k, :]) / k).astype(np.float32)


def apply_params(img, params, blur_scale=1.0):
    """按四步参数渲染预览。params: dict(shadows/highlights/saturation/dehaze)。

    数值语义与 Camera Raw 一致（-100..100 / 0..100），这里做近似。
    """
    x = np.asarray(img, np.float32).copy()
    L0 = luma(x)

    sh = float(params.get("shadows", 0))
    if sh:
        w = np.clip((0.62 - L0) / 0.62, 0, 1) ** 1.2
        x = x + (sh / 100.0) * 0.55 * w[..., None] * (1.0 - x)

    hi = float(params.get("highlights", 0))
    if hi:
        w = np.clip((L0 - 0.45) / 0.55, 0, 1) ** 1.2
        x = x * (1.0 + (hi / 100.0) * 0.55 * w)[..., None]

    sat = float(params.get("saturation", 0))
    if sat:
        L1 = luma(x)[..., None]
        x = L1 + (x - L1) * (1.0 + sat / 100.0)

    de = float(params.get("dehaze", 0))
    if de:
        L2 = luma(x).astype(np.float32)
        rad = max(4, int(round(18 * blur_scale)))
        det = L2 - _box_blur(L2, rad)
        x = x + (de / 100.0) * 1.6 * det[..., None]

    return np.clip(x, 0, 1)


def load_base(path, w=1500):
    im = Image.open(path).convert("RGB")
    if im.width > w:
        im = im.resize((w, int(round(im.height * w / im.width))), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


# ---------------------------------------------------------------- 命令行版（保留）

def read_xmp_values(path):
    import re
    t = open(path, encoding="utf-8-sig").read()

    def val(k, d):
        m = re.search(r'crs:%s="([^"]*)"' % k, t)
        try:
            return float(m.group(1)) if m else d
        except Exception:
            return d
    return dict(highlights=val("Highlights2012", 0.0), shadows=val("Shadows2012", 0.0),
                vibrance=val("Vibrance", 0.0), saturation=val("Saturation", 0.0),
                dehaze=val("Dehaze", 0.0), exposure=val("Exposure2012", 0.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    base = load_base(args.base)
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.base)), "grade.json")
    cur = dict(DEFAULT)
    print("四步调色：阴影 / 高光 / 饱和度 / 去除薄雾")
    for key, name, values, hint in STEPS:
        print("\n%s（%s）候选：%s" % (name, hint, " ".join("%+d" % v for v in values)))
        while True:
            s = input("  选择数值（回车=0）: ").strip()
            if s == "":
                v = 0
                break
            try:
                v = int(s)
                if v in values:
                    break
                print("  只能从上面这些值里选")
            except ValueError:
                print("  请输入数字")
        cur[key] = v

    with open(out, "w", encoding="utf-8") as fh:
        json.dump(cur, fh, indent=1, ensure_ascii=False)
    print("\n最终：" + "  ".join("%s %+d" % (n, cur[k]) for k, n, _, _ in STEPS))
    print("已写入 %s" % out)


def run(base_path, out_path, no_open=True):
    argv = sys.argv[:]
    sys.argv = ["grade.py", "--base", base_path, "--out", out_path]
    try:
        main()
    finally:
        sys.argv = argv


if __name__ == "__main__":
    main()
