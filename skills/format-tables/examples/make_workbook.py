"""Create a fictional measurement workbook with a matching header template."""
import argparse
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def prepared_workbook():
    book = Workbook()
    sheet = book.active
    sheet.title = "Records"
    sheet.append(("Record ID", "Group", "Length (mm)"))
    for cell in sheet[1]:
        cell.font = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
        cell.fill = PatternFill("solid", fgColor="225C81")
    sheet.column_dimensions["A"].width = 16
    sheet.column_dimensions["C"].width = 16
    return book


def build(output):
    output.mkdir(parents=True, exist_ok=False)
    template = prepared_workbook()
    template.save(output / "Example template.xlsx")
    template.close()
    book = prepared_workbook()
    sheet = book.active
    for row in (("0007", "A", 10), ("0018", "A", 15), ("0019", "B", 4)):
        sheet.append(row)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = "A1:C4"
    book.save(output / "Measurements.xlsx")
    book.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New output directory")
    build(parser.parse_args().output)
