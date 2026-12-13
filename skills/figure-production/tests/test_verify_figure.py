import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import NameObject, NumberObject, RectangleObject


SKILL = Path(__file__).resolve().parents[1]
REQUIRED_FOR_STRICT = ("pdffonts", "pdfimages", "pdftohtml", "pdftocairo", "pdftoppm", "inkscape")


class FigureVerification(unittest.TestCase):
    def setUp(self):
        run = tempfile.TemporaryDirectory(prefix="figure-public-")
        self.addCleanup(run.cleanup)
        self.root = Path(run.name)
        self.output = self.root / "图 例"
        subprocess.run([sys.executable, "-B", str(SKILL / "examples/make_figure.py"), str(self.output)],
                       check=True, capture_output=True)

    def inspect(self, path, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(SKILL / "scripts/verify_figure.py"),
                               str(path), *map(str, args)], cwd=self.root, check=False,
                              capture_output=True, encoding="utf-8")

    def test_demo_matches_layouts_and_handles_many_groups(self):
        demo = [sys.executable, "-B", SKILL / "scripts/run.py", "demo"]
        for layout in (SKILL / "assets/layouts").glob("*.svg"):
            target = self.root / layout.stem
            subprocess.run([*demo, "--style", layout.stem, "--output", target],
                           check=True, capture_output=True)
            self.assertEqual((target / layout.name).read_text(encoding="utf-8"),
                             layout.read_text(encoding="utf-8"))
        source = self.root / "custom.csv"
        source.write_text("label,value,group\n" + "".join(
            f"x,{i},G{i}\n" for i in range(28)), encoding="utf-8")
        target = self.root / "many"
        subprocess.run([*demo, "--style", "panels", "--input", source, "--output", target],
                       check=True, capture_output=True)
        svg = ET.parse(target / "panels.svg")
        self.assertEqual(svg.find("{*}title").text, "value")
        headings = [g.find("{*}text").text.split() for g in svg.findall(".//{*}g[@id]")]
        self.assertEqual(headings[-3:], [["Z", "G25"], ["AA", "G26"], ["AB", "G27"]])

    def test_panels_align_categories_and_preserve_ambiguous_rows(self):
        source = self.root / "reordered.csv"
        source.write_text("label,value,group\nNorth,18,A\nSouth,26,A\nSouth,39,B\nNorth,21,B\n"
                          "South,7,C\nSouth,8,C\nNorth,9,D\n", encoding="utf-8")
        target = self.root / "aligned"
        run = subprocess.run([sys.executable, "-B", SKILL / "scripts/run.py", "demo",
                              "--style", "panels", "--input", source, "--output", target],
                             capture_output=True, check=True, encoding="utf-8")
        self.assertIn("标签重复", run.stderr)
        self.assertIn("标签集合不同", run.stderr)
        groups = ET.parse(target / "panels.svg").findall(".//{*}g[@id]")
        self.assertEqual([[t.text for t in g.findall("{*}text")[1:-1]] for g in groups],
                         [["North", "18", "South", "26"], ["North", "21", "South", "39"],
                          ["South", "7", "South", "8"], ["North", "9"]])

    def test_packaged_example_as_individual_files(self):
        cases = (
            ("example.png", "--pixels", "400", "240", "--mode", "RGB", "--min-ppi", "200"),
            ("example.tiff", "--size-mm", "50.8", "30.48", "--min-ppi", "200"),
            ("example.svg", "--size-mm", "50.8", "30.48"),
            ("example.pdf", "--size-mm", "50.8", "30.48"),
        )
        before = {p: p.read_bytes() for p in self.output.iterdir()}
        for filename, *options in cases:
            with self.subTest(filename=filename):
                result = self.inspect(self.output / filename, *options)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Technical file checks passed", result.stdout)
        self.assertEqual({p: p.read_bytes() for p in self.output.iterdir()}, before)
        self.assertEqual(list(self.root.iterdir()), [self.output])

    def test_single_pdf_uses_visible_box_rotation_and_user_unit(self):
        pdf_path = self.root / "cropped.pdf"
        writer = PdfWriter()
        page = writer.add_blank_page(width=300, height=200)
        page.rotation = 90
        page.cropbox = RectangleObject((50, 30, 194, 102))
        page[NameObject("/UserUnit")] = NumberObject(2)
        writer.write(pdf_path)
        result = self.inspect(pdf_path, "--size-mm", "50.8", "101.6")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("50.8 × 101.6 mm (visible box)", result.stdout)
        self.assertIn("MediaBox:", result.stdout)

    def test_custom_tif_path_uses_single_file_checks(self):
        custom = self.root / "上传附件" / "Panel B.tif"
        custom.parent.mkdir()
        shutil.copyfile(self.output / "example.tiff", custom)
        command = [sys.executable, "-B", SKILL / "scripts/run.py", "check", custom, "--size-mm"]
        result = subprocess.run([*command, "50.8", "30.48"], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(subprocess.run([*command, "30.48", "50.8"], capture_output=True).returncode, 1)
        self.assertEqual(list(custom.parent.iterdir()), [custom])

    def test_mismatches_are_reported(self):
        cases = (
            ("example.svg", ["--size-mm", "25", "30.48"], "instead of"),
            ("example.png", ["--min-ppi", "300"], "below 300 ppi"),
            ("example.tiff", ["--mode", "CMYK"], "colour mode"),
            ("example.pdf", ["--max-bytes", "3"], "exceeds 3 bytes"),
        )
        for filename, options, message in cases:
            with self.subTest(filename=filename):
                run = self.inspect(self.output / filename, *options)
                self.assertEqual(run.returncode, 1)
                self.assertIn(message, run.stderr)

    def test_svg_viewbox_does_not_claim_a_physical_size(self):
        svg = self.root / "viewbox.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 20"/>', encoding="utf-8")
        self.assertIn("no absolute width and height", self.inspect(svg).stdout)
        self.assertEqual(self.inspect(svg, "--size-mm", "10", "20").returncode, 1)

    def test_file_extension_must_match_raster_format(self):
        fake = self.root / "fake.tiff"
        shutil.copyfile(self.output / "example.png", fake)
        run = self.inspect(fake)
        self.assertEqual(run.returncode, 1)
        self.assertIn("Suffix and raster format disagree", run.stderr)

    def test_invalid_pdf_reports_a_technical_failure(self):
        bad = self.root / "bad.pdf"
        bad.write_bytes(b"not a PDF")
        run = self.inspect(bad)
        self.assertEqual(run.returncode, 1)
        self.assertIn("Cannot inspect PDF", run.stderr)

    def test_four_layouts_accept_new_negative_values_and_empty_cells(self):
        records = self.root / "新输入.tsv"
        records.write_text("label\tvalue\tgroup\nA&B\t-4\tG1\n新\t\tG1\nZ\t0\tG2\n", encoding="utf-8")
        for style in ("dense", "panels", "journal", "talk"):
            output = self.root / style
            command = [sys.executable, "-B", SKILL/"scripts/run.py", "demo", "--style", style,
                       "--input", records, "--output", output]
            run = subprocess.run(command, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            tree = ET.parse(output/(style + ".svg"))
            self.assertEqual(len(tree.findall(".//{*}circle")), 2)
            self.assertIn("A&B", "".join(tree.getroot().itertext()))
            self.assertIn("NA", "".join(tree.getroot().itertext()))
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)

    @unittest.skipUnless(shutil.which("fc-match"), "requires Fontconfig")
    def test_font_substitution_fails_explicit_request(self):
        result = self.inspect(self.output / "example.svg", "--font-family", "UnavailableFamily123987")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Font substitution", result.stderr)

    def strict_delivery(self):
        project = self.root / "project"
        unit = project / "Figure_A"
        unit.mkdir(parents=True)
        (unit / "cases.json").write_text(json.dumps({"fixture": "fictional"}), encoding="utf-8")
        shutil.copyfile(SKILL / "examples/make_figure.py", unit / "build_figure_x.py")
        shutil.copytree(self.output, unit / "results")
        readme = (SKILL / "assets/figure-readme.md").read_text(encoding="utf-8")
        readme = readme.replace("Figure_X", "example").replace("180 × 150", "50.8 × 30.48")
        readme = readme.replace("4252 × 3543 px at 600 dpi", "400 × 240 px at 200 dpi")
        readme = readme.replace("measurements.tsv", "cases.json")
        readme = readme.replace("python3 example/build_figure_x.py --output-dir", "python3 Figure_A/build_figure_x.py")
        readme = readme.replace("YYYY-MM-DD", "2026-12-12")
        readme_path = unit / "README.md"
        readme_path.write_text(readme + "\n## Caption review\nUser notes.\n", encoding="utf-8")
        return project, readme_path

    @unittest.skipUnless(all(shutil.which(tool) for tool in REQUIRED_FOR_STRICT),
                         "strict proof requires Poppler and Inkscape")
    def test_strict_pdf_rejects_rotated_size_and_extra_pages(self):
        project, readme = self.strict_delivery()
        pdf = readme.parent / "results/example.pdf"
        writer = PdfWriter(clone_from=self.output / "example.pdf")
        writer.pages[0].rotate(90)
        writer.write(pdf)
        single = self.inspect(pdf, "--size-mm", "50.8", "30.48")
        strict = self.inspect(readme, "--project", project, "--work-dir", self.root / "rotated")
        self.assertEqual(single.returncode, 1)
        self.assertEqual(strict.returncode, 1)
        self.assertIn("PDF page size", strict.stderr)
        self.assertFalse((self.root / "rotated/render").exists())
        writer.pages[0].rotation = 0
        writer.add_blank_page(width=144, height=86.4)
        writer.write(pdf)
        multiple = self.inspect(readme, "--project", project, "--work-dir", self.root / "multiple")
        self.assertEqual(multiple.returncode, 1)
        self.assertIn("one-page PDF", multiple.stderr)

    @unittest.skipUnless(all(shutil.which(tool) for tool in REQUIRED_FOR_STRICT),
                         "strict proof requires Poppler and Inkscape")
    def test_strict_proof_shows_visible_crop_at_user_unit_scale(self):
        project, readme = self.strict_delivery()
        pdf = readme.parent / "results/example.pdf"
        writer = PdfWriter(clone_from=self.output / "example.pdf")
        page = writer.pages[0]
        # Keep both bars visually unchanged on a larger sheet with rotated coordinates.
        page.rotation = 270
        page.transfer_rotation_to_content()
        page.rotation = 90
        page.scale_by(.5)
        page[NameObject("/UserUnit")] = NumberObject(2)
        page.cropbox = RectangleObject(page.mediabox)
        page.mediabox = RectangleObject((0, 0, 180, 180))
        writer.write(pdf)
        work = self.root / "visible"
        run = self.inspect(readme, "--project", project, "--work-dir", work)
        self.assertEqual(run.returncode, 0, run.stderr)
        with Image.open(work / "render/pdf.png") as proof:
            self.assertAlmostEqual(proof.width, 254, delta=1)
            self.assertAlmostEqual(proof.height, 152, delta=1)
            red, green, blue = proof.convert("RGB").getpixel((165, 76))
            self.assertGreater(green, max(red, blue))

    @unittest.skipUnless(all(shutil.which(tool) for tool in REQUIRED_FOR_STRICT),
                         "strict proof requires Poppler and Inkscape")
    def test_strict_entry_point_still_checks_four_formats(self):
        project, readme_path = self.strict_delivery()
        unit = readme_path.parent
        readme = readme_path.read_text(encoding="utf-8")
        work = self.root / "proof"
        run = self.inspect(readme_path, "--project", project, "--work-dir", work)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertTrue((work / "render/four-formats.png").is_file())
        self.assertTrue((work / "publication-checks.txt").is_file())
        (unit / "layout.py").write_text("width = 100\n", encoding="utf-8")
        with (unit / "build_figure_x.py").open("a", encoding="utf-8") as handle:
            handle.write("\nimport layout\n")
        missing = self.inspect(readme_path, "--project", project)
        self.assertIn("undeclared local module", missing.stderr)
        self.assertIn("layout.py", missing.stderr)
        (unit / "layout.py").unlink()
        readme_path.write_text(readme + "\n## Rebuild\nunauthorized rerun\n", encoding="utf-8")
        self.assertIn("five standard sections", self.inspect(readme_path, "--project", project).stderr)
        readme_path.write_text(readme, encoding="utf-8")
        (unit / "results/example.tiff").unlink()
        run = self.inspect(readme_path, "--project", project, "--work-dir", self.root / "incomplete")
        self.assertEqual(run.returncode, 1)
        self.assertIn("Output mismatch", run.stderr)
