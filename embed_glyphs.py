"""把 dot/*.png 内联成 dotmatrix.html 里的 base64 字形素材。

用法：.venv/bin/python embed_glyphs.py [素材目录] [html文件]
默认读 dot/、写 dotmatrix.html。按实际覆盖率升序排列（半调要求暗→亮单调）。
"""
import base64
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from dotmatrix import glyph_order

BEGIN = "/* glyph-assets:begin */"
END = "/* glyph-assets:end */"


def _gray(p):
    """字形遮罩用的灰度/alpha 通道。"""
    im = Image.open(p)
    if im.mode in ("RGBA", "LA", "P"):
        a = np.asarray(im.convert("RGBA"), dtype=np.uint8)
        return Image.fromarray(a[..., 3], "L") if a[..., 3].min() < 250 else im.convert("L")
    return im.convert("L")


def build(src_dir, html_path):
    root = Path(src_dir)
    files = glyph_order(root)
    if len(files) < 2:
        raise SystemExit(f"{root}: 至少需要 2 个字形图片，找到 {len(files)} 个")

    items = [(float(np.asarray(_gray(p), dtype=np.float32).mean() / 255.0), p) for p in files]

    lines = [BEGIN, "const GLYPH_ASSETS = ["]
    for i, (cov, p) in enumerate(items):
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        lines.append(f"  {{name:'g{i}', label:'#{i + 1}', cov:{cov:.3f}, "
                     f"src:'data:image/png;base64,{b64}'}},")
    lines += ["];", END]
    block = "\n".join(lines)

    html = Path(html_path).read_text(encoding="utf-8")
    pat = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
    if not pat.search(html):
        raise SystemExit(f"{html_path}: 找不到 {BEGIN} … {END} 标记")
    Path(html_path).write_text(pat.sub(lambda _: block, html), encoding="utf-8")

    print(f"已内联 {len(items)} 个字形 → {html_path}")
    for i, (cov, p) in enumerate(items):
        print(f"  档 {i}: {p.name}  覆盖率 {cov:.3f}")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "dot",
          sys.argv[2] if len(sys.argv) > 2 else "dotmatrix.html")
