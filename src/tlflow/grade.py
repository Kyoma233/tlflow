#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
grade.py — 以你现在的调法为基准，用九宫格做微调收敛。

思路：不给滑块、不让填数字，每轮出一张九宫格（相对当前的增减量），你选一格。
      选完三次，把增量叠加回你的 xmp 数值，生成逐帧 sidecar。

格子里是"预览近似"，最终成片由 Camera Raw 用同样的数值渲染。
"""
import os
import re
import sys
import json
import argparse

import numpy as np
from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None
FONT = r"C:\Windows\Fonts\msyh.ttc"
PREVIEW_W = 1500


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except Exception:
        return ImageFont.load_default()


def luma(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def gam(x):
    x = np.clip(x, 0, None)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def apply_delta(img, dhi=0.0, dsh=0.0, dsat=0.0, dev=0.0):
    """在已有画面上叠加增减量。dhi/dsat 以 -100..100 计，dsh 以 -100..100 计，dev 为 EV。"""
    x = img.astype(np.float32)
    if abs(dev) > 1e-4:
        x = gam(np.clip(lin(x) * (2.0 ** dev), 0, 1))
    L = luma(x)
    if abs(dhi) > 1e-4:                      # 负=压高光；系数有界，不会反相
        w = np.clip((L - 0.45) / 0.55, 0, 1) ** 1.2
        x = x * (1.0 + (dhi / 100.0) * 0.55 * w)[..., None]
    if abs(dsh) > 1e-4:                      # 正=提阴影
        w = np.clip((0.60 - L) / 0.60, 0, 1) ** 1.2
        x = x + (dsh / 100.0) * 0.45 * w[..., None] * (1.0 - x)
    if abs(dsat) > 1e-4:
        L2 = luma(x)[..., None]
        x = L2 + (x - L2) * (1.0 + dsat / 100.0)
    return np.clip(x, 0, 1)


def load_base(path, w=PREVIEW_W):
    im = Image.open(path).convert("RGB")
    if im.width > w:
        im = im.resize((w, int(round(im.height * w / im.width))), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


def grid(base, cells, path, title, cw_frac=0.5):
    n = len(cells)
    cols = 3
    rows = (n + cols - 1) // cols
    cw = int(base.shape[1] * cw_frac)
    ch = int(cw * base.shape[0] / base.shape[1])
    pad, lab, top = 8, 34, 48
    W = cols * cw + (cols + 1) * pad
    H = top + rows * (ch + lab) + (rows + 1) * pad
    canvas = Image.new("RGB", (W, H), (18, 18, 18))
    d = ImageDraw.Draw(canvas)
    d.text((pad, 10), title, font=font(24), fill=(235, 235, 235))
    for i, (label, prm) in enumerate(cells):
        r, c = divmod(i, cols)
        out = apply_delta(base, **prm)
        im = Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGB")
        im = im.resize((cw, ch), Image.LANCZOS)
        x = pad + c * (cw + pad)
        y = top + pad + r * (ch + lab + pad)
        canvas.paste(im, (x, y))
        d.text((x + 6, y + ch + 6), "%d  ·  %s" % (i + 1, label), font=font(20),
               fill=(235, 235, 235) if i == 4 else (205, 205, 205))
    canvas.save(path, quality=93)
    return path


OPEN_ENABLED = [True]


def open_file(p):
    if not OPEN_ENABLED[0]:
        return
    try:
        os.startfile(p)
    except Exception:
        pass


def pick(prompt, n):
    while True:
        s = input(prompt).strip()
        if s.lower() in ("q", "quit"):
            raise SystemExit("已取消")
        if s == "":
            return 4 if n == 9 else None
        try:
            v = int(s)
            if 1 <= v <= n:
                return v - 1
        except ValueError:
            pass
        print("  请输入 1..%d（直接回车选中间那格，q 退出）" % n)


def read_xmp_values(path):
    t = open(path, encoding="utf-8-sig").read()
    def val(k, d):
        m = re.search(r'crs:%s="([^"]*)"' % k, t)
        try:
            return float(m.group(1)) if m else d
        except Exception:
            return d
    return dict(highlights=val("Highlights2012", 0.0), shadows=val("Shadows2012", 0.0),
                vibrance=val("Vibrance", 0.0), saturation=val("Saturation", 0.0),
                exposure=val("Exposure2012", 0.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="按当前 xmp 渲染好的一张 JPEG")
    ap.add_argument("--xmp", required=True, help="当前使用的 xmp（读取基准数值）")
    ap.add_argument("--out", default="")
    ap.add_argument("--no-open", action="store_true", help="不自动打开图片（测试用）")
    args = ap.parse_args()
    OPEN_ENABLED[0] = not args.no_open

    base = load_base(args.base)
    cur = read_xmp_values(args.xmp)
    print("=" * 64)
    print(" 调色微调 · 每轮看一张九宫格，输入编号（回车=中间那格）")
    print(" 当前：高光 %+.0f  阴影 %+.0f  自然饱和 %+.0f  饱和 %+.0f  曝光 %+.2f"
          % (cur["highlights"], cur["shadows"], cur["vibrance"], cur["saturation"], cur["exposure"]))
    print("=" * 64)

    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.base)), "grade.json")
    tmp = os.path.join(os.path.dirname(os.path.abspath(out)), "_grid")
    os.makedirs(tmp, exist_ok=True)

    dhi = dsh = dsat = dev = 0.0

    cells = [("高光 %+d / 阴影 %+d" % (h, s), dict(dhi=h, dsh=s))
             for s in (-25, 0, 25) for h in (-25, 0, 25)]
    p = grid(base, cells, os.path.join(tmp, "1.jpg"),
             "第 1 轮 · 高光（左→右 压得更多）× 阴影（上→下 提得更多）；中间格子＝你现在的样子")
    open_file(p)
    print("\n已打开：" + p)
    i = pick("选哪一格（1-9）: ", 9)
    dhi += cells[i][1]["dhi"]
    dsh += cells[i][1]["dsh"]

    cells = [("高光 %+d / 阴影 %+d" % (h, s), dict(dhi=h, dsh=s))
             for s in (-10, 0, 10) for h in (-10, 0, 10)]
    p = grid(base, cells, os.path.join(tmp, "2.jpg"),
             "第 2 轮 · 再收窄一档（基准已含第 1 轮结果）",
             )
    # 第 2 轮的量要叠加到第 1 轮之上
    for j, (lab, prm) in enumerate(cells):
        cells[j] = (lab, dict(dhi=dhi + prm["dhi"], dsh=dsh + prm["dsh"]))
    p = grid(base, cells, os.path.join(tmp, "2.jpg"),
             "第 2 轮 · 在刚才基础上再收窄一档")
    open_file(p)
    print("\n已打开：" + p)
    i = pick("选哪一格（1-9）: ", 9)
    dhi, dsh = cells[i][1]["dhi"], cells[i][1]["dsh"]

    cells = [("饱和 %+d / 曝光 %+.2fEV" % (sa, ev), dict(dhi=dhi, dsh=dsh, dsat=sa, dev=ev))
             for ev in (-0.10, 0.0, 0.10) for sa in (-12, 0, 12)]
    p = grid(base, cells, os.path.join(tmp, "3.jpg"),
             "第 3 轮 · 饱和度（左→右 更艳）× 曝光（上→下 更亮）")
    open_file(p)
    print("\n已打开：" + p)
    i = pick("选哪一格（1-9）: ", 9)
    dsat = cells[i][1].get("dsat", 0.0)
    dev = cells[i][1].get("dev", 0.0)

    final = dict(
        highlights=cur["highlights"] + dhi,
        shadows=cur["shadows"] + dsh,
        vibrance=cur["vibrance"] + dsat,
        saturation=cur["saturation"],
        exposure=cur["exposure"] + dev,
        delta=dict(highlights=dhi, shadows=dsh, saturation=dsat, exposure=dev),
    )
    print("\n最终：高光 %+.0f  阴影 %+.0f  自然饱和 %+.0f  曝光 %+.2f"
          % (final["highlights"], final["shadows"], final["vibrance"], final["exposure"]))
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(final, fh, indent=1, ensure_ascii=False)
    print("已写入 " + out)
    print("\n下一步： python tlflow.py prepare --src <素材> --look <xmp> --grade \"%s\"" % out)


def run(base_path, xmp_path, out_path, no_open=True):
    """供 CLI 调用的入口：等价于命令行 grade.py --base --xmp --out。"""
    argv = sys.argv[:]
    sys.argv = ["grade.py", "--base", base_path, "--xmp", xmp_path, "--out", out_path]
    if no_open:
        sys.argv.append("--no-open")
    try:
        main()
    finally:
        sys.argv = argv


if __name__ == "__main__":
    main()


