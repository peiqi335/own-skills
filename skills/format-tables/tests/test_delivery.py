"""Exercise the delivery templates, checker and independent checks using fictional records."""
import csv
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from shlex import quote, split
from contextlib import contextmanager
from openpyxl.styles import Border, GradientFill, Side

from openpyxl import load_workbook

SKILL = Path(__file__).resolve().parents[1]
ASSETS = SKILL / "assets"
NAME = "Table_S9_length_observations.xlsx"
CAPTION = ("S9 Table. Length measurements for three fictional records. Each row in Records is one item. "
           "Shares use all measured items in the indicated population. The cutoff includes 10 mm.")


def read_source(path):
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def build(original, template, output):
    rows = read_source(original)
    book = load_workbook(template)
    detail, summary = book.worksheets
    detail.title, summary.title = "Records", "Summaries"
    for i, r in enumerate(rows, 2):
        for j, v in enumerate((r["id"], r["group"], float(r["length_mm"])), 1):
            detail.cell(i, j).value = v
    for i, group in enumerate(("A", "B"), 2):
        summary.cell(i, 2).value = sum(r["group"] == group for r in rows)
    for i, group in enumerate((None, "A"), 6):
        selected = [float(r["length_mm"]) for r in rows if group is None or r["group"] == group]
        summary.cell(i, 2).value = sum(v >= 10 for v in selected) / len(selected)
    output.mkdir(parents=True, exist_ok=True)
    book.save(output / NAME)
    book.close()


def check_science(book_path, source, *, integer_keys=False):
    rows = read_source(source)
    book = load_workbook(book_path, data_only=True)
    try:
        seen = set()
        for i, (key, group, length) in enumerate(list(book["Records"].values)[1:], 2):
            if key in seen:
                raise ValueError(f"Records!A{i}: duplicate record key {key}")
            seen.add(key)
            original = rows[i-2]
            integer_match = (integer_keys and type(key) is int and len(str(abs(key))) <= 15
                             and str(key) == original["id"])
            if not integer_match and (not isinstance(key, str) or key != original["id"]):
                raise ValueError(f"Records!A{i}: identifier differs from original {original['id']}")
            if (group, length) != (original["group"], float(original["length_mm"])):
                raise ValueError(f"Records!B{i}: detail differs from source")
        if set(map(str, seen)) != {r["id"] for r in rows}:
            raise ValueError("Records: source membership differs")
        for i, population in enumerate((rows, [r for r in rows if r["group"] == "A"]), 6):
            count = len([r for r in population if float(r["length_mm"]) >= 10])
            if abs(book["Summaries"][f"B{i}"].value - count / len(population)) > 1e-12:
                raise ValueError(f"Summaries!B{i}: expected {count}/{len(population)} from original")
    finally:
        book.close()


def check_public(folder):
    # Only this synthetic submission is expected to have a plain-text manuscript caption.
    manuscript = (folder / "manuscript.txt").read_text(encoding="utf-8")
    book = load_workbook(folder / NAME, read_only=True, data_only=True)
    try:
        if book["Records"]["C1"].value != "Length (mm)" or book["Summaries"]["B6"].value is None:
            raise ValueError("Public workbook: units or result unavailable")
        for required in ("S9 Table.", "Each row in Records is one item",
                         "all measured items in the indicated population", "cutoff includes 10 mm"):
            if required not in manuscript:
                raise ValueError(f"manuscript.txt: missing public explanation: {required}")
    finally:
        book.close()


