"""Run standalone public commands on synthetic records, without project data."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
import openpyxl

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts/run.py"


class PublicRun(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="rc2 gel 自检 ")
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve()
        self.photo = self.path / "photo.png"
        Image.new("RGB", (560, 400), "#26323a").save(self.photo)

    def invoke(self, *args, status=0):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPT), *map(str, args)],
                                cwd=self.path, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, status, result.stderr + result.stdout)
        return result

    def audit(self, target):
        return json.loads((self.path / target / "annotation-manifest.json").read_text(encoding="utf-8"))

    def test_quick_start_and_immutable_output(self):
        self.assertTrue(json.loads(self.invoke("doctor", "--json").stdout)["ok"])
        self.invoke("demo", "--output", "demo")
        self.assertEqual(self.audit("demo")["visual_status"], "not_reviewed")
        panels = self.audit("demo")["panels"]
        self.assertTrue(panels)
        self.assertTrue(all((self.path / "demo" / p["path"]).is_file() for p in panels))
        photo = self.path / "demo" / "annotated.png"
        original = photo.read_bytes()
        self.invoke("demo", "--output", "demo", status=1)
        self.assertEqual(photo.read_bytes(), original)
        other = Path(self.invoke("demo").stdout.splitlines()[0])
        self.assertEqual(other.read_bytes(), original)

    def test_grid_and_known_orientation(self):
        with Image.open(self.photo) as src:
            im = src.copy()
        im.putpixel((1, 5), (121, 12, 17))
        im.save(self.photo)
        source = self.photo.read_bytes()
        self.invoke("run", self.photo, "--locate", "--rotate", "90", "--mirror", "--output", "grid")
        self.assertEqual(self.audit("grid")["output"]["path"], "grid.png")
        with Image.open(self.path / "grid/view.png") as v:
            self.assertEqual(v.size, (400, 560))
            self.assertEqual(v.getpixel((5, 1)), (121,12,17))
        self.assertEqual(source, self.photo.read_bytes())

    def test_known_multirow_and_equal_labels_across_presets(self):
        (self.path / "records.csv").write_text(
            '排号,孔号,类型,显示名,样本编号,上样顺序\n'
            'A,017,样本,重复,01,3\nA,020,对照,标准,02,2\nA,021,空孔,,,\n'
            'B,04,自定义,重复,01,1\nB,08,样本,"测试一个非常长的说明 test\\n多行",003,4\n'.replace("\\n","\n"),
            encoding="utf-8")
        (self.path / "points.tsv").write_text("row\twell\tx\ty\nB\t04\t20\t320\nA\t020\t170\t30\n"
                                            "A\t017\t80\t20\nA\t021\t260\t20\nB\t08\t130\t310\n",
                                            encoding="utf-8")
        expected = None
        for style in ("standard","simple","paper","dense"):
            self.invoke("run", self.photo, "--records", "records.csv", "--positions", "points.tsv",
                        "--gel", "局部裁切", "--output", style, "--style", style)
            result = self.audit(style)
            keys = [(i["row"], i["well"], i.get("sample_id"), i["point"]) for i in result["sample_mapping"]]
            if not expected:
                expected = keys
            self.assertEqual(expected, keys)
            self.assertEqual(keys[0], ("A", "017", "01", [80,20]))
            self.assertEqual(keys[3], ("B", "04", "01", [20,320]))
            self.assertNotIn("label_box", result["sample_mapping"][2])
            self.assertTrue(result["layout"]["legend"])
            with Image.open(self.path / style / "annotated.png") as im:
                for lane in result["sample_mapping"]:
                    if "label_box" in lane:
                        l,t,r,b = lane["label_box"]
                        self.assertTrue(0 <= l < r < im.width and 0 <= t < b < im.height)

    def test_markers_scales_and_missing_evidence(self):
        (self.path / "labels.md").write_text(
            "|row|well|role|x|y|\n|---|---|---|---|---|\n|a|4|Marker|10|60|\n"
            "|a|6|Marker|260|60|\n|a|7|Marker|500|53|\n", encoding="utf-8")
        (self.path / "scales.csv").write_text(
            "排号,孔号,显示名,y,依据\na,4,A1,360,a.txt\na,6,B1,360,b.txt\na,7,C1,360,c.txt\na,7,C2,380,\n",
            encoding="utf-8")
        self.invoke("run", self.photo, "--records", "labels.md", "--scales", "scales.csv",
                    "--output", "panel", status=2)
        r = self.audit("panel")
        self.assertEqual([s["marker_x"] for s in r["scale_entries"]], [10,260,500])
        self.assertEqual(r["scale_entries"][0]["pixel"],360)
        self.assertNotEqual(r["scale_entries"][0]["label_y"],r["scale_entries"][1]["label_y"])
        self.assertEqual(len(r["issues"]), 1)
        self.assertTrue((self.path / "panel/annotated.png").is_file())

    def test_conflicts_unknown_and_partial(self):
        (self.path / "records.csv").write_text("孔,类型,x,y\n2,对照,50,51\n2,样本,50,51\n"
                                                 "3,空孔,200,50\n5,未登记,280,50\n6,其他,,\n", encoding="utf-8")
        self.invoke("run", self.photo, "--records", "records.csv", "--output", "panel", status=2)
        r = self.audit("panel")
        self.assertIsNone(r["sample_mapping"][0]["point"])
        self.assertEqual(r["sample_mapping"][1]["kind"], "empty")
        self.assertEqual(r["sample_mapping"][2]["kind"], "unrecorded")
        self.assertEqual(len(r["conflicts"]), 1)
        self.assertEqual(r["status"], "needs_review")

    def test_excel_sheet_selection_and_id_formats(self):
        w = openpyxl.Workbook()
        ws = w.create_sheet("编号")
        ws.append(["孔号", "样本编号", "x", "y"])
        ws.append([23, 1, 22, 100])
        ws["B2"].number_format = "00000"
        w.save(self.path / "input.xlsx")
        self.invoke("run", self.photo, "--records", "input.xlsx", "--output", "new", status=1)
        self.assertFalse((self.path / "new").exists())
        self.invoke("run", self.photo, "--records", "input.xlsx", "--sheet", "编号", "--output", "new")
        self.assertEqual(self.audit("new")["sample_mapping"][0]["sample_id"], "00001")

    def test_grid_only_for_unlocated_records(self):
        (self.path / "labels.tsv").write_text("孔\t样本\n3\tA\n4\tB\n", encoding="utf-8")
        self.invoke("run", self.photo, "--records", "labels.tsv", "--output", "new", status=2)
        self.assertFalse((self.path / "new/annotated.png").exists())
        self.assertEqual(self.audit("new")["output"]["path"], "grid.png")

    def test_corrected_label_keeps_original_keys_and_missing_middle_position(self):
        labels = self.path / "labels.csv"
        labels.write_text("排号,孔号,类型,样本编号,显示名\nB,07,Marker,,M\n"
                          "B,08,样本,001,甲\nB,09,样本,002,乙\nB,10,空孔,,\n", encoding="utf-8")
        (self.path / "positions.csv").write_text(
            "排号,孔号,x,y\nB,10,480,220\nB,09,340,220\nB,07,60,220\n", encoding="utf-8")
        args = ("run", self.photo, "--records", labels, "--positions", "positions.csv")
        self.invoke(*args, "--output", "first", status=2)
        labels.write_text(labels.read_text(encoding="utf-8").replace("乙", "丙"), encoding="utf-8")
        self.invoke(*args, "--output", "corrected", status=2)
        for folder, expected in (("first", "乙"), ("corrected", "丙")):
            lanes = self.audit(folder)["sample_mapping"]
            self.assertEqual([(d["row"], d["well"], d["point"]) for d in lanes],
                             [("B","07",[60,220]), ("B","08",None),
                              ("B","09",[340,220]), ("B","10",[480,220])])
            self.assertEqual(lanes[2]["sample_id"], "002")
            self.assertEqual(lanes[2]["visible_text"], [expected])
            self.assertNotIn("label_box", lanes[3])

    def test_linked_input_and_output_parent_are_rejected(self):
        linked = self.path / "alias"
        try:
            linked.symlink_to(self.path, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        self.invoke("run", linked / self.photo.name, "--locate", "--output", "result", status=1)
        self.invoke("demo", "--output", linked / "result", status=1)
        self.assertFalse((self.path / "result").exists())

    def test_mixed_keys_do_not_look_like_ids(self):
        (self.path / "records.csv").write_text(
            "row,well,role,display_label,x,y\nA,1,样本,002,75,115\n"
            "A,2,样本,这是一个需要单独显示的很长的样本标签其宽度显然会超过当前标签区域,240,115\n"
            "A,3,待核,待确认,440,115\n", encoding="utf-8")
        self.invoke("run", self.photo, "--records", "records.csv",
                    "--style", "simple", "--output", "mixed", status=2)
        audit = self.audit("mixed")
        self.assertEqual([lane["visible_text"] for lane in audit["sample_mapping"]],
                         [["002"], ["#2"], ["待确认"]])
        self.assertTrue(audit["layout"]["legend"][0].startswith("#2 "))

    def test_omitted_labels_have_no_legend_entry(self):
        # The second leader would cross the first well, the third fits.
        for side, second in (("top", "70,80"), ("left", "90,60")):
            with self.subTest(side=side):
                (self.path / "records.csv").write_text(
                    "row,well,display_label,x,y\nA,01,first,70,60\n"
                    f"B,02,blocked,{second}\nC,03,last,470,300\n", encoding="utf-8")
                self.invoke("run", self.photo, "--records", "records.csv", "--style", "dense",
                            "--label-side", side, "--output", side, status=2)
                audit = self.audit(side)
                self.assertEqual(audit["sample_mapping"][1]["visible_text"], [])
                self.assertEqual([entry.split() for entry in audit["layout"]["legend"]],
                                 [["1", "A/01", "first"], ["3", "C/03", "last"]])


if __name__ == "__main__":
    unittest.main()
