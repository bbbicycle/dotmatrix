#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dotmatrix.py — 把任意图片转成「科技感点阵 / 字形半调」效果图。

原理：把图片切成规则网格，每个单元格取平均亮度，量化成若干档，
再用一套自绘的点阵字形（+ / □ / ⊡ / X / 四点 / 点阵格 / 实心块）逐级替换，
字形覆盖率与亮度同步上升；颜色取自原图（或可换成渐变调色板），
最后叠加辉光（screen 混合）得到发光质感。

用法:
    python dotmatrix.py input.jpg -o out.png
    python dotmatrix.py input.jpg --cols 140 --cell 12 --glow 0.9
    python dotmatrix.py input.jpg --color palette --palette neon
    python dotmatrix.py --list-palettes
"""

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# ---------------------------------------------------------------- 调色板

PALETTES = {
    # 参考图风格：深海军蓝 → 蓝紫 → 亮蓝 → 青 → 白
    "neon": [
        (0.00, (5, 9, 16)),
        (0.30, (14, 18, 52)),
        (0.50, (52, 40, 190)),
        (0.66, (40, 90, 255)),
        (0.82, (56, 210, 245)),
        (1.00, (255, 255, 255)),
    ],
    # 蓝 + 青绿双色（参考图第二组）
    "cyber": [
        (0.00, (3, 9, 11)),
        (0.32, (10, 34, 60)),
        (0.52, (30, 84, 255)),
        (0.70, (40, 160, 255)),
        (0.86, (40, 240, 190)),
        (1.00, (240, 255, 252)),
    ],
    # 紫 + 品红
    "violet": [
        (0.00, (8, 3, 16)),
        (0.30, (40, 10, 80)),
        (0.52, (130, 30, 215)),
        (0.72, (228, 58, 190)),
        (0.88, (255, 150, 215)),
        (1.00, (255, 250, 255)),
    ],
    # 深绿 → 亮绿 → 白（SpacemiT 品牌色）
    "green": [
        (0.00, (3, 10, 5)),
        (0.30, (8, 38, 16)),
        (0.50, (26, 110, 46)),
        (0.68, (74, 196, 84)),
        (0.84, (170, 245, 176)),
        (1.00, (255, 255, 255)),
    ],
    # 单色青
    "mono": [
        (0.00, (6, 10, 14)),
        (0.30, (30, 60, 70)),
        (0.60, (90, 190, 210)),
        (0.85, (170, 235, 245)),
        (1.00, (255, 255, 255)),
    ],
}


def lerp_palette(stops, n=256):
    xs = np.array([s[0] for s in stops], dtype=np.float32)
    cols = np.array([s[1] for s in stops], dtype=np.float32)
    t = np.linspace(0, 1, n, dtype=np.float32)
    out = np.stack([np.interp(t, xs, cols[:, i]) for i in range(3)], axis=1)
    return out  # (n, 3)


# ---------------------------------------------------------------- 模糊

def _box_blur_axis(a, r, axis):
    if r < 1:
        return a
    n = a.shape[axis]
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r, r)
    ap = np.pad(a, pad, mode="edge")
    cs = np.cumsum(ap, axis=axis, dtype=np.float32)
    zshape = list(cs.shape)
    zshape[axis] = 1
    cs = np.concatenate([np.zeros(zshape, dtype=np.float32), cs], axis=axis)
    k = 2 * r + 1
    hi = np.take(cs, np.arange(k, k + n), axis=axis)
    lo = np.take(cs, np.arange(0, n), axis=axis)
    return (hi - lo) / k


def gauss_blur(a, sigma):
    """三次 box blur 近似高斯，纯 numpy。"""
    if sigma <= 0.3:
        return a
    r = max(1, int(round(sigma * 0.9)))
    out = a
    for _ in range(3):
        out = _box_blur_axis(out, r, 0)
        out = _box_blur_axis(out, r, 1)
    return out


# ---------------------------------------------------------------- 字形

# 按「视觉亮度」由暗到亮排列（不必等于覆盖率，观感优先）
GLYPH_NAMES = ["plus", "box", "boxbar", "quad", "x", "grid3", "grid4", "solid"]


def _draw_glyph(name, size, inset=0.16):
    """在 size×size 的灰度图上画字形（6x6 微网格坐标系，四周留白）。"""
    ss = 4
    P = size * ss
    img = Image.new("L", (P, P), 0)
    d = ImageDraw.Draw(img)
    u = P * (1 - 2 * inset) / 6.0   # 微格单位
    off = P * inset                 # 内容偏移

    def rect(x0, y0, x1, y1):
        d.rectangle([off + x0 * u, off + y0 * u, off + x1 * u, off + y1 * u], fill=255)

    def dot(cx, cy, r):
        d.ellipse([off + (cx - r) * u, off + (cy - r) * u,
                   off + (cx + r) * u, off + (cy + r) * u], fill=255)

    if name == "plus":
        t = 0.55
        rect(0.35, 3 - t, 5.65, 3 + t)
        rect(3 - t, 0.35, 3 + t, 5.65)
    elif name == "box":
        t = 0.45
        rect(0.3, 0.3, 5.7, 0.3 + t)              # top
        rect(0.3, 5.7 - t, 5.7, 5.7)              # bottom
        rect(0.3, 0.3, 0.3 + t, 5.7)              # left
        rect(5.7 - t, 0.3, 5.7, 5.7)              # right
    elif name == "boxbar":
        t = 0.45
        rect(0.3, 0.3, 5.7, 0.3 + t)
        rect(0.3, 5.7 - t, 5.7, 5.7)
        rect(0.3, 0.3, 0.3 + t, 5.7)
        rect(5.7 - t, 0.3, 5.7, 5.7)
        rect(1.7, 2.65, 4.3, 3.35)                # 中间横杠
    elif name == "x":
        t = 0.5
        for k in range(6):
            rect(k, k + 0.5 - t, k + 1, k + 0.5 + t)
            rect(k, 5.5 - k - t, k + 1, 5.5 - k + t)
    elif name == "quad":
        r = 0.72
        for cy in (1.75, 4.25):
            for cx in (1.75, 4.25):
                dot(cx, cy, r)
    elif name == "grid3":
        r = 0.55
        for cy in (1.0, 3.0, 5.0):
            for cx in (1.0, 3.0, 5.0):
                dot(cx, cy, r)
    elif name == "grid4":
        r = 0.42
        for cy in (1.0, 2.34, 3.67, 5.0):
            for cx in (1.0, 2.34, 3.67, 5.0):
                dot(cx, cy, r)
    elif name == "solid":
        rect(0.15, 0.15, 5.85, 5.85)
    else:
        raise ValueError(name)

    return np.asarray(img.resize((size, size), Image.LANCZOS), dtype=np.float32) / 255.0


_glyph_cache = {}


def glyph_set(size, inset=0.16):
    key = (size, inset)
    if key not in _glyph_cache:
        _glyph_cache[key] = [_draw_glyph(n, size, inset) for n in GLYPH_NAMES]
    return _glyph_cache[key]


GLYPH_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_dir_glyph_cache = {}


def glyph_order(root):
    """目录里字形的档位顺序。

    有 order.txt 就按它（每行一个文件名或主干名，可带 # 注释）；否则按覆盖率升序。
    order.txt 里没列到的图接在末尾。
    """
    files = sorted(p for p in root.iterdir() if p.suffix.lower() in GLYPH_EXT)
    if not files:
        return []
    listing = root / "order.txt"
    if not listing.is_file():
        return sorted(files, key=lambda p: _coverage(p))

    ranked, seen = [], set()
    for line in listing.read_text(encoding="utf-8").splitlines():
        name = line.split("#", 1)[0].strip()
        if not name:
            continue
        for p in files:
            if p.name == name or p.stem == name:
                if p not in seen:
                    seen.add(p)
                    ranked.append(p)
                break
        else:
            print(f"警告：order.txt 里的 {name} 在 {root} 里找不到，已忽略", file=sys.stderr)
    rest = sorted((p for p in files if p not in seen), key=lambda p: p.name)
    if rest:
        print(f"提示：order.txt 未列出 {len(rest)} 个文件，已按文件名接在末尾", file=sys.stderr)
    return ranked + rest


def _coverage(p):
    im = Image.open(p)
    if im.mode in ("RGBA", "LA", "P"):
        a = np.asarray(im.convert("RGBA"), dtype=np.uint8)
        src = Image.fromarray(a[..., 3], "L") if a[..., 3].min() < 250 else im.convert("L")
    else:
        src = im.convert("L")
    return float(np.asarray(src, dtype=np.float32).mean())


def load_glyph_dir(path, size, weight=1.0, inset=0.16):
    """读目录里的图片当字形，返回按档位顺序排列的 size×size 遮罩列表。

    遮罩 = 该图缩放到 size×size 后的 0~1 灰度（有透明区域时取 alpha）。
    只读一次，结果按 (目录, size, weight) 缓存；渲染时按亮度档位索引，不做叠图。
    """
    root = Path(path)
    if not root.is_dir():
        raise SystemExit(f"--glyph-dir: 不是目录 {root}")
    key = (root.resolve(), size, round(float(weight), 3), round(float(inset), 3))
    if key in _dir_glyph_cache:
        return _dir_glyph_cache[key]

    files = glyph_order(root)
    if len(files) < 2:
        raise SystemExit(f"--glyph-dir: 至少需要 2 个字形图片，{root} 里只有 {len(files)} 个")

    srcs = []
    for p in files:
        im = Image.open(p)
        if im.mode in ("RGBA", "LA", "P"):
            rgba = np.asarray(im.convert("RGBA"), dtype=np.uint8)
            # 有透明区域 → 用 alpha 当遮罩；整张不透明 → 退回亮度
            src = (Image.fromarray(rgba[..., 3], "L") if rgba[..., 3].min() < 250
                   else im.convert("L"))
        else:
            src = im.convert("L")
        srcs.append(src)

    # 裁掉素材自带的边距（取所有字形内容的并集包围盒，保持相对大小），
    # 再按 inset 缩进放进格子，和内置字形共用同一个「格间留白」
    box = None
    for src in srcs:
        b = src.point(lambda v: 255 if v > 38 else 0).getbbox()
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]),
                                         max(box[2], b[2]), max(box[3], b[3]))
    off = int(round(size * min(max(inset, 0.0), 0.45)))
    inner = max(1, size - 2 * off)
    masks = []
    for src in srcs:
        if box:
            src = src.crop(box)
        cell = Image.new("L", (size, size), 0)
        cell.paste(src.resize((inner, inner), Image.LANCZOS), (off, off))
        masks.append(np.asarray(cell, dtype=np.float32) / 255.0)

    if weight != 1.0:
        # 最高档不衰减，否则亮部永远到不了纯白，出不来「白核」
        last = len(masks) - 1
        masks = [m if i == last else np.clip(m * weight, 0, 1)
                 for i, m in enumerate(masks)]
    _dir_glyph_cache[key] = masks
    return masks


def glyph_levels(args, cell):
    """选定字形的来源：目录里的图片，或内置点阵字形。"""
    if getattr(args, "glyph_dir", None):
        return load_glyph_dir(args.glyph_dir, cell, getattr(args, "glyph_weight", 1.0),
                              getattr(args, "inset", 0.16))
    return glyph_set(cell, getattr(args, "inset", 0.16))


# ---------------------------------------------------------------- 主流程

def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def cell_hue_sat(cells):
    """每格平均色的 HSV 色相（0~360）与饱和度（0~1）。"""
    r, g, b = cells[..., 0], cells[..., 1], cells[..., 2]
    mx, mn = cells.max(-1), cells.min(-1)
    d = mx - mn
    dd = np.where(d > 1e-6, d, 1.0)
    hue = np.where(mx == r, ((g - b) / dd) % 6,
                   np.where(mx == g, (b - r) / dd + 2, (r - g) / dd + 4)) * 60.0
    sat = np.where(mx > 1e-4, d / np.maximum(mx, 1e-4), 0.0)
    return hue, sat


# 明度分层：每层可以有多个字形，层内按色相挑字形。
# 例如 12221 = 5 层：#1 | #2 #3 | #4 #5 | #6 #7 | #8
TIER_PATTERNS = {"12221": [1, 2, 2, 2, 1], "1331": [1, 3, 3, 1]}


def tier_groups(pattern, n):
    """把 n 个字形按分层方式切成若干层，返回 [[字形序号, ...], ...]。"""
    if pattern in (None, "", "flat"):
        return [[i] for i in range(n)]
    sizes = TIER_PATTERNS.get(pattern) or [int(c) for c in pattern if c.isdigit()]
    if sum(sizes) != n or not all(sizes):
        print(f"提示：分层 {pattern} 合计 {sum(sizes)} 个，与字形数 {n} 不符，改为每档一个",
              file=sys.stderr)
        return [[i] for i in range(n)]
    groups, i = [], 0
    for k in sizes:
        groups.append(list(range(i, i + k)))
        i += k
    return groups


def pick_glyph(tier, hue, sat, groups, hue_shift, grey_sat):
    """层号 → 字形序号。层内有 k 个字形时把色相轮从 hue_shift 起均分成 k 段，
    第 j 段用层内第 j 个字形；饱和度低于 grey_sat（灰/白，色相不可靠）用层内第一个。"""
    level = np.zeros_like(tier)
    seg = ((hue - hue_shift) % 360.0)
    for t, g in enumerate(groups):
        m = tier == t
        if not m.any():
            continue
        k = len(g)
        if k == 1:
            level[m] = g[0]
            continue
        j = np.clip((seg / (360.0 / k)).astype(np.int32), 0, k - 1)
        j = np.where(sat < grey_sat, 0, j)
        level[m] = np.asarray(g, dtype=np.int32)[j[m]]
    return level


def render(src, args):
    im = Image.open(src).convert("RGB")
    if args.crop:
        im = im.crop(tuple(int(v) for v in args.crop.split(",")))
    W, H = im.size

    cols = args.cols
    rows = max(1, int(round(cols * H / W)))
    cw, ch = W / cols, H / rows

    small = im.resize((cols, rows), Image.LANCZOS)
    cells = np.asarray(small, dtype=np.float32) / 255.0  # (rows, cols, 3)

    # 明度：人眼亮度（绿权重大，蓝紫会被算得很暗）与 RGB 最大值（各色相一视同仁）按比例混合
    luma = 0.2126 * cells[..., 0] + 0.7152 * cells[..., 1] + 0.0722 * cells[..., 2]
    vm = float(getattr(args, "value_mix", 0.0))
    lum = luma * (1 - vm) + cells.max(-1) * vm

    # 自动色阶：把亮度拉伸到 0..1，避免低对比照片糊成一片
    if args.auto:
        lo, hi = np.percentile(lum, [args.p_lo, args.p_hi])
        lum = np.clip((lum - lo) / max(1e-6, hi - lo), 0, 1)

    # 局部对比：用高反差增强，让亮部里的暗细节（logo、文字）不被压平
    if args.detail > 0:
        base = gauss_blur(np.clip(lum, 0, 1), 1.0)
        lum = np.clip(lum + (np.clip(lum, 0, 1) - base) * args.detail, 0, 1)

    lum_vis = np.clip(lum, 0, 1)

    # 亮度曲线：压低暗部，保留高光
    l = np.clip(lum, 0, 1) ** args.gamma
    l = smoothstep(l)
    l = np.clip((l - args.black) / max(1e-6, 1 - args.black), 0, 1)
    l = l ** args.contrast

    # 着色
    if args.color == "palette":
        pal = lerp_palette(PALETTES[args.palette]) / 255.0
        idx = np.clip((l * 255).astype(np.int32), 0, 255)
        color = pal[idx].copy()
        # 高光再往白色推，形成参考图里的白色「热点」
        whiten = (l ** args.whiten_pow)[..., None] * args.whiten
        color = color * (1 - whiten) + whiten
    else:
        gray = lum_vis[..., None]
        c = gray + (cells - gray) * args.sat          # 提饱和
        c = np.clip(c, 0, 1)
        whiten = (l ** args.whiten_pow)[..., None] * args.whiten
        c = c * (1 - whiten) + whiten                 # 高光趋于白
        if args.color == "tint":
            t = np.array(args.tint, dtype=np.float32) / 255.0
            c = c * t[None, None, :] * 1.6
        # 暗部混入底色
        floor = np.array(args.bg_rgb, dtype=np.float32) / 255.0
        vis = smoothstep(l * 1.4)[..., None]
        c = c * vis + floor * (1 - vis)
        color = np.clip(c, 0, 1)

    # HDR 提亮：高光过曝成纯白，形成参考图那种「白核」
    if args.hdr > 0:
        color = color * (1 + args.hdr * (l ** 1.5))[..., None]

    # 字形：内置点阵，或 --glyph-dir 里的图片（整份只加载一次，之后按档位索引）
    C = args.cell
    glyphs = glyph_levels(args, C)

    # 明度分层（可选 4x4 Bayer 抖动，消除色带），层内再按色相挑字形
    groups = tier_groups(getattr(args, "tiers", "flat"), len(glyphs))
    T = len(groups)
    lq = l
    if args.dither > 0 and T > 1:
        bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6],
                          [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) / 16.0 - 0.5
        tile = np.tile(bayer, (rows // 4 + 1, cols // 4 + 1))[:rows, :cols]
        lq = l + tile * args.dither / (T - 1)
    tier = np.clip((lq * (T - 1) + 0.5).astype(np.int32), 0, T - 1)
    tier = np.where(l < args.cut, 0, tier)     # 极暗处统一用最低层
    hue, sat = cell_hue_sat(cells)
    level = pick_glyph(tier, hue, sat, groups, args.hue_shift, args.grey_sat)

    # 层内亮度补偿：同层字形覆盖率不同，按「层平均覆盖率 / 本字形覆盖率」调颜色，
    # 让色相换字形时看起来一样亮
    if args.tier_comp > 0:
        cov = np.array([max(float(m.mean()), 1e-4) for m in glyphs], dtype=np.float32)
        f = np.ones(len(glyphs), dtype=np.float32)
        for g in groups:
            f[g] = np.clip(cov[g].mean() / cov[g], 0.6, 1.6)
        f = 1 + (f - 1) * args.tier_comp
        color = color * f[level][..., None]

    C = args.cell
    out = np.zeros((rows * C, cols * C, 3), dtype=np.float32)

    for gy in range(rows):
        y0 = gy * C
        for gx in range(cols):
            x0 = gx * C
            g = glyphs[level[gy, gx]]
            out[y0:y0 + C, x0:x0 + C] = color[gy, gx] * g[..., None]

    # 双尺度辉光：只吃亮部，近晕 + 远晕叠加
    if args.glow > 0:
        bl = (out.max(axis=2, keepdims=True) ** args.glow_pow)
        bright = out * bl
        g1 = gauss_blur(bright, args.glow_size)
        g2 = gauss_blur(bright, args.glow_size * 3.2) * 0.65
        g = (g1 + g2) * args.glow
        out = 1 - (1 - out) * (1 - np.clip(g, 0, 1))

    # 轻微整体色调映射 + 背景底噪网格（可选）
    out = np.clip(out, 0, 1) ** (1 / args.exposure)

    if args.vignette > 0:
        yy = np.linspace(-1, 1, out.shape[0], dtype=np.float32)[:, None]
        xx = np.linspace(-1, 1, out.shape[1], dtype=np.float32)[None, :]
        r = np.sqrt(xx ** 2 + yy ** 2) / 1.4142
        v = 1 - args.vignette * smoothstep((r - 0.35) / 0.65)
        out = out * v[..., None]

    res = Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))
    if args.scale != 1:
        res = res.resize((int(res.width * args.scale), int(res.height * args.scale)),
                         Image.LANCZOS)
    return res


PRESETS = {
    # 参考图 1：蓝紫 → 青 → 白，大光斑
    "ref1": dict(cols=100, cell=14, color="palette", palette="neon",
                 contrast=1.25, glow=1.5, glow_size=9.0, glow_pow=2.2,
                 whiten=0.85, whiten_pow=2.0, vignette=0.35),
    # 参考图 2：蓝 + 青绿双色
    "ref2": dict(cols=100, cell=14, color="palette", palette="cyber",
                 contrast=1.15, glow=1.35, glow_size=8.0, glow_pow=2.0,
                 whiten=0.75, whiten_pow=2.2, vignette=0.3),
    # 绿色品牌调
    "green": dict(cols=150, cell=12, color="palette", palette="green",
                  contrast=1.3, glow=1.5, glow_size=9.0, glow_pow=2.0,
                  whiten=0.9, whiten_pow=1.9, vignette=0.3),
    # 保留原图配色（默认）：深色场 + 饱和主体 + 小面积白核
    "photo": dict(cols=48, cell=28, color="source", sat=2.0, tiers="12221",
                  contrast=1.0, black=0.02, cut=0.0, dither=0.45,
                  glow=0.9, glow_size=8.0, glow_pow=2.2,
                  whiten=0.3, whiten_pow=3.0, hdr=0.08,
                  glyph_weight=1.0, bg_rgb="30,42,72", vignette=0.35),
}


def main(argv=None):
    p = argparse.ArgumentParser(description="图片 → 科技感点阵字形半调图")
    p.add_argument("input", nargs="?", help="输入图片")
    p.add_argument("-o", "--output", default="dotmatrix.png")
    p.add_argument("--cols", type=int, default=48, help="横向格子数 (默认48)")
    p.add_argument("--cell", type=int, default=28, help="每格像素 (默认28)")
    p.add_argument("--inset", type=float, default=0.16,
                   help="格间留白：字形四周空隙占格子的比例 (默认0.16)")
    p.add_argument("--glyph-dir", default=None,
                   help="字形图片目录（有 order.txt 按它排档，否则按覆盖率）。"
                        "默认用脚本旁的 dot/；传 builtin 用内置点阵")
    p.add_argument("--glyph-weight", type=float, default=1.0,
                   help="字形遮罩的覆盖率增益，配合 --glyph-dir 调轻重 (默认1.0)")
    p.add_argument("--tiers", default="12221",
                   help="明度分层：12221（5 层）/ 1331（4 层）/ flat（每档一个字形）；"
                        "也可写任意数字串，合计须等于字形数")
    p.add_argument("--hue-shift", type=float, default=200,
                   help="层内按色相选字形时，色相轮从几度开始切分 (默认200)")
    p.add_argument("--grey-sat", type=float, default=0.15,
                   help="饱和度低于此值（灰/白）用层内第一个字形")
    p.add_argument("--tier-comp", type=float, default=1.0,
                   help="层内亮度补偿 0~1：抵消同层字形覆盖率差")
    p.add_argument("--value-mix", type=float, default=0.3,
                   help="明度算法：0=人眼亮度（蓝紫偏暗），1=RGB 最大值（各色相平等）")
    p.add_argument("--color", choices=["source", "palette", "tint"], default="source")
    p.add_argument("--palette", default="neon", choices=sorted(PALETTES))
    p.add_argument("--tint", default="80,180,255", help="--color tint 的颜色 r,g,b")
    p.add_argument("--bg-rgb", default="30,42,72", help="暗部底色 r,g,b")
    p.add_argument("--sat", type=float, default=2.0, help="饱和度增益")
    p.add_argument("--gamma", type=float, default=0.9, help="亮度 gamma")
    p.add_argument("--contrast", type=float, default=1.0, help="对比度")
    p.add_argument("--black", type=float, default=0.02, help="黑场裁剪")
    p.add_argument("--auto", type=int, default=1, help="自动色阶 (1开/0关)")
    p.add_argument("--p-lo", type=float, default=3.0, help="色阶下限百分位")
    p.add_argument("--p-hi", type=float, default=99.5, help="色阶上限百分位")
    p.add_argument("--cut", type=float, default=0.0, help="低于此亮度用最低档字形")
    p.add_argument("--dither", type=float, default=0.45, help="Bayer 抖动强度 0~1")
    p.add_argument("--detail", type=float, default=1.2, help="局部对比增强，保留亮区细节")
    p.add_argument("--whiten", type=float, default=0.3, help="高光趋白程度")
    p.add_argument("--whiten-pow", type=float, default=3.0)
    p.add_argument("--glow", type=float, default=0.9, help="辉光强度")
    p.add_argument("--glow-size", type=float, default=8.0, help="辉光半径")
    p.add_argument("--glow-pow", type=float, default=2.2, help="辉光只吃亮部")
    p.add_argument("--exposure", type=float, default=1.05)
    p.add_argument("--hdr", type=float, default=0.08, help="高光过曝强度（白核）")
    p.add_argument("--vignette", type=float, default=0.35)
    p.add_argument("--scale", type=float, default=1.0, help="输出额外缩放")
    p.add_argument("--crop", default=None, help="先裁剪：left,top,right,bottom（像素）")
    p.add_argument("--preset", default="photo", choices=sorted(PRESETS))
    p.add_argument("--list-palettes", action="store_true")

    # 预设：先解析出 preset，再把它灌进默认值，命令行显式参数仍然优先
    pre, _ = p.parse_known_args(argv)
    p.set_defaults(**PRESETS[pre.preset])
    args = p.parse_args(argv)

    if args.list_palettes:
        print("\n".join(sorted(PALETTES)))
        return 0
    if not args.input:
        p.print_help()
        return 1

    if args.glyph_dir is None:
        here = Path(__file__).resolve().parent / "dot"
        args.glyph_dir = str(here) if here.is_dir() else None
    elif args.glyph_dir == "builtin":
        args.glyph_dir = None

    args.tint = tuple(int(v) for v in args.tint.split(","))
    args.bg_rgb = tuple(int(v) for v in args.bg_rgb.split(","))

    render(args.input, args).save(args.output)
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
