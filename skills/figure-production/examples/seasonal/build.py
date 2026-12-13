"""Paired seasonal readings from the six fictional records shipped with this skill."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid
from xml.etree import ElementTree as ET

from PIL import Image

HERE = Path(__file__).resolve().parent
SITES = ("North", "Central", "South")
SEASONS = ("Spring", "Autumn")
SPRING, AUTUMN = "#006B70", "#AA461F"


def read_pairs(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if sorted(rows.fieldnames or []) != ["group", "label", "value"]:
            raise ValueError("Expected label, value and group columns")
        values = {}
        for row in rows:
            key = row["label"], row["group"]
            if None in row or key[0] not in SITES or key[1] not in SEASONS or key in values:
                raise ValueError(f"Unexpected or duplicate site and season at line {rows.line_num}: {key}")
            value = int(row["value"] or "")
            if not 15 <= value <= 40:
                raise ValueError("This example uses a fixed 15–40 mm scale")
            values[key] = value
    missing = [(site, season) for site in SITES for season in SEASONS if (site, season) not in values]
    if missing:
        raise ValueError(f"Missing site and season: {missing}")
    return {site: tuple(values[site, season] for season in SEASONS) for site in SITES}


def plot(pairs, style):
    # A 4 × 2 inch canvas, in points. Fixed axis for comparisons across runs.
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="101.6mm",
                     height="50.8mm", viewBox="0 0 288 144")
    ET.SubElement(svg, "title").text = "Spring and autumn readings at three sites"
    ET.SubElement(svg, "rect", width="288", height="144", fill=style["background"])
    body = ET.SubElement(svg, "g", fill=style["text_color"],
                         attrib={"font-family": style["font_family"], "font-size": str(style["label_pt"])})

    def label(parent, x, y, value, anchor="start", **attrs):
        ET.SubElement(parent, "text", x=str(x), y=str(y),
                      attrib={"text-anchor": anchor, **attrs}).text = str(value)

    def line(parent, x1, y1, x2, y2, color, weight):
        ET.SubElement(parent, "line", x1=str(x1), y1=str(y1), x2=str(x2), y2=str(y2),
                      stroke=color, attrib={"stroke-width": str(weight)})

    def mark(parent, x, y, season):
        d = style["marker_diameter_pt"]
        if season == "Spring":
            ET.SubElement(parent, "circle", cx=str(x), cy=str(y), r=str(d/2), fill=SPRING)
        else:
            ET.SubElement(parent, "rect", x=str(x-d/2), y=str(y-d/2), width=str(d), height=str(d),
                          fill=AUTUMN)

    def scale(value):
        return 52 + 6 * (value - 15)

    bold = {"font-size": str(style["subtitle_pt"]), "font-weight": "bold"}
    label(body, 9, 16, "Readings by site (mm)", **bold)
    for x, season in zip((177, 229), SEASONS):
        mark(body, x, 13, season)
        label(body, x+6, 16, season)
    axis = ET.SubElement(body, "g", id="scale")
    label(axis, 9, 37, "Site", **bold)
    label(axis, 276, 37, "Change", "end", **bold)
    for tick in range(15, 41, 5):
        x = scale(tick)
        line(axis, x, 43, x, 119, style["grid_color"], style["grid_line_pt"])
        label(axis, x, 37, tick, "middle")
    for i, (site, (spring, autumn)) in enumerate(pairs.items()):
        y = 55 + 26*i
        row = ET.SubElement(body, "g", id=site)
        label(row, 9, y+3, site)
        line(row, scale(spring), y, scale(autumn), y, "#82999D", style["data_line_pt"])
        if spring == autumn:
            raise ValueError(f"Coincident markers at {site} require a different layout")
        for value, season, color, offset in zip((spring, autumn), SEASONS, (SPRING, AUTUMN), (-4, 10)):
            mark(row, scale(value), y, season)
            ET.SubElement(row, "rect", x=str(scale(value)-5), y=str(y+offset-7),
                          width="10", height="8", fill=style["background"])
            label(row, scale(value), y+offset, value, "middle", fill=color)
        label(row, 276, y+3, f"{autumn-spring:+d}".replace("-", "−"), "end", **bold)
        segment = row.find("line")
        if any((int(segment.get(attr))-52)/6+15 != v
               for attr, v in zip(("x1", "x2"), (spring, autumn))):
            raise ValueError(f"Position mismatch at {site}")
    label(body, 9, 135, "Change = autumn − spring (mm)")
    ET.indent(svg)
    return ET.ElementTree(svg)


def build(output):
    pairs = read_pairs(HERE.parent / "records.csv")
    style = json.loads((HERE.parents[1] / "assets/style.json").read_text(encoding="utf-8"))
    dpi = style["combination_ppi"]
    output.mkdir(parents=True, exist_ok=True)
    if output.is_symlink() or any(output.iterdir()):
        raise ValueError("Select a new or empty output directory")
    master = output / "Seasonal.svg"
    plot(pairs, style).write(master, encoding="utf-8", xml_declaration=True)
    with tempfile.TemporaryDirectory() as profile:
        env = dict(os.environ, INKSCAPE_PROFILE_DIR=profile, GSETTINGS_BACKEND="memory",
                   XDG_CACHE_HOME=profile)
        # A read-only Linux runtime can supply licensed fonts without publishing them.
        share = Path(sys.prefix) / "share"
        if sys.platform.startswith("linux") and (share / "fonts").is_dir():
            env["XDG_DATA_HOME"] = str(share)
        tag = [f"--app-id-tag=season{uuid.uuid4().hex}"] if sys.platform.startswith("linux") else []
        for ext in (".pdf", ".png"):
            subprocess.run(["inkscape", *tag, master, f"--export-filename={master.with_suffix(ext)}",
                            f"--export-dpi={dpi}"], env=env, check=True)
    with Image.open(master.with_suffix(".png")) as png:
        png.convert("RGB").save(master.with_suffix(".tiff"), compression="tiff_lzw", dpi=(dpi, dpi))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        build(args.output_dir)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
