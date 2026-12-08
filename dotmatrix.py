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


# ---------------------------------------------------------------- 主流程

def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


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

    lum = (0.2126 * cells[..., 0] + 0.7152 * cells[..., 1] + 0.0722 * cells[..., 2])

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

    # 亮度量化（可选 4x4 Bayer 抖动，消除色带）
    L = len(GLYPH_NAMES)
    lq = l
    if args.dither > 0:
        bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6],
                          [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) / 16.0 - 0.5
        tile = np.tile(bayer, (rows // 4 + 1, cols // 4 + 1))[:rows, :cols]
        lq = l + tile * args.dither / (L - 1)
    level = np.clip((lq * (L - 1) + 0.5).astype(np.int32), 0, L - 1)
    level = np.where(l < args.cut, 0, level)   # 极暗处统一用最低档

    C = args.cell
    glyphs = glyph_set(C)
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
    # 保留原图配色
    "photo": dict(cols=100, cell=14, color="source", sat=1.4,
                  contrast=1.2, glow=1.3, glow_size=8.0, glow_pow=2.2,
                  whiten=0.65, whiten_pow=2.4, vignette=0.3),
}


def main(argv=None):
    p = argparse.ArgumentParser(description="图片 → 科技感点阵字形半调图")
    p.add_argument("input", nargs="?", help="输入图片")
    p.add_argument("-o", "--output", default="dotmatrix.png")
    p.add_argument("--cols", type=int, default=120, help="横向格子数 (默认120)")
    p.add_argument("--cell", type=int, default=12, help="每格像素 (默认12)")
    p.add_argument("--color", choices=["source", "palette", "tint"], default="source")
    p.add_argument("--palette", default="neon", choices=sorted(PALETTES))
    p.add_argument("--tint", default="80,180,255", help="--color tint 的颜色 r,g,b")
    p.add_argument("--bg-rgb", default="10,18,34", help="暗部底色 r,g,b")
    p.add_argument("--sat", type=float, default=1.25, help="饱和度增益")
    p.add_argument("--gamma", type=float, default=0.9, help="亮度 gamma")
    p.add_argument("--contrast", type=float, default=1.1, help="对比度")
    p.add_argument("--black", type=float, default=0.04, help="黑场裁剪")
    p.add_argument("--auto", type=int, default=1, help="自动色阶 (1开/0关)")
    p.add_argument("--p-lo", type=float, default=3.0, help="色阶下限百分位")
    p.add_argument("--p-hi", type=float, default=99.5, help="色阶上限百分位")
    p.add_argument("--cut", type=float, default=0.02, help="低于此亮度用最低档字形")
    p.add_argument("--dither", type=float, default=0.8, help="Bayer 抖动强度 0~1")
    p.add_argument("--detail", type=float, default=1.2, help="局部对比增强，保留亮区细节")
    p.add_argument("--whiten", type=float, default=0.55, help="高光趋白程度")
    p.add_argument("--whiten-pow", type=float, default=2.2)
    p.add_argument("--glow", type=float, default=0.85, help="辉光强度")
    p.add_argument("--glow-size", type=float, default=6.0, help="辉光半径")
    p.add_argument("--glow-pow", type=float, default=2.0, help="辉光只吃亮部")
    p.add_argument("--exposure", type=float, default=1.05)
    p.add_argument("--hdr", type=float, default=1.2, help="高光过曝强度（白核）")
    p.add_argument("--vignette", type=float, default=0.35)
    p.add_argument("--scale", type=float, default=1.0, help="输出额外缩放")
    p.add_argument("--crop", default=None, help="先裁剪：left,top,right,bottom（像素）")
    p.add_argument("--preset", default="ref1", choices=sorted(PRESETS))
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

    args.tint = tuple(int(v) for v in args.tint.split(","))
    args.bg_rgb = tuple(int(v) for v in args.bg_rgb.split(","))

    render(args.input, args).save(args.output)
    print(f"saved: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
