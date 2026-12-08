# 科技感点阵图生成器

把任意图片转成「点阵字形半调 + 霓虹辉光」效果：每个格子不再是一块纯色方块，而是按亮度换成
`+` → `□` → `⊡` → `❖` → `✕` → 点阵格 → 实心块 的字形，颜色取自原图或渐变调色板，再叠双尺度辉光。

## 安装

```bash
python3 -m venv .venv
.venv/bin/pip install pillow numpy
```

## 用法

```bash
# 默认（参考图 1 的蓝紫青风格）
.venv/bin/python dotmatrix.py 你的图.jpg -o out.png

# 保留原图配色
.venv/bin/python dotmatrix.py 你的图.jpg -o out.png --preset photo

# 蓝+青绿双色（参考图 2）
.venv/bin/python dotmatrix.py 你的图.jpg -o out.png --preset ref2
```

### 实例：K1 芯片图

```bash
# 整图，保留原图绿色（推荐）
.venv/bin/python dotmatrix.py 你的图.webp -o out_整图.png \
  --preset photo --cols 300 --cell 8 --detail 1.0 --hdr 0.05 --glow 0.55 --glow-size 6 --whiten 0.18 --sat 1.6

# 只裁芯片区域做特写（--crop 左,上,右,下 像素）
.venv/bin/python dotmatrix.py 你的图.webp -o out_特写.png \
  --crop 760,280,1240,860 --preset green --cols 130 --cell 14 \
  --detail 1.0 --hdr 0.05 --glow 0.55 --glow-size 6 --whiten 0.18 --contrast 1.0
```

经验：
- 主体越小，`--cols` 要越大（文字至少要占 ~25 格高才可读）
- 主体本身很亮（白色产品图）时，`--hdr` `--glow` `--whiten` 都要压低，否则会糊成白块
- 想让 logo、文字更清晰，加大 `--detail`

常用参数：

| 参数 | 说明 |
|---|---|
| `--cols 100` | 横向格子数，越大越细腻（输出宽 = cols × cell） |
| `--cell 14` | 每格像素尺寸，越大字形越粗 |
| `--preset ref1\|ref2\|photo` | 预设风格 |
| `--color source\|palette\|tint` | 上色方式 |
| `--palette neon\|cyber\|violet\|mono` | `--color palette` 时的配色 |
| `--glow 1.5 --glow-size 9` | 辉光强度 / 半径（自动叠加 3.2× 的宽晕） |
| `--whiten 0.85 --whiten-pow 2.0` | 高光趋向纯白的程度 |
| `--contrast` `--gamma` `--black` `--auto` | 亮度曲线 |
| `--dither 0.8` | Bayer 抖动，消除色带 |
| `--scale 2` | 输出放大（矢量感的字形可无损放大） |
| `--crop l,t,r,b` | 先裁剪再处理 |
| `--detail 1.2` | 局部对比，保留亮区里的 logo/文字 |
| `--hdr 1.2` | 高光过曝强度（白核），白色主体要调低 |
| `--preset green` | 深绿→亮绿→白 |

## 本地 HTML 调参器（推荐先用这个）

`dotmatrix.html` 是单文件网页版，和 CLI 用同一套算法，但所有参数都能实时滑杆调整、立刻看效果。

它是单文件、零依赖的：**直接双击 `dotmatrix.html` 用浏览器打开即可**（图片通过 data URL 读入，不受 file:// 的跨域限制）。

如果某个浏览器仍然拦截、弹出「不允许读取像素」提示，就起一个本地服务再打开：

```bash
cd 本目录
python3 -m http.server 8765
```

然后访问 <http://localhost:8765/dotmatrix.html>

界面分三块：

| 区域 | 作用 |
|---|---|
| 左侧顶部 | 拖入 / 粘贴 / 选择图片；一键套用 5 个风格预设；导出 PNG |
| 左侧滑块区 | 6 组参数：网格与裁剪、亮度曲线、字形、颜色、辉光、输出 |
| 右侧画布 | 实时预览（点一下进入全屏，再点退出） |

参数分组说明：

- **网格 / 裁剪**：`横向格数` 决定细节量（输出宽 = 格数 × 格子像素），`格子像素` 决定字形粗细；四个裁剪滑杆按原图百分比裁切，做主体特写时用。
- **亮度**：自动色阶开关 + 上下百分位、gamma、对比度、黑场，然后是一条**亮度曲线**——拖动控制点即可把某段中间调推向暗部或亮部；曲线区上方有 6 个快捷曲线（线性 / S 形 / 中间调压暗 / 中间调提亮 / 暗部抬升 / 高光压缩），曲线上双击加点、拖走、双击删点。之后是局部对比（`detail`）、暗部阈值和抖动。
- **字形**：8 个字形的小缩略图，点一下循环切换 **正常 → 底色 → 关闭**。「底色」= 该档亮度用背景色绘制，可以做出暗部镂空、刻线的感觉；「关闭」= 跳过这一档。顺序即亮度梯度。
- **字形·颜色**：`底色字形亮度` 控制被设为「底色」的字形有多亮（1 = 与暗部底色相同，0 = 完全看不见）。
- **颜色**：上色方式（原图 / 调色板 / 单色染色）、内置调色板、自定义 4 色（会自动插值成渐变）、饱和度、高光趋白、暗部底色。
- **辉光**：强度、半径、只吃亮部（`glowPow`）、HDR 白核、曝光、暗角。
- **输出**：导出倍数（矢量感字形可 2× 无损放大）。

