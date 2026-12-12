"""Small contract checks. No network, no rasterization, no private datasets."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import provider


def options(*args):
    parser = argparse.ArgumentParser()
    provider.add_options(parser)
    return parser.parse_args(args, namespace=argparse.Namespace(labels={}))


class GDVProvider(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.out = self.work / '新 输出'
        self.out.mkdir()
        self.track = provider.demo()[0].with_name('tracks.svg')

    def test_strict_check_no_conversion_or_output(self):
        with patch.object(provider.strict, 'require_cairo', side_effect=AssertionError):
            records = provider.build(provider.demo(), self.out, options('--mode', 'check'))
        self.assertEqual(records[0]['type'], 'gdv.evidence')
        self.assertTrue(records[0]['summary']['synthetic'])
        self.assertEqual(records[0]['review']['visual'], 'pending')
        self.assertEqual(list(self.out.iterdir()), [])

    def fixture(self):
        path = self.work / 'spec.json'
        for source in (provider.demo()[0], self.track, self.track.with_name('metadata.json')):
            (self.work / source.name).write_bytes(source.read_bytes())
        return path, json.loads(path.read_bytes())

    def test_full_viewport_and_center_label_survive_composition(self):
        path, _ = self.fixture()
        svg = self.work / 'tracks.svg'
        data = svg.read_text(encoding='utf-8').replace('287', '1400').replace(
            '</svg>', '<g transform="translate(0,1200)"><circle cx="80" cy="50" r="15"/></g></svg>')
        svg.write_text(data, encoding='utf-8')
        before = svg.read_bytes()
        spec, original = provider.strict.load_spec(path)
        composed = ET.fromstring(provider.strict.compose(spec, original))
        nested = composed.find('{*}svg')
        self.assertEqual(composed.get('width'), '1700')
        self.assertEqual(nested.get('viewBox'), '0 0 1000 1400')
        self.assertIsNotNone(nested.find('{*}g[@transform="translate(0,1200)"]/{*}circle'))
        self.assertIn('窗口中心 1,500 bp', list(composed.itertext()))
        self.assertEqual(svg.read_bytes(), before)

    def test_synthetic_identity_inherited_and_conflict_rejected(self):
        path, data = self.fixture()
        del data['synthetic']
        path.write_text(json.dumps(data), encoding='utf-8')
        spec, original = provider.strict.load_spec(path)
        self.assertTrue(spec['synthetic'])
        svg = provider.strict.compose(spec, original).decode('utf-8')
        self.assertIn('合成轨道', svg)
        self.assertNotIn('官方轨道快照', svg)
        data['synthetic'] = False
        path.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '合成资料标识不一致'):
            provider.strict.load_spec(path)

    def test_unmatched_empty_track_retains_registration_only(self):
        path, data = self.fixture()
        data['tracks'][-1]['title'] = 'Absent from this picture'
        path.write_text(json.dumps(data), encoding='utf-8')
        spec, original = provider.strict.load_spec(path)
        row, = provider.build([path], self.out, options('--mode', 'check'))
        self.assertIn('仅登记为空', ' '.join(row['issues']))
        self.assertIn('仅登记为空', provider.strict.compose(spec, original).decode('utf-8'))
        row['summary'].update(files=['assets/a.png'], preview='assets/a.png')
        provider._page(self.out, row, [], [], spec['tracks'])
        page = (self.out / row['entry']).read_text(encoding='utf-8')
        self.assertIn('仅登记为空', page)
        self.assertNotIn('窗口内无数据', page)
        self.assertIn(data['tracks'][-1]['content_evidence'], page)
        self.assertEqual(json.loads(path.read_bytes()), data)

    def test_invalid_spec_does_not_become_gallery(self):
        spec = self.work / 'spec.json'
        spec.write_text('{"official_svg": "missing.svg"}', encoding='utf-8')
        with self.assertRaises(ValueError):
            provider.build([spec], self.out, options('--mode', 'check'))

    def test_active_svg_does_not_block_other_input(self):
        bad = self.work / 'not-static.svg'
        bad.write_text('<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>')
        rows = provider.build([bad, self.track], self.out, options('--mode', 'check'))
        self.assertEqual([r['status'] for r in rows], ['error', 'ready'])
        self.assertNotIn(str(bad), str(rows[0]['issues']))

    def test_explicit_archive_only(self):
        rows = provider.build([self.track], self.out, options('--mode', 'archive'))
        relative = rows[0]['summary']['files'][0]
        self.assertIsNone(rows[0]['entry'])
        self.assertEqual((self.out / relative).read_bytes(), self.track.read_bytes())
        self.assertTrue(relative.endswith('.bin'))

    def test_panels_cannot_escape(self):
        listing = self.work / 'panels.json'
        listing.write_text(json.dumps({'panels':[{'file':'../outside.svg'}]}))
        with self.assertRaises(ValueError):
            provider.build([listing], self.out, options('--mode', 'check'))

    def test_paths_in_rendering_metadata_are_not_published(self):
        data = {'font': {'path': '/private/fonts/private-font.otf', 'sha256': 'kept'},
                'environment': [{'system_root_relative': 'home/person/lib.so'},
                                {'location': r'C:\Users\person\private-font.otf'}],
                'other': {'/workstation/fonts/local.ttf': 'ignored'}}
        text = json.dumps(provider._public_info(data))
        for sensitive in ('person', 'private-font.otf', 'workstation'):
            self.assertNotIn(sensitive, text)
        self.assertIn('kept', text)

    def test_conflicting_organism_stays_unassociated(self):
        args = options('--mode', 'check')
        args.labels = {str(provider.demo()[0]): {'organism': 'another record'}}
        record, = provider.build(provider.demo(), self.out, args)
        self.assertTrue(record['summary']['identity_conflict'])
        self.assertEqual(record['summary']['organism'], 'Fictional record')

    def test_details_escape_labels_and_do_not_copy_source(self):
        row = provider._record(1, 'gallery', self.track, '<script>hi()</script>')
        row['summary'].update(files=['assets/a.png'], preview='assets/a.png')
        provider._page(self.out, row, [('sample', 'demo')], ['text <b>not markup</b>'])
        text = (self.out / row['entry']).read_text(encoding='utf-8')
        self.assertNotIn('<script>', text)
        self.assertNotIn(str(self.track), text)
        self.assertNotIn('tracks.svg', text)
        self.assertIn('text &lt;b&gt;', text)

    def test_evidence_groups_preserve_sources_and_separate_review_states(self):
        row = provider._record(1, 'evidence', self.track, '示例')
        row['summary'].update(files=['assets/a.png', 'assets/a.json'], preview='assets/a.png')
        row['issues'].append('当前处理说明')
        note = '保留原始裁切。技术复核 pending。来源版本 A。'
        tracks = [
            dict(role='one', title='原轨道 A', status='loaded', evidence='共同来源',
                 content_evidence='可见一条线。视觉复核 pending。'),
            dict(role='two', title='原轨道 B', status='available_empty', evidence='共同来源',
                 content_evidence='已记录为空。'),
        ]
        provider._page(self.out, row, [('组装', '版本 A')], [note], tracks,
                       sources=['记录 A'], coordinates=['同次窗口', '同次窗口'], limit='仅展示此窗口。')
        page = (self.out / row['entry']).read_text(encoding='utf-8')
        self.assertEqual(page.count('<details>'), 3)
        self.assertNotIn('<details open', page)
        self.assertIn('<summary>轨道信息与数据来源</summary>', page)
        self.assertIn('<summary>坐标及版本说明</summary>', page)
        self.assertIn('<summary>原始资料附注</summary>', page)
        self.assertEqual(page.count('共同来源'), 1)
        self.assertEqual(page.count('同次窗口'), 1)
        for value in ['记录 A', 'loaded', 'available_empty', '可见一条线。', '已记录为空。',
                      '保留原始裁切。', '来源版本 A。', '仅展示此窗口。', 'assets/a.json']:
            self.assertIn(value, page)
        for value in ['pending', '当前处理说明', '来源与视觉仍需复核', '<script']:
            self.assertNotIn(value, page)
        self.assertIn(note, '\n'.join(row['annotations']))
        self.assertEqual(row['issues'], ['当前处理说明'])

    def test_gallery_does_not_invent_metadata_or_review_notes(self):
        row = provider._record(1, 'gallery', self.track, '图册')
        row['summary'].update(files=['assets/a.png'], preview='assets/a.png')
        provider._page(self.out, row, [('类别', '普通图册')], [], sources=['已有画面'])
        page = (self.out / row['entry']).read_text(encoding='utf-8')
        self.assertIn('<summary>图册信息与数据来源</summary>', page)
        self.assertNotIn('坐标及版本说明', page)
        self.assertNotIn('原始资料附注', page)
        self.assertNotIn('待核', page)
        self.assertNotIn('annotations', row)
