"""Small, offline XML2 regressions using only the synthetic example."""
import argparse
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import blastn_xml as xml
import provider

SAMPLE = (ROOT / "examples/observations-xml2.xml").read_bytes()


class XML2(unittest.TestCase):
    def produce(self, raw, query=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name)
        src, site = work / "test.xml", work / "site"
        src.write_bytes(raw)
        site.mkdir()
        records = provider.build([src], site, argparse.Namespace(labels={}, query=query))
        self.assertEqual(src.read_bytes(), raw)
        return records, site

    def test_distinct_queries_and_aliases(self):
        (first, second), site = self.produce(SAMPLE)
        self.assertEqual(first["summary"], dict(query="Example A", database="demo-only", length=20, hits=1))
        self.assertEqual((first["status"], second["status"]), ("results", "empty"))
        self.assertEqual(second["summary"]["length"], 32)
        page = (site / first["entry"]).read_text("utf-8")
        for text in ("DemoAlias", "DEMO001.1", "Plus/Minus", "Graphic Summary", "Descriptions", "Alignments"):
            self.assertIn(text, page)
        self.assertEqual(page.count("<pre>"), 1)
        (chosen,), site = self.produce(SAMPLE, "Example B")
        self.assertEqual(chosen["status"], "empty")
        self.assertNotIn("DEMO001", (site / chosen["entry"]).read_text("utf-8"))

    def test_single_and_unqualified(self):
        single = ET.tostring(ET.fromstring(SAMPLE)[0])
        for raw in (single, SAMPLE.replace(b' xmlns="http://www.ncbi.nlm.nih.gov"', b'')):
            records, _ = self.produce(raw)
            self.assertEqual(records[0]["status"], "results")

    def test_placeholder_titles_select_only_their_own_ids(self):
        raw = SAMPLE.replace(b"Example A", b"No definition line").replace(b"Example B", b" None ")
        (a, b), _ = self.produce(raw)
        self.assertEqual([a["summary"]["query"], b["summary"]["query"]], ["Demo_1", "Demo_2"])
        (chosen,), site = self.produce(raw, "Demo_2")
        page = (site / chosen["entry"]).read_text("utf-8")
        self.assertIn("<dd>Demo_2</dd>", page)
        self.assertNotIn("Demo_1", page)
        self.assertNotIn("DEMO001", page)
        with self.assertRaises(ValueError):
            self.produce(raw.replace(b"Demo_2", b"Demo_1"), "Demo_1")

    def test_version_retained_without_overriding_a_different_accession(self):
        for identifier in (b"DEMO001.1", b"ref|DEMO001.1|", b"gi|12|gb|DEMO001.1|"):
            with self.subTest(identifier=identifier):
                (first, _), site = self.produce(SAMPLE.replace(b"ref|DEMO001.1|", identifier))
                page = (site / first["entry"]).read_text("utf-8")
                self.assertIn("DEMO001.1</td>", page)
                self.assertIn('"query_id": "Demo_1"', page)
                self.assertIn('"source_id": "' + identifier.decode() + '"', page)
        (first, _), site = self.produce(SAMPLE.replace(b"ref|DEMO001.1|", b"ref|OTHER.2|"))
        self.assertIn("DEMO001</td>", (site / first["entry"]).read_text("utf-8"))
        (bad, good), _ = self.produce(SAMPLE.replace(b"DEMO001</accession>", b"DEMO001.2</accession>"))
        self.assertIn("版本", bad["issues"][0])
        self.assertEqual(good["status"], "empty")

    def test_contradictory_counts_hold_only_the_affected_query(self):
        wrong_gap = SAMPLE.replace(b"<gaps>0", b"<gaps>1")
        for raw, field in ((wrong_gap, "Hsp_align-len"),
                           (wrong_gap.replace(b"<identity>10", b"<identity>9"), "Hsp_gaps"),
                           (SAMPLE.replace(b"<identity>10", b"<identity>9"), "Hsp_midline")):
            with self.subTest(field=field):
                (bad, good), site = self.produce(raw)
                self.assertIn(field, bad["issues"][0])
                self.assertEqual(bad["status"], "unknown")
                self.assertNotIn("hits", bad["summary"])
                self.assertIsNone(bad["entry"])
                self.assertEqual(good["status"], "empty")
                self.assertTrue((site / good["entry"]).is_file())
                self.assertEqual(provider.check_export(site.parent/"test.xml", {}), "partial")
        single = ET.tostring(ET.fromstring(wrong_gap)[0])
        _, site = self.produce(single)
        self.assertEqual(provider.check_export(site.parent/"test.xml", {}), "incomplete")
        # Only use the bar count when the midline uses that notation.
        (normal, _), _ = self.produce(SAMPLE.replace(b"||||||||||", b"**********"))
        self.assertEqual(normal["status"], "results")

    def test_bad_query_keeps_its_sibling(self):
        for raw in (SAMPLE.replace(b"<hits/>", b""),
                    SAMPLE.replace(b"No hits found", b"server unavailable"),
                    SAMPLE.replace(b"<hits/>", b"<hits><wrong/></hits>"),
                    SAMPLE.replace(b"<hits/>", b"<hits/><hits/>")):
            (first, bad), _ = self.produce(raw)
            self.assertEqual(first["status"], "results")
            self.assertTrue(bad["issues"])
            self.assertNotIn("hits", bad["summary"])
            self.assertIsNone(bad["entry"])

    def test_faults_do_not_become_empty(self):
        for raw in (SAMPLE.replace(b"<program>blastn", b"<program>other", 1),
                    SAMPLE.replace(b"<hit-strand>Minus", b"<hit-strand>Plus"),
                    SAMPLE.replace(b"<midline>||||||||||</midline>", b""),
                    b"<BlastOutput2><error><Err/></error></BlastOutput2>"):
            records, _ = self.produce(raw)
            self.assertTrue(records[0]["issues"])
            self.assertNotIn("hits", records[0]["summary"])

    def test_unresolved_documents_rejected(self):
        for raw in (b"<BlastXML2 xmlns:xi='http://www.w3.org/2001/XInclude'><xi:include href='other'/></BlastXML2>",
                    b'<!DOCTYPE BlastXML2 [<!ENTITY x "opaque">]><BlastXML2/>',
                    b'<!DOCTYPE BlastXML2 SYSTEM "other"><BlastXML2/>', SAMPLE[:-20]):
            with self.assertRaises(ValueError):
                xml.read_report(raw)


if __name__ == "__main__":
    unittest.main()
