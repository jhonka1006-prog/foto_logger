"""Genera apple-touch-icon.png, icon-192.png, icon-512.png a partir del SVG.

Uso:
    python scripts/generate_icons.py

Pillow no renderiza SVG directamente; replicamos el motif del favicon
con primitivas geometricas. Una sola fuente de verdad: el dict `MOTIF`.
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).parent.parent
STATIC = ROOT / "static"

# Misma paleta que static/favicon.svg
PAPER = (244, 241, 234)
ACCENT = (194, 85, 42)

# Geometría relativa al lienzo 64×64 del SVG.
MOTIF = [
    # (color, x, y, w, h, radius_ratio)
    (PAPER, 0, 0, 64, 64, 0.1875),  # fondo
    (ACCENT, 10, 10, 44, 44, 0.136),  # marco terracota
    (PAPER, 18, 18, 28, 28, 0.107),  # hueco central
    (ACCENT, 24, 24, 16, 16, 0.125),  # sello
]


def _round_rect(draw, xy, radius, fill):
    """Pillow ≥8.0 trae rounded_rectangle nativo."""
    draw.rounded_rectangle(xy, radius=radius, fill=fill)


def render(size: int, *, transparent_outer: bool = False) -> Image.Image:
    mode = "RGBA" if transparent_outer else "RGB"
    background = (0, 0, 0, 0) if transparent_outer else PAPER
    img = Image.new(mode, (size, size), background)
    draw = ImageDraw.Draw(img)
    scale = size / 64
    for color, x, y, w, h, r_ratio in MOTIF:
        sx = int(x * scale)
        sy = int(y * scale)
        sw = int(w * scale)
        sh = int(h * scale)
        radius = int(min(sw, sh) * r_ratio)
        resolved_color = (*color, 255) if transparent_outer else color
        _round_rect(draw, (sx, sy, sx + sw, sy + sh), radius, resolved_color)
    return img


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--macos-source", type=Path)
    args = parser.parse_args()
    targets = [
        ("apple-touch-icon.png", 180),
        ("icon-192.png", 192),
        ("icon-512.png", 512),
    ]
    for name, size in targets:
        path = STATIC / name
        render(size).save(path, format="PNG", optimize=True)
        print(f"  ✓ {path.relative_to(ROOT)} ({size}×{size})")
    if args.macos_source:
        args.macos_source.parent.mkdir(parents=True, exist_ok=True)
        # macOS does not mask custom icons automatically. Keep the web icons
        # opaque, but give the .icns source true transparent outer corners.
        render(1024, transparent_outer=True).save(args.macos_source, format="PNG", optimize=True)
        print(f"  ✓ {args.macos_source} (1024×1024)")


if __name__ == "__main__":
    main()
