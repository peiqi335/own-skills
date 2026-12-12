"""Exercise the two-file workflow on a synthetic cropped, two-row picture."""
import csv
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageChops

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/run.py"


class SavePair(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="gel 组会 ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / "原图"
        self.folder.mkdir()
        self.photo = self.folder / "局部.1.png"
        Image.new("RGB", (420, 640), "#344152").save(self.photo)
        self.png = self.folder / "局部.1_标注.png"
        self.table = self.folder / "局部.1_孔位.csv"
        self.labels = self.root / "labels.csv"
        self.labels.write_text(
            "排号,孔号,类型,样本编号,显示名,分组\nA,07,Marker,,,\nA,08,样本,001,牛,甲组\n"
            "A,09,空孔,,,\nB,07,样本,002,牛,乙组\nB,08,NTC,C01,,\n", encoding="utf-8")
        (self.root / "points.csv").write_text(
            "row,well,x,y\nB,08,360,310\nA,09,360,130\nA,07,60,130\n"
            "B,07,200,310\nA,08,200,130\n", encoding="utf-8")

    def invoke(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPT), "run", str(self.photo),
             "--save-pair", *map(str, args)], cwd=self.root, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr + result.stdout)
        return result

    def first_pair(self):
        self.invoke("--records", self.labels, "--positions", "points.csv", "--rotate", "90", "--mirror")
        with self.table.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    def edited_copy(self, rows):
        path = self.root / "edit.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_only_pair_and_edit_one_label(self):
        source = self.photo.read_bytes()
        rows = self.first_pair()
        self.assertEqual(set(self.folder.iterdir()), {self.photo, self.png, self.table})
        self.assertEqual(self.photo.read_bytes(), source)
        self.assertTrue(self.table.read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertEqual({(r["原图SHA256"], r["顺时针旋转"], r["水平镜像"]) for r in rows},
                         {(hashlib.sha256(source).hexdigest(), "90", "1")})
        self.assertEqual([(r["排号"], r["孔号"], r["样本编号"], r["显示名"], r["x"], r["y"]) for r in rows], [
            ("A", "07", "", "M", "60", "130"), ("A", "08", "001", "牛", "200", "130"),
            ("A", "09", "", "", "360", "130"), ("B", "07", "002", "牛", "200", "310"),
            ("B", "08", "C01", "NTC", "360", "310")])
        self.assertEqual(rows[2]["类型"], "空孔")
        self.assertNotIn("标尺刻度", rows[0])
        self.assertNotIn("自定义版式", rows[0])
        before = self.png.read_bytes(), self.table.read_bytes()
        rows[1]["显示名"] = "牛1"
        self.invoke("--records", self.edited_copy(rows))
        self.assertEqual((self.png.read_bytes(), self.table.read_bytes()), before)
        with (self.folder / "局部.1_孔位_v2.csv").open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(list(csv.DictReader(stream)), rows)
        with Image.open(self.png) as a, Image.open(self.folder / "局部.1_标注_v2.png") as b:
            self.assertEqual(a.size, (640, 420))
            self.assertEqual(a.size, b.size)
            self.assertEqual(a.getpixel((360, 130)), (52, 65, 82))  # empty well
            change = ImageChops.difference(a, b).getbbox()
            self.assertIsNotNone(change)
            self.assertTrue(100 < change[0] < change[2] < 300 and change[3] < 130, change)

    def test_reuse_optional_scales_and_colors(self):
        (self.root / "scales.csv").write_text(
            "排号,孔号,y,显示名,依据\nA,07,190,500,示例\nA,07,230,200,示例\n", encoding="utf-8")
        (self.root / "style.json").write_text('{"sample":"#ff0022"}', encoding="utf-8")
        self.invoke("--records", self.labels, "--positions", "points.csv", "--style", "standard",
                    "--custom-style", "style.json", "--scales", "scales.csv")
        with Image.open(self.png) as image:
            self.assertGreater(image.width, 420)
        self.invoke("--records", self.table)
        self.assertEqual(self.png.read_bytes(), (self.folder / "局部.1_标注_v2.png").read_bytes())

    def test_unlocated_wells_do_not_leave_a_grid_or_an_orphan_csv(self):
        self.invoke("--records", self.labels, ok=False)
        self.assertEqual(set(self.folder.iterdir()), {self.photo})

    def test_partial_issues_do_not_publish_or_consume_a_version(self):
        records = self.root / "partial.csv"
        header = "排号,孔号,类型,显示名,x,y\nA,06,Marker,,60,130\nA,07,样本,猪,150,130\n"
        for last, reason in (
            ("样本,牛,,130", "核对孔位"),
            ("待核,牛,200,130", "待核"),
            ("样本,牛,150,130", "共用坐标"),
            ("样本,牛,152,130", "过密"),
        ):
            with self.subTest(reason=reason):
                records.write_text(header + "A,08," + last + "\n", encoding="utf-8")
                result = self.invoke("--records", records, ok=False)
                self.assertEqual(result.returncode, 2)
                self.assertIn(reason, result.stdout)
                self.assertEqual(set(self.folder.iterdir()), {self.photo})
        records.write_text(header + "A,08,样本,牛,200,130\n", encoding="utf-8")
        self.invoke("--records", records)
        self.assertEqual(set(self.folder.iterdir()), {self.photo, self.png, self.table})

    def test_skip_half_occupied_versions_and_use_simple_by_default(self):
        self.table.write_bytes(b"keep")
        occupied = self.folder / "局部.1_标注_v2.png"
        occupied.write_bytes(b"keep")
        args = ("--records", self.labels, "--positions", "points.csv")
        self.invoke(*args)
        self.invoke(*args, "--style", "simple")
        self.assertEqual((self.table.read_bytes(), occupied.read_bytes()), (b"keep", b"keep"))
        self.assertFalse(self.png.exists())
        self.assertFalse((self.folder / "局部.1_孔位_v2.csv").exists())
        for suffix in ("标注_v3.png", "孔位_v3.csv"):
            first = self.folder / ("局部.1_" + suffix)
            self.assertEqual(first.read_bytes(), first.with_name(first.name.replace("_v3", "_v4")).read_bytes())

    def test_reject_unmatched_source_or_inconsistent_orientation(self):
        rows = self.first_pair()
        rows[-1]["水平镜像"] = "0"
        self.invoke("--records", self.edited_copy(rows), ok=False)
        self.invoke("--records", self.table, "--rotate", "0", ok=False)
        Image.new("RGB", (420, 640), "#344153").save(self.photo)
        self.invoke("--records", self.table, ok=False)
        self.invoke("--records", self.labels, "--positions", self.table, ok=False)
        self.assertEqual(set(self.folder.iterdir()), {self.photo, self.png, self.table})

    def test_incompatible_outputs(self):
        for extra in (("--locate",), ("--output", "full")):
            self.invoke("--records", self.labels, "--positions", "points.csv", *extra, ok=False)
        self.assertFalse((self.root / "full").exists())
        self.assertEqual(set(self.folder.iterdir()), {self.photo})
