# tlflow

> **延时摄影** RAW 批量调色出片工具（Windows + Photoshop）：选一个文件夹，自动调色、防闪烁、配乐，输出 4K 成片。
> 不需要 Lightroom，不需要 LRTimelapse，也不需要装 Python。

![成片](docs/images/hero.jpg)

![预览](docs/images/preview.gif)

## 下载即用（Windows，推荐）

**[⬇ tlflow_bundle.zip](https://github.com/anjuju3337/tlflow/releases/latest/download/tlflow_bundle.zip)**（约 70 MB）

> GitHub 在国内可能打不开，也可以用百度网盘：
> https://pan.baidu.com/s/1a62UTAEkwiSvr3QZgIg62g?pwd=y9uf 提取码 `y9uf`

1. 解压到任意位置
2. 双击 `tlflow.exe`
3. 选文件夹 → 选帧率 → 点「开始出片」

包里已经带了 Python 运行时和 ffmpeg，**唯一要求是电脑里有 Photoshop**（Camera Raw 在里面）。
详细步骤见包内的 `使用说明.txt`。

不想下载也行，往下看「从源码安装」。

---

## 支持的文件

只接受相机原始文件（RAW），按扩展名识别：

```
RAF  NEF  CR2  CR3  ARW  ORF  RW2  DNG  SRW  PEF  X3F  等
```

JPEG / PNG / TIFF 会被忽略并提示 —— 它们已被相机渲染过，再调色会失真。

## 整个流程

```
选文件夹 → 选帧率 → 选滤镜 → 四步调色 → 渲染 → 出片
```

成片落在 **照片文件夹\延时出片\** 里，长边 3840，画面比例跟原片一致（不裁切）。

### 1. 选帧率

弹窗里给 12 / 15 / 20 / 24 / 25 / 30 六档，选完立刻显示成片时长：

```
41 张 ÷ 25 帧/秒 ≈ 1.6 秒
```

### 2. 选滤镜

![选择滤镜](docs/images/filter.jpg)

按相机品牌列出可用的配置文件。默认会选中**你拍摄时用的胶片模拟**（从 RAW 的 EXIF 读出来），
拿不准就选带「推荐」标记的 **Adobe 风景**。

### 3. 四步调色

![调色向导](docs/images/wizard.jpg)

四个参数各自独立成一步，每步 9 个候选值，点一下选中：

| 步骤 | 候选值 |
|---|---|
| 阴影 | −20 −10 0 +10 +20 +30 +40 +50 +60 |
| 高光 | −60 −50 −40 −30 −20 −10 0 +10 +20 |
| 饱和度 | −10 −5 0 +5 +10 +15 +25 +30 +35 |
| 去除薄雾 | −10 −5 0 +5 +10 +15 +25 +30 +35 |

- 前面的选择会累积到后面
- 任意一步都能「上一步」回去改；最后的汇总页也能「返回修改」
- 按住「按住对比原图」，九宫格会变回未调色的原图，松手恢复

### 4. 渲染

窗口里显示 `137/273 帧  已用 22 分  剩余约 21 分`，中断了重新点开始会自动续跑。

## 依赖

| 项目 | 打包版 | 源码版 |
|---|---|---|
| Windows | ✓ | ✓ |
| Photoshop | **必需** | **必需** |
| Python 3.8+ | 已内置 | 需要 |
| ffmpeg | 已内置 | 需在 PATH 或设置 `FFMPEG` |

## 从源码安装

```bat
git clone https://github.com/anjuju3337/tlflow.git
cd tlflow
pip install -e .
```

```bat
tlflow doctor     :: 自检：Photoshop / ffmpeg / 依赖
tlflow start      :: 选文件夹 → 调色 → 出片
```

打包 exe：

```bat
pip install pyinstaller
pyinstaller --noconfirm --clean --onedir --windowed --name tlflow ^
  --paths src --hidden-import tlflow --hidden-import tlflow.app launcher.py
```

## 参数

| 参数 | 说明 | 默认 |
|---|---|---|
| `--width` | 输出**长边**像素 | `3840` |
| `--aspect` | `auto` 按原片比例 / `4:3` / `3:2` / `16:9` | `auto` |
| `--fps` | 12 / 15 / 20 / 24 / 25 / 30 | `25` |
| `--crf` | x264 质量（越小越好） | `16` |
| `--deflicker` | 0=不处理，1=完全压平 | `0.6` |
| `--fade` | 首尾淡入淡出秒数 | `0.4` |
| `--limit` | 只处理前 N 帧（试跑） | 全部 |
| `--music` | 配乐路径，或 `auto` 自动生成 | `auto` |
| `--music-style` | `air` / `warm` / `pulse` | `air` |
| `--ev` | 曝光过渡增量，如 `0:-0.15` | `0:0` |
| `--profile` | 指定相机配置文件 | 向导里选 |

## 命令行（进阶）

| 命令 | 作用 |
|---|---|
| `tlflow start` | 一键流程 |
| `tlflow prepare` | 只建工作区与逐帧参数 |
| `tlflow tune` | 只做调色向导 |
| `tlflow render` | 只驱动 Photoshop 渲染 |
| `tlflow assemble` | 只做防闪烁与编码 |
| `tlflow all` | prepare + render + assemble |
| `tlflow doctor` | 环境自检 |

已经有调好的 `.xmp` 时，把它放在首帧旁边（同名）即可，向导会在它基础上做增量：

```bat
tlflow start "D:\shots" --look "D:\shots\IMG_0001.xmp"
```

## 曝光过渡

固定参数在日落尾段会过度处理，可用逐帧增量平滑收掉：

```bat
--ev "0:-0.15" --ev-start-frame 140
```

逐帧写入配置，过渡处没有跳变。

## 配乐

```bat
--music auto                      :: 现场合成，无版权，长度与成片一致
--music "D:\music\sunset.mp3"     :: 用自己的曲子
```

## 工作原理

1. **Camera Raw 没有命令行**，唯一宿主是 Photoshop。tlflow 用 COM 静默驱动 PS，
   由它读取每帧旁边的 `.xmp` 出图 —— 全程后台，不需要人工操作 PS。
2. **调色参数完全由工具生成**：向导里的选择写进每一帧的 `.xmp`，所以不必事先在 ACR 里调一张。
3. **预览用近似算法**（亮度通道运算 + ACR 实测校准），成片始终由真实的 Camera Raw 渲染。
4. **防闪烁**只压高频抖动（默认 60%），保留自然的光线变化，不改颜色。
5. **工作区按素材目录分区**，换文件夹不会串帧；素材变少时会自动清理多余旧帧。
6. **中间文件不进 C 盘**：素材在 C 盘时工作区放到 D 盘，其它盘则就近放（同盘硬链接，零拷贝）。

## 目录

```
launcher.py              exe 入口（默认开窗口，--cli 走命令行）
src/tlflow/app.py        桌面窗口
src/tlflow/cli.py        命令行：prepare / tune / render / assemble / all
src/tlflow/onboard.py    一键流程与自检（doctor / start）
src/tlflow/grade.py      四步调色的参数与预览算子
src/tlflow/grade_web.py  调色向导（网页）
src/tlflow/filter_web.py 选滤镜（网页）
src/tlflow/profiles.py   相机识别与滤镜清单
src/tlflow/music.py      配乐合成
tests/                   单元测试（不依赖 PS / ffmpeg）
```

## 许可

MIT。打包版内含 ffmpeg（GPL 构建），再分发时请遵守其许可。


