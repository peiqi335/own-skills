"""Exercise the installed skill with only its public synthetic inputs."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
import scan_gel as scanner
from gel_fonts import default_label_font, resolve_fonts, ruler_font
from gel_io import manifest_path, sha256
from review_gel import write_panels


class PublicExampleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="gel public 示例 ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()

    def test_installed_example_runs_without_history_and_refuses_to_replace_results(self):
        install = self.root / ".agents" / "skills" / "gel-annotation"
        for folder, names in {
            "assets": ("layouts.json",),
            "examples": ("synthetic-input.png", "records.csv", "run_example.py"),
            "scripts": ("run.py", "gel_fonts.py", "gel_io.py", "gel_layout.py", "gel_records.py"),
        }.items():
            (install / folder).mkdir(parents=True)
            for name in names:
                shutil.copyfile(SKILL / folder / name, install / folder / name)
        example = install / "examples/run_example.py"
        command = [sys.executable, "-X", "utf8", "-B", str(example), "demo"]
        result = subprocess.run(command, cwd=self.root, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        demo = self.root / "demo"
        src = install / "examples/synthetic-input.png"
        out = demo / "annotated.png"
        archive = json.loads((demo / "annotation-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(archive["source_sha256"], sha256(src))
        self.assertEqual(archive["sources"][1]["sha256"], sha256(install / "examples/records.csv"))
        self.assertEqual(archive["output"]["sha256"], sha256(out))
        self.assertEqual([d["display_label"] for d in archive["sample_mapping"]],
                         ["Marker", "样品 1", "样品 2", "NTC"])
        with Image.open(src) as original, Image.open(demo / "view.png") as view:
            self.assertEqual(original.convert("RGB").tobytes(), view.tobytes())
        with Image.open(out) as image:
            self.assertEqual(image.mode, "RGB")
            self.assertEqual(image.size, (1200, 900))
        with Image.open(demo / "comparison.png") as image:
            self.assertEqual(image.size, (1224, 526))
        self.assertTrue(archive["panels"])
        self.assertTrue(all((demo / panel["path"]).is_file() for panel in archive["panels"]))
        self.assertEqual(archive["visual_status"], "not_reviewed")
        rerun = subprocess.run(command, cwd=self.root, capture_output=True, encoding="utf-8")
        self.assertNotEqual(rerun.returncode, 0)
        self.assertEqual(archive["output"]["sha256"], sha256(out))

    def test_font_environment_is_used_and_missing_font_is_reported(self):
        path = default_label_font("regular")[0]
        with patch.dict("os.environ", GEL_ANNOTATION_FONT_REGULAR=str(path)):
            fonts = resolve_fonts()
        self.assertEqual(fonts["regular"]["path"], path)
        self.assertEqual(fonts["regular"]["sha256"], sha256(path))
        self.assertEqual(fonts["regular"]["resolution"], "GEL_ANNOTATION_FONT_REGULAR")
        with patch.dict("os.environ", GEL_ANNOTATION_FONT_REGULAR=str(self.root / "missing-font.ttf")):
            with self.assertRaisesRegex(SystemExit, "missing/nonregular input"):
                resolve_fonts()

    def test_preview_ruler_has_built_in_fallback(self):
        with patch("gel_fonts.Path.is_file", return_value=False):
            font = ruler_font(14)
        self.assertTrue(font.getbbox("x=123"))

    def test_rightmost_ruler_label_leaves_a_margin(self):
        original = Image.new("RGB", (1200, 250))
        [panel] = write_panels(original, original, self.root, "ruler", [169, 0, 1002, 250])
        with Image.open(panel["path"]) as image:
            header = image.crop((image.width - 55, 42, image.width, 62))
            tick = header.point(lambda channel: 255 if channel > 64 else 0).getbbox()
            self.assertIsNotNone(tick)
            self.assertLessEqual(tick[2], header.width - 2)

    def test_selected_protected_root_and_source_are_checked_for_preview_output(self):
        source = self.root / "original" / "grid.jpg"
        source.parent.mkdir()
        Image.new("RGB", (120, 100)).save(source)
        before = sha256(source)
        with self.assertRaisesRegex(SystemExit, "contains a protected input"):
            scanner.out_dir_for(source, source.parent)
        nearby = self.root / "separate-originals"
        with self.assertRaisesRegex(SystemExit, "overlaps protected directory"):
            scanner.out_dir_for(source, nearby / "scan", protected=[nearby])
        self.assertFalse(nearby.exists())
        self.assertEqual(sha256(source), before)

    def test_manifest_preserves_cross_volume_paths(self):
        path = self.root / "source.png"
        with patch("gel_io.os.path.relpath", side_effect=ValueError("different volume")):
            self.assertEqual(manifest_path(path, self.root), path.as_posix())


if __name__ == "__main__":
    unittest.main()
