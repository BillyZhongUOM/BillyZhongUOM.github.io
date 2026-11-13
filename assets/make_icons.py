#!/usr/bin/env python3
"""Generate the PNG icons that sit beside assets/favicon.svg.

    python3 assets/make_icons.py

Writes favicon-48.png (browser tab fallback where SVG icons are not supported)
and apple-touch-icon.png (180x180, home screen). Same mark as the SVG: "XZ" in a
serif on the site's navy. Needs Pillow; run it only if the mark or colour changes.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
NAVY = (11, 61, 107)      # --accent
PAPER = (251, 250, 247)   # --paper

SERIF_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "/Library/Fonts/Georgia.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
]


def serif(size):
    for path in SERIF_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    raise SystemExit("No serif font found; add a path to SERIF_CANDIDATES.")


def mark(size, radius_ratio, out_name):
    # Draw at 4x and downsample for clean edges at small sizes.
    scale = 4
    big = size * scale
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, big - 1, big - 1], radius=int(big * radius_ratio), fill=NAVY)
    font = serif(int(big * 0.47))
    box = d.textbbox((0, 0), "XZ", font=font)
    x = (big - (box[2] - box[0])) / 2 - box[0]
    y = (big - (box[3] - box[1])) / 2 - box[1]
    d.text((x, y), "XZ", font=font, fill=PAPER)
    img = img.resize((size, size), Image.LANCZOS)
    img.save(HERE / out_name, "PNG")
    print("Wrote %s (%dx%d)" % (out_name, size, size))


def main():
    mark(48, 0.094, "favicon-48.png")
    # iOS applies its own corner mask, so the touch icon is a full square.
    mark(180, 0.0, "apple-touch-icon.png")


if __name__ == "__main__":
    main()