class TableTemplate(unittest.TestCase):
    def test_reader_layout_and_cached_results(self):
        path = ASSETS / "supplementary-table-template.xlsx"
        book = load_workbook(path)
        self.addCleanup(book.close)
        records, summary = book.worksheets
        self.assertEqual(summary["B5"].value, "Share with length\n≥10 mm (%)")
        self.assertEqual(summary.row_dimensions[5].height, 31.5)
        for sheet in (records, summary):
            self.assertEqual(sheet.sheet_view.zoomScale, 100)
            self.assertTrue(sheet.sheet_view.showGridLines)
            self.assertEqual(sheet.sheet_format.defaultRowHeight, 15.75)
            for row in sheet:
                for cell in row:
                    if cell.value is None:
                        continue
                    with self.subTest(sheet=sheet.title, cell=cell.coordinate):
                        self.assertEqual(cell.font.name, "Times New Roman")
                        self.assertEqual(cell.font.sz, 11)
                        self.assertFalse(cell.font.bold)
                        self.assertEqual(cell.alignment.vertical, "center")
                        self.assertTrue(cell.alignment.wrap_text)
                        side = "right" if cell.data_type in ("n", "f") else "left"
                        self.assertEqual(cell.alignment.horizontal, side)
        cached = load_workbook(path, data_only=True)
        self.addCleanup(cached.close)
        for address, expected in {"B2": 2, "B3": 1, "B6": 2 / 3, "B7": 1}.items():
            self.assertEqual(summary[address].data_type, "f")
            self.assertAlmostEqual(cached[summary.title][address].value, expected)


