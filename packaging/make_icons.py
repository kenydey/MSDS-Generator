# -*- coding: utf-8 -*-
"""生成 MSDS Generator 图标与安装程序向导图。

用法：
    python packaging/make_icons.py
需要 Pillow 与 ImageMagick（用于 SVG -> PNG）。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ICON_DIR = ROOT / "assets" / "icons"
SVG = ICON_DIR / "msds_icon.svg"
MASTER = ICON_DIR / "msds_1024.png"
ICO = ICON_DIR / "msds.ico"
WIZARD = ROOT / "packaging" / "installer_wizard.bmp"
SMALL = ROOT / "packaging" / "installer_small.bmp"


def render_master() -> None:
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["magick", "-background", "none", str(SVG), "-resize", "1024x1024", str(MASTER)],
        check=True,
    )


def save_ico() -> None:
    image = Image.open(MASTER).convert("RGBA")
    sizes = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)]
    image.save(ICO, format="ICO", sizes=sizes)


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        Path("C:/Windows/Fonts/msyhbd.ttc") if bold else Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/arialbd.ttf") if bold else Path("C:/Windows/Fonts/arial.ttf"),
    ]
    for path in candidates:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=size, index=0)
            except Exception:
                continue
    return ImageFont.load_default()


def _gradient(size: tuple[int, int]) -> Image.Image:
    width, height = size
    top = (8, 28, 51)
    bottom = (14, 116, 144)
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color)
    return image


def make_wizard() -> None:
    width, height = 164, 314
    bg = _gradient((width, height)).convert("RGBA")
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse((-40, 230, 120, 390), fill=(52, 211, 153, 22))
    od.ellipse((90, -50, 230, 90), fill=(34, 211, 238, 26))
    bg = Image.alpha_composite(bg, overlay)

    icon = Image.open(MASTER).convert("RGBA")
    icon.thumbnail((112, 112), Image.LANCZOS)
    bg.alpha_composite(icon, ((width - icon.width) // 2, 38))

    draw = ImageDraw.Draw(bg)
    title_font = _font(24, bold=True)
    sub_font = _font(17, bold=True)
    cn_font = _font(13)
    en_font = _font(10)

    title = "MSDS"
    subtitle = "GENERATOR"
    tw = draw.textlength(title, font=title_font)
    draw.text(((width - tw) / 2, 168), title, font=title_font, fill=(255, 255, 255, 255))
    sw = draw.textlength(subtitle, font=sub_font)
    draw.text(((width - sw) / 2, 200), subtitle, font=sub_font, fill=(125, 211, 252, 255))

    draw.line([(28, 238), (136, 238)], fill=(45, 212, 191, 190), width=2)
    cn = "化学品安全数据表"
    cw = draw.textlength(cn, font=cn_font)
    draw.text(((width - cw) / 2, 252), cn, font=cn_font, fill=(226, 232, 240, 240))
    en = "SAFETY DATA SHEET"
    ew = draw.textlength(en, font=en_font)
    draw.text(((width - ew) / 2, 274), en, font=en_font, fill=(148, 163, 184, 230))

    bg.convert("RGB").save(WIZARD, format="BMP")


def make_small() -> None:
    size = 55
    bg = _gradient((size, size)).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=12, fill=255)
    bg.putalpha(mask)
    icon = Image.open(MASTER).convert("RGBA")
    icon.thumbnail((46, 46), Image.LANCZOS)
    bg.alpha_composite(icon, ((size - icon.width) // 2, (size - icon.height) // 2))
    bg.convert("RGB").save(SMALL, format="BMP")


def main() -> None:
    render_master()
    save_ico()
    make_wizard()
    make_small()
    for path in (MASTER, ICO, WIZARD, SMALL):
        print(f"{path}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
