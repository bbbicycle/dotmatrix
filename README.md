# 科技感点阵图生成器

把任意图片转成「点阵字形半调 + 霓虹辉光」效果：每个格子按亮度换成不同疏密的字形
（`+` → `□` → `⊡` → `❖` → `✕` → 点阵格 → 实心块），颜色取自原图或渐变调色板，再叠双尺度辉光。

提供两个版本，算法一致：

- **网页版 `dotmatrix.html`** — 单文件、零依赖，拖动滑杆实时预览，调好导出 PNG
- **命令行 `dotmatrix.py`** — 批量和脚本化用

## 网页版

用 Chrome / Edge / Safari 打开 `dotmatrix.html`（双击即可）。

如果浏览器提示「不允许读取图片像素」，起个本地服务再打开：

```bash
python3 -m http.server 8765
```

然后访问 <http://localhost:8765/dotmatrix.html>

用法：拖入或粘贴图片 → 套一个风格预设 → 用滑杆微调 → 「导出 PNG」。
参数自动保存在浏览器里，也可以导出 / 导入 JSON 配置。

主要分组：

| 分组 | 内容 |
|---|---|
| 网格 / 裁剪 | 横向格数（细节量）、格子像素（字形粗细）、格间留白、按百分比裁剪 |
| 亮度 | 自动色阶、gamma、对比度、黑场、**亮度曲线**（拖控制点把中间调推向暗部或亮部）、细节增强、抖动 |
| 字形 | 8 档字形，点一下切换 正常 / 底色 / 关闭；「底色」用背景色绘制，做暗部镂空 |
| 颜色 | 原图配色 / 调色板 / 单色染色，自定义 4 色渐变，饱和度、高光趋白 |
| 辉光 | 强度、半径、只吃亮部、高光过曝（白核）、曝光、暗角 |
| 输出 | 导出倍数（字形是矢量感的，可无损放大） |

每组标题右侧有「随机」，顶部有「↶ 撤销」（`⌘Z` / `Ctrl+Z`，最近 10 步）。

## 命令行

```bash
pip install -r requirements.txt

python dotmatrix.py 你的图.jpg -o out.png
python dotmatrix.py 你的图.jpg -o out.png --preset photo      # 保留原图配色
python dotmatrix.py 你的图.jpg -o out.png --color palette --palette cyber
python dotmatrix.py --list-palettes
```

常用参数：

| 参数 | 说明 |
|---|---|
| `--cols 120` | 横向格子数，越大越细腻（输出宽 = cols × cell） |
| `--cell 12` | 每格像素尺寸，越大字形越粗 |
| `--inset 0.16` | 格间留白：字形四周空隙占格子的比例（内置字形和 PNG 素材都生效） |
| `--preset ref1\|ref2\|green\|photo` | 预设风格 |
| `--color source\|palette\|tint` | 上色方式；`--palette neon\|cyber\|violet\|green\|mono` |
| `--detail 1.2` | 局部对比，保留亮区里的 logo / 文字 |
| `--hdr 0.1` | 高光过曝强度；主体本身很亮时要压低 |
| `--glow 0.8 --glow-size 7` | 辉光强度与半径 |
| `--whiten 0.3 --whiten-pow 2.0` | 高光趋向纯白 |
| `--contrast` `--gamma` `--black` `--auto` | 亮度曲线 |
| `--crop l,t,r,b` | 先裁剪再处理（像素） |
| `--scale 2` | 输出放大 |
| `--glyph-dir dot` | 字形图片目录，默认就是脚本旁的 `dot/`；`--glyph-dir builtin` 用内置点阵 |
| `--glyph-weight 1.0` | 字形覆盖率增益；素材太「重」导致亮部糊白时调小 |
| `--tiers 12221\|1331\|flat` | 明度分层方式，默认 `12221`（见下） |
| `--hue-shift 200` | 层内按色相选字形时，色相轮的起点角度 |
| `--grey-sat 0.15` | 饱和度低于此值（灰/白）用层内第一个字形 |
| `--tier-comp 1` | 层内亮度补偿，抵消同层字形覆盖率差 |
| `--value-mix 0.3` | 明度算法：0 = 人眼亮度（蓝紫偏暗），1 = RGB 最大值 |

**明度分层**

明度决定格子落在哪一层，最暗、最亮两端始终是同一批字形；同一层有多个字形时，按颜色挑其中一个：

- `12221`（默认，5 层）：#1 \| #2 #3 \| #4 #5 \| #6 #7 \| #8
- `1331`（4 层）：#1 \| #2 #3 #4 \| #5 #6 #7 \| #8
- `flat`：每档一个字形（旧方式）

层内有 k 个字形时，色相轮从 `--hue-shift` 起均分成 k 段，依次对应层内字形。

网页端 `dotmatrix.html` 内置了同一套素材。换素材后重新内联一次：

```bash
.venv/bin/python embed_glyphs.py dot dotmatrix.html
```

主体本身很亮（白色产品图）时，`--hdr`、`--glow`、`--whiten` 都要压低，否则会糊成白块；
主体越小 `--cols` 要越大，文字至少要占 ~25 格高才可读。

---

面向 AI / 开发者的项目结构、算法说明和后续计划见 [AGENTS.md](AGENTS.md)。
