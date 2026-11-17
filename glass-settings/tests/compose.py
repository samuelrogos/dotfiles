#!/usr/bin/env python3
"""Preview helper: put the transparent window screenshots on top of a wallpaper.

The real glass (blur, refraction, edge light) is drawn by the hyprliquid plugin inside Hyprland.
This only imitates the first two ingredients (blur and the tint from the window rule), so you can
judge contrast and colour. It is not what the plugin renders.

    python3 tests/compose.py SHOTS_DIR OUT_DIR [BACKDROP_IMAGE]
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

TINT = (0x1A, 0x1B, 0x26, 0.5)   # tint_color in the generated window rule
BLUR = 30                        # px at 2x
PAD = 110


def backdrop(path: Path | None, size: tuple[int, int], tmp: Path) -> Image.Image:
    if path is None:
        path = tmp / "backdrop.jpg"
        subprocess.run(["convert", "-seed", "31", "-size", f"{size[0] // 2}x{size[1] // 2}", "plasma:fractal", "-blur", "0x6", str(path)], check=True)
    return Image.open(path).convert("RGB").resize(size, Image.LANCZOS)


def compose(shot: Path, out: Path, bg_path: Path | None) -> None:
    win = Image.open(shot).convert("RGBA")
    w, h = win.size
    canvas = backdrop(bg_path, (w + 2 * PAD, h + 2 * PAD), out.parent)

    region = canvas.crop((PAD, PAD, PAD + w, PAD + h)).filter(ImageFilter.GaussianBlur(BLUR))
    region = ImageEnhance.Color(region).enhance(1.25)
    glass = Image.alpha_composite(region.convert("RGBA"), Image.new("RGBA", (w, h), (*TINT[:3], int(255 * TINT[3]))))

    radius = 48
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)

    shadow = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(shadow).rounded_rectangle((PAD, PAD + 18, PAD + w, PAD + h + 18), radius, fill=120)
    shadow = shadow.filter(ImageFilter.GaussianBlur(40))
    canvas = Image.composite(Image.new("RGB", canvas.size, (0, 0, 0)), canvas, shadow)

    canvas.paste(glass.convert("RGB"), (PAD, PAD), mask)
    result = canvas.convert("RGBA")
    result.alpha_composite(win, (PAD, PAD))
    result.convert("RGB").save(out, quality=92) if out.suffix.lower() in (".jpg", ".jpeg") else result.save(out)


def main() -> int:
    shots = Path(sys.argv[1])
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    bg = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    for png in sorted(shots.glob("*.png")):
        compose(png, out / png.name, bg)
        print("composed", png.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
