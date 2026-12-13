"""Editable reference layouts. Interpret only explicitly named measurements as numbers."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
import unicodedata

from openpyxl import Workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

STYLES = ("detail", "summary", "wide", "multi", "submission")


def width_hint(text):
    return max(sum(2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
                   for ch in line) for line in str(text).split("\n"))


def add(sheet, row):
    cells = []
    for value in row:
        if isinstance(value, str) and len(value) > 32767:
            raise ValueError("单元格超过 32,767 字符，请先按内容拆分。")
        cell = Cell(sheet, value=value)
        if isinstance(value, str):
            # A leading '=' in imported text is data, never an instruction to Excel.
            cell.data_type = "s"
        cells.append(cell)
    sheet.append(cells)


def read(path, numeric):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t" if path.suffix.lower() == ".tsv" else ",",
                            strict=True)
        cols = next(reader, [])
        if not cols or len(cols) > 16384 or any(not c.strip() for c in cols) or len(set(cols)) != len(cols):
            raise ValueError("列名为空、重复或列数超过工作表上限。")
        if set(numeric) - set(cols):
            raise ValueError(f"缺少指定的数值列 {set(numeric) - set(cols)}")
        rows = []
        for r in reader:
            if len(r) != len(cols) or not any(r):
                raise ValueError(f"第 {reader.line_num} 行为空或列数不符。")
            for i, value in enumerate(r):
                if not value:
                    r[i] = None
                elif cols[i] in numeric:
                    value = Decimal(value)
                    if not value.is_finite() or not -307 <= value.adjusted() <= 307 or len(value.as_tuple().digits) > 15:
                        raise ValueError(f"第 {reader.line_num} 行超出数值精度。请按文本导入。")
                    r[i] = value
            rows.append(r)
    if not rows:
        raise ValueError("未找到数据行。")
    return cols, rows


def format_sheet(sheet, headers=1, submission=False, filters=False):
    widths = {}
    for i, column in enumerate(sheet.columns, 1):
        width = max((width_hint(c.value) for c in column if c.value is not None), default=10)
        widths[i] = min(52, max(16, width + 6))
        sheet.column_dimensions[get_column_letter(i)].width = widths[i]
    for i, row in enumerate(sheet.rows, 1):
        lines = 1
        for c in row:
            header = i <= headers
            numeric = c.value is not None and c.data_type == "n"
            c.alignment = Alignment(horizontal="right" if numeric else "left", indent=1,
                                    vertical="center", wrap_text=True)
            if numeric and isinstance(c.value, Decimal):
                c.number_format = "General"
            fg = "000000" if submission else ("FFFFFF" if header else "17354A")
            c.font = Font(name="Times New Roman" if submission else "Calibri", size=11,
                          bold=header, color=fg)
            if submission and (header or i == sheet.max_row):
                c.border = Border(bottom=Side(style="thin", color="000000"))
            if not submission:
                bg = ("125B63" if i == 1 else "336E87") if header else ("F0F6F6" if i % 2 == 0 else "FFFFFF")
                c.fill = PatternFill("solid", fgColor=bg)
            count = sum(1 + width_hint(line) // (widths[c.column] - 5) for line in str(c.value).split("\n"))
            lines = max(lines, count)
        sheet.row_dimensions[i].height = min(408, 18 * lines + 7)
    if not submission:
        sheet.freeze_panes = "B" + str(headers + 1)
        if filters:
            sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False
    sheet.print_title_rows = f"1:{headers}"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1 if sum(widths.values()) < 145 else 0
    sheet.page_setup.fitToHeight = 0
    if sum(widths.values()) > 85:
        sheet.page_setup.orientation = "landscape"


def make(path, style, group, numeric):
    cols, rows = read(path, numeric)
    wb = Workbook()
    wb.remove(wb.active)
    if style in ("detail", "submission", "multi", "wide"):
        sheet = wb.create_sheet("Records")
        if style == "wide":
            if len(cols) < 3:
                raise ValueError("多级表头示例需至少三列，前两列为记录信息。")
            add(sheet, ["Record information", None, "Reported fields"])
            sheet.merge_cells("A1:B1")
            if len(cols) > 3:
                sheet.merge_cells(start_row=1, end_row=1, start_column=3, end_column=len(cols))
        add(sheet, cols)
        for row in rows:
            add(sheet, row)
        format_sheet(sheet, headers=2 if style == "wide" else 1, submission=style == "submission",
                     filters=style in ("detail", "multi"))
    if style in ("summary", "multi"):
        if not group or group not in cols:
            raise ValueError("汇总需明确对应分组列，请用 --group 指定 CSV 中的列名。")
        groups = {}
        for row in rows:
            name = row[cols.index(group)]
            if name is None:
                raise ValueError("有行缺少分组。请确认纳入范围，或先保留明细。")
            groups.setdefault(name, []).append(row)
        sheet = wb.create_sheet("Summary")
        add(sheet, [group, "Rows", "All rows", "Share of rows"] +
            [c for n in numeric for c in (n + " · valid n", n + " · mean")])
        for name, records in groups.items():
            data = [name, len(records), len(rows), len(records) / len(rows)]
            for n in numeric:
                values = [r[cols.index(n)] for r in records if r[cols.index(n)] is not None]
                data += [len(values), sum(values) / len(values) if values else None]
            add(sheet, data)
        format_sheet(sheet)
        for cell in sheet["D"][1:]:
            cell.number_format = "0.00%"
    if style == "multi":
        note = wb.create_sheet("Definitions")
        add(note, ["Field", "Storage", "Missing", "Source"])
        for col in cols:
            add(note, [col, "Number" if col in numeric else "Text", "Empty cell", path.name])
        add(note, ["Share of rows", "Fraction", "Not applicable", "Group rows / all source rows"])
        if numeric:
            add(note, ["Mean", "Arithmetic mean", "Excluded from valid n", "Nonempty values in group"])
        format_sheet(note)
    return wb


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--style", choices=STYLES, default="detail")
    cli.add_argument("--group", default="group")
    cli.add_argument("--number", action="append", default=[])
    args = cli.parse_args()
    try:
        numeric = list(dict.fromkeys(args.number))
        if args.input.resolve() == Path(__file__).with_name("records.csv").resolve() and not numeric:
            numeric.append("reading_mm")
        if args.style in ("summary", "multi") and args.group in numeric:
            cli.error("分组列不能同时用作数值列。")
        book = make(args.input, args.style, args.group, numeric)
        args.output.mkdir(parents=True, exist_ok=False)
        book.save(args.output / f"{args.style}.xlsx")
        book.close()
    except (OSError, ValueError, csv.Error, InvalidOperation) as error:
        cli.error(f"未生成工作簿，请核对输入列或目录。{error}")
