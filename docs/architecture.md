# 架构说明

## 为什么是"扫盘 + 驱动 Photoshop"而不是自己写 RAW 引擎

自研 RAW 解码（libraw/rawpy）能出图，但**拿不到 Camera Raw 的相机配置文件**（Velvia、PROVIA、
NOSTALGIC Neg 等）。这类配置文件是 Adobe 的私有实现，自己写等于重新发明一遍调色。

所以 tlflow 的定位是**调度器**：

```
素材目录 ──► sidecar 生成器 ──► Photoshop(ACR) ──► JPEG ──► 后处理 ──► 编码
```

颜色永远由 ACR 决定，工具只负责"把什么参数喂给哪一帧"。

## 关键机制

### 1. 逐帧 sidecar

ExtendScript 没有 JSON，所以每一批任务会把文件列表和输出目录**直接生成成一份 .jsx**，
交给 `DoJavaScriptFile` 执行。脚本内置：

- 断点续跑（输出文件 > 20KB 就跳过）
- 逐帧日志（OK / SKIP / ERR + 耗时）
- 异常时关闭文档，不污染下一帧

### 2. 参数签名

`job.json` 里存一份 `sig`（sha1 of xmp 模板 + 曝光斜坡 + 调色覆盖）。
`render` 发现签名变了就把旧 JPEG 移到 `out/out_stale_<time>/`，
避免"改了颜色但只重渲了部分帧"导致的新旧混剪。

### 3. 顺序很重要

```
解码 ──► ACR 上色 ──► 曝光/增益 ──► 画幅缩放 ──► ICC 转 sRGB ──► PNG ──► x264
```

把亮度增益放在上色**之前**，画面会被推到 ACR 曲线的高光段，整片发粉 —— 早期版本踩过。

### 4. 色彩管理

ACR 按 Photoshop 的工作空间出图（常见是 Display P3）。视频没有 profiles，
所以必须在编码前 **P3 → sRGB** 转换，否则播放器按 bt709 解释会明显偏饱和。

### 5. 防闪烁

```
luma[i] ──► smooth(sigma=9帧) ──► gain = lerp(1, target/luma, deflicker)
```

只压高频抖动，保留缓慢的自然变暗；帧数足够时 sigma 取 9 帧（约 45 秒素材）刚好。

## 数据流

```
src/*.RAF ──hardlink──► work/raw/*.RAF
                      └► work/raw/*.xmp      (逐帧参数)
                                │
                        Photoshop 静默批渲
                                ▼
                        work/out/*.jpg         (P3，JPEG q12)
                                │
                        测亮度/防闪烁/缩放/转 sRGB
                                ▼
                        work/seq/*.png
                                │
                            ffmpeg
                                ▼
                      成片 mp4（bt709）
```