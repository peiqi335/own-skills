"""Small, serial CLI regressions for scope, grouping, portable links and reassembly."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import quote, unquote

from shared.contract import check_delivery, digest, read
from tools.distribute import SKILLS_DIR

XML = SKILLS_DIR / 'blastn/examples/observations.xml'
PAGE = SKILLS_DIR / 'primer-blast/examples/north.html'


class SiteContract(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='offline-site-')
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name).resolve()
        self.materials = self.work / 'materials'
        self.materials.mkdir()

    def cli(self, skill, action, *args, output, exits=(0,), forbidden=()):
        command = [sys.executable, '-B', '-X', 'utf8']
        if forbidden:
            # Audit actual opens before the CLI sees the registration. A missing row in
            # result-set.json alone would not prove the file had never been hashed.
            command.extend(['-c', '''
import json, os, runpy, sys
forbidden = set(json.loads(sys.argv.pop(1)))
def guard(event, args):
    if event == "open" and isinstance(args[0], (bytes, str)):
        if os.path.abspath(os.fsdecode(args[0])) in forbidden:
            raise AssertionError("read outside the requested inputs")
sys.addaudithook(guard)
sys.argv.pop(0)
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
''', json.dumps(list(map(str, forbidden)))])
        command.extend([SKILLS_DIR / skill / 'scripts/run.py', action, *args, '-o', output, '--json'])
        result = subprocess.run(command, cwd=self.work, capture_output=True, encoding='utf-8', timeout=45)
        self.assertIn(result.returncode, exits, (result.stdout, result.stderr))
        return json.loads(result.stdout)

    @staticmethod
    def section(site, tab):
        html = (site / 'index.html').read_text(encoding='utf-8')
        return html.split(f'<section id="{tab}" class="view">', 1)[1].split('<section id="', 1)[0]

    def test_demo_in_skill_uses_external_directory(self):
        import os
        skill = SKILLS_DIR / 'primer-blast'
        completed = subprocess.run([sys.executable, '-B', 'scripts/run.py', 'demo', '--json'],
                                   cwd=skill, env=dict(os.environ, TMPDIR=str(self.work), TEMP=str(self.work), TMP=str(self.work)),
                                   check=True, capture_output=True, encoding='utf-8', timeout=20)
        path = Path(json.loads(completed.stdout)['output'])
        self.assertTrue(path.is_relative_to(self.work) and path.is_file())

    def test_links_file_does_not_enlarge_requested_inputs(self):
        chosen = self.materials / 'requested.xml'
        private = self.materials / '3.记录' / 'private.xml'
        other = self.materials / 'sibling.xml'
        private.parent.mkdir()
        for path in (chosen, other, private):
            shutil.copyfile(XML, path)
        labels = self.materials / 'links.json'
        rows = [{'file': path.relative_to(self.materials).as_posix(), 'namespace': 'demo',
                 'subject': path.stem, 'sha256': '0' * 64} for path in (other, private)]
        rows.append({'file': chosen.name, 'namespace': 'demo', 'subject': 'selected'})
        labels.write_text(json.dumps(rows), encoding='utf-8')
        output = self.work / 'selection'
        result = self.cli('blastn', 'run', chosen, '--labels', labels,
                          output=output, exits=(2,), forbidden=(other, private))
        self.assertEqual(len(result['notes']), 2)
        data = json.loads((output / 'result-set.json').read_bytes())
        self.assertEqual([s['name'] for s in data['sources'].values()], [chosen.name])
        self.assertEqual([s['id'] for s in data['subjects'].values()], ['selected'])

    def test_same_assay_in_different_projects_and_databases(self):
        template = PAGE.read_text(encoding='utf-8')
        rows = []
        # Same project and same database belong together even across two files.
        for n, (namespace, database) in enumerate([('P', 'First'), ('P', 'First'),
                                                  ('P', 'Second'), ('Q', 'First')]):
            path = self.materials / f'{n}.html'
            path.write_text(template.replace('Demo archive', database), encoding='utf-8')
            rows.append(dict(file=path.name, namespace=namespace, subject='one', dataset='batch'))
        (self.materials / 'links.json').write_text(json.dumps(rows), encoding='utf-8')
        output = self.work / 'groups'
        self.cli('primer-blast', 'run', self.materials, output=output)
        self.assertEqual(self.section(output, 'matrix').count('<table class="matrix">'), 3)
        assays = self.section(output, 'assays').split('<table class="records">', 1)[1]
        body = assays.split('<tbody>', 1)[1].split('</tbody>', 1)[0]
        self.assertEqual(len(re.findall(r'<tr\b', body)), 3)

    def test_original_links_do_not_cross_sources_or_imported_modules(self):
        unique = self.materials / 'unique.xml'
        shutil.copyfile(XML, unique)
        for subdir in ('left', 'right'):
            directory = self.materials / subdir
            directory.mkdir()
            shutil.copyfile(XML, directory / 'copy.xml')
        selected = self.work / 'selected'
        self.cli('blastn', 'run', unique, '--query', 'Example B', output=selected)
        output = self.work / 'portable'
        result = self.cli('blastn', 'site', self.materials, selected, '--source-root', self.work,
                          output=output, exits=(2,))
        self.assertTrue(any('copy.xml' in n for n in result['notes']))
        # Six records from this run and one imported, restricted to a single query.
        rows = re.findall(r'<tr\b[^>]*>(.*?)</tr>', self.section(output, 'sources'), re.S)
        rows = [row for row in rows if '<td>' in row]
        self.assertEqual(len(rows), 7)
        old_id = json.loads((selected / 'result-set.json').read_bytes())['collection_id']
        imported = [row for row in rows if old_id in row]
        self.assertEqual(len(imported), 1)
        self.assertNotIn('<a download', imported[0])
        links = re.findall(r'<a download href="([^"]+)">', ''.join(rows))
        self.assertEqual(links, ['../materials/unique.xml'] * 2)

    def test_subject_originals_survive_move_and_reject_misdirected_downloads(self):
        bundle = self.work / '整套档案'
        raw = bundle / '原始 资料'
        rows = []
        for obj in ('A', 'B'):
            path = raw / obj / '示例 报告.xml'
            path.parent.mkdir(parents=True)
            path.write_bytes(XML.read_bytes() + (b'\n' if obj == 'B' else b''))
            rows.append(dict(file=path.relative_to(raw).as_posix(), namespace='demo', subject=obj))
        (raw / 'links.json').write_text(json.dumps(rows), encoding='utf-8')
        self.cli('blastn', 'site', raw, '--source-root', bundle, output=bundle/'网站')
        moved = bundle.rename(self.work / '移动 后')
        site = moved / '网站'
        manifest = site / read(site/'site.json')['modules'][0]['manifest']
        data = read(manifest)
        paths = {row['subject']: moved/'原始 资料'/row['file'] for row in rows}
        hrefs = {obj: quote('../' + path.relative_to(moved).as_posix()) for obj, path in paths.items()}
        allowed = {}
        for record in data['records']:
            obj = data['subjects'][record['subject_refs'][0]]['id']
            allowed[data['collection_id'], record['source_refs'][0]] = hrefs[obj]

        def verify():
            return check_delivery(site, [(manifest.parent, data)], moved, source_links=allowed)

        # Two queries per input, once on the home page and again on its own subject page.
        self.assertEqual(verify()['downloads'], 8)
        for key, subject in data['subjects'].items():
            page = site / 'subjects' / f'{key}.html'
            html = page.read_text(encoding='utf-8')
            downloads = re.findall(r'<a download href="([^"]+)">', html)
            self.assertEqual([(page.parent/unquote(h)).resolve() for h in downloads],
                             [paths[subject['id']]] * 2)
        original = paths['A'].read_bytes()
        paths['A'].write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '原件内容与登记摘要不符'):
            verify()
        paths['A'].write_bytes(original)
        # A same-named file authorized for a different subject cannot replace this row.
        other = 'B' if subject['id']=='A' else 'A'
        page.write_text(html.replace(downloads[0], '../'+hrefs[other], 1), encoding='utf-8')
        checks = read(site/'checks.json')
        checks['files'][page.relative_to(site).as_posix()] = digest(page)
        (site/'checks.json').write_text(json.dumps(checks), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '原件链接与当前页面的来源登记不符'):
            verify()

    def test_reassemble_preserves_incomplete_site_notes(self):
        source = self.materials / 'view.xml'
        shutil.copyfile(XML, source)
        unsupported = self.materials / 'unreadable.xyz'
        unsupported.write_text('Fictional input', encoding='utf-8')
        site = self.work / 'first'
        self.cli('blastn', 'site', source, unsupported, output=site, exits=(2,))
        notes = json.loads((site / 'site.json').read_bytes())['notes']
        self.assertTrue(notes)
        rebuilt = self.work / 'second'
        self.cli('primer-blast', 'assemble', site, output=rebuilt, exits=(2,))
        preserved = json.loads((rebuilt / 'site.json').read_bytes())['notes']
        self.assertEqual([s.removeprefix('原站提示 · ') for s in preserved], notes)
        for note in notes:
            self.assertIn(note, (rebuilt / '整理说明.txt').read_text(encoding='utf-8'))
            self.assertNotIn(note, (rebuilt / 'index.html').read_text(encoding='utf-8'))

    def test_prior_sites_only_enter_by_explicit_request(self):
        saved = self.materials / 'previous'
        self.cli('blastn','run',XML,output=saved)
        shutil.copyfile(PAGE,self.materials/'this.html')
        output = self.work/'current'
        result = self.cli('primer-blast','site',self.materials,output=output,
                          forbidden=(saved/'site.json',saved/'result-set.json'))
        self.assertEqual(result['records'],1)
        self.assertEqual(json.loads((output/'site.json').read_bytes())['counts'],{'primer-blast':1,'blastn':0,'gdv':0})
        self.assertFalse((output/'整理说明.txt').exists())
        both = self.work/'combined'
        self.cli('primer-blast','site',self.materials,saved,output=both)
        self.assertEqual(json.loads((both/'site.json').read_bytes())['counts'],{'primer-blast':1,'blastn':2,'gdv':0})

    def test_report_values_stay_in_page_and_annotations_stay_outside(self):
        report = self.materials / 'one.html'
        report.write_bytes(PAGE.read_bytes()+b'<input name="PRIMER_PRODUCT_MAX" value="42">')
        labels = [dict(file=report.name, namespace='Demo', subject='X',
                       registered={'PRIMER_PRODUCT_MAX':'41'})]
        (self.materials / 'links.json').write_text(json.dumps(labels),encoding='utf-8')
        site = self.work / 'read'
        result = self.cli('primer-blast','run',self.materials,output=site)
        self.assertEqual(result['review'],0)
        self.assertIn('表单登记 41，网页返回 42', (site/'整理说明.txt').read_text(encoding='utf-8'))
        self.assertIn('<td>41</td><td>42</td>', (site/'reports/r1.html').read_text(encoding='utf-8'))
        for page in site.rglob('*.html'):
            self.assertNotRegex(page.read_text(encoding='utf-8'),r'待核|字段冲突|data-note=|核对记录|<sup>[!?]|#review')
        rebuilt = self.work / 'again'
        self.cli('primer-blast','assemble',site,output=rebuilt)
        self.assertEqual((site/'整理说明.txt').read_bytes(),(rebuilt/'整理说明.txt').read_bytes())

    def test_report_summaries_do_not_merge_or_overstate_the_evidence(self):
        text = PAGE.read_text(encoding='utf-8')
        second = text[text.index('<div class="prPairInfo">'):text.index('</body>')]
        second = second.replace('Primer pair 1','Primer pair 2').replace('= 96','= 111')
        empty = PAGE.with_name('south.html').read_text(encoding='utf-8')
        materials = {
            'group': text.replace('</body>',second+'</body>'),
            'part': re.sub('<pre>.*?</pre>', '<pre>product length = 96</pre>',text,flags=re.S),
            'none': empty.replace('No target templates were found','No primers were found'),
            'single': text,
            'empty': empty,
        }
        labels = []
        for key, body in materials.items():
            name = key+'.html'
            (self.materials/name).write_text(body.replace('Example 07',key),encoding='utf-8')
            labels.append(dict(file=name,namespace='demo',subject=key))
        (self.materials/'links.json').write_text(json.dumps(labels),encoding='utf-8')
        output = self.work/'individual'
        self.cli('primer-blast','run',self.materials,output=output,exits=(2,))
        data = read(output/'result-set.json')
        records = {r['summary']['assay']:r for r in data['records']}
        self.assertEqual([p['lengths'] for p in records['group']['summary']['pairs']], [[96],[111]])
        for key in ('group','part'):
            self.assertFalse(records[key]['subject_refs'])
            self.assertTrue((output/records[key]['entry']).is_file())
        self.assertTrue(records['single']['subject_refs'])
        merged = self.work/'combined'
        self.cli('gdv','assemble',output,output=merged,exits=(2,))
        for site in (output,merged):
            matrix = self.section(site,'matrix')
            self.assertIn('未找到引物',matrix)
            self.assertIn('>—</a>',matrix)
            self.assertIn('>96</a>',matrix)
            self.assertNotIn('111',re.sub(r' [^ >]+="[^"]*"', '',matrix))
            self.assertNotIn('group →',matrix)
            self.assertNotIn('part →',matrix)
            self.assertIn('同页 2 对', self.section(site,'primer-blast'))
            self.assertIn('详情不全', self.section(site,'primer-blast'))

    def test_withheld_query_is_distinct_from_zero_hits(self):
        raw = XML.with_name('observations-xml2.xml').read_bytes()
        path = self.materials/'contradiction.xml'
        path.write_bytes(raw.replace(b'<gaps>0',b'<gaps>1',1))
        site = self.work/'withheld'
        self.cli('blastn','run',path,output=site,exits=(2,))
        table = self.section(site,'blastn')
        self.assertIn('未展示详情',table)
        self.assertEqual(table.count('>0 hits<'),1)
        self.assertNotIn('未报告产物',(site/'index.html').read_text(encoding='utf-8'))
        self.assertIn('Hsp_gaps',(site/'整理说明.txt').read_text(encoding='utf-8'))
