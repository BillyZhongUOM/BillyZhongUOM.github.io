#!/usr/bin/env python3
"""Render the Chinese name in Xingkai (行楷) as two small PNGs for the page heading.

    python3 assets/make_name_zh.py            # writes name-zh-light.png and name-zh-dark.png
    python3 assets/make_name_zh.py --weight Light

Why an image: visitors' phones and Windows machines rarely have a Xingkai font,
so live text would fall back to an ordinary typeface there. A picture of the three
characters looks the same everywhere. The real text stays on the page as the
image's alt text, in the bio and in the structured data.

The lettering comes from "Xingkai SC" (行楷-简), a font that ships with macOS, so
this script only runs on a Mac that has it. Needs Pillow. Re-run it if the name,
weight or the ink colours below change, then run build.py.
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
NAME = json.loads((HERE.parent / "content" / "profile.json").read_text(encoding="utf-8"))["name_zh"]

# One ink per theme. Keep in step with --ink-2 in site.css.
INKS = {"light": (71, 83, 95), "dark": (180, 191, 202)}

FONT_SIZE = 220        # px; about four times the largest size it is shown at
TRACKING = -0.05       # space between characters, in em (negative: the glyphs carry wide side bearings)
PAD = 6                # transparent margin so strokes are never clipped


def find_xingkai():
    roots = [
        Path("/System/Library/AssetsV2/com_apple_MobileAsset_Font8"),
        Path("/System/Library/AssetsV2/com_apple_MobileAsset_Font7"),
        Path("/System/Library/Fonts"),
        Path("/Library/Fonts"),
        Path.home() / "Library" / "Fonts",
    ]
    for root in roots:
        if root.exists():
            for path in root.rglob("Xingkai.ttc"):
                return path
    sys.exit("Xingkai.ttc not found. Open Font Book, download 'Xingkai SC' (行楷-简), and run again.")


def load_face(path, weight):
    index = 0
    while True:
        try:
            font = ImageFont.truetype(str(path), FONT_SIZE, index=index)
        except OSError:
            break
        family, style = font.getname()
        if family == "Xingkai SC" and style == weight:
            return font
        index += 1
    sys.exit("No 'Xingkai SC %s' face inside %s" % (weight, path))


def render(font, ink):
    step = int(FONT_SIZE * (1 + TRACKING))
    canvas = Image.new("L", (step * len(NAME) + FONT_SIZE, FONT_SIZE * 2), 0)
    draw = ImageDraw.Draw(canvas)
    for i, ch in enumerate(NAME):
        draw.text((FONT_SIZE // 2 + i * step, FONT_SIZE // 2), ch, font=font, fill=255)
    box = canvas.getbbox()
    box = (box[0] - PAD, box[1] - PAD, box[2] + PAD, box[3] + PAD)
    alpha = canvas.crop(box)
    out = Image.new("RGBA", alpha.size, ink + (0,))
    out.putalpha(alpha)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weight", default="Bold", choices=["Light", "Bold"])
    ap.add_argument("--suffix", default="", help="extra text in the file name, for trying variants")
    args = ap.parse_args()

    font = load_face(find_xingkai(), args.weight)
    for theme, ink in INKS.items():
        img = render(font, ink)
        name = "name-zh-%s%s.png" % (theme, args.suffix)
        img.save(HERE / name, "PNG", optimize=True)
        print("Wrote %s (%dx%d), %s, Xingkai SC %s" % (name, img.width, img.height, NAME, args.weight))


if __name__ == "__main__":
    main()
