"""Offline, clean-workspace tests of the public layout aids."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from pptx import Presentation

RUN = Path(__file__).resolve().parents[1] / "scripts" / "run.py"


class Layouts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="论文 样张 ")
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name)

    def cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", RUN, *args, "--json"],
                              cwd=self.cwd, env={**os.environ, "PAPER2PPT_SOFFICE": "absent-binary"},
                              text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["ok"], code == 0)
        return result

    def test_doctor_read_only(self):
        self.assertIsNone(self.cli("doctor")["renderer"])
        self.assertEqual(list(self.cwd.iterdir()), [])

    def test_themes_produce_editable_content_and_notes(self):
        for theme in ("seminar", "conference", "dense"):
            with self.subTest(theme=theme):
                info = self.cli("demo", "--theme", theme)
                self.assertEqual(info["visual_review"], "pending")
                deck = Presentation(info["file"])
                self.assertEqual(len(deck.slides), 4)
                table, = [s.table for s in deck.slides[2].shapes if s.has_table]
                self.assertEqual(table.cell(1, 2).text, "57")
                self.assertEqual(table.cell(3, 3).text, "86")
                notes = deck.slides[2].notes_slide.notes_text_frame.text
                self.assertIn("paper.md", notes)
                self.assertIn("相反结果", notes)
                self.assertEqual(self.cli("check", info["file"], "--require-notes")["notes_slides"], 4)

    def test_fresh_content_and_no_overwrite(self):
        source = self.cwd / "文稿.md"
        source.write_text("# 独立样例\n\n项目背景\n\n## 来源\n\n不同内容\n\n> 阅读说明", encoding="utf-8")
        before = source.read_bytes()
        info = self.cli("compose", source, "--output", "工作 稿")
        self.assertEqual([p["title"] for p in info["pages"]], ["独立样例", "来源"])
        deck = Path(info["file"])
        old = deck.read_bytes()
        self.cli("compose", source, "--output", "工作 稿", code=1)
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(old, deck.read_bytes())

    def test_explicit_outline_figure_ratio_and_source(self):
        source = self.cwd / "article.txt"
        source.write_text("Page 3, independent resource.", encoding="utf-8")
        plan = self.cwd / "plan.json"
        data = dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    slides=[dict(title="两张独立图片", images=["a.png", "b.png"], body="并列比较",
                                 locator="Page 3", notes="两组条件不同。")])
        plan.write_text(json.dumps(data), encoding="utf-8")
        for n, size in [("a.png", (330, 110)), ("b.png", (90, 240))]:
            Image.new("RGB", size, "green").save(self.cwd / n)
        path = self.cli("compose", source, "--outline", plan)["file"]
        deck = Presentation(path)
        pics = [s for s in deck.slides[0].shapes if s.name in ("a.png", "b.png")]
        self.assertEqual(len(pics), 2)
        self.assertLessEqual(abs(pics[0].width / 3 - pics[0].height), 1)  # integer EMU
        self.assertLessEqual(abs(pics[1].height * 90 / 240 - pics[1].width), 1)
        self.assertIn("Page 3", deck.slides[0].notes_slide.notes_text_frame.text)
        source.write_text("unexpected revision", encoding="utf-8")
        report = self.cli("compose", source, "--outline", plan, code=1)
        self.assertIn("source_sha256", str(report))

    def test_only_second_table_line_can_be_a_separator(self):
        source = self.cwd / "rows.md"
        source.write_text("# A\nB\n## C\n|X|Y|\n|:---|---:|\n|---|---|\n|1|2|\n|---|---|",
                          encoding="utf-8")
        deck = Presentation(self.cli("compose", source)["file"])
        table, = [s.table for s in deck.slides[1].shapes if s.has_table]
        self.assertEqual([[c.text for c in r.cells] for r in table.rows],
                         [["X", "Y"], ["---", "---"], ["1", "2"], ["---", "---"]])

    def test_block_inconsistent_table_and_no_writes(self):
        source = self.cwd / "a.md"
        source.write_text("# A\nB\n## C\n|A|B|\n|---|---|\n|W|", encoding="utf-8")
        self.cli("compose", source, "--output", "draft", code=1)
        self.assertFalse((self.cwd / "draft").exists())
        source.write_text("# A\nB\n## C\n|A|B|\n|---|\n|1|2|", encoding="utf-8")
        self.cli("compose", source, "--output", "draft", code=1)
        self.assertFalse((self.cwd / "draft").exists())
