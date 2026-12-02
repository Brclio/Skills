#!/usr/bin/env python3
"""Make a numbered, EXIF-oriented contact grid for inspecting an original vehicle photo."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("photo", type=Path)
    cli.add_argument("preview", type=Path, help="new PNG in a working directory")
    cli.add_argument("--columns", type=int, default=30)
    cli.add_argument("--rows", type=int, help="default: approximately square cells")
    args = cli.parse_args()
    with Image.open(args.photo) as original:
        img = ImageOps.exif_transpose(original).convert("RGB")
    cols = args.columns
    rows = args.rows if args.rows is not None else max(1, round(cols * img.height / img.width))
    if not 1 <= cols <= img.width or not 1 <= rows <= img.height:
        cli.error("use positive grid dimensions no larger than the source pixel dimensions")
    scale = min(34 * cols / img.width, 1550 / img.width)
    width, height = max(1, round(img.width * scale)), max(1, round(img.height * scale))
    margin = 32
    sheet = Image.new("RGB", (width + margin, height + margin), "white")
    sheet.paste(img.resize((width, height), Image.Resampling.LANCZOS), (margin, margin))
    draw = ImageDraw.Draw(sheet)
    for r in range(rows):
        y = margin + (r + .5) * height / rows
        draw.text((2, y - 5), str(r + 1), fill="black")
        for c in range(cols):
            x = margin + (c + .5) * width / cols
            if r == 0:
                draw.text((x - 5, 8), str(c + 1), fill="black")
            draw.ellipse((x - 2, y - 2, x + 2, y + 2), outline="black", fill="white")
    with args.preview.open("xb") as out:
        sheet.save(out, "PNG")
    print(f"{cols} columns × {rows} rows. Store {rows} strings, each {cols} characters wide.")


if __name__ == "__main__":
    main()
