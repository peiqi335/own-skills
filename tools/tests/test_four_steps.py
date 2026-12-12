"""Four small workflows. Only fictional fixtures and in-process mock responses."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from shared import acquisition, cli
from shared.contract import check_delivery, digest, read
from tools.distribute import SKILLS_DIR, install

PAIR = 'primer-blast'
REPORT = SKILLS_DIR/PAIR/'examples/north.html'
XML = SKILLS_DIR/'blastn/examples/observations-xml2.xml'
IMAGE = SKILLS_DIR/'gdv/examples/synthetic/tracks.svg'


class FourSteps(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.archive = self.work/'档案'
        self.history = self.archive/'来源与登记/获取记录.json'
        self.raw = self.archive/'原始资料'
        self.site = self.archive/'离线结果'
        for name in ('socket.socket.connect', 'socket.getaddrinfo', 'urllib.request.build_opener'):
            guard = patch(name, side_effect=AssertionError('unexpected external access'))
            guard.start()
            self.addCleanup(guard.stop)

    def acquire(self, skill, *flags, items=None, code=0):
        args = ['run.py','acquire','-o',str(self.archive),*flags]
        if items is not None:
            manifest = self.work/'request.json'
            manifest.write_text(json.dumps({'items':items}), encoding='utf-8')
            args.insert(2,str(manifest))
        stream = StringIO()
        with patch.object(sys,'argv',args), redirect_stdout(stream):
            self.assertEqual(cli.execute(SKILLS_DIR/skill), code)
        return json.loads(stream.getvalue())

    def make(self, skill, mode, source):
        command = [sys.executable,'-B',SKILLS_DIR/skill/'scripts/run.py',mode,source,'--json']
        plan = subprocess.run(command+['--plan'], capture_output=True,encoding='utf-8',check=True)
        self.assertTrue(json.loads(plan.stdout)['inputs'])
        self.assertFalse(self.site.exists())
        result = subprocess.run(command+['-o',self.site], capture_output=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,(result.stdout,result.stderr))
        return json.loads(result.stdout)

    def test_1_new_request_no_results(self):
        for module in (PAIR,'blastn','gdv'):
            plan = self.acquire(module,'--plan')
            self.assertEqual(len(plan['plan']),8)
            self.assertTrue(plan['approval_required'])
            self.assertEqual((plan['requests'],plan['handoffs']),(0,1))
            self.assertFalse(self.archive.exists())
        plan = self.acquire(PAIR,'--plan')
        job = self.acquire(PAIR,'--confirm',plan['confirmation'],code=2)['items'][0]
        self.assertFalse(self.raw.exists())
        self.assertEqual(job['status'],'handoff')
        history = self.history.read_bytes()
        self.assertEqual(self.acquire(PAIR,'--progress')['pending'],1)
        self.assertEqual(self.history.read_bytes(),history)
        extra = self.work/'extra.csv'
        extra.write_text('Example\n',encoding='utf-8')
        item = dict(module=PAIR,action='export',file=extra.name,resume=job['ticket'])
        identity = {'namespace':'example','subject':'object1'}
        self.acquire(PAIR,'--import-only',items=[dict(item,label=identity)],code=2)
        self.assertEqual(self.acquire(PAIR,'--progress')['items'][0]['status'],'attachment')
        with self.assertRaises(ValueError):
            self.acquire(PAIR,'--import-only',items=[dict(item,module='blastn')])
        shutil.copyfile(REPORT,self.work/REPORT.name)
        self.acquire(PAIR,'--import-only',items=[dict(item,file=REPORT.name)])
        self.assertEqual(read(self.raw/'links.json')['records'][-1]['subject'],'object1')
        self.assertEqual(self.acquire(PAIR,'--progress')['pending'],0)
        self.assertEqual(len(read(self.history)['records']),3)

    def test_2_existing_mock_and_interruption(self):
        item = dict(module='blastn',action='existing',id='FICTIONAL_PRIVATE_REF')
        with patch.object(acquisition,'_download',side_effect=OSError) as get:
            p = self.acquire('blastn','--plan',items=[item])
            get.assert_not_called()
            self.assertNotIn(item['id'],str(p))
            self.assertEqual(p['requests'],1)
            get.side_effect = KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                self.acquire('blastn','--confirm',p['confirmation'],items=[item])
            state = self.acquire('blastn','--progress')['items'][0]
            self.assertEqual(state['status'],'interrupted')
            with self.assertRaises(ValueError):
                self.acquire('blastn','--confirm',p['confirmation'],items=[item])
            get.side_effect = None
            get.return_value = 200,XML.read_bytes()
            retry = dict(item,resume=state['ticket'])
            code = self.acquire('blastn','--plan',items=[retry])['confirmation']
            self.acquire('blastn','--confirm',code,items=[retry])
            self.assertFalse(self.acquire('blastn','--plan',items=[item])['approval_required'])
            self.assertEqual(get.call_count,2)
        original = self.raw/read(self.history)['records'][0]['file']
        self.assertEqual(original.read_bytes(),XML.read_bytes())
        self.assertEqual(self.acquire('blastn','--progress')['pending'],0)
        original.write_bytes(b'changed')
        self.assertEqual(self.acquire('blastn','--progress')['items'][0]['status'],'changed')

    def test_3_local_only(self):
        source = self.work/'local.html'
        shutil.copyfile(REPORT,source)
        result = self.make(PAIR,'run',source)
        self.assertEqual(result['delivery']['pages'],1)
        self.assertFalse(self.history.exists())
        self.assertEqual(digest(source),digest(REPORT))
        data = read(self.site/'result-set.json')
        index = self.site/'index.html'
        index.write_text(index.read_text(encoding='utf-8')+'<a href="missing.pdf">x</a>',encoding='utf-8')
        check = self.site/'checks.json'
        info = read(check)
        info['files']['index.html'] = digest(index)
        check.write_text(json.dumps(info),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'缺少目标文件'):
            check_delivery(self.site,[(self.site,data)])

    def test_4_one_batch_then_offline_site(self):
        label = dict(namespace='demo',subject='Example-01')
        items = [dict(module=PAIR,action='existing',id='PRIVATE_JOB',label=label),
                 dict(module='blastn',action='existing',id='PRIVATE_RID',label=label),
                 dict(module='gdv',action='view',label=label)]
        plan = self.acquire(PAIR,'--plan',items=items)
        self.assertEqual((plan['requests'],plan['handoffs']),(1,2))
        with patch.object(acquisition,'_download',return_value=(200,XML.read_bytes())) as get:
            done = self.acquire(PAIR,'--confirm',plan['confirmation'],items=items,code=2)
            get.assert_called_once()
        self.assertEqual(done['pending'],2)
        imports = []
        for index, source in [(0,REPORT),(2,IMAGE)]:
            shutil.copyfile(source,self.work/source.name)
            imports.append(dict(module=items[index]['module'],action='export',
                                file=source.name,resume=done['items'][index]['ticket']))
        with self.assertRaises(ValueError):
            self.acquire('gdv','--import-only',items=[dict(imports[0],label={'subject':'different'})])
        self.acquire('gdv','--import-only',items=imports)
        self.assertEqual(self.acquire('blastn','--progress')['pending'],0)
        made = self.make(PAIR,'site',self.raw)
        self.assertEqual(made['delivery']['pages'],4)
        self.assertGreater(made['delivery']['links'],0)
        website = read(self.site/'site.json')
        self.assertEqual(website['counts'],{PAIR:1,'blastn':2,'gdv':1})
        self.assertEqual(len(website['subjects']),1)
        for path in self.site.rglob('*'):
            if path.is_file():
                for secret in ['PRIVATE_JOB','PRIVATE_RID',done['items'][0]['ticket'],plan['confirmation']]:
                    self.assertNotIn(secret.encode(),path.read_bytes(),path)

    def test_same_basename_distinct_objects_and_held_revision(self):
        items = []
        for subject, example in [('A',REPORT), ('B',REPORT.with_name('south.html'))]:
            dest = self.work/subject/'report.html'
            dest.parent.mkdir()
            shutil.copyfile(example,dest)
            items.append(dict(module=PAIR,action='export',file=f'{subject}/report.html',
                              label=dict(namespace='demo',subject=subject)))
        for _ in range(2):
            self.assertEqual(self.acquire(PAIR,'--import-only',items=items)['received'],2)
        rows = read(self.raw/'links.json')['records']
        self.assertEqual([r['subject'] for r in rows],['A','B'])
        self.assertEqual(len({r['file'] for r in rows}),2)
        self.assertEqual(self.make(PAIR,'site',self.raw)['delivery']['pages'],2)
        self.assertEqual(len(read(self.site/'site.json')['subjects']),2)
        # A later revision of the SECOND subject must not slip past the first one.
        (self.work/'B/report.html').write_bytes(REPORT.read_bytes()+b' ')
        self.acquire(PAIR,'--import-only',items=items[1:],code=2)
        self.assertFalse(read(self.raw/'links.json')['records'][-1]['selected'])
        for row in rows:
            self.assertEqual(digest(self.raw/row['file']),row['sha256'])
        built = subprocess.run([sys.executable,'-B',SKILLS_DIR/PAIR/'scripts/run.py','site',self.raw,
                                '-o',self.work/'new','--json'],capture_output=True,encoding='utf-8')
        self.assertEqual(built.returncode,2)
        self.assertIn('尚未选用',str(json.loads(built.stdout)['notes']))

    def test_continue_after_bad_export(self):
        for module, example in [(PAIR,REPORT),('blastn',XML),('gdv',IMAGE)]:
            with self.subTest(module=module):
                job = self.acquire(module,'--plan')
                ticket = self.acquire(module,'--confirm',job['confirmation'],code=2)['items'][0]['ticket']
                entry = dict(module=module,action='export',file=example.name,resume=ticket)
                p = self.work/example.name
                p.write_bytes(b'<broken/>')
                result = self.acquire(PAIR,'--import-only',items=[entry],code=2)
                self.assertEqual(result['items'][0]['validation'],'incomplete')
                before = self.history.read_bytes()
                progress = self.acquire(module,'--progress')
                self.assertEqual(progress['pending'],1)
                self.assertEqual(before,self.history.read_bytes())
                shutil.copyfile(example,p)
                done = self.acquire(PAIR,'--import-only',items=[entry])
                self.assertEqual(done['items'][0]['validation'],'ready')
                self.assertEqual(self.acquire(module,'--progress')['pending'],0)
                with self.assertRaises(ValueError):
                    self.acquire(PAIR,'--import-only',items=[entry])
                old, new = read(self.raw/'links.json')['records'][-2:]
                self.assertFalse(old['selected'])
                self.assertNotIn('selection_pending',old)
                self.assertEqual((self.raw/old['file']).read_bytes(),b'<broken/>')
                self.assertEqual(digest(self.raw/new['file']),digest(example))
        self.assertEqual(self.make(PAIR,'site',self.raw)['delivery']['pages'],4)

    def test_confirmed_version_switch_is_read_only_and_matches_site(self):
        label = dict(namespace='example',subject='same')
        jobs = [dict(module=PAIR,action='new',label=label)] * 2
        plan = self.acquire(PAIR,'--plan',items=jobs)
        results = self.acquire(PAIR,'--confirm',plan['confirmation'],items=jobs,code=2)
        for i, row in enumerate(results['items']):
            (self.work/'saved.html').write_bytes(REPORT.read_bytes() + b' ' * i)
            self.acquire(PAIR,'--import-only',items=[dict(module=PAIR,action='export',
                         resume=row['ticket'],file='saved.html')],code=2 if i else 0)
        progress = lambda: self.acquire('blastn','--progress')
        self.assertEqual(progress()['pending'],1)
        register = self.raw/'links.json'
        links = read(register)
        old, new = links['records']
        old['selected'], new['selected'] = False, True
        new.pop('selection_pending')
        register.write_text(json.dumps(links),encoding='utf-8')
        before = {p:p.read_bytes() for p in self.archive.rglob('*') if p.is_file()}
        state = progress()
        self.assertEqual([r['status'] for r in state['items']], ['archived','received'])
        self.assertEqual(state['pending'],0)
        self.assertEqual(before,{p:p.read_bytes() for p in self.archive.rglob('*') if p.is_file()})
        self.assertEqual(self.make(PAIR,'site',self.raw)['delivery']['pages'],1)
        data = read(next(self.site.rglob('result-set.json')))
        self.assertEqual([src['sha256'] for src in data['sources'].values()],[new['sha256']])
        self.assertEqual(self.history.read_bytes(),before[self.history])
        (self.raw/new['file']).write_bytes(b'changed')
        self.assertEqual(progress()['items'][1]['status'],'changed')

    def test_old_ticket_rechecked_without_editing_or_unlocking_good_files(self):
        from shared.archive import Archive
        code = self.acquire(PAIR,'--plan')['confirmation']
        ticket = self.acquire(PAIR,'--confirm',code,code=2)['items'][0]['ticket']
        # Simulate an rc.5 receipt, with no validation verdict.
        Archive(self.archive).save(PAIR,'early.html',b'<html>Incomplete</html>',
            source='local',origin='export',status='received',ticket=ticket,label={})
        before = self.history.read_bytes()
        self.assertEqual(self.acquire(PAIR,'--progress')['items'][0]['status'],'incomplete')
        self.assertEqual(before,self.history.read_bytes())
        shutil.copyfile(REPORT,self.work/'correct.html')
        entry = dict(module=PAIR,action='export',file='correct.html',resume=ticket)
        self.acquire('blastn','--import-only',items=[entry])
        self.assertEqual(self.make(PAIR,'site',self.raw)['delivery']['pages'],1)
        first,second = read(self.raw/'links.json')['records']
        self.assertFalse(first['selected'])
        self.assertEqual((self.raw/first['file']).read_bytes(),b'<html>Incomplete</html>')
        self.assertEqual(digest(self.raw/second['file']),digest(REPORT))
        with self.assertRaises(ValueError):
            self.acquire(PAIR,'--import-only',items=[entry])

    def test_gdv_fallback_checks_only_managed_interpreters(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skill = home/'project/.agents/skills/gdv'
            skill.mkdir(parents=True)
            (skill/'VERSION').write_text('2.0.0')
            exe = 'Scripts/python.exe' if sys.platform=='win32' else 'bin/python'
            for name in ('3-broken','2-usable','1-unused'):
                folder = home/'.local/share/own-skills'/name
                (folder/exe).parent.mkdir(parents=True)
                (folder/exe).touch()
                (folder/'pyvenv.cfg').touch()
            (home/'untrusted/bin').mkdir(parents=True)
            (home/'untrusted/bin/python').touch()
            with patch.object(Path,'home',return_value=home), patch.dict(sys.modules,{'PIL':None}), \
                    patch('shared.cli.subprocess.run') as probe:
                probe.side_effect = [subprocess.CompletedProcess([],1),subprocess.CompletedProcess([],0)]
                self.assertEqual(cli.runtime(skill),str(home/'.local/share/own-skills/2-usable'/exe))
                self.assertEqual(cli.runtime(skill.parent/PAIR),sys.executable)
                self.assertEqual(probe.call_count,2)
                self.assertEqual([Path(c.args[0][0]).parent.parent.name for c in probe.call_args_list],
                                 ['3-broken','2-usable'])
                self.assertTrue(all('-I' in c.args[0] for c in probe.call_args_list))

    def test_discovery_uses_interfaces_instead_of_release_numbers(self):
        versions = {PAIR: '1.0.0', 'blastn': '2.0.2', 'gdv': '4.5.0-rc.1'}
        peers = {name: install(self.work, name) for name in versions}
        for name, skill in peers.items():
            (skill/'VERSION').write_text(versions[name], encoding='utf-8')
        root = peers[PAIR]
        self.assertEqual(cli.providers(root), peers)
        scripts = peers['blastn']/'scripts'
        # Discovery must never run the neighbour, even when its API is valid.
        marker = self.work/'unexpected-import'
        provider = scripts/'provider.py'
        source = provider.read_text(encoding='utf-8')
        provider.write_text(source + f'\nPath({str(marker)!r}).touch()\n', encoding='utf-8')
        self.assertEqual(cli.providers(root), peers)
        self.assertFalse(marker.exists())
        for path, invalid in (
            (provider, source.replace('def check_export(path, label)', 'def check_export(path)')),
            (provider, 'not valid python'),
            (scripts/'shared/__init__.py', 'PROTOCOL = "9.0"'),
            (scripts/'shared/cli.py', 'def main(root): pass'),
            (peers['blastn']/'VERSION', '2.invalid'),
        ):
            with self.subTest(path=path.name):
                previous = path.read_bytes()
                path.write_text(invalid, encoding='utf-8')
                self.assertNotIn('blastn', cli.providers(root))
                path.write_bytes(previous)

    def test_versioned_receipt_rechecked_after_reader_renumbering(self):
        from shared.archive import Archive
        root = install(self.work,'blastn')
        (root/'VERSION').write_text('1.0.0',encoding='utf-8')
        archive = Archive(self.archive)
        data = XML.read_bytes().replace(b'<gaps>0', b'<gaps>1')
        receipt = archive.save('blastn', XML.name, data, source='local', origin='export',
            status='received', label={}, validation='ready', reader_version='2.0.2')
        before = self.history.read_bytes()
        result = acquisition.receipt_check(root, archive, receipt, {'module':'blastn'})
        self.assertEqual(result, 'partial')
        self.assertEqual(self.history.read_bytes(), before)
        self.assertEqual((self.raw/receipt['file']).read_bytes(), data)

    def test_old_ready_receipts_keep_their_ticket_after_review(self):
        from shared.archive import Archive
        for module,good,previous in (
            (PAIR,REPORT, REPORT.read_bytes().split(b'Forward primer  1')[0] +
                b'</pre></div></div></div></body></html>'),
            ('blastn',XML,XML.read_bytes().replace(b'<gaps>0', b'<gaps>1')),
        ):
            with self.subTest(module=module):
                plan = self.acquire(module,'--plan')
                item = self.acquire(module,'--confirm',plan['confirmation'],code=2)['items'][0]
                ticket = item['ticket']
                # 2.0.1 had no reader version on a ready receipt.
                receipt = Archive(self.archive).save(module, good.name, previous,
                    source='local',origin='export',status='received',ticket=ticket,
                    label={},validation='ready')
                snapshot = self.history.read_bytes()
                state = self.acquire(PAIR,'--progress')
                self.assertEqual(state['pending'],1)
                self.assertEqual(next(x['status'] for x in state['items'] if x['ticket']==ticket),'partial')
                self.assertEqual(snapshot,self.history.read_bytes())
                shutil.copyfile(good,self.work/good.name)
                replacement = dict(module=module,action='export',file=good.name,resume=ticket)
                result = self.acquire(PAIR,'--import-only',items=[replacement])
                self.assertEqual(result['items'][0]['validation'],'ready')
                self.assertEqual(self.acquire(PAIR,'--progress')['pending'],0)
                self.assertEqual((self.raw/receipt['file']).read_bytes(),previous)
                with self.assertRaises(ValueError):
                    self.acquire(PAIR,'--import-only',items=[replacement])
