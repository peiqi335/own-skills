"""Offline behavioral tests for the two public CLIs."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pptx import Presentation
from pptx.util import Inches

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import preflight


class Tools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='文献 汇报 ')
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = ROOT / 'examples/paper.md'

    def cli(self, script, *args, status=0):
        proc = subprocess.run([sys.executable, '-X', 'utf8', '-B', SCRIPTS / script, *args, '--json'],
                              cwd=self.work, capture_output=True, encoding='utf-8')
        self.assertEqual(proc.returncode, status, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result['ok'], not status)
        return result

    def presentation(self, notes=True):
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
        shape.text = '合成测试 · 目录检索基准'
        if notes:
            slide.notes_slide.notes_text_frame.text = '数据出处为合成样例表 1，长短目录的结果不同。'
        path = self.work / '文献 汇报.pptx'
        deck.save(path)
        return path

    def test_preflight_no_implicit_creation(self):
        out = self.work / 'new'
        self.cli('preflight.py', self.source, '--output', out, status=1)
        self.assertFalse(out.exists())
        self.cli('preflight.py', self.source, '--output', out, '--create-output')
        self.assertTrue(out.is_dir())

    def test_preflight_parent_then_compose_in_new_subdirectory(self):
        target = self.work / 'new-talk'
        self.cli('preflight.py', self.source, '--output', '.')
        self.assertFalse(target.exists())
        result = self.cli('run.py', 'compose', self.source, '--output', target.name)
        self.assertEqual(Path(result['file']).resolve(), (target / 'presentation.pptx').resolve())
        self.cli('run.py', 'check', result['file'], '--require-notes')

    def test_missing_input_does_not_create_output(self):
        out = self.work / 'new'
        self.cli('preflight.py', self.work / 'missing.pdf', '--output', out, '--create-output', status=1)
        self.assertFalse(out.exists())

    def test_identifier_is_not_full_text(self):
        result = self.cli('preflight.py', 'https://example.org/file?token=private-value', '--output', self.work)
        self.assertIsNone(result['source']['available'])
        self.assertNotIn('private-value', str(result))

    def test_renderer_override_and_platform_lookup(self):
        with patch.dict(os.environ, {'PAPER2PPT_SOFFICE': sys.executable}):
            self.assertIsNotNone(preflight.find_renderer())
        for platform, suffix in [('win32', 'soffice.exe'), ('darwin', 'MacOS/soffice')]:
            with self.subTest(platform=platform), patch.object(sys, 'platform', platform), \
                    patch.dict(os.environ, {'PAPER2PPT_SOFFICE': '', 'ProgramFiles': 'Apps'}), \
                    patch('shutil.which', side_effect=lambda n: n if n.replace(chr(92), '/').endswith(suffix) else None):
                self.assertTrue(preflight.find_renderer())

    def test_notes_and_read_only_inspection(self):
        path = self.presentation()
        before = path.read_bytes()
        report = self.work / '结构.md'
        result = self.cli('inspect_pptx.py', path, '--require-notes', '--report', report)
        self.assertEqual(result['slides'], 1)
        self.assertTrue(report.read_text(encoding='utf-8'))
        self.assertEqual(path.read_bytes(), before)

    def test_missing_notes(self):
        path = self.presentation(notes=False)
        self.cli('inspect_pptx.py', path)
        self.assertTrue(self.cli('inspect_pptx.py', path, '--require-notes', status=1)['errors'])

    def test_report_cannot_replace_presentation(self):
        path = self.presentation()
        before = path.read_bytes()
        self.cli('inspect_pptx.py', path, '--report', path, status=1)
        self.assertEqual(path.read_bytes(), before)

    def test_bad_package(self):
        path = self.work / 'bad.pptx'
        path.write_bytes(b'not a presentation')
        self.assertTrue(self.cli('inspect_pptx.py', path, status=1)['errors'])
