"""Verify the worked example against its actual SVG objects and input files."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

SKILL = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
class SeasonalExample(unittest.TestCase):
    def test_pairs_react_to_data_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in ("examples/seasonal/build.py", "examples/records.csv", "assets/style.json"):
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(SKILL / relative, target)
            data = root / "examples/records.csv"
            original = data.read_text(encoding="utf-8")

            def run(folder, expected_error=None):
                dest = root / folder
                dest.mkdir()
                result = subprocess.run([sys.executable, root / "examples/seasonal/build.py",
                                         "--output-dir", dest], capture_output=True)
                if expected_error:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(expected_error, result.stderr)
                    self.assertFalse(list(dest.iterdir()))
                    return
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual({f.name for f in dest.iterdir()},
                                 {"Seasonal" + ext for ext in (".svg", ".pdf", ".png", ".tiff")})
                return ET.parse(dest / "Seasonal.svg").getroot()

            baseline = run("original")
            changed = original.replace("Central,27", "Central,29").splitlines()
            changed[-2], changed[-1] = changed[-1], changed[-2]
            data.write_text("\n".join(changed), encoding="utf-8")
            revised = run("changed")
            for version, autumn, change in ((baseline, 27, "−5"), (revised, 29, "−3")):
                row = version.find(".//*[@id='Central']")
                self.assertEqual(row.find("{*}circle").get("cx"), "154")
                square = next(r for r in row.findall("{*}rect") if r.get("width") == "3.5")
                self.assertEqual(float(square.get("x")) + 1.75, 52 + (autumn - 15) * 6)
                self.assertEqual([t.text for t in row.findall("{*}text")], ["Central", "32", str(autumn), change])
            for site in ("North", "South"):
                key = f".//*[@id='{site}']"
                self.assertEqual(ET.tostring(baseline.find(key)), ET.tostring(revised.find(key)))
            data.write_text(original.replace("Central,27,Autumn\n", ""), encoding="utf-8")
            run("incomplete", b"Missing site and season")
            data.unlink()
            run("absent", b"records.csv")
            data.write_text(original, encoding="utf-8")
            self.assertEqual(ET.tostring(run("restored")), ET.tostring(baseline))
