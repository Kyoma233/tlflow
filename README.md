# tlflow · 延时摄影自动流程

> 把一天的延时素材（几百张 RAW）变成**带调色、带防闪烁、带配乐的 4K 成片**，
> 全程只做 3 次选择。**不需要 Lightroom，也不需要 LRTimelapse。**

[English](README.en.md) · [架构说明](docs/architecture.md) · [踩过的坑](docs/pitfalls.md)

```
273 张 RAF ──► Camera Raw 渲染 ──► 逐帧调色/曝光斜坡 ──► 防闪烁 ──► 4K H.264 + 配乐
   (约 22 分钟素材)               (Photoshop 静默驱动)              (10.9 秒成片)
```

![成片](docs/images/hero.jpg)

<sub>富士 GFX100S · 273 帧 / 5 秒间隔 / 102 MP · 4:3 全画幅 3840×2880 · 25fps · 调色为 Camera Raw 中所见即所得</sub>

**时间线（同一段素材的 0.6s / 3.8s / 7.0s / 9.8s）：**

![时间线](docs/images/timeline.jpg)

**动态预览（10fps 压缩版，原片 25fps）：**

![预览](docs/images/preview.gif)

---

## 为什么需要 Photoshop

Camera Raw **没有命令行接口**，唯一能调用它渲染引擎的宿主就是 Photoshop。

tlflow 通过 COM 在后台静默驱动 PS（`app.displayDialogs = DialogModes.NO`），
PS 会自动读取每张 RAW 旁边的 `.xmp` 并出图 —— **你不需要操作 PS，它只是渲染引擎**。

这条链路在 GFX100S 的 273 帧上实测：**0 失败**，与手工在 ACR 里导出的结果逐像素差 **0.16/255**。

---

## 安装

```bat
:: 需要：Windows + Photoshop（任何能识别你相机的版本）+ Python 3.8+
git clone https://github.com/anjuju3337/tlflow.git
cd tlflow
pip install -e .

:: ffmpeg：任选一种
::   1) 放到仓库根目录 / 或 ffmpeg.exe 在 PATH 里
::   2) 设置环境变量 FFMPEG=D:\tools\ffmpeg.exe
::   3) 装过 LRTimelapse 的话会自动找到它自带的 ffmpeg
```

---

## 三步出片

先在 Camera Raw 里**挑一帧调到你满意**（曝光、高光、阴影、配置文件），点「完成」，
旁边会生成同名 `.xmp` —— 这是整套流程的颜色基石。

```bat
:: 1) 建工作区（同盘硬链接，不占额外空间）+ 逐帧 sidecar
tlflow prepare --src "E:\raf" --look "E:\raf\DSCF5069.xmp"

:: 2) 调色微调（可选但推荐）：三轮九宫格，只输入 1-9
tlflow tune --work "E:\_tlflow_work"

:: 3) 全量渲染 + 合成
tlflow all --src "E:\raf" --look "E:\raf\DSCF5069.xmp" ^
           --grade "E:\_tlflow_work\grade.json" ^
           --music "music.mp3"
```

输出：`timelapse_YYYYMMDD_3840x2880.mp4`（4:3 全画幅、25fps、CRF16、bt709）

---

## 调色为什么是"选格子"

按大多数人的实际情况：**初始曝光没问题，无非降高光、提阴影、加饱和、微调曝光**。
所以不给滑块，直接出 3×3 对比图：

| 轮次 | 维度 | 步长 |
|---|---|---|
| 1 | 高光 × 阴影 | ±40 |
| 2 | 在选中格附近收窄 | ±15 |
| 3 | 饱和度 × 曝光 | ±12 / ±0.12EV |

**中间那格永远等于"你现在的样子"**，整个过程是在你已有的调法上做增量，
不会推翻重来。三轮结束把增量叠加回 xmp 数值。

> 格子图是给人眼选方向的**近似预览**；最终成片仍由 Camera Raw 用同样的数值渲染。

---

## 日落过渡（holy grail）

固定参数做延时，天黑之后高光/阴影会被过度处理。tlflow 用**逐帧 sidecar 插值**解决：

```bat
--ev "0.05:-0.10"          :: 曝光从 +0.05 平滑降到 -0.10
--ev-start-frame 140       :: 第 140 帧开始过渡
```

smoothstep 曲线，一帧一个 xmp，所以画面上看不到跳变。

---

## 防闪烁

按**成片亮度**逐帧测 luma → 高斯平滑 → 反向增益，默认只压 60% 的抖动
（`--deflicker 0.6`），保留自然变暗趋势，且**不动颜色**。

---

## 配乐：可以完全自动

```bat
--music "D:\music\sunset.mp3"     :: 用你自己的曲子
--music auto                      :: 让 tlflow 现场合成一段（默认 air 风格）
--music auto --music-style warm    :: warm=温暖钢琴 / air=空灵氛围 / pulse=轻脉冲
```

自动配乐是**纯代码合成**（加法合成 + 卷积混响），**不采样任何现有音乐**，
所以没有版权问题、可以商用；长度与成片严格一致，首尾淡入淡出自动对齐。

## 常用参数

| 参数 | 说明 | 默认 |
|---|---|---|
| `--aspect` | `4:3` 全画幅 / `16:9` 裁切 / `3:2` | `4:3` |
| `--width` | 输出宽度 | `3840` |
| `--crf` | x264 质量（越小越好） | `16` |
| `--deflicker` | 0=不处理，1=完全压平 | `0.6` |
| `--fade` | 首尾淡入淡出秒数 | `0.4` |
| `--long` | PS 导出长边像素（4K 输出 5824 足够） | `5824` |
| `--limit` | 只处理前 N 帧（试跑用） | 全部 |
| `--music` | 配乐文件路径；填 `auto` 则自动生成 | 无 |
| `--music-style` | 自动配乐风格：`air` / `warm` / `pulse` | `air` |

---

## 断点续跑与失效

- 中断后重跑 `render` 会跳过已完成的帧
- **改调色参数后，旧帧自动作废**（移动到 `out/out_stale_*`），不会新旧混剪
- 参数签名存在 `job.json` 里，改任何一项都会触发重新渲染

---

## 已知限制

- 只支持**固定机位**延时，不处理运镜
- 逐帧 xmp 只能覆盖**全局**参数，局部蒙版会被压成平均值
- PS 批渲期间独占 Photoshop，不要同时修图
- 1 亿像素约 12 秒/帧（GFX100S），273 帧约 55 分钟
- 自带配乐生成器（`tlflow.music`）只是可选实验功能，音色偏简单

---

## 目录结构

```
src/tlflow/
  cli.py           子命令：prepare / tune / render / assemble / all / wizard
  grade.py         九宫格调色收敛
  music.py         可选：原创配乐合成（无版权素材）
tests/             纯函数单元测试（不碰 PS/ffmpeg）
docs/              架构与踩坑记录
examples/          开箱即用的 bat
```

---

## License

MIT

