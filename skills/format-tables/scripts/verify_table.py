#!/usr/bin/env python3
"""Check a supplementary workbook directly or inspect a strict project delivery."""
import argparse
import re
import sys
import unicodedata
from collections import defaultdict
from copy import copy
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile, BadZipFile
from xml.etree import ElementTree as ET

from markdown_it import MarkdownIt
from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries, get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

SECTIONS = (
    "Title, files and manuscript references", "Worksheets and field definitions",
    "Data sources and record locations", "Calculations and record matching",
    "Rebuild", "Verification and submission status",
)
BLOCK_HEADER = ("Worksheet", "Block range", "Row unit and key", "Fields, units and denominator")
SOURCE_HEADER = ("Worksheet, block and fields", "Input actually read", "Upstream original record",
                 "Record locator", "Processing and role")


def content(token):
    return "".join(x.content for x in token.children or [] if x.type in ("text", "code_inline"))


class ExplicitAnchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if value and (key == "id" or (tag == "a" and key == "name")):
                self.names.add(value)


def markdown_anchors(tokens):
    explicit = ExplicitAnchors()
    headings = set()
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            title = content(tokens[index + 1]).strip().lower()
            base = "".join(char for char in title if char in "-_ " or
                           unicodedata.category(char)[0] in "LMN").replace(" ", "-")
            slug = base
            suffix = 0
            while slug in headings:
                suffix += 1
                slug = f"{base}-{suffix}"
            headings.add(slug)
        if token.type == "html_block":
            explicit.feed(token.content)
        for child in token.children or ():
            if child.type == "html_inline":
                explicit.feed(child.content)
    return headings | explicit.names


def file_links(token, document, anchors, parser, errors):
    files = []
    for node in token.children or []:
        if node.type != "link_open":
            continue
        uri = node.attrGet("href")
        dest = urlsplit(uri)
        if dest.scheme in ("http", "https", "mailto"):
            continue
        path = Path(unquote(dest.path))
        if dest.scheme or dest.netloc or path.is_absolute():
            errors.append(f"README link {uri}: use a relative local link or a public URL")
        else:
            target = (document.parent / path).resolve() if dest.path else document
            if not target.is_file():
                errors.append(f"README link {uri}: target is missing or is not a file")
                continue
            if dest.fragment and target.suffix.lower() in (".md", ".markdown"):
                if target not in anchors:
                    anchors[target] = markdown_anchors(parser.parse(target.read_text(encoding="utf-8")))
                if unquote(dest.fragment) not in anchors[target]:
                    errors.append(f"README link {uri}: Markdown anchor does not exist")
            if dest.path or dest.fragment:
                files.append(target)
    return files


