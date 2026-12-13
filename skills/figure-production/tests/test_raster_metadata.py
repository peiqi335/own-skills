"""Regression checks for single files and the strict four-format inspection."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

from PIL import Image

SKILL = Path(__file__).resolve().parents[1]


class RasterMetadata(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = Image.new("RGB", (300, 150))

    def check(self, path, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", SKILL / "scripts/run.py",
                               "check", path, *args], capture_output=True, encoding="utf-8")

    def test_single_frame_jpeg(self):
        path = self.root / "photo.jpg"
        self.image.save(path)
        result = self.check(path, "--pixels", "300", "150")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.image.save(path, dpi=(300, 300))
        result = self.check(path, "--min-ppi", "300", "--size-mm", "25.4", "12.7")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_tiff_requires_two_axes_and_physical_units(self):
        path = self.root / "scan.tiff"
        for tags in ({}, {282: 300, 296: 2}, {282: 300, 283: 300},
                     {282: 300, 283: 300, 296: 1}):
            with self.subTest(tags=tags):
                self.image.save(path, tiffinfo=tags)
                result = self.check(path)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("resolution metadata is unavailable", result.stdout)
                self.assertNotIn("Size at recorded resolution", result.stdout)
                self.assertEqual(self.check(path, "--min-ppi", "1").returncode, 1)

    def test_tiff_centimetres_and_multiple_frames(self):
        path = self.root / "scan.tif"
        self.image.save(path, tiffinfo={282: 100, 283: 50, 296: 3})
        result = self.check(path, "--size-mm", "30", "30", "--min-ppi", "127")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.image.save(path, save_all=True, append_images=[self.image])
        result = self.check(path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("single raster frame", result.stderr)

    def test_four_formats_reject_implicit_tiff_resolution(self):
        output = self.root / "results"
        subprocess.run([sys.executable, "-B", SKILL / "examples/make_figure.py", output],
                       capture_output=True, check=True)
        artwork = runpy.run_path(str(SKILL / "scripts/verify_figure.py"))["artwork"]
        spec = SimpleNamespace(stem="example", mm=(50.8, 30.48), pixels=(400, 240), dpi=200)
        artwork(spec, output)
        Image.new("RGB", spec.pixels).save(output / "example.tiff", tiffinfo={282: 200, 283: 200})
        with self.assertRaisesRegex(ValueError, "TIFF dpi"):
            artwork(spec, output)
