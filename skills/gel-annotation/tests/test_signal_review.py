"""Check scan candidates and the original pixels in the positioning previews."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import review_gel
import scan_gel


def scanner_output(fn, image, **kw):
    with tempfile.TemporaryDirectory() as temp, io.StringIO() as output:
        root = Path(temp).resolve()
        src = root / "input.png"
        image.save(src)
        with contextlib.redirect_stdout(output):
            fn(src, root, **kw)
        return json.loads(output.getvalue())


class SignalReviewTests(unittest.TestCase):
    def test_flat_image_no_invented_wells_or_bands(self):
        image = Image.new("L", (520, 200), 100)
        data = scanner_output(scan_gel.cmd_detect_wells, image, row="5,75",
                              x0=0, x1=520, n=11)
        self.assertEqual(data["lane_x"], [])
        self.assertEqual(data["n_wells"], 0)
        self.assertIsNone(data["pitch"])
        self.assertEqual(data["status"], "needs_review")
        self.assertTrue(data["reason"])
        bands = scanner_output(scan_gel.cmd_detect_bp, image, marker_x=90, y_range="80,180")
        self.assertEqual(bands["bands"], [])

    def test_single_wall_image_edge_weak_contrast_and_clipped_selection(self):
        for name in ("single wall", "image edge", "weak", "clipped selection"):
            with self.subTest(name=name):
                image = Image.new("L", (300, 150), 40)
                draw = ImageDraw.Draw(image)
                left = 0
                if name == "single wall":
                    draw.rectangle((80, 52, 84, 88), fill=210)
                elif name == "image edge":
                    draw.rectangle((0, 52, 28, 88), fill=170)
                elif name == "weak":
                    draw.rectangle((78, 52, 122, 88), fill=42)
                else:
                    draw.rectangle((78, 52, 122, 88), fill=180)
                    left = 88
                result = scanner_output(scan_gel.cmd_detect_wells, image, row="52,89",
                                        x0=left, x1=300)
                self.assertEqual(result["wells"], [])
                self.assertEqual(result["status"], "needs_review")

    def test_visible_wells_supply_centers_and_pitch(self):
        image = Image.new("L", (610, 150), 32)
        draw = ImageDraw.Draw(image)
        xs = [90, 200, 310, 420, 530]
        for x in xs:
            draw.rectangle((x-22, 54, x+22, 86), fill=182)
        data = scanner_output(scan_gel.cmd_detect_wells, image, row="54,87", x0=35, x1=585)
        self.assertEqual(data["stage"], "detect-wells")
        self.assertAlmostEqual(data["pitch"], 110, delta=3)
        self.assertEqual(data["n_wells"], len(xs))
        for measured, x in zip(data["lane_x"], xs):
            self.assertAlmostEqual(measured, x, delta=2)

    def test_adjacent_wells_cannot_supply_walls_for_the_gap(self):
        image = Image.new("L", (630, 200), 30)
        draw = ImageDraw.Draw(image)
        for x in [100, 200, 300, 400, 500]:
            draw.rectangle((x-26, 55, x+26, 85), fill=182)
        data = scanner_output(scan_gel.cmd_detect_wells, image, row="55,86",
                              x0=50, x1=551, well1=150)
        self.assertTrue(all(abs(x-150) > 4 for x in data["lane_x"]), data)
        self.assertTrue(any(abs(x-100) <= 2 for x in data["lane_x"]), data)
        self.assertEqual(data["status"], "needs_review")
        self.assertTrue(data["reason"])

    def test_wells_with_an_outer_rim_and_central_dark_stripe(self):
        image = Image.new("L", (650, 190), 100)
        draw = ImageDraw.Draw(image)
        xs, ys = [80, 186, 289, 396, 502], [78, 78, 77, 76, 76]
        for x, y in zip(xs, ys):
            draw.rounded_rectangle((x-38, y-18, x+38, y+18), radius=7, fill=69)
            draw.rounded_rectangle((x-32, y-13, x+32, y+13), radius=5, fill=123)
            draw.rounded_rectangle((x-16, y-3, x+16, y+3), radius=3, fill=76)
        data = scanner_output(scan_gel.cmd_detect_wells, image, row="63,91",
                              x0=27, x1=555, n=5)
        self.assertEqual(data["n_wells"], 5, data)
        for measured, x in zip(data["lane_x"], xs):
            self.assertAlmostEqual(measured, x, delta=2)

    def test_unseen_middle_slot_does_not_renumber_later_candidates(self):
        image = Image.new("L", (650, 180), 150)
        draw = ImageDraw.Draw(image)
        for x in [110, 210, 410, 510]:
            draw.rectangle((x-25, 52, x+25, 88), fill=40)
            for offset in [-28, 28]:
                draw.rectangle((x+offset-2, 52, x+offset+2, 88), fill=220)
        data = scanner_output(scan_gel.cmd_detect_wells, image, row="52,89",
                              x0=61, x1=560, n=5, well1=110)
        self.assertEqual(data["n_wells"], 4, data)
        for item, x in zip(data["wells"], [110, 210, 410, 510]):
            self.assertAlmostEqual(item["x"], x, delta=3)
            self.assertIsNone(item["well"])
            self.assertTrue(61 <= item["left_wall"] < item["right_wall"] < 560)
        self.assertEqual(data["status"], "needs_review")
        self.assertTrue(data["reason"])

    def test_scan_unique_directories_and_edge_zoom(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = root / "input.png"
            Image.new("RGB", (600, 400), "black").save(source)
            before = source.read_bytes()
            with patch.object(scan_gel, "TMP_ROOT", root / "scans"):
                first = scan_gel.out_dir_for(source, None)
                second = scan_gel.out_dir_for(source, None)
            self.assertNotEqual(first, second)
            with contextlib.redirect_stdout(io.StringIO()):
                scan_gel.cmd_zoom(source, first, "10,10", 240)
            with Image.open(first / "zoom_10_10.jpg") as zoom:
                # The clipped 130px source box scales to 640px, so x=10 maps to 49.
                red, green, blue = zoom.getpixel((49, 500))
                self.assertGreater(green, red + 80)
                self.assertGreater(blue, red + 80)
            self.assertEqual(source.read_bytes(), before)

    def test_scan_panels_clip_to_edges_and_overlap_without_gaps(self):
        bound = review_gel.clipped((-15, 5, 253, 150), (260, 117))
        self.assertEqual(bound, (0, 5, 253, 117))
        boxes = review_gel.split_boxes(bound, max_width=100, max_height=50, overlap=16)
        mask = Image.new("1", (260, 117))
        for x0, y0, x1, y1 in boxes:
            self.assertTrue(0 < x1 - x0 <= 100)
            self.assertTrue(0 < y1 - y0 <= 50)
            self.assertEqual((x0, y0, x1, y1), review_gel.clipped((x0, y0, x1, y1), mask.size))
            mask.paste(1, (x0, y0, x1, y1))
        self.assertEqual(mask.getbbox(), bound)
        self.assertEqual(mask.crop(bound).getextrema(), (1, 1))
        for axis in (0, 1):
            intervals = sorted({(box[axis], box[axis + 2]) for box in boxes})
            self.assertGreater(len(intervals), 1)
            for previous, current in zip(intervals, intervals[1:]):
                self.assertEqual(previous[1] - current[0], 16)

    def test_lanes_preserve_edge_and_tilted_well_pixels(self):
        with tempfile.TemporaryDirectory() as temp, io.StringIO() as output:
            root = Path(temp).resolve()
            source = root / "input.png"
            image = Image.new("RGB", (2050, 250), (42, 42, 42))
            for x, y in [(8, 75), (900, 90), (2040, 105)]:
                image.putpixel((x, y), (x % 256, y, 100))
            image.save(source)
            dest = root / "preview"
            with contextlib.redirect_stdout(output):
                scan_gel.main(["--out-dir", str(dest), "lanes", str(source),
                               "--xs", "8,900,2040", "--ys", "75,90,105", "--span", "30,150"])
            data = json.loads(output.getvalue())
            self.assertEqual(data["lane_x"], [8, 900, 2040])
            self.assertEqual(data["lane_y"], [75, 90, 105])
            self.assertEqual(data["visual_status"], "not_reviewed")
            panels = data["review_panels"]
            self.assertGreater(len(panels), 1)
            self.assertEqual(panels[0]["source_box"][0], 0)
            self.assertEqual(panels[-1]["source_box"][2], image.width)
            covered = set()
            for panel in panels:
                self.assertEqual(panel["scale"], 1)
                x0, y0, x1, y1 = panel["source_box"]
                with Image.open(panel["path"]) as sheet:
                    rx, ry = panel["raw_offset"]
                    ox, oy = panel["overlay_offset"]
                    self.assertGreaterEqual(oy, ry + y1 - y0)
                    self.assertGreaterEqual(sheet.height, oy + y1 - y0)
                    self.assertGreaterEqual(sheet.width, ox + x1 - x0)
                    raw = sheet.crop((rx, ry, rx+x1-x0, ry+y1-y0))
                    self.assertEqual(raw.tobytes(), image.crop((x0, y0, x1, y1)).tobytes())
                    for x, y in zip(data["lane_x"], data["lane_y"]):
                        if x0 <= x < x1 and y0 <= y < y1:
                            self.assertEqual(sheet.getpixel((ox+x-x0, oy+y-y0)), scan_gel.CYAN)
                            covered.add(x)
            self.assertEqual(covered, set(data["lane_x"]))

    def test_lanes_rejects_removed_config_argument(self):
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as raised:
            scan_gel.build_parser().parse_args(["lanes", "image.png", "--xs", "90", "--spec", "config.json"])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("--spec", err.getvalue())

    def test_seven_peaks_keep_positions_without_ladder_sizes(self):
        image = Image.new("L", (250, 600), 32)
        draw = ImageDraw.Draw(image)
        ys = [70, 145, 220, 295, 370, 445, 520]
        for y in ys:
            draw.rectangle((64, y-4, 96, y+4), fill=240 if y == 295 else 190)
        data = scanner_output(scan_gel.cmd_detect_bp, image, marker_x=80,
                              y_range="30,560", n_bands=7)
        self.assertEqual(data["n_bands"], 7)
        self.assertEqual([b["y"] for b in data["bands"] if b["strongest"]], [295])
        self.assertIsNone(data["recommended_guide_500bp"])
        for band, y in zip(data["bands"], ys):
            self.assertAlmostEqual(band["y"], y, delta=1)
            self.assertGreater(band["prominence"], 0)
            self.assertGreater(band["brightness"], 32)
            self.assertNotIn("label", band)


if __name__ == "__main__":
    unittest.main()