其他行为：

- 每组标题右侧有 **随机** 按钮（亮度 / 字形 / 颜色 / 辉光），只随机该组参数，适合快速找方向。
- 顶部 **↶ 撤销**（或 `⌘Z` / `Ctrl+Z`）回退最近 10 步；连续拖动滑杆只算一步。

- 参数自动存 localStorage，刷新不丢；「参数管理」里可导出 / 导入 JSON，用来在机器之间搬配置。
- 调好之后点「导出 PNG」直接下载；文件名是 `原图名_dotmatrix.png`。
- 想换到 CLI 批量跑，可以把 HTML 里的参数按同名参数写进命令行（`cols`→`--cols`，`glowSize`→`--glow-size`，`whitenPow`→`--whiten-pow`，依次类推）。

## 放到 GitHub / 给别人用

仓库里已经带了 `.gitignore`（排除 `.venv`、`.DS_Store`、`out*.png`）和 `requirements.txt`。

```bash
git init
git add .
git commit -m "dot matrix generator"
gh repo create 仓库名 --public --source=. --push     # 或用 GitHub 网页建仓后 git remote add origin ... && git push -u origin main
```

别人怎么用，两种方式：

1. **最省事：开 GitHub Pages。** 仓库 Settings → Pages → Source 选 `Deploy from a branch`，分支 `main`、目录 `/ (root)`，保存后访问
   `https://<用户名>.github.io/<仓库名>/dotmatrix.html` —— 直接点开就能用，不用装任何东西。
2. **下载后用网页版**：Download ZIP 解压，双击 `dotmatrix.html`。
3. **用 CLI**：需要 Python 3 + `pip install -r requirements.txt`，然后 `python dotmatrix.py 图.jpg -o out.png`。

Web 版是纯前端、单文件，不需要服务器、不上传图片；CLI 版才需要 Python 依赖。

## 原理

1. 图片缩到 `cols × rows` 的网格，每格取平均色与亮度；
2. 亮度做自动色阶 + gamma + smoothstep + 对比度，量化成 8 档字形；
3. 字形在运行时用 PIL 绘制（6×6 微网格、四周留白、4× 超采样），保证任意 `--cell` 都清晰；
4. 每格 `颜色 × 字形遮罩` 合成点阵层；
5. 取亮部做两档高斯模糊叠加（screen 混合）得到辉光，再加暗角。

## 与参考图的差距

参考图是「拍摄屏幕」的产物，带有镜头虚焦、摩尔纹、屏幕暗部漏光。当前输出更“干净”：
字形边缘锐、辉光按像素计算。如果想要更贴近实拍质感，可以再加
轻微镜头模糊（`--soft`）、屏幕像素格栅、噪点与色彩溢出，这些是后续可选项。

## 开源方案现状

现有的开源项目基本都是「图片 → ASCII / 终端字符画」：

- [juselara1/asciigen](https://github.com/juselara1/asciigen) — numpy+OpenCV，支持彩色输出
- [aliyahscoding/img-to-ascii](https://github.com/aliyahscoding/img-to-ascii) — CLI，可换字符集，输出 PNG
- [zero-to-mastery/ascii-art 的 matrix-effect-color.py](https://github.com/zero-to-mastery/ascii-art/blob/master/ascii-art-matrix-effect-color.py) — 彩色矩阵雨效果
- [Furlanetto-Dev/image-to-ascii](https://github.com/Furlanetto-Dev/image-to-ascii) — Java，支持视频
- 终端方向还有 chafa、ascii-image-converter 这类工具

它们输出的是**字符**，字符形状由等宽字体决定、字符间无留白控制，且没有「按覆盖率排序的字形梯度 +
辉光」这一层。要复刻参考图这种「字形即像素、亮度即覆盖率、颜色带辉光」的效果，自己实现更直接——
本仓库就是这个实现，约 300 行，无重依赖。

## 可以继续做的方向

- 视频版：逐帧渲染后 ffmpeg 合成，或每帧随机闪烁部分格子模拟「数据流」
- 交互版：WebGL shader 版，实时鼠标光晕（参考图那种光源跟随）
- 透视版：参考图里有斜切台面，可加 homography 变换
