from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook
from openpyxl.styles import Font


SKILL = Path(__file__).resolve().parents[1]


class PublicWorkbook(unittest.TestCase):
    def setUp(self):
        run = tempfile.TemporaryDirectory(prefix="table-public-")
        self.addCleanup(run.cleanup)
        self.root = Path(run.name) / "示例"
        subprocess.run([sys.executable, "-B", str(SKILL / "examples/make_workbook.py"), str(self.root)],
                       check=True, capture_output=True)
        self.book = self.root / "Measurements.xlsx"
        self.template = self.root / "Example template.xlsx"

    def inspect(self, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(SKILL / "scripts/verify_table.py"),
                               str(self.book), *map(str, args)], check=False, capture_output=True,
                              encoding="utf-8")

    def inspect_journal(self, region="Records!A1:C1"):
        return self.inspect("--template", self.template, "--template-range", region)

    def modify(self, operation):
        book = load_workbook(self.book)
        try:
            operation(book["Records"])
            book.save(self.book)
        finally:
            book.close()

    def test_standalone_workbook_accepts_example_layout_and_preserves_file(self):
        before = self.book.read_bytes()
        run = self.inspect("--block", "Records!A1:C4")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("workbook structure", run.stdout)
        self.assertEqual(self.book.read_bytes(), before)
        book = load_workbook(self.book)
        try:
            self.assertEqual((book["Records"]["A2"].value, book["Records"]["A2"].data_type), ("0007", "s"))
        finally:
            book.close()

    def test_errors_and_pending_formula_results_keep_distinct_exit_codes(self):
        self.modify(lambda sheet: setattr(sheet["C2"], "value", "=1+2"))
        run = self.inspect()
        self.assertEqual(run.returncode, 2, run.stderr)
        self.assertIn("Records!C2: missing cached formula result", run.stderr)
        self.modify(lambda sheet: setattr(sheet["C3"], "value", "#REF!"))
        run = self.inspect()
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertIn("Records!C3: spreadsheet error #REF!", run.stderr)
        self.assertIn("Records!C2: missing cached formula result", run.stderr)

    def test_block_checks_and_unregistered_sheet_outside_declared_scope(self):
        run = self.inspect("--block", "Absent!A1:B2")
        self.assertEqual(run.returncode, 1)
        self.assertIn("Absent: worksheet missing", run.stderr)
        run = self.inspect("--block", "Records!A1:C7")
        self.assertEqual(run.returncode, 1)
        self.assertIn("Records: declared block extends beyond", run.stderr)
        run = self.inspect("--block", "Records!A1:C4", "--block", "Records!B1:B2")
        self.assertEqual(run.returncode, 1)
        self.assertIn("Records: overlapping blocks", run.stderr)
        self.modify(lambda sheet: setattr(sheet["C1"], "value", None))
        run = self.inspect("--block", "Records!A1:C4")
        self.assertEqual(run.returncode, 1)
        self.assertIn("Records!C1: missing or nontext column header", run.stderr)

    def test_template_check_applies_only_to_selected_ranges(self):
        self.modify(lambda sheet: setattr(sheet["C2"], "value", 30))
        run = self.inspect_journal()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.modify(lambda sheet: setattr(sheet["C1"], "value", "Length (cm)"))
        run = self.inspect_journal()
        self.assertEqual(run.returncode, 1)
        self.assertIn("Records!C1: fixed template text differs", run.stderr)

    def test_template_fixed_formulas_values_and_types_allow_blank_inputs(self):
        template = load_workbook(self.template)
        sheet = template["Records"]
        sheet["A2"], sheet["B2"], sheet["C2"] = "=1+2", 0, 1
        sheet["C3"] = "=10+5"
        template.save(self.template)
        template.close()

        def replace_fixed(sheet):
            sheet["A2"], sheet["B2"], sheet["C2"] = 3, 7, True
            sheet["C3"] = "=5+10"

        self.modify(replace_fixed)
        run = self.inspect_journal("Records!A2:C3")
        self.assertEqual(run.returncode, 1, run.stderr)
        for addr in ("A2", "C3"):
            self.assertIn(f"Records!{addr}: fixed template formula differs", run.stderr)
        for addr in ("B2", "C2"):
            self.assertIn(f"Records!{addr}: fixed template value differs", run.stderr)
        # A3 and B3 were left blank for data entry in the template.
        self.assertNotIn("Records!A3", run.stderr)
        self.assertNotIn("Records!B3", run.stderr)

    def test_template_style_and_intersecting_merges(self):
        run = self.inspect_journal("Records!A21:C21")
        self.assertEqual(run.returncode, 1)
        self.assertIn("Records!A21:C21: selected range extends beyond the template", run.stderr)
        self.modify(lambda sheet: setattr(sheet["B1"], "font", Font(name="Arial")))
        run = self.inspect_journal()
        self.assertEqual(run.returncode, 1)
        self.assertIn("Records!B1: template style differs in font", run.stderr)
        self.modify(lambda sheet: sheet.merge_cells("A1:A2"))
        run = self.inspect_journal()
        self.assertEqual(run.returncode, 1)
        self.assertIn("Records!A1:C1: template merged ranges differ", run.stderr)

    def test_text_id_and_layout_flags_are_scoped(self):
        self.assertEqual(self.inspect("--text-id", "Records!A2:A4").returncode, 0)
        self.modify(lambda sheet: setattr(sheet["A2"], "value", 7))
        result = self.inspect("--text-id", "Records!A2:A4")
        self.assertEqual(result.returncode, 1)
        self.assertIn("expected text identifier", result.stderr)
        self.modify(lambda sheet: setattr(sheet["A2"], "value", 1234567890123456))
        self.assertEqual(self.inspect("--layout").returncode, 2)
        self.modify(lambda sheet: setattr(sheet["A3"], "value", "X" * 40))
        self.assertIn("内容可能截断", self.inspect("--layout").stderr)

    def test_demo_rejects_unclosed_quotes_but_preserves_multiline_fields(self):
        for suffix, delimiter in (("csv", ","), ("tsv", "\t")):
            with self.subTest(suffix=suffix):
                records = self.root / f"input.{suffix}"
                folder = self.root / suffix
                command = [sys.executable, "-B", SKILL / "scripts/run.py", "demo", "--input", records,
                           "--output", folder, "--style", "multi"]
                bad = 'id,group,location\n001,A,"North\n002,B,South\n003,C,West\n'.replace(",", delimiter)
                records.write_text(bad, encoding="utf-8")
                result = subprocess.run(command, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(folder.exists())
                records.write_text(bad.replace('North', 'North\nEast"'), encoding="utf-8", newline="\n")
                result = subprocess.run(command, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                book = load_workbook(folder / "multi.xlsx")
                self.assertEqual(list(book["Records"].values)[1:],
                                 [("001", "A", "North\nEast"), ("002", "B", "South"), ("003", "C", "West")])
                self.assertEqual(book["Summary"]["C2"].value, 3)
                book.close()

    def test_demo_five_templates_preserve_identifiers_without_evaluating_text(self):
        records = self.root / "新输入.csv"
        records.write_text("id,group,reading_mm\n=1+2,A,1\n03-04,B,0\n00004,A,\n", encoding="utf-8")
        for style in ("detail", "summary", "wide", "multi", "submission"):
            folder = self.root / style
            command = [sys.executable, "-B", SKILL / "scripts/run.py", "demo", "--input", records,
                       "--output", folder, "--style", style]
            result = subprocess.run(command, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            book = load_workbook(folder / (style + ".xlsx"))
            if style != "summary":
                sheet = book["Records"]
                row = 3 if style == "wide" else 2
                self.assertEqual(sheet.cell(row, 1).value, "=1+2")
                self.assertEqual(sheet.cell(row, 1).data_type, "s")
                self.assertEqual(sheet.cell(row + 1, 1).value, "03-04")
                self.assertEqual(sheet.cell(row + 2, 1).value, "00004")
            if style in ("multi", "summary"):
                self.assertEqual(book["Summary"]["B2"].value, 2)
                self.assertEqual(book["Summary"]["C2"].value, 3)
            book.close()
