"""Read existing identity and display records, preserving physical keys as text."""
from __future__ import annotations

import csv
import io
import json
from itertools import zip_longest
import re

ALIASES = {
    "row": ("排", "排号", "排编号", "row_id", "孔排", "行号"),
    "well": ("孔", "孔号", "物理孔号", "lane", "泳道", "泳道号"),
    "sample_id": ("样本", "样本名", "样品名", "样本编号", "样本id", "编号", "sample", "id"),
    "display_label": ("标签", "名称", "显示名", "登记名", "显示名称", "显示标签", "name", "label"),
    "role": ("类型", "角色", "类别", "type"),
    "group": ("分组", "组", "组名"),
    "loading_order": ("上样顺序", "顺序", "order"),
    "x": ("孔心x", "中心x", "pixel_x", "lane_x"),
    "y": ("孔心y", "中心y", "pixel_y", "lane_y", "纵坐标"),
    "source": ("依据", "来源", "标尺依据", "bp_source"),
}
FIELDS = {alias: key for key, names in ALIASES.items() for alias in (key, *names)}
ROLES = {
    "marker": ("marker", "ladder", "标尺", "标记"),
    "empty": ("empty", "blank_well", "空", "空孔"),
    "pending": ("unknown", "pending", "待确认", "不明", "待核", "?"),
    "unrecorded": ("unrecorded", "未登记", "未记录"),
    "control": ("control", "对照", "ntc", "pc", "nc", "阴性对照", "阳性对照"),
    "sample": ("sample", "样品", "样本"),
}

IMAGE_FIELDS = ("原图SHA256", "顺时针旋转", "水平镜像")
STYLES = ("standard", "simple", "paper", "dense")
SIDES = ("top", "bottom", "left", "right")


def saved_settings(rows, digest):
    """Check the entire saved table before filtering rows or reusing coordinates."""
    extras = [r.get("extra", {}) for r in rows]
    if not any(key in e for e in extras for key in IMAGE_FIELDS):
        return None
    settings = {tuple(e.get(key) for key in (*IMAGE_FIELDS, "标注版式", "标签方向", "自定义版式")) for e in extras}
    if len(settings) != 1:
        raise ValueError("孔位表各行的原图、方向或版式不一致，请核对来源。")
    source, angle, mirror, style, side, custom = settings.pop()
    if source != digest:
        raise ValueError("孔位表与原图 SHA256 不符，不能复用坐标。")
    if angle not in ("0", "90", "180", "270") or mirror not in ("0", "1"):
        raise ValueError("孔位表缺少有效的旋转或镜像方向。")
    if style not in STYLES or side not in SIDES:
        raise ValueError("孔位表的版式或标签方向无效。")
    return int(angle), mirror == "1", style, side, custom


def saved_scales(rows):
    scales = []
    for row in rows:
        data = row["extra"].get("标尺刻度")
        if not data:
            continue
        ticks = json.loads(data)
        if not isinstance(ticks, list) or not all(isinstance(t, list) and len(t) == 3
                and all(isinstance(s, str) for s in t) for t in ticks):
            raise ValueError("孔位表的标尺刻度格式无效。")
        for y, label, source in ticks:
            scales.append(dict(row=row["row"], well=row["well"], y=y, display_label=label, source=source))
    return scales


def wells_csv(lanes, guides, digest, rotate, mirror, style, side, custom):
    """One row per physical well, including empty wells. Never persist rejected points."""
    ticks = {}
    for g in guides:
        if g.get("drawn"):
            ticks.setdefault((g["row"], g["well"]), []).append([str(g["pixel"]), g["display_label"], g["source"]])
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    header = ["排号", "孔号", "类型", "样本编号", "显示名", "x", "y", "分组", "上样顺序",
              *IMAGE_FIELDS, "标注版式", "标签方向"]
    metadata = [digest, rotate, int(mirror), style, side]
    if custom:
        header.append("自定义版式")
        metadata.append(custom)
    if ticks:
        header.append("标尺刻度")
    writer.writerow(header)
    for lane in lanes:
        if lane.get("conflict"):
            lane = dict(row=lane["row"], well=lane["well"], role="待核")
        row = [lane["row"], lane["well"], lane.get("role"), lane.get("sample_id"),
               lane.get("display_label"), *(lane.get("point") or ("", "")),
               lane.get("group"), lane.get("loading_order"), *metadata]
        if ticks:
            entries = ticks.get((lane["row"], lane["well"]))
            row.append(json.dumps(entries, ensure_ascii=False) if entries else "")
        writer.writerow(row)
    return stream.getvalue().encode("utf-8-sig")


def markdown_rows(text):
    def cells(line):
        return [v.replace(r"\|", "|").strip() for v in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
    rows = []
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if i and "|" in line
              and all(re.fullmatch(r":?-{3,}:?", s) for s in cells(line))]
    if len(starts) != 1:
        raise ValueError("请将本图对应的一张 Markdown 表单独提供。")
    i = starts[0]
    rows.append(cells(lines[i - 1]))
    for line in lines[i + 1:]:
        if "|" not in line:
            break
        rows.append(cells(line))
    return rows


def workbook_rows(path, sheet):
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        if not sheet and len(book.sheetnames) != 1:
            raise ValueError("工作簿有多张表，请用 --sheet 指定其中一张 " + str(book.sheetnames))
        if sheet and sheet not in book.sheetnames:
            raise ValueError(f"找不到工作表 {sheet}")
        ws = book[sheet or book.sheetnames[0]]
        if (ws.max_column or 0) > 256 or (ws.max_row or 0) > 20000:
            raise ValueError("工作表超出记录读取范围，请只提供本图使用的单元格区域。")
        rows = []
        for cells in ws.iter_rows():
            row = []
            for cell in cells:
                value = cell.value
                if cell.data_type in ("f", "e", "d"):
                    raise ValueError(f"{ws.title} {cell.coordinate} 包含公式、错误或日期，请先核实显示文字。")
                if isinstance(value, int) and re.fullmatch("0+", cell.number_format or ""):
                    value = str(value).zfill(len(cell.number_format))
                row.append("" if value is None else str(value))
            rows.append(row)
        return rows
    finally:
        book.close()


