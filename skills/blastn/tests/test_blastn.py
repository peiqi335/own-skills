"""Small local regression examples for the BLASTN producer, independent of the site shell."""
import argparse
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import provider
import blastn_view as view


class Reports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.src = self.work / "ZED_1_F.xml"
        self.out = self.work / "site"
        self.out.mkdir()
        self.tree = ET.parse(ROOT / "examples/observations.xml")
        self.iterations = self.tree.find("BlastOutput_iterations")

    def produce(self, query=None):
        self.tree.write(self.src, encoding="utf-8")
        initial = self.src.read_bytes()
        records = provider.build([self.src], self.out, argparse.Namespace(labels={}, query=query))
        self.assertEqual(initial, self.src.read_bytes())
        self.assertFalse(list(self.out.rglob("*.xml")))
        return records

    def test_multi_and_single_selection(self):
        record, = self.produce("Example B")
        self.assertEqual(record["status"], "empty")
        self.assertEqual(record["summary"]["length"], 32)
        page = (self.out / record["entry"]).read_text("utf-8")
        self.assertIn("无命中", page)
        self.assertNotIn("Example A", page)
        self.assertNotIn("DEMO001", page)
        self.assertNotIn("单引物", page)
        self.assertNotIn("blastn-short", page)

    def test_ambiguous_selection(self):
        self.iterations.append(copy.deepcopy(self.iterations[0]))
        for text in ("Example A", "missing"):
            with self.assertRaises(ValueError):
                self.produce(text)
        self.assertFalse(list(self.out.iterdir()))

    def test_classic_placeholder_title_and_plain_versioned_hit(self):
        self.iterations[0].find("Iteration_query-def").text = "No definition line"
        self.iterations[1].find("Iteration_query-def").text = " "
        self.tree.find(".//Hit_id").text = "DEMO001.1"
        first, second = self.produce()
        self.assertEqual([r["summary"]["query"] for r in (first,second)], ["Query_1","Query_2"])
        self.assertIn("DEMO001.1</td>", (self.out / first["entry"]).read_text("utf-8"))
        self.assertEqual(provider.check_export(self.src, {}), "ready")

    def test_broken_hit_keeps_other_queries(self):
        bad = self.tree.find(".//Hsp")
        bad.remove(bad.find("Hsp_midline"))
        first, second = self.produce()
        self.assertEqual(first["status"], "unknown")
        self.assertIn("Hsp_midline", first["issues"][0])
        self.assertIsNone(first["entry"])
        self.assertEqual(second["status"], "empty")

    def test_missing_hit_list(self):
        self.iterations[1].remove(self.iterations[1].find("Iteration_hits"))
        self.assertEqual(self.produce()[1]["status"], "unknown")

    def test_program_rejection(self):
        self.tree.find("BlastOutput_program").text = "different"
        record, = self.produce()
        self.assertEqual(record["status"], "error")
        self.assertNotIn("hits", record["summary"])

    def test_all_segments_and_duplicate_anchors(self):
        self.iterations.remove(self.iterations[1])
        hits = self.iterations[0].find("Iteration_hits")
        segments = hits[0].find("Hit_hsps")
        segments.append(copy.deepcopy(segments[0]))
        hits.append(copy.deepcopy(hits[0]))
        hits[0].find("Hit_def").text = "<script>bad()</script>"
        record, = self.produce()
        page = (self.out / record["entry"]).read_text("utf-8")
        self.assertEqual(record["summary"]["hits"], 3)
        self.assertEqual(page.count("<pre>"), 5)
        self.assertEqual(page.count("id='alnHdr_2001'"), 1)
        self.assertIn("href='#alnHdr_2001_2'", page)
        self.assertIn("DEMO001.1", page)
        self.assertNotIn("<script>bad()", page)
        self.assertIn('href="../assets/viewer.css"', page)
        self.assertTrue((self.out / "assets/viewer.css").is_file())

    def test_union_and_reverse(self):
        self.assertEqual(view.fmt_cover([dict(qfrom=17,qto=3),dict(qfrom=1,qto=11)],20),"85%")
        h = dict(qseq="AC-GT", hseq="A-CGT", mid="|  ||", qfrom=10, qto=7,
                 hfrom=20, hto=17, strand="Minus/Minus")
        self.assertIn("AC-GT  7", view.aln_pre(h))
        self.assertIn("A-CGT  17", view.aln_pre(h))


if __name__ == "__main__":
    unittest.main()
