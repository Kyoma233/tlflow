# tlflow

> 延时摄影自动流程：在一张 RAW 上调好颜色，自动套用到整批素材，
> 输出带防闪烁与配乐的 4K 成片。**不需要 Lightroom，不需要 LRTimelapse。**

![成片](docs/images/hero.jpg)

![时间线](docs/images/timeline.jpg)

![预览](docs/images/preview.gif)

**▶ [1080p 完整演示](https://github.com/anjuju3337/tlflow/releases/download/v0.1.0/tlflow-demo-1080p.mp4)**（5.7 MB）

---

## 支持的文件

只接受 **相机原始文件（RAW）**，按扩展名识别：

`
RAF  NEF  CR2  CR3  ARW  ORF  RW2  DNG  SRW  PEF  X3F  等
`

JPEG / PNG / TIFF 会被忽略并提示——它们已经被相机渲染过，再调色会失真。

## 依赖

| 项目 | 说明 |
|---|---|
| Windows | 通过 COM 驱动 Photoshop |
| Photoshop | 提供 Camera Raw 渲染引擎（能识别你的相机即可） |
| Python 3.8+ | `numpy`、`Pillow` |
| ffmpeg | 放在 PATH、仓库根目录，或设置 `FFMPEG` 环境变量 |

## 安装

```bat
git clone https://github.com/anjuju3337/tlflow.git
cd tlflow
pip install -e .
```

## 快速开始

```bat
tlflow doctor     :: 自检：Photoshop / ffmpeg / 依赖
tlflow start      :: 选文件夹 → 调色 → 出片
```

`start` 会依次做：

1. 弹出文件夹选择窗口（不用手输路径）
2. 扫描 RAW，找到里面第一帧
3. 如果还没有调好的 `.xmp`，提示你在 Camera Raw 里调一帧
4. 打开调色向导：浏览器里点三轮九宫格
5. 渲染全部帧 → 防闪烁 → 编码 → 配乐 → 出片

全程只需要：**选文件夹、在 ACR 里调色、点三下格子**。

## 分步执行（进阶）

先在 Camera Raw 里挑一帧调到满意，点「完成」，旁边会生成同名 `.xmp`。

```bat
:: 1) 建工作区 + 逐帧参数
tlflow prepare --src "D:\shots" --look "D:\shots\IMG_0001.xmp"

:: 2) 调色向导（可选）：浏览器里点选三轮
tlflow tune --work "D:\_tlflow_work"

:: 3) 渲染 + 合成
tlflow all --src "D:\shots" --look "D:\shots\IMG_0001.xmp" ^
           --grade "D:\_tlflow_work\grade.json" --music auto
```

---

## 调色向导

`tlflow tune` 会启动一个只监听本机的页面，自动在浏览器里打开：

![调色向导](docs/images/wizard.jpg)

每轮 9 格，点一下选中、点「下一步」；三轮结束自动写回参数。
中间那格永远是"你现在的样子"，所以整个过程是在已有调色上做增量。

不喜欢网页的话：`tlflow tune --work ... --console` 回到命令行选格子。

## 主要命令

| 命令 | 作用 |
|---|---|
| `tlflow doctor` | 环境自检，缺什么会告诉你 |
| `tlflow start` | 一键：选文件夹 → 调色 → 出片 |
| `tlflow prepare` | 只建工作区与逐帧参数 |
| `tlflow tune` | 只做调色向导 |
| `tlflow render` | 只驱动 Photoshop 渲染 |
| `tlflow assemble` | 只做防闪烁与编码 |
| `tlflow all` | prepare + render + assemble |

## 参数

| 参数 | 说明 | 默认 |
|---|---|---|
| `--aspect` | `4:3` 全画幅 / `16:9` 裁切 / `3:2` | `4:3` |
| `--width` | 输出宽度 | `3840` |
| `--crf` | x264 质量（越小越好） | `16` |
| `--deflicker` | 0=不处理，1=完全压平 | `0.6` |
| `--fade` | 首尾淡入淡出秒数 | `0.4` |
| `--limit` | 只处理前 N 帧（试跑） | 全部 |
| `--music` | 配乐路径，或 `auto` 自动生成 | 无 |
| `--music-style` | `air` / `warm` / `pulse` | `air` |
| `--ev` | 曝光过渡，如 `0.05:-0.10` | 不变 |

## 曝光过渡

固定参数在日落尾段会过度处理，用逐帧参数插值解决：

```bat
--ev "0.05:-0.10" --ev-start-frame 140
```

逐帧写入配置，过渡处没有跳变。

## 配乐

```bat
--music "D:\music\sunset.mp3"     :: 自己的曲子
--music auto                      :: 现场合成，无版权，长度与成片一致
```

## 工作原理

1. **Camera Raw 没有命令行**，唯一宿主是 Photoshop。tlflow 用 COM 静默驱动 PS，
   让它读取每帧旁边的 `.xmp` 出图，不需要人工操作 PS。
2. **逐帧参数**由 `prepare` 写入；`tune` 的九宫格结果与曝光过渡都叠加在这里。
3. **防闪烁**只压高频抖动（默认 60%），保留自然的光线变化，不改颜色。

## 目录

```
src/tlflow/cli.py     命令行：prepare / tune / render / assemble / all
src/tlflow/grade.py   九宫格调色收敛
src/tlflow/music.py   配乐合成
src/tlflow/onboard.py 一键流程与自检（doctor / start）
tests/                单元测试（不依赖 PS/ffmpeg）
```

## 许可

MIT