def read_document(path, errors, reviews):
    raw = path.read_text(encoding="utf-8")
    parser = MarkdownIt("commonmark").enable("table")
    tokens = parser.parse(raw)
    anchors = {path: markdown_anchors(tokens)}
    if re.search(r"\{\{[^{}\n]+\}\}", raw):
        errors.append("README: replace template placeholders")
    sections, prose, tables, links = [], defaultdict(list), defaultdict(list), defaultdict(list)
    current = ""
    row = table = None
    for i, token in enumerate(tokens):
        if token.type == "heading_open" and token.tag == "h2":
            current = content(tokens[i + 1])
            sections.append(current)
        elif token.type == "table_open":
            table = []
            tables[current].append(table)
        elif token.type == "tr_open":
            row = []
            table.append(row)
        elif token.type == "tr_close":
            row = None
        elif token.type == "inline":
            files = file_links(token, path, anchors, parser, errors)
            value = content(token).strip()
            links[current].extend(files)
            if row is not None:
                row.append((value, files))
            elif tokens[i-1].type != "heading_open":
                prose[current].append(value)
        elif token.type == "fence" and current != SECTIONS[-1]:
            prose[current].append(token.content.strip())
    if sections != list(SECTIONS):
        errors.append("README: expected the six template headings in order")
    for section in (SECTIONS[0], *SECTIONS[3:]):
        if not any(prose[section]):
            errors.append(f"README: empty section {section}")
    if not any(re.match(r"Public caption\.\s+\S", p) for p in prose[SECTIONS[0]]):
        errors.append("README: missing 'Public caption.' text")
    if not links[SECTIONS[4]] or not any(t.type == "fence" and t.content.strip()
            for t in section_tokens(tokens, SECTIONS[4])):
        errors.append("Rebuild: link the code/entry and include the build command")
    for label in ("Source addresses.", "Original records and calculations.", "Submission data access.",
                  "Project technical review.", "Journal and submission stage.", "Author confirmation."):
        if not any(p.startswith(label) and p[len(label):].strip() for p in prose[SECTIONS[-1]]):
            errors.append(f"README: missing status field {label}")

    def required_rows(section, header):
        for table in tables[section]:
            if table and tuple(v for v, _ in table[0]) == header and len(table) > 1:
                return table[1:]
        errors.append(f"{section}: missing registration table or records")
        return []

    blocks = defaultdict(list)
    for row in required_rows(SECTIONS[1], BLOCK_HEADER):
        name, region, unit, fields = (item[0] for item in row)
        if not all((name, unit, fields)) or not re.fullmatch(r"[A-Z]+[1-9]\d*:[A-Z]+[1-9]\d*",region):
            errors.append(f"README block {name} {region}: incomplete row or invalid A1 range")
            continue
        left, top, right, bottom = range_boundaries(region)
        if right < left or bottom <= top or right > 16384 or bottom > 1048576:
            errors.append(f"README block {name}!{region}: invalid limits")
            continue
        blocks[name].append((left, top, right, bottom))
    for row in required_rows(SECTIONS[2], SOURCE_HEADER):
        target, direct, upstream, locator, role = row
        if not all(v for v, _ in row):
            errors.append(f"source row {target[0]}: incomplete source or locator")
        if not direct[1]:
            errors.append(f"{target[0]}: link the specific local input file or manifest")
        if re.fullmatch(r"Unresolved\s*—\s*\S.*", upstream[0]):
            reviews.append(f"source row {target[0]}: {upstream[0]}")
        elif re.match(r"^Unresolved\b", upstream[0]) or (not upstream[1] and upstream[0] != "Same file"):
            errors.append(f"{target[0]}: unresolved original record ({upstream[0]})")
    return blocks, links[SECTIONS[0]]


def section_tokens(tokens, name):
    active = False
    for i, token in enumerate(tokens):
        if token.type == "heading_open" and token.tag == "h2":
            active = content(tokens[i+1]) == name
        if active:
            yield token


def check_package(path, errors, reviews=None):
    with ZipFile(path) as package:
        for name in package.namelist():
            if name.startswith(("xl/externalLinks/", "xl/queryTables/")) or name == "xl/connections.xml":
                errors.append(f"{name}: unexpected drawing, embedded content or connection"
                              if reviews is None else f"{name}: workbook has a data connection")
            if name.startswith(("xl/threadedComments/", "xl/embeddings/")) or name == "xl/vbaProject.bin":
                if reviews is None:
                    errors.append(f"{name}: unexpected drawing, embedded content or connection")
                else:
                    reviews.append(f"{name}: confirm embedded content can be shared")
            if reviews is None and name.startswith("xl/drawings/drawing"):
                errors.append(f"{name}: unexpected drawing, embedded content or connection")
            if name.endswith(".rels"):
                for rel in ET.fromstring(package.read(name)):
                    if rel.get("TargetMode") == "External":
                        target = rel.get("Target", "")
                        if not (rel.get("Type", "").endswith("/hyperlink") and
                                urlsplit(target).scheme in ("https", "http", "mailto")):
                            errors.append(f"{name}: review external dependency {target}")


