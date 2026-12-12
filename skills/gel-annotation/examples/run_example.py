#!/usr/bin/env python3
"""Reproduce the bundled synthetic example in a new directory."""

import argparse
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


def run(output):
    output = output.absolute()
    entry = Path(__file__).resolve().parents[1] / "scripts/run.py"
    subprocess.run([sys.executable, "-X", "utf8", "-B", str(entry), "demo", "--output", str(output)],
                   check=True, stdout=subprocess.DEVNULL)

    previews = []
    for name in ("view.png", "annotated.png"):
        with Image.open(output / name) as image:
            previews.append(ImageOps.contain(image, (600, 600), Image.Resampling.LANCZOS))
    canvas = Image.new("RGB", (1224, 76 + max(p.height for p in previews)), "white")
    draw = ImageDraw.Draw(canvas)
    title = ImageFont.load_default(size=20)
    label_font = ImageFont.load_default(size=16)
    draw.text((8, 8), "Well annotation demo | Synthetic image, no experiment", font=title, fill="#172033")
    for x, preview, label in zip((8, 616), previews, ("Synthetic input", "Annotated output")):
        draw.text((x, 40), label, font=label_font, fill="#172033")
        canvas.paste(preview, (x, 65))
    with (output / "comparison.png").open("xb") as handle:
        canvas.save(handle, format="PNG")
    return output / "comparison.png"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="an entirely new output directory")
    args = parser.parse_args()
    try:
        print(run(args.output))
    except (OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Unable to reproduce sample: {exc}\n")


if __name__ == "__main__":
    main()
