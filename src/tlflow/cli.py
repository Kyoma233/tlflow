#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
tlflow — 延时摄影自动流程（无需 Lightroom / LRTimelapse）

链路：ACR 调好一帧 → 逐帧 sidecar(.xmp) → Photoshop 静默批渲 → 防闪烁
      → 色彩管理转换 → 缩放/画幅 → 编码 → 可选配乐

用法：
  python tlflow.py                     # 交互向导（推荐）
  python tlflow.py prepare  --src ... --look ... --ev 0.05:-0.10
  python tlflow.py render   --work ...
  python tlflow.py assemble --work ... --aspect 4:3 --width 3840
  python tlflow.py all      --src ... --look ...
"""
from __future__ import print_function
import os
import sys
import glob
import json
import time
import shutil
import argparse
import subprocess
import tempfile
import hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np
from PIL import Image, ImageCms

Image.MAX_IMAGE_PIXELS = None

# ---------------------------------------------------------------- 环境探测

def find_ffmpeg():
    # 打包后的 exe / 脚本同目录
    here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False)
                                           else __file__))
    for name in ("ffmpeg.exe", "ffmpeg"):
        p = os.path.join(here, name)
        if os.path.isfile(p):
            return p
    # 常见安装位置
    for p in (r"C:\Program Files\LRTimelapse 7\ffmpeg.exe",
              r"C:\Program Files\LRTimelapse 6\ffmpeg.exe"):
        if os.path.isfile(p):
            return p
    cands = []
    v = os.environ.get("FFMPEG")
    if v:
        cands.append(v)
    cands += [
        r"C:\Program Files\LRTimelapse 7\ffmpeg.exe",
        r"C:\Program Files\LRTimelapse 6\ffmpeg.exe",
        r"C:\Program Files\LRTimelapse 5\ffmpeg.exe",
        os.path.join(HERE, "ffmpeg.exe"),
        os.path.join(HERE, "bin", "ffmpeg.exe"),
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    w = shutil.which("ffmpeg")
    if w:
        return w
    raise SystemExit(
        "找不到 ffmpeg。\n"
        "  1) 把 ffmpeg.exe 放到本工具同目录，或\n"
        "  2) 设置环境变量 FFMPEG=完整路径，或\n"
        "  3) 装 LRTimelapse（自带 ffmpeg）")


def find_photoshop():
    """Photoshop 的 COM ProgID 固定是 Photoshop.Application。"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "try { $p = New-Object -ComObject Photoshop.Application; "
                            "$p.Version } catch { '' }"],
                           capture_output=True, text=True, timeout=90)
        ver = (r.stdout or "").strip()
        return ver or None
    except Exception:
        return None


# ---------------------------------------------------------------- 工具函数

def _dur(sec):
    """把秒数说成人话：37 秒 / 12 分 / 1.2 小时"""
    sec = float(sec)
    if sec < 90:
        return "%.0f 秒" % sec
    if sec < 5400:
        return "%.0f 分" % (sec / 60.0)
    return "%.1f 小时" % (sec / 3600.0)


def log(msg, **kw):
    print(msg, **kw)
    sys.stdout.flush()


# 中性 sidecar：不依赖任何事先存在的 xmp，ACR 会以默认渲染 + 这里给出的参数出图
NEUTRAL_XMP = """<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/"
   crs:Version="18.3"
   crs:ProcessVersion="15.4"
   crs:WhiteBalance="As Shot"
   crs:Exposure2012="+0.00"
   crs:Highlights2012="+0"
   crs:Shadows2012="+0"
   crs:Vibrance="+0"
   crs:Saturation="+0"
   crs:Dehaze="+0">
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
"""

# Camera Raw 能识别的 RAW 扩展名（含各品牌与 DNG）
RAW_EXTS = {
    "3fr", "ari", "arw", "bay", "cr2", "cr3", "crw", "dcr", "dng", "erf", "fff",
    "gpr", "iiq", "k25", "kdc", "mdc", "mef", "mos", "mrw", "nef", "nrw", "orf",
    "pef", "ptx", "pxn", "raf", "raw", "rw2", "rwl", "sr2", "srf", "srw", "x3f",
}

def frames_in(src):
    """列出目录下所有 RAW 文件（多品牌），按文件名排序。"""
    fs = []
    for n in os.listdir(src):
        p = os.path.join(src, n)
        if not os.path.isfile(p):
            continue
        ext = n.rsplit(".", 1)[-1].lower() if "." in n else ""
        if ext in RAW_EXTS:
            fs.append(p)
    return sorted(fs)


def smooth(y, sigma):
    r = int(3 * sigma)
    x = np.arange(-r, r + 1)
    k = np.exp(-(x ** 2) / (2 * sigma ** 2))
    k /= k.sum()
    return np.convolve(np.pad(y, (r, r), mode="edge"), k, mode="valid")