def layout_findings(sheet, ranges, errors, reviews):
    """Classify observable layout. Record ownership and identifier fidelity need sources."""
    grouped = defaultdict(list)
    for span in sorted(sheet.merged_cells.ranges, key=lambda v: (v.min_row, v.min_col)):
        left, top, right, bottom = span.bounds
        owners = [b for b in ranges if b[0] <= left <= right <= b[2] and b[1] <= top <= bottom <= b[3]]
        where = f"{sheet.title}!{span}"
        anchor = sheet.cell(top, left)
        if len(owners) != 1:
            errors.append(f"{where}: merge crosses or lies outside the declared block")
        elif top == owners[0][1]:
            errors.append(f"{where}: merge includes a column header")
        elif (left != right and top != bottom) or anchor.data_type != "s" or not str(anchor.value or "").strip():
            errors.append(f"{where}: only a one-dimensional text label may be merged")
        else:
            purpose = ("vertical group labels: verify row membership and independent keys"
                       if left == right else "horizontal labels: verify summary rows and source fields")
            grouped[purpose].append(str(span))

    sides = ("top", "bottom", "left", "right", "start", "end", "diagonal", "vertical", "horizontal")
    borders = {}
    for cell in sheet._cells.values():
        if not cell.has_style or not cell._style.borderId:
            continue
        drawn = {s for s in sides if getattr(getattr(cell.border, s, None), "style", None)}
        if drawn:
            borders[cell.row, cell.column] = drawn

    # Check all four edges, including edges of empty cells. Do not infer an outline
    # from a single horizontal separator or a single boxed value.
    framed = set()
    for left, top, right, bottom in ranges if borders else ():
        if top >= bottom or right <= left or not {"top", "left"} <= borders.get((top, left), set()):
            continue
        def edges():
            for c in range(left, right+1):
                yield top, c, "top"
                yield bottom, c, "bottom"
            for r in range(top, bottom+1):
                yield r, left, "left"
                yield r, right, "right"
        if all(side in borders.get((r, c), ()) for r, c, side in edges()):
            region = f"{get_column_letter(left)}{top}:{get_column_letter(right)}{bottom}"
            errors.append(f"{sheet.title}!{region}: full block outline")
            framed.update((r,c) for r,c,_ in edges())
    for (r,c), drawn in sorted(borders.items()):
        if (r,c) in framed:
            continue
        cell = sheet.cell(r,c)
        if (drawn == {"diagonal"} and bool(cell.border.diagonalUp) != bool(cell.border.diagonalDown)
                and any((c,r)==(left,top) for left,top,_,_ in ranges)
                and isinstance(cell.value,str)
                and len({line.strip() for line in cell.value.splitlines() if line.strip()}) == 2):
            continue
        grouped["border: verify its purpose and orientation"].append(cell.coordinate)
    for purpose, locations in grouped.items():
        reviews.append(f"{sheet.title}!{', '.join(locations)}: {purpose}")


def check_block(sheet, bounds, previous, errors, *, strict):
    left, top, right, bottom = bounds
    name = sheet.title
    if right > sheet.max_column or bottom > sheet.max_row:
        errors.append(f"{name}: declared block extends beyond the used range at row {bottom}, column {right}")
        return
    if any(left <= r and l <= right and top <= b and t <= bottom for l,t,r,b in previous):
        errors.append(f"{name}: overlapping blocks near header row {top}")
    seen_headers = set()
    for col in range(left, right + 1):
        header = sheet.cell(top, col)
        if not isinstance(header.value, str) or not header.value.strip():
            errors.append(f"{name}!{header.coordinate}: missing or nontext column header")
        elif header.value.strip() in seen_headers:
            errors.append(f"{name}!{header.coordinate}: repeated header {header.value!r}")
        else:
            seen_headers.add(header.value.strip())
    if strict and all(sheet.cell(bottom, col).value is None for col in range(left, right + 1)):
        errors.append(f"{name} row {bottom}: declared block ends in an empty row")


def check_cells(sheet, cached_sheet, ranges, errors, reviews, *, strict):
    # Inspect instantiated cells only. A distant formatted cell need not inflate the scan.
    comments = []
    for cell in list(sheet._cells.values()):
        addr = f"{sheet.title}!{cell.coordinate}"
        if cell.comment:
            if strict:
                errors.append(f"{addr}: cell comment")
            else:
                comments.append(cell.coordinate)
        if cell.value is None:
            continue
        if strict and not any(l <= cell.column <= r and t <= cell.row <= b for l,t,r,b in ranges):
            errors.append(f"{addr}: value outside declared blocks")
        if cell.data_type == "e":
            errors.append(f"{addr}: spreadsheet error {cell.value}")
        elif cell.data_type == "f":
            result = cached_sheet[cell.coordinate]
            if result.data_type == "e":
                errors.append(f"{addr}: formula error {result.value}")
            elif result.value is None:
                findings = errors if strict else reviews
                findings.append(f"{addr}: missing cached formula result")
        if strict:
            font = cell.font
            color = font.color
            black = (color is None or (color.type == "auto" and color.auto)
                     or (color.type == "theme" and color.theme == 1 and color.tint == 0)
                     or (color.type == "indexed" and color.indexed in (0,8,64))
                     or (color.type == "rgb" and color.rgb[-6:].upper() == "000000"))
            if font.name != "Times New Roman" or font.sz != 11 or not black or cell.fill.fill_type:
                errors.append(f"{addr}: expected Times New Roman 11 pt, black, no fill")
    if comments:
        reviews.append(f"{sheet.title}!{', '.join(comments)}: confirm comments can be shared")