class TableDelivery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        table = self.root / "Table_S9"
        table.mkdir()
        self.orig = self.root / "original.tsv"
        self.orig.write_text("id\tgroup\tlength_mm\n0007\tA\t10\n0018\tA\t15\n0019\tB\t4\n", encoding="utf-8")
        entry = self.root / "workflow.py"
        shutil.copyfile(__file__, entry)
        template = self.root / "layout.xlsx"
        shutil.copyfile(ASSETS / "supplementary-table-template.xlsx", template)
        self.out = table / "results" / NAME
        readme = (ASSETS / "table-readme.md").read_text(encoding="utf-8")
        command = f"{quote(sys.executable)} -B workflow.py --build original.tsv layout.xlsx trial"
        parts = ["9", "Length observations", "9", "length_observations", "Results 1.", CAPTION,
                 "Records", "A1:C4", "One fictional item per record ID.", "ID, group and length in mm.",
                 "Records and Summaries, all fields", "Original measurements", "../original.tsv",
                 "Original measurements", "../original.tsv", "id, group, length_mm", "Transcribed and aggregated.",
                 "Keep every item. Include values at the cutoff. Divide the count by all measured items in each population.",
                 f"Fixture root, Python {sys.version.split()[0]} with openpyxl.", "Builder", "../workflow.py",
                 command, NAME + " only.", "Synthetic review specimen, 2026-12-10.",
                 "The original measurements are in the recorded local TSV.",
                 "Compare identities, lengths and threshold shares with the original TSV.",
                 "Submission access has not been checked.",
                 "Temporary rebuild. Visual inspection recorded separately.", "Under test.",
                 "No journal selected.", "Workbook and manuscript caption only.", "Pending."]
        it = iter(parts)
        readme = re.sub(r"\{\{[^{}]+\}\}", lambda _: next(it), readme)
        assert next(it, None) is None
        readme = readme.replace("\n## Data sources", "| Summaries | A1:B3 | One group | Counts of source items. |\n"
                                "| Summaries | A5:B7 | One population | Share using measured items in that population. |\n\n## Data sources")
        readme = readme.replace("Transcribed and aggregated. |", "Transcribed and aggregated. |\n\n"
                                "The builder reads the [layout workbook](../layout.xlsx) for formatting.")
        self.doc = table / "README.md"
        self.doc.write_text(readme, encoding="utf-8")
        recorded_command = re.search(r"```bash\n([^\n]+)\n```", readme).group(1)
        subprocess.run(split(recorded_command), cwd=self.root, check=True)
        self.out.parent.mkdir()
        shutil.copyfile(self.root / "trial" / NAME, self.out)
        self.public = self.root / "detached"
        self.public.mkdir()
        shutil.copyfile(self.out, self.public / NAME)
        (self.public / "manuscript.txt").write_text(CAPTION, encoding="utf-8")

    def generic(self):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(SKILL/"scripts/verify_table.py"), str(self.doc)],
                              capture_output=True, encoding="utf-8")

    def edit(self,sheet,cell,value):
        book = load_workbook(self.out)
        book[sheet][cell] = value
        book.save(self.out)
        book.close()

    @contextmanager
    def modified_book(self):
        book = load_workbook(self.out)
        try:
            yield book
            book.save(self.out)
        finally:
            book.close()

    @unittest.skipUnless(shutil.which("libreoffice"), "needs a spreadsheet engine to evaluate COUNT")
    def test_source_integer_keys_and_count(self):
        self.orig.write_text(self.orig.read_text(encoding="utf-8").replace("0007", "7").replace("0018", "18").replace("0019", "19"), encoding="utf-8")
        with self.modified_book() as book:
            for i, row in enumerate(read_source(self.orig), 2):
                cell = book["Records"].cell(i, 1)
                cell.number_format = "0"
                cell.value = int(row["id"])
            book["Summaries"]["B3"] = "=COUNT(Records!A2:A4)-B2"
        out = self.root / "recalculated"
        out.mkdir()
        subprocess.run(["libreoffice", "-env:UserInstallation="+(self.root/"profile").as_uri(),
                        "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(self.out)],
                       capture_output=True, check=True, timeout=45)
        result = out / NAME
        check_science(result, self.orig, integer_keys=True)
        formulas = load_workbook(result, data_only=False)
        values = load_workbook(result, data_only=True)
        self.assertIn("COUNT(", formulas["Summaries"]["B3"].value)
        self.assertEqual(values["Summaries"]["B3"].value, 1)
        values.close()
        formulas.close()

    @unittest.skipUnless(shutil.which("libreoffice"), "needs a spreadsheet engine to recalculate the template")
    def test_original_template_shares_exclude_missing_and_count_zero(self):
        out = self.root / "recalculated"
        out.mkdir()
        for name, a1, a2, combined, group in (
            ("missing", 10, None, 0.5, 1),
            ("zero", 10, 0, 1/3, 0.5),
            ("empty", None, None, 0, "n.a."),
        ):
            with self.subTest(case=name):
                # Exercise the shipped formulas, not the fixture builder's static summaries.
                path = self.root / f"{name}.xlsx"
                book = load_workbook(ASSETS / "supplementary-table-template.xlsx")
                records = book["Example records"]
                records["C2"], records["C3"], records["C4"] = a1, a2, 8.6
                book.save(path)
                book.close()
                subprocess.run(["libreoffice", "-env:UserInstallation="+(self.root/"profile").as_uri(),
                                "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(path)],
                               capture_output=True, check=True, timeout=45)
                values = load_workbook(out / path.name, data_only=True)
                try:
                    summary = values["Example summaries"]
                    self.assertEqual(summary["B2"].value, 2)
                    self.assertAlmostEqual(summary["B6"].value, combined)
                    self.assertEqual(summary["B7"].value, group)
                finally:
                    values.close()

    def test_long_key_distortion(self):
        self.orig.write_text(self.orig.read_text(encoding="utf-8").replace("0007", "12345678901234567"), encoding="utf-8")
        self.edit("Records", "A2", 12345678901234500)
        with self.assertRaisesRegex(ValueError, "Records!A2: identifier differs"):
            check_science(self.out, self.orig, integer_keys=True)

    def test_group_and_summary_labels(self):
        with self.modified_book() as book:
            book["Records"].merge_cells("B2:B3")  # two group-A observations
            sheet = book["Summaries"]
            sheet["A8"] = "Total observations in the two groups"
            sheet.merge_cells("A8:B8")
            sheet["C8"] = 3
            sheet["C5"] = "Records (n)"
        self.doc.write_text(self.doc.read_text(encoding="utf-8").replace("A5:B7", "A5:C8"), encoding="utf-8")
        run = self.generic()
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn("Records!B2:B3: vertical group labels", run.stderr)
        self.assertIn("Summaries!A8:B8: horizontal labels", run.stderr)

    def test_merged_column_headers(self):
        with self.modified_book() as book:
            book["Records"].merge_cells("A1:B1")
        run = self.generic()
        self.assertEqual(run.returncode, 1)
        self.assertIn("Records!A1:B1: merge includes a column header", run.stderr)

    def test_cross_block_merge(self):
        with self.modified_book() as book:
            book["Summaries"].merge_cells("A3:A5")
        run = self.generic()
        self.assertEqual(run.returncode, 1)
        self.assertIn("Summaries!A3:A5: merge crosses", run.stderr)

    def test_merge_obscures_independent_record(self):
        with self.modified_book() as book:
            book["Records"].merge_cells("A2:A3")
        self.assertEqual(self.generic().returncode, 2)
        with self.assertRaisesRegex(ValueError, "Records!A3: identifier differs"):
            check_science(self.out, self.orig)

    def test_matrix_corner_diagonal(self):
        with self.modified_book() as book:
            sheet = book["Summaries"]
            sheet["A1"] = "Reference group\nObservation group"
            sheet["A1"].border = Border(diagonal=Side(style="thin"), diagonalDown=True)
        run = self.generic()
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_ambiguous_border(self):
        with self.modified_book() as book:
            book["Summaries"]["B3"].border = Border(bottom=Side(style="thin"))
        run = self.generic()
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn("Summaries!B3: border", run.stderr)

    def test_whole_block_outline(self):
        edge = Side(style="thin")
        with self.modified_book() as book:
            for row in book["Records"]["A1:C4"]:
                for cell in row:
                    cell.border = Border(left=edge if cell.column==1 else None,
                                         right=edge if cell.column==3 else None,
                                         top=edge if cell.row==1 else None,
                                         bottom=edge if cell.row==4 else None)
        run = self.generic()
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("Records!A1:C4: full block outline", run.stderr)

    def test_good_delivery(self):
        run = self.generic()
        self.assertEqual(run.returncode, 0, run.stderr)
        check_science(self.out,self.orig)
        check_public(self.public)

    def test_gradient_fill_is_reported_without_stopping_strict_checks(self):
        with self.modified_book() as book:
            book["Records"]["A2"].fill = GradientFill(stop=("FF0000", "FFFFFF"))
            book["Summaries"]["B3"] = "#REF!"
        run = self.generic()
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("Records!A2: expected Times New Roman 11 pt, black, no fill", run.stderr)
        self.assertIn("Summaries!B3: spreadsheet error #REF!", run.stderr)
        self.assertNotIn("Traceback", run.stderr)

    def test_all_declared_workbooks_are_checked_and_named(self):
        extra = self.out.parent / "extra.xlsx"
        shutil.copyfile(self.out, extra)
        text = self.doc.read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if re.match(r"^\| (Records|Summaries) \|", line)]
        blocks = "\n".join(line.replace("| ", "| extra.xlsx::", 1) for line in rows)
        text = text.replace("**Manuscript reference.", "[Extra](results/extra.xlsx)\n\n**Manuscript reference.")
        self.doc.write_text(text, encoding="utf-8")
        self.assertIn("missing worksheet registrations", self.generic().stderr)
        text = text.replace(rows[-1] + "\n", rows[-1] + "\n" + blocks + "\n")
        self.doc.write_text(text, encoding="utf-8")
        inspected = self.generic()
        self.assertEqual(inspected.returncode, 0, inspected.stderr)
        self.out = extra
        self.edit("Records", "C2", "=1+2")
        broken = self.generic()
        self.assertEqual(broken.returncode, 1)
        self.assertIn("extra.xlsx: Records!C2: missing cached formula", broken.stderr)

    def test_original_link(self):
        self.doc.write_text(self.doc.read_text(encoding="utf-8").replace("(../original.tsv)", "(../lost-original.tsv)", 1), encoding="utf-8")
        run = self.generic()
        self.assertNotEqual(run.returncode,0)
        self.assertIn("lost-original.tsv",run.stderr)

    def test_required_source_statuses(self):
        original = self.doc.read_text(encoding="utf-8")
        for label in ("Source addresses.", "Original records and calculations.", "Submission data access."):
            for replacement in ("", f"- **{label}**"):
                with self.subTest(label=label, replacement=replacement):
                    self.doc.write_text(re.sub(r"(?m)^- \*\*" + re.escape(label) + r"\*\*.*$",
                                               replacement, original), encoding="utf-8")
                    run = self.generic()
                    self.assertEqual(run.returncode, 1)
                    self.assertIn("missing status field " + label, run.stderr)

    def replace_upstream(self, replacement):
        self.doc.write_text(self.doc.read_text(encoding="utf-8").replace(
            "| [Original measurements](../original.tsv) | id, group, length_mm",
            f"| {replacement} | id, group, length_mm"), encoding="utf-8")

    def test_offline_original_and_scoped_status(self):
        (self.root / "register.md").write_text("Measurements v1, offline at /archive/measurements.tsv. Key: id.", encoding="utf-8")
        self.replace_upstream("[Historical measurements register](../register.md)")
        self.doc.write_text(self.doc.read_text(encoding="utf-8").replace(
            "Compare identities, lengths and threshold shares with the original TSV.",
            "Historical address checked. Original not inspected. Calculations not checked this time."), encoding="utf-8")
        run = self.generic()
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_disclosed_gap_and_error_precedence(self):
        self.replace_upstream("Unresolved — historical release of the comparison series is unknown")
        run = self.generic()
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn("REVIEW", run.stderr)
        self.assertIn("source row Records and Summaries, all fields: Unresolved", run.stderr)
        self.doc.write_text(self.doc.read_text(encoding="utf-8").replace(
            "release of the comparison series", "release of the [comparison series](../missing.tsv)"), encoding="utf-8")
        run = self.generic()
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("REVIEW", run.stderr)
        self.assertIn("missing.tsv", run.stderr)

    def test_incomplete_source_rows(self):
        original = self.doc.read_text(encoding="utf-8")
        for value in ("", "Unresolved", "Unresolved —"):
            with self.subTest(upstream=value):
                self.doc.write_text(original, encoding="utf-8")
                self.replace_upstream(value)
                self.assertEqual(self.generic().returncode, 1)
        self.doc.write_text(original.replace("[Original measurements](../original.tsv)", "", 1), encoding="utf-8")
        self.assertIn("link the specific local input", self.generic().stderr)

    def test_local_markdown_fragments(self):
        notes = self.root / "notes.md"
        notes.write_text('## 2.1.5 *Species* 核查\n## Results\n## Results\n'
                         '## Results-1\n<a name="archive-v1"></a>\n'
                         '<span id="run.id">record</span>\n'
                         '\n```html\n<a id="sample"></a>\n```\n', encoding="utf-8")
        original = self.doc.read_text(encoding="utf-8")
        valid = ("#verification-and-submission-status", "../notes.md#215-species-%E6%A0%B8%E6%9F%A5",
                 "../notes.md#results-1", "../notes.md#results-1-1",
                 "../notes.md#archive-v1", "../notes.md#run.id")
        self.doc.write_text(original + "\n" + " ".join(f"[link]({uri})" for uri in valid), encoding="utf-8")
        run = self.generic()
        self.assertEqual(run.returncode, 0, run.stderr)
        missing = ("#no-such-section", "../notes.md#sample", "../notes.md#removed")
        self.doc.write_text(original + "\n" + " ".join(f"[link]({uri})" for uri in missing), encoding="utf-8")
        run = self.generic()
        self.assertEqual(run.returncode, 1, run.stderr)
        for uri in missing:
            self.assertIn(f"README link {uri}: Markdown anchor does not exist", run.stderr)

    def test_duplicate_key(self):
        self.edit("Records","A3","0007")
        with self.assertRaisesRegex(ValueError, "Records!A3: duplicate"):
            check_science(self.out,self.orig)

    def test_wrong_denominator(self):
        self.edit("Summaries","B7",2/3)
        with self.assertRaisesRegex(ValueError, "Summaries!B7: expected 2/2"):
            check_science(self.out,self.orig)

    def test_lost_leading_zeros(self):
        self.edit("Records","A2",7)
        with self.assertRaisesRegex(ValueError,"Records!A2: identifier differs"):
            check_science(self.out,self.orig)

    def test_internal_caption_only(self):
        (self.public/"manuscript.txt").write_text("See S9 Table.", encoding="utf-8")
        self.assertIn(CAPTION,self.doc.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError,"manuscript.txt: missing public explanation"):
            check_public(self.public)

    def test_undeclared_block(self):
        self.doc.write_text(self.doc.read_text(encoding="utf-8").replace("| Summaries | A5:B7", "| Summaries | A5:B6"), encoding="utf-8")
        run=self.generic()
        self.assertNotEqual(run.returncode,0)
        self.assertIn("Summaries!A7",run.stderr)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--build":
        build(*(Path(v) for v in sys.argv[2:]))
    else:
        unittest.main()