def load(path, sheet=None):
    ext = path.suffix.lower()
    if ext == ".xlsx":
        rows = workbook_rows(path, sheet)
    elif ext in (".md", ".markdown"):
        rows = markdown_rows(path.read_text(encoding="utf-8-sig"))
    elif ext in (".csv", ".tsv"):
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, delimiter="\t" if ext == ".tsv" else ",", strict=True))
    else:
        raise ValueError(f"记录需为 CSV、TSV、Markdown 或 XLSX 文件，收到 {path.name}")
    rows = [r for r in rows if any(s.strip() for s in r)]
    if len(rows) < 2:
        raise ValueError(f"{path.name} 缺少表头或记录。")
    names = [FIELDS.get(s.strip().lower().replace(" ", "_"), s.strip()) for s in rows[0]]
    # A generic number is not necessarily a row or an identity.
    if "编号" in rows[0] and "row" not in names and "display_label" in names and "well" in names:
        raise ValueError("编号可能指样本或排号。请根据记录说明将该列明确为排号或样本编号，勿按图片推断。")
    nonblank = [k for k in names if k]
    if "well" not in names or len(nonblank) != len(set(nonblank)):
        raise ValueError(f"{path.name} 需要孔号列且表头不能重名。识别结果 {names}")
    result = []
    if len(rows) > 20000:
        raise ValueError("记录较多，请只提供本图使用的行。")
    for number, cells in enumerate(rows[1:], 2):
        record = {}
        for field, value in zip_longest(names, cells, fillvalue=""):
            value = value.strip()
            if not field and value:
                raise ValueError(f"{path.name} 第 {number} 行有未命名列。")
            if field in ALIASES:
                if len(value) > 1024:
                    raise ValueError(f"第 {number} 行 {field} 内容过长，请提供简短的显示字段。")
                record[field] = value
            elif field:
                record.setdefault("extra", {})[field] = value
        if not record.get("well") or any(record[k] and not record[k].isprintable() for k in ("row", "well") if k in record):
            raise ValueError(f"{path.name} 第 {number} 行需要明确的排号、孔号。")
        record["row"] = record.get("row") or "1"
        result.append(record)
    return result


def pixel(value, limit):
    value = float(value)
    if not 0 <= value < limit:
        raise ValueError("坐标在当前图像之外。")
    return min(round(value), limit - 1)


def merge(records, positions, scales, size):
    """Unconfirmed identities/positions stay in the audit and never shift other keys."""
    lanes, conflicts, issues = {}, [], []
    for rows, geometry in ((records, False), (positions, True)):
        seen = set()
        for item in rows:
            key = (item["row"], item["well"])
            target = lanes.setdefault(key, dict(row=key[0], well=key[1]))
            fields = ("x", "y") if geometry else item.keys()
            if key in seen or any(target.get(k) and item.get(k) and target[k] != item[k] for k in fields):
                conflicts.append(item)
                target["conflict"] = True
            else:
                target.update({k: item[k] for k in fields if item.get(k)})
            seen.add(key)
    occupied = {}
    for (r, w), d in lanes.items():
        role = d.get("role", "")
        d["kind"] = next((k for k, v in ROLES.items() if role.lower() in v),
                         "other" if role else "sample" if d.get("sample_id") else
                         "label" if d.get("display_label") else "unrecorded")
        if d.get("conflict") or (d["kind"] == "empty" and (d.get("sample_id") or
                d.get("display_label", "").lower() not in (*ROLES["empty"], ""))):
            d["conflict"] = True
            issues.append(f"{r}/{w} 的记录有冲突，保留来源，暂停该孔。")
        if d["kind"] in ("pending", "unrecorded"):
            issues.append(f"{r}/{w} 身份未登记或待核。")
        if d["kind"] == "sample" and not (d.get("sample_id") or d.get("display_label")):
            issues.append(f"{r}/{w} 缺少样本标识。")
        d["point"] = None
        if not d.get("x") or not d.get("y"):
            issues.append(f"{r}/{w} 需要看图核对孔位。")
            continue
        try:
            xy = (pixel(d["x"], size[0]), pixel(d["y"], size[1]))
        except ValueError:
            issues.append(f"{r}/{w} 坐标无效，请核对图片方向和范围。")
            continue
        if xy in occupied:
            occupied[xy]["point"] = None
            issues.append(f"{r}/{w} 与其他孔共用坐标，暂停重叠孔。")
        elif not d.get("conflict"):
            d["point"] = xy
        occupied[xy] = d
    guides = {}
    for s in scales:
        key = (s["row"], s["well"])
        d = lanes.get(key)
        if not (d and d["kind"] == "marker" and d["point"] and s.get("source") and s.get("display_label")):
            issues.append(f"{key} 尺寸条目缺少可核对的 Marker、标签或依据，略去。")
            continue
        try:
            y = pixel(s.get("y", ""), size[1])
        except ValueError:
            issues.append(f"{key} 标尺位置无效，略去。")
            continue
        index = (*key, y)
        if index in guides:
            guides[index] = None
            issues.append(f"{key} 位置 {y} 有多条刻度记录，暂停此刻度。")
        else:
            guides[index] = dict(s, pixel=y, marker_x=d["point"][0])
    return list(lanes.values()), [g for g in guides.values() if g], conflicts, issues