def luma(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def parse_ev(s):
    """'0.05:-0.10' -> (0.05, -0.10)"""
    if not s:
        return None, None
    a, _, b = s.partition(":")
    return float(a), float(b or a)


# ---------------------------------------------------------------- prepare
# 用硬链接把 RAF 链到工作目录（同盘零拷贝），并为每帧生成 sidecar

def cmd_prepare(args):
    src = os.path.abspath(args.src)
    look = os.path.abspath(args.look) if getattr(args, "look", "") else ""
    if not os.path.isdir(src):
        raise SystemExit("素材目录不存在: %s" % src)
    if look and not os.path.isfile(look):
        raise SystemExit("侧车文件不存在: %s" % look)

    fs = frames_in(src)
    if not fs:
        raise SystemExit("目录里没有可识别的 RAW 文件: %s" % src)
    if args.limit:
        fs = fs[:args.limit]

    work = os.path.abspath(args.work or default_work(src))
    raw = os.path.join(work, "raw")
    out = os.path.join(work, "out")
    os.makedirs(raw, exist_ok=True)
    os.makedirs(out, exist_ok=True)

    base = open(look, encoding="utf-8-sig").read() if look else NEUTRAL_XMP
    if "crs:Exposure2012=" not in base:
        raise SystemExit("侧车文件里找不到 crs:Exposure2012，这不像是 Camera Raw 的 xmp")
    import re
    prof = getattr(args, "profile", "") or ""
    if prof:
        base = re.sub(r'crs:CameraProfile="[^"]*"', "", base)
        base = base.replace("crs:Exposure2012=",
                            'crs:CameraProfile="%s"\n   crs:Exposure2012=' % prof, 1)
    ev0, ev1 = parse_ev(args.ev)
    i0 = int(args.ev_start_frame or max(1, int(len(fs) * 0.5)))
    i1 = int(args.ev_end_frame or len(fs))
    if ev0 is None:
        ev0, ev1 = 0.0, 0.0        # 只是斜坡增量；基准曝光来自 sidecar

    # 基准曝光：sidecar 里那一帧原本的 Exposure2012
    m_ev = re.search(r'crs:Exposure2012="([^"]*)"', base)
    base_ev = float(m_ev.group(1)) if m_ev else 0.0

    grade = None
    if getattr(args, "grade", ""):
        if not os.path.isfile(args.grade):
            raise SystemExit("grade.json 不存在: %s" % args.grade)
        grade = json.load(open(args.grade, encoding="utf-8"))
        grade_delta_ev = float((grade.get("delta") or {}).get("exposure", 0.0))
        _parts = []
        for k, name in (("shadows", "阴影"), ("highlights", "高光"),
                        ("saturation", "饱和度"), ("dehaze", "去除薄雾")):
            if k in grade:
                _parts.append("%s %+.0f" % (name, grade[k]))
        if "vibrance" in grade and "saturation" not in grade:
            _parts.append("自然饱和 %+.0f" % grade["vibrance"])
        log("调色覆盖：" + ("  ".join(_parts) if _parts else "（无）"))

    linked = 0
    for i, f in enumerate(fs, start=1):
        stem = os.path.splitext(os.path.basename(f))[0]
        dst = os.path.join(raw, os.path.basename(f))
        if not os.path.exists(dst):
            try:
                os.link(f, dst)        # 同盘硬链接，不占空间
            except OSError:
                shutil.copy2(f, dst)   # 跨盘退化为复制
                linked += 1
        t = np.clip((i - i0) / float(max(1, i1 - i0)), 0.0, 1.0)
        s = t * t * (3 - 2 * t)        # smoothstep，避免过渡处出现折点
        ev = base_ev + (grade_delta_ev if grade else 0.0) + ev0 + (ev1 - ev0) * s
        txt = re.sub(r'crs:Exposure2012="[^"]*"', 'crs:Exposure2012="%+.2f"' % ev, base)
        if grade:                     # 把调色向导的结果覆盖进每一帧
            for key, xk in (("highlights", "Highlights2012"), ("shadows", "Shadows2012"),
                            ("vibrance", "Vibrance"), ("saturation", "Saturation"),
                            ("dehaze", "Dehaze")):
                if key in grade:
                    txt = re.sub(r'crs:%s="[^"]*"' % xk,
                                 'crs:%s="%+d"' % (xk, int(round(grade[key]))), txt)
        with open(os.path.join(raw, stem + ".xmp"), "w", encoding="utf-8", newline="") as fh:
            fh.write(txt)

    # 清理工作区里不属于本次素材的旧帧（素材变少/换名时必须做，否则会多渲）
    want = {os.path.basename(f) for f in fs}
    removed = 0
    try:
        for n in os.listdir(raw):
            stem, ext = os.path.splitext(n)
            if ext.lower().lstrip(".") not in RAW_EXTS:
                continue
            if n not in want:
                for p2 in (os.path.join(raw, n), os.path.join(raw, stem + ".xmp"),
                           os.path.join(out, stem + ".jpg")):
                    if os.path.isfile(p2):
                        os.remove(p2)
                removed += 1
        if removed:
            log("清理旧帧 %d 个（不属于当前素材）" % removed)
    except Exception as e:
        log("清理旧帧失败：%s" % e)

    meta = dict(src=src, work=work, look=look or "(neutral)", n=len(fs), ev=[ev0, ev1],
                ev_frames=[i0, i1], long=args.long, aspect=args.aspect, width=args.width,
                grade=grade, sig=signature(base, ev0, ev1, i0, i1, grade))
    with open(os.path.join(work, "job.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)

    log("素材   %d 帧  (%s)" % (len(fs), src))
    if not look:
        log("调色   （无预设，使用中性参数 + 向导）")
    log("工作区 %s   (硬链接 %d 个, 复制 %d 个)" % (work, len(fs) - linked, linked))
    log("曝光   %.2f → %.2f EV，第 %d 帧起过渡到第 %d 帧" % (ev0, ev1, i0, i1))
    log("下一步： python tlflow.py render --work \"%s\"" % work)
    return work


def default_work(src):
    """工作区位置：默认不进 C 盘，按素材目录唯一命名。

    规则（可用环境变量 TLFLOW_WORK_ROOT 覆盖）：
      · 素材在 C 盘 → 放 D:\\_tlflow_work（C 盘只留系统）
      · 素材在 D/E 等 → 放该盘的 _tlflow_work（同盘可硬链接，零拷贝）
      · 其它磁盘都不存在时，才退回素材所在盘
    """
    import hashlib
    root = os.environ.get("TLFLOW_WORK_ROOT", "").strip()
    src_drive = (os.path.splitdrive(os.path.abspath(src))[0] or "C:").upper()
    if not root:
        if src_drive == "C:":
            for d in ("D:", "E:", "F:"):
                if os.path.isdir(d + os.sep):
                    root = d + os.sep + "_tlflow_work"
                    break
        if not root:
            root = src_drive + os.sep + "_tlflow_work"
    name = os.path.basename(os.path.abspath(src)).strip("\\/") or "root"
    name = "".join(ch for ch in name if ch not in '\\/:*?"<>|')[:24]
    h = hashlib.sha1(os.path.abspath(src).lower().encode("utf-8")).hexdigest()[:6]
    return os.path.join(root, "%s_%s" % (name, h))


def signature(base_xmp, ev0, ev1, i0, i1, grade):
    """调色参数一改，签名就变，旧的渲染结果自动作废（移到 out_stale_*）。"""
    h = hashlib.sha1()
    h.update(base_xmp.encode("utf-8"))
    h.update(("%.3f|%.3f|%d|%d|%s" % (ev0, ev1, i0, i1, sorted((grade or {}).items()))).encode())
    return h.hexdigest()[:12]


# ---------------------------------------------------------------- render
# 生成 job.jsx 并用 COM 驱动 Photoshop 静默出图，支持断点续跑

JSX_HEAD = """#target photoshop
app.displayDialogs = DialogModes.NO;
var FILES = [
%s
];
var OUTDIR = "%s";
var LOGP = "%s";
var LONG = %d, SHORT = %d;  // SHORT 仅保留兼容
function w(s) { var f = new File(LOGP); f.open("a"); f.writeln(s); f.close(); }
if (new File(LOGP).exists) new File(LOGP).remove();
w("START " + FILES.length);
for (var i = 0; i < FILES.length; i++) {
    var src = new File(FILES[i]);
    var dst = new File(OUTDIR + src.name.replace(/\\.RAF$/i, ".jpg"));
    if (dst.exists && dst.length > 20000) { w("SKIP " + i + " " + dst.name); continue; }
    var t0 = new Date().getTime();
    try {
        var doc = app.open(src);
        var dw = doc.width.as("px"), dh = doc.height.as("px");
        var sc = LONG / (dw > dh ? dw : dh);
        doc.resizeImage(UnitValue(Math.round(dw * sc), "px"),
                        UnitValue(Math.round(dh * sc), "px"), null,
                        ResampleMethod.BICUBICSHARPER);
        var opt = new JPEGSaveOptions();
        opt.quality = 12; opt.embedColorProfile = true;
        opt.formatOptions = FormatOptions.STANDARDBASELINE;
        doc.saveAs(dst, opt, true, Extension.LOWERCASE);
        doc.close(SaveOptions.DONOTSAVECHANGES);
        w("OK " + i + " " + dst.name + " " + ((new Date().getTime() - t0) / 1000).toFixed(1));
    } catch (e) {
        w("ERR " + i + " " + src.name + " :: " + e.message);
        try { app.activeDocument.close(SaveOptions.DONOTSAVECHANGES); } catch (e2) {}
    }
}
w("DONE");
"""


def cmd_render(args):
    work = os.path.abspath(args.work)
    meta_p = os.path.join(work, "job.json")
    if not os.path.isfile(meta_p):
        raise SystemExit("没找到 job.json，先跑 prepare：%s" % work)
    meta = json.load(open(meta_p, encoding="utf-8"))
    raw, out = os.path.join(work, "raw"), os.path.join(work, "out")
    files = sorted(f for f in glob.glob(os.path.join(raw, "*.RAF")))
    if args.limit:
        files = files[:args.limit]

    # 调色/曝光参数变了就让旧结果失效，避免"续跑"把新调色当成已完成
    sig = meta.get("sig", "")
    sigf = os.path.join(out, "_sig.txt")
    old = open(sigf, encoding="utf-8").read().strip() if os.path.isfile(sigf) else ""
    if old != sig:
        stale = [f for f in glob.glob(os.path.join(out, "*.jpg"))]
        if stale:
            box = os.path.join(out, "out_stale_" + time.strftime("%H%M%S"))
            os.makedirs(box, exist_ok=True)
            for f in stale:
                shutil.move(f, os.path.join(box, os.path.basename(f)))
            log("参数已变，%d 张旧图移到 %s" % (len(stale), box))
        with open(sigf, "w", encoding="utf-8") as fh:
            fh.write(sig)

    long_side = meta.get("long") or 5824
    ratio = 3 / 4 if meta.get("aspect") == "4:3" else 9 / 16
    short_side = int(round(long_side * ratio / 2)) * 2

    # ExtendScript 没有 JSON，直接把路径写进脚本；脚本放临时目录避免中文路径问题
    tmp = tempfile.gettempdir()
    jsx = os.path.join(tmp, "tlflow_job.jsx")
    logp = os.path.join(tmp, "tlflow_render.log").replace("\\", "/")
    arr = ",\n".join('  "%s"' % f.replace("\\", "/") for f in files)
    with open(jsx, "w", encoding="utf-8") as fh:
        fh.write(JSX_HEAD % (arr, out.replace("\\", "/") + "/", logp, long_side, short_side))

    ver = find_photoshop()
    if not ver:
        raise SystemExit("无法连接 Photoshop（需要已安装并能正常启动的 PS）")
    log("Photoshop %s  渲染 %d 帧 → %s" % (ver, len(files), out))
    log("预计约 %s（按每帧 10 秒估，实际会随时修正）" % _dur(len(files) * 10))

    t0 = time.time()
    ps = ("$ErrorActionPreference='Stop'; "
          "$ps = New-Object -ComObject Photoshop.Application; "
          "$ps.DoJavaScriptFile('%s')" % jsx.replace("\\", "/"))
    proc = subprocess.Popen(["powershell", "-NoProfile", "-Command", ps],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    logf = os.path.join(tmp, "tlflow_render.log")
    total = len(files)
    last_done = -1
    while proc.poll() is None:
        time.sleep(5)
        done = newcnt = 0
        try:
            for line in open(logf, encoding="utf-8", errors="ignore"):
                if line.startswith(("OK ", "SKIP ", "ERR ")):
                    done += 1
                    if line.startswith("OK "):
                        newcnt += 1
        except Exception:
            pass
        if done == last_done or done == 0:
            continue
        last_done = done
        el = time.time() - t0
        per = el / max(done, 1)
        eta = per * (total - done)
        log("  %d/%d 帧  已用 %s  剩余约 %s  (%.1f 秒/帧)" % (
            done, total, _dur(el), _dur(eta), per))

    ok = skip = err = 0
    finished = False
    if os.path.exists(logf):
        for line in open(logf, encoding="utf-8", errors="ignore"):
            if line.startswith("OK "):
                ok += 1
            elif line.startswith("SKIP "):
                skip += 1
            elif line.startswith("ERR "):
                err += 1
                log("  " + line.strip())
            elif line.startswith("DONE"):
                finished = True
    log("完成：新渲 %d，跳过 %d，失败 %d，用时 %s" % (ok, skip, err, _dur(time.time() - t0)))

    # Photoshop 被关掉/崩溃时，脚本会在中途停下且不报错，这里必须显式发现它
    if not finished or (ok + skip) < len(files):
        log("")
        log("渲染被中断：已完成 %d / %d 帧。" % (ok + skip, len(files)))
        log("常见原因：Photoshop 被关闭或崩溃、机器睡眠、被安全软件拦截。")
        log("处理好后重新运行即可，已渲好的帧会自动跳过。")
        raise SystemExit(2)
    if err:
        log("有失败帧，检查后重跑 render 会自动续跑")
    log("下一步： python tlflow.py assemble --work \"%s\"" % work)


# ---------------------------------------------------------------- assemble

def cmd_assemble(args):
    work = os.path.abspath(args.work)
    args.keep_jpegs = not getattr(args, "no_jpegs", False)
    meta_p = os.path.join(work, "job.json")
    meta = json.load(open(meta_p, encoding="utf-8")) if os.path.isfile(meta_p) else {}
    out = os.path.join(work, "out")
    allowed = {os.path.splitext(os.path.basename(f))[0].lower()
               for f in glob.glob(os.path.join(work, "raw", "*.RAF"))}
    seen = {}
    for pat in ("*.jpg", "*.JPG"):
        for f in glob.glob(os.path.join(out, pat)):
            if allowed and os.path.splitext(os.path.basename(f))[0].lower() not in allowed:
                continue
            seen[os.path.normcase(f)] = f
    fs = [seen[k] for k in sorted(seen)]
    if not fs:
        raise SystemExit("没有渲染结果，先跑 render")

    width = args.width or meta.get("width") or 3840
    aspect = (args.aspect or meta.get("aspect") or "auto").strip().lower()
    if aspect in ("auto", "orig", "original"):
        # 长边固定为 width，另一边按素材实际比例（横竖都能用）
        try:
            with Image.open(fs[0]) as _im:
                w0, h0 = _im.size
                _ct = float(getattr(args, "crop_top", 0) or 0)
                _cb = float(getattr(args, "crop_bottom", 0) or 0)
                h0 = max(32, int(h0 * (1 - _ct - _cb)))
        except Exception:
            w0, h0 = 4, 3
        if w0 >= h0:
            w_out = width
            h_out = int(round(width * h0 / float(w0) / 2)) * 2
        else:
            h_out = width
            w_out = int(round(width * w0 / float(h0) / 2)) * 2
        width, height = w_out, h_out
        log("画幅：长边 %d，按素材原比例 → %d×%d" % (args.width or meta.get("width") or 3840,
                                                     width, height))
    elif aspect == "16:9":
        height = int(round(width * 9 / 16 / 2)) * 2
    elif aspect == "3:2":
        height = int(round(width * 2 / 3 / 2)) * 2
    else:
        height = int(round(width * 3 / 4 / 2)) * 2

    # 1) 测亮度
    log("测亮度 %d 帧 ..." % len(fs))
    m = []
    for f in fs:
        im = Image.open(f)
        im.draft("RGB", (480, 480))
        im = im.convert("RGB")
        im.thumbnail((480, 480), Image.BILINEAR)
        m.append(float(luma(np.asarray(im, np.float32) / 255.0).mean()))
    m = np.array(m)
    ref = smooth(m, 9.0)
    gain = 1.0 + (ref / m - 1.0) * args.deflicker
    gain = np.clip(smooth(gain, 1.5), 0.7, 1.6)
    if len(m) > 1:
        jb = np.abs(np.diff(m)) / m[1:]
        ja = np.abs(np.diff(m * gain)) / (m * gain)[1:]
    else:
        jb = ja = np.array([0.0])       # 单帧时不计算帧间跳变
    log("亮度 %.3f → %.3f（%.2f EV）  帧间跳变 最大 %.2f%%→%.2f%%  均值 %.2f%%→%.2f%%" % (
        m[0], m[-1], np.log2(m[0] / m[-1]),
        jb.max() * 100, ja.max() * 100, jb.mean() * 100, ja.mean() * 100))

    # 2) 逐帧：增益 → 缩放/裁切 → 色彩空间 → PNG
    seq = os.path.join(work, "seq")
    os.makedirs(seq, exist_ok=True)
    srgb = ImageCms.createProfile("sRGB")
    t0 = time.time()
    for i, f in enumerate(fs):
        src = Image.open(f)
        icc = src.info.get("icc_profile")
        im = src.convert("RGB")
        if args.deflicker > 0 and abs(gain[i] - 1.0) > 1e-4:
            a = np.clip(np.asarray(im, np.float32) / 255.0 * gain[i], 0, 1)
            im = Image.fromarray((a * 255 + 0.5).astype(np.uint8), "RGB")
        for _ in range(2):        # 两次 Lanczos 比一次暴力缩小更干净
            if im.width > width * 2:
                im = im.resize((im.width // 2, im.height // 2), Image.LANCZOS)
        ct = float(getattr(args, "crop_top", 0) or 0)
        cb = float(getattr(args, "crop_bottom", 0) or 0)
        if ct or cb:
            _w, _h = im.size
            _t, _b = int(_h * ct), int(_h * cb)
            if _h - _t - _b > 32 and _w > 32:
                im = im.crop((0, _t, _w, _h - _b))
        iw, ih = im.size
        s = max(width / iw, height / ih)
        nw, nh = int(round(iw * s)), int(round(ih * s))
        im = im.resize((nw, nh), Image.LANCZOS)
        left, top = (nw - width) // 2, (nh - height) // 2
        im = im.crop((left, top, left + width, top + height))
        if icc:
            try:
                im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(
                    __import__("io").BytesIO(icc)), srgb, outputMode="RGB", renderingIntent=1)
            except Exception:
                pass
        im.save(os.path.join(seq, "%04d.png" % i), compress_level=1)
        if i % 20 == 0:
            log("  渲染 %3d/%d  %.0fs" % (i, len(fs), time.time() - t0))

    # 3) 编码
    ff = find_ffmpeg()
    dur = len(fs) / 25.0
    outfile = args.out or os.path.join(os.path.dirname(work),
                                       "timelapse_%s_%dx%d.mp4" % (time.strftime("%Y%m%d"),
                                                                   width, height))
    vf = "fade=t=in:st=0:d=%.2f,fade=t=out:st=%.2f:d=%.2f,format=yuv420p" % (
        args.fade, max(0.01, dur - args.fade), args.fade)
    fps = str(getattr(args, "fps", 0) or meta.get("fps") or 25)
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "warning", "-framerate", fps,
           "-i", os.path.join(seq, "%04d.png")]
    music_path = args.music
    if music_path and music_path.strip().lower() == "auto":
        # --music auto：生成一段与成片等长的原创配乐（无版权，可商用）
        from . import music as musicmod
        os.makedirs(os.path.join(work, "music"), exist_ok=True)
        music_path = os.path.join(work, "music", "auto_%s.wav" % args.music_style)
        musicmod.generate(music_path, style=args.music_style, dur=dur)
        log("已生成配乐 %s（%s 风格，%.2fs）" % (os.path.basename(music_path),
                                                args.music_style, dur))
    if music_path:
        cmd += ["-i", os.path.abspath(music_path)]     # 所有输入必须在输出选项之前
    cmd += ["-vf", vf]
    if music_path:
        af = []
        if abs(args.music_vol) > 1e-6:
            af.append("volume=%.1fdB" % args.music_vol)
        af.append("afade=t=in:st=0:d=0.9")
        af.append("afade=t=out:st=%.2f:d=2.2" % max(0.1, dur - 2.4))
        af.append("apad")
        cmd += ["-af", ",".join(af), "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-t", "%.3f" % dur,      # 精确截断，避免 apad/-shortest 把容器撑长
            "-c:v", "libx264", "-preset", "slow", "-crf", str(args.crf),
            "-profile:v", "high", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart", outfile]
    log("编码 %s" % os.path.basename(outfile))
    rc = subprocess.run(cmd).returncode
    if rc != 0:
        raise SystemExit("编码失败，返回码 %d" % rc)
    size = os.path.getsize(outfile) / 1024 / 1024
    log("成片 %s  %.1f MB  %d×%d  %.2fs" % (outfile, size, width, height, dur))
    report = os.path.join(work, "report.txt")
    with open(report, "w", encoding="utf-8") as fh:
        fh.write("frames %d\nluma %.3f -> %.3f (%.2f EV)\njump %.2f%% -> %.2f%%\n"
                 "output %s\nsize %.1f MB\n" % (len(fs), m[0], m[-1], np.log2(m[0] / m[-1]),
                                                jb.max() * 100, ja.max() * 100, outfile, size))
    log("报告 %s" % report)

    # 调色后的 JPG 也放到素材目录，方便随时翻看（同盘硬链接，不额外占空间）
    if getattr(args, "keep_jpegs", True):
        try:
            src_dir = meta.get("src") or ""
            if src_dir and os.path.isdir(src_dir):
                dst_dir = os.path.join(src_dir, "延时出片", "调色帧")
                os.makedirs(dst_dir, exist_ok=True)
                n_link = n_copy = 0
                for name in sorted(os.listdir(out)):
                    if not name.lower().endswith(".jpg"):
                        continue
                    a = os.path.join(out, name)
                    b = os.path.join(dst_dir, name)
                    if os.path.exists(b):
                        os.remove(b)
                    try:
                        os.link(a, b)
                        n_link += 1
                    except Exception:
                        shutil.copy2(a, b)
                        n_copy += 1
                log("调色帧 %d 张 → %s（硬链接 %d，复制 %d）" % (
                    n_link + n_copy, dst_dir, n_link, n_copy))
        except Exception as e:
            log("导出调色帧失败：%s" % e)


def cmd_all(args):
    """prepare → render → assemble 一条命令跑完。"""
    work = cmd_prepare(args)
    log("")
    cmd_render(argparse.Namespace(work=work, limit=args.limit))
    log("")
    cmd_assemble(argparse.Namespace(work=work, width=args.width, aspect=args.aspect,
                                    crf=args.crf, deflicker=args.deflicker,
                                    fade=args.fade, out=args.out,
                                    music=args.music, music_vol=args.music_vol,
                                    music_style=args.music_style))


def cmd_tune(args):
    """渲 1 帧当基准 → 九宫格微调 → 写 grade.json。"""
    work = os.path.abspath(args.work)
    if not os.path.isfile(os.path.join(work, "job.json")):
        raise SystemExit("先跑 prepare 建立工作区：%s" % work)
    log("先渲 1 帧作为调色基准 ...")
    cmd_render(argparse.Namespace(work=work, limit=1))
    outs = sorted(glob.glob(os.path.join(work, "out", "*.jpg")))
    if not outs:
        raise SystemExit("没有渲染出基准帧")
    base = outs[0]
    stem = os.path.splitext(os.path.basename(base))[0]
    xmp = os.path.join(work, "raw", stem + ".xmp")
    if not os.path.isfile(xmp):
        raise SystemExit("找不到对应 xmp: %s" % xmp)
    gj = os.path.join(work, "grade.json")
    if getattr(args, "console", False):
        log("调色微调（命令行模式）...")
        from . import grade as grademod
        grademod.run(base, gj)
    else:
        log("正在打开调色向导 ...")
        from . import grade_web
        grade_web.run(base, xmp, gj)
    log("")
    log("调色参数已写入 %s" % gj)
    log("下一步：用新参数重跑全流程")
    log("  python tlflow.py all --src \"<素材目录>\" --look \"<xmp>\" --grade \"%s\"" % gj)


# ---------------------------------------------------------------- wizard

def cmd_wizard(args):
    log("=" * 56)
    log(" 延时自动流程 · 向导")
    log("=" * 56)
    src = input("1) RAF 素材目录（例 E:\\raf）: ").strip().strip('"')
    fs = frames_in(src)
    log("   找到 %d 帧" % len(fs))
    look = input("2) 你在 Camera Raw 调好的那一帧的 .xmp 路径\n"
                 "   （就在那张 RAF 旁边，同名）: ").strip().strip('"')
    aspect = (input("3) 画幅  [4:3 全幅 / 16:9 裁切]  默认 4:3: ").strip() or "4:3")
    width = (input("4) 输出宽度 [默认 3840]: ").strip() or "3840")
    ev = (input("5) 曝光过渡 起:止（例 0.05:-0.10，直接回车=不变）: ").strip() or "0.05:0.05")
    music = input("6) 配乐文件（mp3/wav，回车=不要）: ").strip().strip('"')
    work = default_work(src)
    args2 = argparse.Namespace(src=src, look=look, work=work, ev=ev, limit=0,
                               ev_start_frame=0, ev_end_frame=0, long=5824,
                               aspect=aspect, width=int(width))
    cmd_prepare(args2)
    log("\n开始 Photoshop 批渲（可以离开，别开 Photoshop）...")
    cmd_render(argparse.Namespace(work=work, limit=0))
    log("\n开始合成 ...")
    cmd_assemble(argparse.Namespace(work=work, width=int(width), aspect=aspect, crf=16,
                                    deflicker=0.6, fade=0.4, out=None,
                                    music=music or None, music_vol=0))


# ---------------------------------------------------------------- main

def _cmd_doctor(args):
    from . import onboard
    return onboard.cmd_doctor(args)


def _cmd_start(args):
    from . import onboard
    return onboard.cmd_start(args)


def main():
    ap = argparse.ArgumentParser(description="延时摄影自动流程")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("prepare", help="建工作区 + 生成逐帧 sidecar")
    p.add_argument("--src", required=True)
    p.add_argument("--look", default="", help="调好的 .xmp（省略则用中性参数）")
    p.add_argument("--profile", default="", help="相机配置文件（滤镜）")
    p.add_argument("--grade", default="", help="grade.py 输出的 json")
    p.add_argument("--work", default="")
    p.add_argument("--ev", default="0:0", help="起:止 曝光斜坡增量（基准曝光来自 sidecar）")
    p.add_argument("--ev-start-frame", type=int, default=0)
    p.add_argument("--ev-end-frame", type=int, default=0)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--long", type=int, default=5824, help="导出长边像素")
    p.add_argument("--aspect", default="auto", help="auto/4:3/3:2/16:9")
    p.add_argument("--width", type=int, default=3840)
    p.set_defaults(func=cmd_prepare)

    p = sub.add_parser("render", help="驱动 Photoshop 批渲")
    p.add_argument("--work", required=True)
    p.add_argument("--limit", type=int, default=0)
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("assemble", help="防闪烁 + 缩放 + 编码")
    p.add_argument("--work", required=True)
    p.add_argument("--width", type=int, default=0)
    p.add_argument("--aspect", default="")
    p.add_argument("--crf", type=int, default=16)
    p.add_argument("--fps", type=int, default=25, choices=[12, 15, 20, 24, 25, 30])
    p.add_argument("--crop-top", type=float, default=0.0, help="先切掉顶部比例，如 0.06")
    p.add_argument("--crop-bottom", type=float, default=0.0, help="先切掉底部比例")
    p.add_argument("--no-jpegs", action="store_true", help="不在素材目录留调色后的 JPG")
    p.add_argument("--deflicker", type=float, default=0.6)
    p.add_argument("--fade", type=float, default=0.4)
    p.add_argument("--music", default="", help="配乐路径；填 auto 则自动生成")
    p.add_argument("--music-style", default="air", choices=["air", "warm", "pulse"])
    p.add_argument("--music-vol", type=float, default=0.0)
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_assemble)

    p = sub.add_parser("all", help="prepare+render+assemble 一条命令跑完")
    p.add_argument("--src", required=True)
    p.add_argument("--look", default="", help="调好的 .xmp（省略则用中性参数）")
    p.add_argument("--grade", default="", help="grade.py 输出的 json")
    p.add_argument("--work", default="")
    p.add_argument("--ev", default="0:0", help="起:止 曝光斜坡增量")
    p.add_argument("--ev-start-frame", type=int, default=0)
    p.add_argument("--ev-end-frame", type=int, default=0)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--long", type=int, default=5824)
    p.add_argument("--aspect", default="auto", help="auto/4:3/3:2/16:9")
    p.add_argument("--width", type=int, default=3840)
    p.add_argument("--crf", type=int, default=16)
    p.add_argument("--fps", type=int, default=25, choices=[12, 15, 20, 24, 25, 30])
    p.add_argument("--crop-top", type=float, default=0.0, help="先切掉顶部比例，如 0.06")
    p.add_argument("--crop-bottom", type=float, default=0.0, help="先切掉底部比例")
    p.add_argument("--no-jpegs", action="store_true", help="不在素材目录留调色后的 JPG")
    p.add_argument("--deflicker", type=float, default=0.6)
    p.add_argument("--fade", type=float, default=0.4)
    p.add_argument("--music", default="", help="配乐路径；填 auto 则自动生成")
    p.add_argument("--music-style", default="air", choices=["air", "warm", "pulse"])
    p.add_argument("--music-vol", type=float, default=0.0)
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_all)

    p = sub.add_parser("tune", help="渲 1 帧 + 九宫格微调调色")
    p.add_argument("--work", required=True)
    p.set_defaults(func=cmd_tune)

    p = sub.add_parser("doctor", help="环境自检（Photoshop / ffmpeg / 依赖）")
    p.set_defaults(func=_cmd_doctor)

    p = sub.add_parser("start", help="一键流程：选文件夹 → 调色 → 出片")
    p.add_argument("path", nargs="?", default="", help="照片文件夹（可把文件夹拖到图标上）")
    p.add_argument("--src", default="", help="照片文件夹（等同位置参数）")
    p.add_argument("--pick", action="store_true", help="强制弹出文件夹选择框")
    p.add_argument("--look", default="", help="调好的 .xmp（省略则自动找首帧旁边的）")
    p.add_argument("--work", default="")
    p.add_argument("--grade", default="")
    p.add_argument("--ev", default="0:0")
    p.add_argument("--ev-start-frame", type=int, default=0)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--long", type=int, default=5824)
    p.add_argument("--aspect", default="auto", help="auto/4:3/3:2/16:9")
    p.add_argument("--width", type=int, default=3840)
    p.add_argument("--crf", type=int, default=16)
    p.add_argument("--fps", type=int, default=25, choices=[12, 15, 20, 24, 25, 30])
    p.add_argument("--crop-top", type=float, default=0.0, help="先切掉顶部比例，如 0.06")
    p.add_argument("--crop-bottom", type=float, default=0.0, help="先切掉底部比例")
    p.add_argument("--no-jpegs", action="store_true", help="不在素材目录留调色后的 JPG")
    p.add_argument("--deflicker", type=float, default=0.6)
    p.add_argument("--fade", type=float, default=0.4)
    p.add_argument("--music", default="auto", help="auto 或音频路径，默认 auto")
    p.add_argument("--music-style", default="air", choices=["air", "warm", "pulse"])
    p.add_argument("--no-tune", action="store_true", help="跳过调色向导")
    p.add_argument("--no-filter", action="store_true", help="跳过选滤镜")
    p.add_argument("--console", action="store_true", help="调色向导用命令行模式")
    p.add_argument("--out", default="")
    p.set_defaults(func=_cmd_start)

    p = sub.add_parser("wizard", help="交互式全流程")
    p.set_defaults(func=cmd_wizard)

    ap.add_argument("--wizard", action="store_true")
    a = ap.parse_args()
    if not getattr(a, "func", None):
        a = argparse.Namespace(cmd="wizard", func=cmd_wizard)
    a.func(a)


if __name__ == "__main__":
    main()




























