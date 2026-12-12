"""Only synthetic private files and simulated local I/O failures."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from shared.archive import Archive


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / '研究 资料'
        self.store = Archive(self.root)
        self.options = dict(source='local', origin='export', status='received')

    def save(self, name='原始文件.bin', data=b'\x00\xff\r\n', **kw):
        options = {**self.options, **kw}
        return self.store.save('gdv', name, data, **options)

    def rows(self):
        return json.loads(self.store.links.read_bytes())['records']

    def events(self):
        return json.loads(self.store.history.read_bytes())['records']

    def test_preserve_bytes_source_and_private_reference(self):
        self.assertFalse(self.root.exists())
        r = self.save(source='https://www.ncbi.nlm.nih.gov/example?secret=test#credential',
                      origin='public', reference='private_123', version='v1',
                      label={'namespace':'demo', 'subject':'001'})
        self.assertEqual((self.store.raw / r['file']).read_bytes(), b'\x00\xff\r\n')
        self.assertEqual(r['sha256'], hashlib.sha256(b'\x00\xff\r\n').hexdigest())
        self.assertTrue(r['selected'])
        self.assertEqual(self.rows()[0]['subject'], '001')
        self.assertEqual(self.events()[0]['reference'], 'private_123')
        self.assertNotIn('private_123', repr(r) + repr(self.rows()))
        self.assertNotIn('secret', repr(self.events()))
        self.assertNotIn('credential', repr(self.events()))
        self.assertEqual(datetime.fromisoformat(r['acquired_at']).tzinfo, timezone.utc)

    def test_preserve_existing_versions_and_bindings(self):
        r = self.save(label={'subject': '001'})
        first = self.store.links.read_bytes()
        self.assertEqual(Archive(self.root).save('gdv', '原始文件.bin', b'\x00\xff\r\n',
                         label={'subject': '001'}, **self.options)['file'], r['file'])
        changed = self.save(label={'subject': '002'})
        self.assertIn('reason', changed)
        self.assertFalse(changed['selected'])
        self.assertEqual(self.store.links.read_bytes(), first)
        v2 = self.save(data=b'new copy', label={})
        self.assertFalse(v2['selected'])
        self.assertNotEqual(r['file'], v2['file'])
        self.assertEqual((self.store.raw / v2['file']).read_bytes(), b'new copy')
        self.assertEqual((self.store.raw / r['file']).read_bytes(), b'\x00\xff\r\n')
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(len(self.events()), 4)
        self.assertFalse(self.rows()[1]['selected'])

    def test_missing_response_and_ancillary_material(self):
        self.assertIsNone(self.save(data=None, status='handoff')['file'])
        self.assertFalse(self.store.raw.exists())
        self.save('supplement.csv')
        self.assertFalse(self.rows()[0]['selected'])
        self.assertEqual(len(self.events()), 2)

    def test_invalid_input_and_unmanaged_registry(self):
        for options in ({'name': '../x'}, {'name': 'a\\x'}, {'name':'site.json'}, {'name':'CON'},
                        {'source':'https://user:password@www.ncbi.nlm.nih.gov'}, {'source':'Bearer SECRET'},
                        {'reference':'foo?token=secret'}, {'label': {'cookie':'secret'}},
                        {'label':{'file':'other'}}, {'label':{'subject':'https://example.test'}}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.save(**options)
        self.assertFalse(self.root.exists())
        for target in [self.store.history, self.store.links]:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'{"records":[]}')
            with self.assertRaises(ValueError):
                Archive(self.root)
            with self.assertRaises(ValueError):
                self.save()
            self.assertEqual(target.read_bytes(), b'{"records":[]}')
            target.unlink()

    def test_no_symlink_and_no_overwrite(self):
        self.store.raw.mkdir(parents=True)
        foreign = self.base / 'unrelated'
        foreign.mkdir()
        try:
            (self.store.raw / 'gdv').symlink_to(foreign, target_is_directory=True)
        except OSError:
            self.skipTest('symlinks unavailable')
        with self.assertRaises(ValueError):
            self.save()
        self.assertEqual(list(foreign.iterdir()), [])
        (self.store.raw / 'gdv').unlink()
        (self.store.raw / 'gdv').mkdir()
        old = self.store.raw / 'gdv' / '原始文件.bin'
        old.write_bytes(b'unmanaged')
        self.assertFalse(self.save(label={})['selected'])
        self.assertEqual(old.read_bytes(), b'unmanaged')

    def test_atomic_recovery(self):
        self.save(label={})
        snapshot = {p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        replace = os.replace

        def fail_second_write(src, dest):
            if dest == self.store.links:
                raise OSError('synthetic disk failure')
            replace(src, dest)

        with patch('shared.archive.os.replace', fail_second_write), self.assertRaises(OSError):
            self.save('second.bin')
        self.assertEqual(snapshot, {p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertFalse((self.root / '.acquisition.lock').exists())

    def test_distinguish_sources_without_exposing_reference(self):
        first = self.save(reference='PRIVATE_A',label={})
        second = self.save(reference='PRIVATE_B',data=b'other source',label={})
        again = self.save(reference='PRIVATE_B',data=b'other source',label={})
        self.assertTrue(first['selected'] and second['selected'] and again['selected'])
        self.assertEqual(again['file'],second['file'])
        self.assertNotEqual(first['file'],second['file'])
        self.assertNotIn('PRIVATE_',self.store.links.read_text(encoding='utf-8'))
        revision = self.save(reference='PRIVATE_B',data=b'changed source',label={})
        self.assertFalse(revision['selected'])
        self.assertIn('reason',revision)
        self.assertEqual((self.store.raw/second['file']).read_bytes(),b'other source')
