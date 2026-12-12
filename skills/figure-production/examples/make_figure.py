"""Build four small files representing the same two fictional bars."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw


def build(output):
    output.mkdir(parents=True, exist_ok=False)
    image = Image.new("RGB", (400, 240), "white")
    draw = ImageDraw.Draw(image)
    draw.line((40, 22, 40, 203, 360, 203), fill="#24333A", width=3)
    bars = ((106, 114, 177, 202, "#225C81"), (237, 62, 308, 202, "#398B75"))
    svg_bars = []
    for left, top, right, bottom, color in bars:
        draw.rectangle((left, top, right - 1, bottom - 1), fill=color)
        svg_bars.append(f'<rect x="{left}" y="{top}" width="{right-left}" height="{bottom-top}" fill="{color}"/>')
    draw.text((138, 218), "A", fill="#24333A")
    draw.text((269, 218), "B", fill="#24333A")
    image.save(output / "example.png", dpi=(200, 200))
    image.save(output / "example.tiff", dpi=(200, 200), compression="tiff_lzw")
    image.save(output / "example.pdf", resolution=200)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="50.8mm" height="30.48mm" viewBox="0 0 400 240">'
        '<title>Two fictional bars</title><rect width="400" height="240" fill="white"/>'
        '<path d="M40 22V203H360" stroke="#24333A" stroke-width="3" fill="none"/>'
        + "".join(svg_bars)
        + '<g fill="#24333A" font-size="10" font-family="sans-serif">'
          '<text x="138" y="227">A</text><text x="269" y="227">B</text></g></svg>\n'
    )
    (output / "example.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New output directory")
    build(parser.parse_args().output)