def check_readability(sheet, text_ranges, inspect_layout, errors, reviews):
    """Flag layout risks without claiming a renderer has verified the workbook."""
    risks = defaultdict(list)
    widths = {}
    for dimension in sheet.column_dimensions.values():
        if dimension.min is not None and dimension.max is not None:
            for i in range(dimension.min, min(16384, dimension.max) + 1):
                widths[i] = dimension.width
    for cell in sheet._cells.values():
        if cell.value is None:
            continue
        in_id = any(left <= cell.column <= right and top <= cell.row <= bottom
                    for left, top, right, bottom in text_ranges)
        if in_id and cell.data_type != "s":
            errors.append(f"{sheet.title}!{cell.coordinate}: expected text identifier, found {cell.data_type}")
        if not inspect_layout:
            continue
        if cell.data_type == "n" and abs(cell.value) >= 10**15:
            risks["16 位以上数值，请核对原始精度及编号类型"].append(cell.coordinate)
        if cell.is_date:
            risks["日期或时间，请对照原始记录排除自动转换"].append(cell.coordinate)
        if cell.data_type != "s" or cell.alignment.wrap_text or cell.alignment.shrink_to_fit:
            continue
        width = widths.get(cell.column, sheet.sheet_format.defaultColWidth or 8.43)
        length = max(sum(2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
                         for ch in line) for line in cell.value.split("\n"))
        remaining = width - length - 3 * cell.alignment.indent
        if remaining < 0:
            risks["内容可能截断，请按实际字体核对"].append(cell.coordinate)
        elif remaining < 2 and (cell.row, cell.column + 1) in sheet._cells:
            risks["邻列间距可能过小"].append(cell.coordinate)
    for reason, locations in risks.items():
        reviews.append(f"{sheet.title}!{', '.join(locations[:8])}（共 {len(locations)} 处）{reason}")


def check_workbook(path, blocks, errors, reviews, *, strict=True, template=None, template_ranges=None,
                   text_ranges=None, inspect_layout=False):
    check_package(path, errors, None if strict else reviews)
    book = load_workbook(path)
    cached = None
    try:
        cached = load_workbook(path, data_only=True)
        for name in sorted((text_ranges or {}).keys() - set(book.sheetnames)):
            errors.append(f"{name}: identifier worksheet missing from workbook")
        if strict:
            if set(book.sheetnames) != set(blocks):
                errors.append(f"worksheet list differs: workbook={book.sheetnames}, README={list(blocks)}")
        else:
            for name in sorted(blocks.keys() - set(book.sheetnames)):
                errors.append(f"{name}: worksheet missing from workbook")
        for sheet in book.worksheets:
            name = sheet.title
            ranges = blocks.get(name, [])
            if strict and name in ("Example records", "Example summaries"):
                errors.append(f"{name}: replace the template sheet and its example data")
            if sheet.sheet_state != "visible":
                (errors if strict else reviews).append(f"{name}: sheet is {sheet.sheet_state}")
            if strict:
                if sheet.freeze_panes:
                    errors.append(f"{name}!{sheet.freeze_panes}: frozen panes")
                if sheet.auto_filter.ref:
                    errors.append(f"{name}!{sheet.auto_filter.ref}: filter menu")
                for table in sheet.tables.values():
                    errors.append(f"{name}!{table.ref}: Excel table {table.name}")
                for rule in sheet.conditional_formatting:
                    errors.append(f"{name}!{rule.sqref}: conditional formatting")
                layout_findings(sheet, ranges, errors, reviews)
                if sheet.sheet_view.showGridLines is False or sheet.sheet_view.zoomScale not in (None,100):
                    errors.append(f"{name}: expected visible gridlines and 100% zoom")
            for dim in (*sheet.row_dimensions.values(), *sheet.column_dimensions.values()):
                if strict and (dim.hidden or dim.outlineLevel or dim.collapsed):
                    errors.append(f"{name} dimension {dim.index}: hidden or grouped")
                elif dim.hidden:
                    reviews.append(f"{name} dimension {dim.index}: hidden")
            for i, bounds in enumerate(ranges):
                check_block(sheet, bounds, ranges[:i], errors, strict=strict)
            check_cells(sheet, cached[name], ranges, errors, reviews, strict=strict)
            identifiers = (text_ranges or {}).get(name, [])
            for left, top, right, bottom in identifiers:
                if bottom > sheet.max_row or right > sheet.max_column:
                    errors.append(f"{name}: identifier range exceeds the used bounds")
            if identifiers or inspect_layout:
                check_readability(sheet, identifiers, inspect_layout, errors, reviews)
        if template is not None:
            compare_template(book, template, template_ranges, errors)
    finally:
        book.close()
        if cached is not None:
            cached.close()


