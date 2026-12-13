"""Editable SVG comparison example, using a user-provided UTF-8 CSV/TSV."""
import argparse
import csv
import sys
from math import ceil, isfinite
from pathlib import Path
import unicodedata
from xml.sax.saxutils import escape

# Physical canvas width in mm, target label size in pt, accent, ink, grid.
STYLES = {
    "journal": (106, 8.5, "#006E76", "#17354A", "#D6E0E5"),
    "panels": (180, 8.5, "#305C98", "#192F44", "#DFE4E8"),
    "dense": (180, 7.5, "#93401F", "#382E27", "#E6DBCF"),
    "talk": (305, 19, "#1468B3", "#15364A", "#D1DFE7"),
}


def read_rows(path, label, value, group):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t" if path.suffix.lower() == ".tsv" else ",")
        names = reader.fieldnames or []
        if not {label, value} <= set(names) or len(set(names)) != len(names):
            raise ValueError(f"请指定有效的名称和值列。现有列名 {names}")
        if label == value or (group and (group not in names or group in (label, value))):
            raise ValueError("名称、数值和分组须使用不同且已有的列。")
        if not group and "group" in names and "group" not in (label, value):
            group = "group"
        rows = {}
        for r in reader:
            if None in r or None in r.values() or not r[label].strip() or (group and not r[group].strip()):
                raise ValueError(f"第 {reader.line_num} 行存在缺列、多列或空名称。")
            text = r[value].strip()
            v = float(text) if text else None
            if v is not None and not isfinite(v):
                raise ValueError(f"第 {reader.line_num} 行数值非有限。")
            rows.setdefault(r[group] if group else "", []).append((r[label], v, text))
    if not rows:
        raise ValueError("没有数据行。")
    return rows


def width_hint(label):
    return sum(1.1 if unicodedata.east_asian_width(ch) in ("W", "F") else .76 for ch in label)


def panel_letter(index):
    letters = ""
    number = index + 1
    while number:
        number, digit = divmod(number - 1, 26)
        letters = chr(65 + digit) + letters
    return letters


def align_panel_rows(rows):
    """Align comparable categories without inferring paired observations."""
    orders = {}
    aligned = {}
    for group, records in rows.items():
        by_label = {record[0]: record for record in records}
        if len(by_label) != len(records):
            print(f"分组 {group} 的标签重复，保留该组原序，请勿按行比较。", file=sys.stderr)
            aligned[group] = records
            continue
        order = orders.setdefault(frozenset(by_label), tuple(by_label))
        aligned[group] = [by_label[label] for label in order]
    if len(orders) > 1:
        print("各组标签集合不同，仅对齐集合相同的组。请按标签核对，勿跨集合按行比较。", file=sys.stderr)
    return aligned


def draw(rows, style, title):
    if style == "panels" and len(rows) > 1:
        rows = align_panel_rows(rows)
    width, pt, accent, ink, grid = STYLES[style]
    # Compose in typographic points. Never shrink the text to fit longer labels.
    mm = 25.4 / 72
    w = width / mm
    values = [v for points in rows.values() for _, v, _ in points if v is not None]
    if not values:
        raise ValueError("无可绘制数值。请提供测量值，缺失值不替换为零。")
    low, high = min(0, min(values)), max(0, max(values))
    span = high - low or 1
    if not isfinite(span):
        raise ValueError("数值跨度超出示例范围。请按适当单位换算并注明。")
    cols = min(2, len(rows)) if style == "panels" else 1
    pad = pt * 1.5
    panel_width = (w - (cols + 1) * pad) / cols
    labels = [name for points in rows.values() for name, _, _ in points]
    numbers = [text or "NA" for points in rows.values() for _, _, text in points]
    if any("\n" in t or "\r" in t for t in [title, *labels, *rows, *numbers]):
        raise ValueError("本例使用单行文字，请为多行文字改用分层布局。")
    left = (max(map(width_hint, labels)) + 1) * pt
    right = panel_width - (max(map(width_hint, numbers)) + 1) * pt
    if right - left < 7 * pt or width_hint(title) * pt * 1.22 > w - 2 * pad:
        raise ValueError("标题、标签或数值过宽。请使用已确认的简称或调整母版尺寸。")
    zero = left + (-low / span) * (right - left)
    pitch = pt * (1.62 if style == "dense" else 2.15)
    band = max(len(points) for points in rows.values()) * pitch + 4.7 * pt
    h = ceil(4 * pt + ceil(len(rows) / cols) * band)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" height="{h*mm:.3f}mm" viewBox="0 0 {w:.4f} {h}">',
           f'<title>{escape(title)}</title><rect width="100%" height="100%" fill="#fff"/>',
           f'<g font-family="Arial, sans-serif" font-size="{pt}" fill="{ink}">']

    def text(x, y, value, attrs=""):
        svg.append(f'<text x="{x:.3f}" y="{y:.3f}" {attrs}>{escape(value)}</text>')

    text(pad, 2.15 * pt, title, f'font-size="{pt*1.22}" font-weight="bold"')
    for j, (name, records) in enumerate(rows.items()):
        title_label = (f"{panel_letter(j)}   " if cols > 1 else "") + name
        if width_hint(title_label) * pt > panel_width:
            raise ValueError("分组标签过宽，请调整为单栏或使用已确认的简称。")
        svg.append(f'<g id="group-{j+1}" transform="translate({pad+(j%cols)*(panel_width+pad):.4f} {3.7*pt+j//cols*band:.3f})">')
        text(0, pt, title_label, f'fill="{accent}" font-weight="bold"')
        bottom = 1.8 * pt + len(records) * pitch
        svg.append(f'<path d="M{zero:.3f} {1.7*pt}V{bottom:.3f}" stroke="{ink}" stroke-width=".65"/>')
        for i, (label, number, original) in enumerate(records):
            y = 1.8 * pt + pitch * (i + .5)
            text(0, y + .33*pt, label)
            svg.append(f'<path d="M{left:.3f} {y:.3f}H{right:.3f}" stroke="{grid}" stroke-width=".55"/>')
            if number is not None:
                x = left + ((number - low) / span) * (right - left)
                svg.append(f'<path d="M{zero:.3f} {y:.3f}H{x:.3f}" stroke="{accent}" stroke-width="{pt*.23}"/>')
                svg.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{pt*.36}" fill="{accent}"/>')
            text(panel_width, y + .33*pt, original or "NA", 'text-anchor="end"')
        text(zero, bottom + 1.1*pt, "0", 'text-anchor="middle"')
        svg.append("</g>")
    return "\n".join([*svg, "</g></svg>\n"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--style", choices=STYLES, default="journal")
    parser.add_argument("--label", default="label")
    parser.add_argument("--group")
    parser.add_argument("--value", default="value")
    parser.add_argument("--title", help="目标量及其单位")
    args = parser.parse_args()
    try:
        groups = read_rows(args.input, args.label, args.value, args.group)
        result = draw(groups, args.style, args.title or args.value)
        args.output.mkdir(parents=True, exist_ok=False)
        (args.output / f"{args.style}.svg").write_text(result, encoding="utf-8")
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
