"""The ZIP shipped to users contains exactly the independently reviewed files."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools import bundle, distribute


class Bundle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='发行 测试 ')
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / 'checkout'
        source = distribute.ROOT
        public = (source / 'tools/public-files.txt').read_text(encoding='utf-8').splitlines()
        for relative in ['tools/public-files.txt', 'LICENSE', *public]:
            dest = self.repo / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, dest)
        for name in distribute.SKILLS:
            (self.repo / 'skills' / name / 'VERSION').write_bytes(b'9.0.1\n')
        for relative in bundle.RESOURCES.values():
            if relative != 'LICENSE':
                path = self.repo / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'one\r\ntwo\r\n')
        (self.repo / 'VERSION').write_bytes(b'2.0.0\r\n')
        for fixture in [patch.object(bundle, 'ROOT', self.repo),
                        patch.multiple(distribute, ROOT=self.repo, SKILLS_DIR=self.repo / 'skills')]:
            fixture.start()
            self.addCleanup(fixture.stop)

    def test_public_bundle(self):
        first = bundle.build(self.base / 'first')
        archive = bundle.verify(first)
        second = bundle.build(self.base / 'second')
        self.assertEqual(archive.read_bytes(), (second / archive.name).read_bytes())
        self.assertEqual(archive.name, 'own-skills-v2.0.0.zip')
        self.assertEqual({item.name for item in first.iterdir()}, {archive.name, 'SHA256SUMS'})
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.assertEqual((first / 'SHA256SUMS').read_bytes(), f'{digest}  {archive.name}\n'.encode())
        with zipfile.ZipFile(archive) as z:
            root = archive.stem + '/'
            expected = {'manifest.json', 'VERSION', *bundle.RESOURCES}
            info = json.loads(z.read(root + 'manifest.json'))
            self.assertEqual(info['version'], '2.0.0')
            self.assertEqual(set(info['skills']), set(distribute.SKILLS))
            for name in distribute.SKILLS:
                files = distribute.inputs(name)
                self.assertEqual(info['skills'][name], dict(version='9.0.1', files=distribute._hashes(files)))
                for rel, raw in files.items():
                    key = f'skills/{name}/{rel}'
                    expected.add(key)
                    self.assertEqual(z.read(root + key), raw)
            self.assertCountEqual(z.namelist(), [root + name for name in expected])
            for launcher in ('安装-macOS.command', '安装-Linux.sh'):
                self.assertEqual(z.getinfo(root + launcher).external_attr >> 16, 0o100755)
                self.assertEqual(z.read(root + launcher), b'one\ntwo\n')
            self.assertEqual(z.read(root + '安装-Windows.bat'), b'one\r\ntwo\r\n')
        with self.assertRaises(FileExistsError):
            bundle.build(first)

    def test_tampered_archive_even_with_updated_digest(self):
        folder = bundle.build(self.base / 'candidate')
        path = bundle.verify(folder)
        path.write_bytes(b'other zip')
        with self.assertRaisesRegex(ValueError, '发行输入不符'):
            bundle.verify(folder)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (folder / 'SHA256SUMS').write_bytes(f'{digest}  {path.name}\n'.encode())
        with self.assertRaisesRegex(ValueError, '发行输入不符'):
            bundle.verify(folder)
        path.write_bytes((bundle.build(self.base / 'copy') / path.name).read_bytes())
        with self.assertRaisesRegex(ValueError, 'SHA256SUMS'):
            bundle.verify(folder)

    def test_independent_release_locks(self):
        folder = bundle.build(self.base / 'candidate')
        with self.assertRaisesRegex(ValueError, '请先定档'):
            bundle.verify(folder, freeze=True)
        for name in distribute.SKILLS:
            distribute.freeze(name)
        record = bundle.verify(folder, freeze=True)
        self.assertEqual(record, self.repo / 'releases/2.0.0.json')
        original = record.read_bytes()
        with self.assertRaises(FileExistsError):
            bundle.verify(folder, freeze=True)
        (self.repo / 'tools/install.py').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '总包 2.0.0 与定档清单不符'):
            bundle.build(self.base / 'bad')
        self.assertEqual(record.read_bytes(), original)
        (self.repo / 'VERSION').write_bytes(b'2.0.1\n')
        self.assertTrue(bundle.build(self.base / 'good').is_dir())
        (self.repo / 'skills' / distribute.SKILLS[0] / 'README.md').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '9.0.1 与定档清单不符'):
            bundle.build(self.base / 'bad')
        self.assertFalse((self.base / 'bad').exists())


if __name__ == '__main__':
    unittest.main()