def named_ranges(values, *, block=False):
    result = defaultdict(list)
    for value in values:
        name, separator, address = value.rpartition("!")
        if not name or not separator or not re.fullmatch(r"[A-Z]+[1-9]\d*(?::[A-Z]+[1-9]\d*)?", address):
            raise ValueError(f"expected 'Worksheet!A1:D4', got {value!r}")
        left, top, right, bottom = range_boundaries(address)
        if right < left or bottom < top or right > 16384 or bottom > 1048576 or (block and top == bottom):
            raise ValueError(f"{value}: invalid range or block with no body")
        result[name].append((left, top, right, bottom))
    return result


def template_content(cell):
    value = cell.value
    if cell.data_type == "f" and not isinstance(value, str):
        # openpyxl stores array and data-table formulas as separate objects per workbook.
        value = (type(value), vars(value))
    return cell.data_type, value


def compare_template(book, template, ranges, errors):
    reference = load_workbook(template)
    try:
        for name, areas in ranges.items():
            if name not in book.sheetnames or name not in reference.sheetnames:
                errors.append(f"{name}: expected worksheet in both template and delivery")
                continue
            actual_sheet, expected_sheet = book[name], reference[name]
            for left, top, right, bottom in areas:
                area = f"{get_column_letter(left)}{top}:{get_column_letter(right)}{bottom}"
                if right > expected_sheet.max_column or bottom > expected_sheet.max_row:
                    errors.append(f"{name}!{area}: selected range extends beyond the template's used bounds")
                    continue

                def intersecting_merges(sheet):
                    return {str(merge) for merge in sheet.merged_cells.ranges
                            if left <= merge.max_col and merge.min_col <= right
                            and top <= merge.max_row and merge.min_row <= bottom}

                actual_merges = intersecting_merges(actual_sheet)
                expected_merges = intersecting_merges(expected_sheet)
                if actual_merges != expected_merges:
                    errors.append(f"{name}!{area}: template merged ranges differ: "
                                  f"expected {sorted(expected_merges)}, found {sorted(actual_merges)}")
                # Compare the union of materialized cells rather than expanding a mostly blank range.
                cells = set(actual_sheet._cells) | set(expected_sheet._cells)
                for row, col in sorted(cells):
                    if not (left <= col <= right and top <= row <= bottom):
                        continue
                    actual, expected = actual_sheet.cell(row, col), expected_sheet.cell(row, col)
                    addr = f"{name}!{actual.coordinate}"
                    if expected.value is not None and template_content(actual) != template_content(expected):
                        kind = {"s": "text", "f": "formula"}.get(expected.data_type, "value")
                        errors.append(f"{addr}: fixed template {kind} differs from {expected.value!r} "
                                      f"(expected type {expected.data_type}, found {actual.data_type})")
                    styles = ("font", "fill", "alignment", "border", "number_format")
                    differences = [attr for attr in styles
                                   if copy(getattr(actual, attr)) != copy(getattr(expected, attr))]
                    if differences:
                        errors.append(f"{addr}: template style differs in {', '.join(differences)}")
    finally:
        reference.close()


