# AGENTS.md

给在本仓库工作的 AI 代理看的说明。用户向的用法见 [README.md](README.md)。

## 项目概述

把照片转成「点阵字形半调 + 霓虹辉光」图。核心思路不是滤镜，而是**用字形覆盖率代替灰度**：

1. 图片缩到 `cols × rows` 的网格，每格取平均 RGB 与亮度；
2. 亮度经自动色阶 → 局部对比 → 曲线 → gamma → smoothstep → 黑场 → 对比度 → 用户亮度曲线，量化成 N 档；
3. 每档对应一个按「视觉亮度」排序的字形，覆盖率随档位上升；
4. 每格用 `颜色 × 字形遮罩` 合成，颜色来自原图或渐变调色板；
5. 取亮部做两段高斯模糊，`screen` 混合叠加成辉光，最后加暗角。

同一算法有两份独立实现（**不是共享代码**）：`dotmatrix.py`（CLI）和 `dotmatrix.html`（网页调参器）。

## 项目结构

```
dotmatrix.html   单文件网页版（HTML + CSS + 一段内联 <script>，约 800 行），主要开发对象
dotmatrix.py     CLI 版（Pillow + NumPy），约 380 行
requirements.txt CLI 依赖：pillow>=10, numpy>=1.24
README.md        用户文档
```

没有测试、没有构建步骤、没有 package.json。网页版零依赖，直接打开或静态托管即可。

### dotmatrix.py

| 区块 | 内容 |
|---|---|
| `PALETTES` / `lerp_palette` | 5 套渐变调色板（neon/cyber/violet/green/mono），按亮度插值成 256 项 LUT |
| `_box_blur_axis` / `gauss_blur` | 纯 numpy 三次 box blur 近似高斯 |
| `GLYPH_NAMES` / `_draw_glyph` / `glyph_set` | 运行时用 PIL 绘制字形：6×6 微网格、`inset` 留白、4× 超采样后 LANCZOS 缩回，按 `(size, inset)` 缓存 |
| `render(src, args)` | 主流程，顺序见文件内注释 |
| `PRESETS` / `main` | argparse 两遍解析：先取 `--preset`，再 `set_defaults` 灌预设，显式参数仍优先 |

### dotmatrix.html

结构：`<style>` → 侧栏（图片 / 预设 / `#controls` / 参数管理）→ `#stage`（`#drop` + `#out` 画布）→ 内联脚本。

脚本内的关键块，按出现顺序：

- `GLYPHS`、`GLYPH_LABEL`、`PALETTES`、`PALETTE_LABEL` — 常量
- `DEFAULTS`、`PRESETS` — 参数默认值与风格预设
- `SPEC` — **UI 的唯一数据源**：分组、控件类型（`range` / `check` / `select` / `color` / `colors` / `curve` / `glyphs`）、`min/max/step/tip`、`show(p)` 条件显隐、`rand` 随机组标记
- `STORE = 'dotmatrix.params.v1'`、`loadParams/mergeParams/saveParams` — localStorage 持久化；`mergeParams` 兼容旧的布尔字形值
- `buildUI/buildRow/buildCurveEditor/buildGlyphPicker` — 全部由 `SPEC` 驱动生成；`rowsByKey` 用于显隐
- `buildCurveLUT` — 单调三次 Hermite（Fritsch–Carlson），256 项 LUT
- `history` / `pushHistory(key, force)` / `undo()` — 撤销栈，`HIST_MAX = 10`，同 key 800ms 内合并为一步
- `randLight/randGlyph/randColor/randGlow` + `randomizeGroup(kind)` — 分组随机
- `drawGlyph/glyphMasks` — 和 Python 版同样的字形几何，画在 canvas 上取 alpha 遮罩
- `clamp01/smooth/hex2rgb/paletteLUT/boxBlur3/downsample/blurred` — 数学与模糊工具
- `render()` — 主流程，写两份 `ImageData`：`od`（成品）与 `bd`（辉光用的亮部 pass）
- `loadFile/loadURL`、拖放、粘贴、`#export`（`toBlob` 下载）、JSON 参数导入导出

## 必须知道的坑

- **两份实现会不同步。** 曲线、字形三态（正常/底色/关闭）、随机抖动、分组随机、撤销目前只有网页版。改 CLI 时不要假设它们存在。
- **改参数必须同时改三处**：`DEFAULTS`、`SPEC`（否则 UI 里没有控件）、以及 `render()` 里真正使用它的地方。`PRESETS` 里的键必须是 `DEFAULTS` 的子集。
- **`changed()` 走 `requestAnimationFrame`**，标签页不可见时 rAF 被节流，自动化验证会看到「没渲染」。测试时直接调 `render()`。
- **不要用 blob URL 加载图片**。`loadFile` 用 `FileReader.readAsDataURL` 是为了让 `file://` 下也能 `getImageData`；改成 `URL.createObjectURL` 会让 canvas 被判定跨域，读像素抛 `SecurityError`（`downsample` 里有一次性兜底提示）。
- **字形遮罩为 0 的像素不会被写 RGB**，画布背景因而是黑色，而不是 `P.bg`。`P.bg` 只用于暗部混色和「底色」字形。
- **`ctx.filter = 'blur()'`** 在部分浏览器不可用，`FILTER_OK` 检测后会退化到「缩小再放大」的近似模糊。
- **调色板模式**用处理后的亮度 `L` 查 LUT；**原图模式**用原始亮度做饱和度、用 `L` 做高光趋白 / HDR / 暗部底色混合。
- **量化**：`level = round((l + noise * dither / (N-1)) * (N-1))`，`noise` 来自 4×4 Bayer 或 `hash2()` 逐格伪随机（同 seed 结果固定）。
- 历史栈在 `set()`、字形点击、曲线拖拽、预设、随机、导入 JSON、重置处手动 push；新增任何直接改 `P` 的入口都要记得 `pushHistory`。
- CLI 的 `render()` 里有一行未使用的 `cw, ch = W / cols, H / rows`，无害。

## 验证方式

没有自动化测试。改动后至少做一次实际渲染：

```bash
.venv/bin/python dotmatrix.py 任意图.jpg -o /tmp/out.png    # CLI
```

网页版用浏览器打开 `dotmatrix.html`（或 `python3 -m http.server 8765`），确认：
参数改动即时反映、控制台无报错、导出的 PNG 尺寸等于 `cols × cell` × `rows × cell`。
边界值：极小图（1×1）、灰度图、超大图（400 格以上）、所有字形关闭、裁剪到只剩 1 像素。

## 后续计划

- **功能对齐**：把网页版的亮度曲线、字形底色、随机抖动/种子、分组随机补进 CLI（`--curve "0,0 .5,.3 1,1"` 之类）
- **实拍质感**：镜头轻微虚焦、屏幕像素格栅、噪点、色差溢出，让输出更接近「拍摄屏幕」的原图
- **视频版**：逐帧渲染 + ffmpeg 合成，或让部分格子随机闪烁模拟数据流
- **交互版**：WebGL / shader 重写，做鼠标跟随光晕
- **透视版**：homography 变换，支持斜切台面
- **测试**：给 CLI 加 golden image 回归（固定输入 + 固定参数，比对像素哈希）
- **自定义字形**：允许用户导入字形集或调整字形梯度顺序