def verify(path, reviews):
    errors = []
    if path.name != "README.md" or not re.fullmatch(r"Table_S[1-9]\d*",path.parent.name):
        return ["expected Table_S<number>/README.md"]
    blocks, files = read_document(path, errors, reviews)
    folder = path.parent / "results"
    books = list(dict.fromkeys(p for p in files if p.parent == folder.resolve() and p.suffix.lower() == ".xlsx"))
    if not books:
        return errors + [f"{folder}: first section must link the project workbook"]
    # The first workbook in the template is the project workbook. A journal may also
    # require a separately linked XLSX source-data attachment.
    book = books[0]
    if not re.fullmatch(path.parent.name + r"_[a-z0-9]+(?:_[a-z0-9]+)*\.xlsx",book.name):
        errors.append(f"{book.name}: table number or short English name differs")
    for extra in folder.iterdir():
        if extra.resolve() not in files:
            errors.append(f"{extra.name}: unlisted results item")
    # "file.xlsx::Sheet" identifies a sibling workbook. Unqualified rows belong to the first.
    registered = {p.name: {} for p in books}
    for label, areas in blocks.items():
        filename, separator, sheet = label.partition("::")
        if not separator:
            filename, sheet = book.name, label
        if filename not in registered or not sheet:
            errors.append(f"unknown delivery workbook or sheet: {label}")
            continue
        registered[filename].setdefault(sheet, []).extend(areas)
    for target in books:
        local_errors, local_reviews = [], []
        areas = registered[target.name]
        if not areas:
            local_errors.append(f"missing worksheet registrations, use {target.name}::Sheet")
        try:
            check_workbook(target, areas, local_errors, local_reviews, strict=True)
        except (OSError, ValueError, BadZipFile, KeyError, InvalidFileException, ET.ParseError) as exc:
            local_errors.append(f"cannot inspect workbook: {exc}")
        errors.extend(f"{target.name}: {message}" for message in local_errors)
        reviews.extend(f"{target.name}: {message}" for message in local_reviews)
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Workbook (.xlsx) or a Table_S<number>/README.md")
    parser.add_argument("--profile", choices=("general", "strict", "journal"),
                        help="Defaults to strict for README, journal with --template, and general for XLSX")
    parser.add_argument("--block", action="append", default=[], metavar="WORKSHEET!A1:D4",
                        help="Optional single-header block to check in the existing workbook")
    parser.add_argument("--template", type=Path, help="Local XLSX provided as the journal template")
    parser.add_argument("--text-id", action="append", default=[], metavar="SHEET!A2:A20",
                        help="Require nonblank cells in this identifier range to be stored as text")
    parser.add_argument("--layout", action="store_true", help="Flag likely spacing and data conversion risks")
    parser.add_argument("--template-range", action="append", default=[], metavar="WORKSHEET!A1:D1",
                        help="Compare nonblank values, formulas, types, styles and merges in this template range")
    args = parser.parse_args()
    path = args.input.resolve()
    profile = args.profile or ("strict" if path.suffix.lower() == ".md" else
                               "journal" if args.template else "general")
    if profile == "strict" and (args.block or args.template or args.template_range or args.text_id or args.layout):
        parser.error("block and template options require an XLSX input")
    if profile == "journal" and not (args.template and args.template_range):
        parser.error("journal checks require --template and at least one --template-range")
    if profile != "journal" and (args.template or args.template_range):
        parser.error("template options require the journal profile")
    reviews = []
    try:
        if profile == "strict":
            errors = verify(path, reviews)
        else:
            errors = []
            if path.suffix.lower() != ".xlsx":
                raise ValueError("direct checks require an XLSX workbook")
            if args.template is not None and args.template.suffix.lower() != ".xlsx":
                raise ValueError("journal template must be XLSX")
            if args.template is not None and args.template.resolve() == path:
                raise ValueError("journal template must be a separate workbook")
            blocks = named_ranges(args.block, block=True)
            ranges = named_ranges(args.template_range)
            check_workbook(path, blocks, errors, reviews, strict=False,
                           template=args.template, template_ranges=ranges,
                           text_ranges=named_ranges(args.text_id), inspect_layout=args.layout)
    except (OSError, ValueError, BadZipFile, KeyError, InvalidFileException, ET.ParseError) as exc:
        errors = [f"cannot inspect delivery: {exc}"]
    for review in reviews:
        print(f"REVIEW {path}: {review}", file=sys.stderr)
    for issue in errors[:40]:
        print(f"{path}: {issue}",file=sys.stderr)
    if errors:
        print(f"{len(errors)} issue(s).",file=sys.stderr)
        return 1
    if reviews:
        print("Manual review pending. No automatic errors.", file=sys.stderr)
        return 2
    check_label = {"strict": "project structure and machine-checkable workbook",
                   "general": "workbook structure", "journal": "workbook structure and selected template ranges"}
    print(f"{path}: {check_label[profile]} checks passed. "
          "Source values, rendering and submission status require separate review.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
