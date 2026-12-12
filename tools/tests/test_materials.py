"""Representative local workflows. No public service or original study files."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from shared.contract import digest
from shared.intake import inspect
from tools.distribute import SKILLS_DIR

PAGE=SKILLS_DIR/'primer-blast/examples/north.html'
XML=SKILLS_DIR/'blastn/examples/observations-xml2.xml'


class Materials(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.folder=self.base/'资料'
        self.folder.mkdir()

    def invoke(self,*args,rc=0):
        result=subprocess.run([sys.executable,'-B',SKILLS_DIR/'blastn/scripts/run.py',*args,'--json'],
                              capture_output=True,text=True,encoding='utf-8',timeout=30)
        self.assertEqual(result.returncode,rc,(result.stdout,result.stderr))
        return json.loads(result.stdout)

    def test_explicit_versions(self):
        f=self.folder
        for name in ('old.json','new.json'):
            (f/name).write_text('{"official_svg":"archive.svg","locus_id":"demo"}')
        shutil.copyfile(XML,f/'item.xml2')
        plan=self.invoke('site',f,'--plan')
        self.assertEqual(plan['inputs'],{'blastn':1})
        self.assertEqual(plan['selection']['expected'],{'blastn':2})
        self.assertTrue(plan['notes'])
        rows=[dict(module='gdv',file=name,subject='demo',selected=name=='new.json',
                   sha256=digest(f/name)) for name in ['old.json','new.json']]
        (f/'links.json').write_text(json.dumps(dict(kind='research-materials',version=1,records=rows)))
        groups,_,_,notes=inspect([f])
        self.assertFalse(notes)
        self.assertEqual(groups['gdv'],[f/'new.json'])
        (f/'new.json').write_text('{}')
        groups,_,_,notes=inspect([f])
        self.assertNotIn('gdv',groups)
        self.assertTrue(notes)

    def test_import_offline_build_and_move(self):
        f=self.folder
        for src in (PAGE,XML):
            shutil.copyfile(src,f/src.name)
        links=[dict(module=k,action='export',file=s.name,label={'namespace':'test','subject':'A'})
               for k,s in [('primer-blast',PAGE),('blastn',XML)]]
        request=f/'request.json'
        request.write_text(json.dumps(dict(items=links)))
        dest=self.base/'my files'
        self.invoke('acquire',request,'-o',dest,'--import-only')
        site=dest/'离线结果'
        self.invoke('site',dest/'原始资料','-o',site)
        self.assertTrue((dest/'index.html').exists())
        site=site.rename(self.base/'moved')
        report=json.loads((site/'checks.json').read_bytes())
        self.assertEqual(report['coverage']['pages'],{'primer-blast':1,'blastn':2})
        self.assertEqual(report['coverage']['subjects'],1)
        self.assertFalse(list(site.rglob('获取记录.json')))
        self.assertFalse(list(site.rglob('links.json')))
        self.assertEqual(report['visual'],'pending')

    def test_automatic_registration_only_on_build(self):
        f=self.folder
        shutil.copyfile(PAGE,f/'a.html')
        shutil.copyfile(XML,f/'b.xml')
        self.invoke('site',f,'--plan')
        self.assertFalse((f/'links.json').exists())
        self.invoke('site',f,'-o',self.base/'first')
        first=json.loads((f/'links.json').read_bytes())
        self.assertEqual(len(first['records']),2)
        self.assertTrue(all('subject' not in r for r in first['records']))
        shutil.copyfile(PAGE,f/'added.html')
        self.invoke('site',f,'-o',self.base/'second')
        rows=json.loads((f/'links.json').read_bytes())['records']
        self.assertEqual(rows[:2],first['records'])
        self.assertEqual(rows[-1]['file'],'added.html')

    def test_added_image_requires_explicit_scope_then_joins_register(self):
        f=self.folder
        folder=f/'gdv'
        folder.mkdir()
        image=folder/'added.svg'
        shutil.copyfile(SKILLS_DIR/'gdv/examples/synthetic/tracks.svg',image)
        shutil.copyfile(image,folder/'old.svg')
        shutil.copyfile(XML,f/'report.xml')
        rows=[dict(module='blastn',file='report.xml'),
              dict(module='gdv',file='gdv/old.svg',selected=False)]
        register=f/'links.json'
        register.write_text(json.dumps(dict(kind='research-materials',version=1,records=rows)))
        before=register.read_bytes()
        first=self.invoke('site',f,'--plan')
        self.assertEqual(first['inputs'],{'blastn':1})
        self.assertEqual(len(first['notes']),1)
        self.assertIn('added.svg',first['notes'][0])
        chosen=self.invoke('site',f,image,'--plan')
        self.assertEqual(chosen['inputs'],{'blastn':1,'gdv':1})
        self.assertFalse(chosen['notes'])
        self.assertEqual(register.read_bytes(),before)
        made=self.invoke('site',f,image,'-o',self.base/'site')
        self.assertEqual(made['delivery']['pages'],3)
        updated=json.loads(register.read_bytes())['records']
        self.assertEqual(updated[:-1],rows)
        self.assertEqual(updated[-1],dict(module='gdv',file='gdv/added.svg',sha256=digest(image)))
        # An image used by a strict input stays an attachment, not a second standalone picture.
        shutil.copytree(SKILLS_DIR/'gdv/examples/synthetic',folder/'strict')
        plan=self.invoke('site',f,'--plan')
        self.assertEqual(plan['inputs'],{'blastn':1,'gdv':2})
        self.assertFalse(plan['notes'])

    def test_reassemble_standalone_directory_preserves_site_notes(self):
        site=self.base/'single'
        extra=self.folder/'extra.zip'
        extra.write_bytes(b'fictional')
        original=self.invoke('run',XML,extra,'-o',site,rc=2)
        self.assertEqual(len(original['notes']),1)
        note='原站提示 · '+original['notes'][0]
        merged=self.base/'merged'
        first=self.invoke('assemble',site,'-o',merged,rc=2)
        self.assertEqual(first['notes'],[note])
        again=self.invoke('site',merged,site,'-o',self.base/'again',rc=2)
        self.assertEqual(again['notes'],[note])
        self.assertEqual(again['records'],2)
        self.assertNotIn('extra.zip',(merged/'index.html').read_text(encoding='utf-8'))
        self.assertEqual((merged/'整理说明.txt').read_text(encoding='utf-8').count(note),1)
        (site/'site.json').write_text('{broken')
        broken=self.invoke('assemble',site,'--plan')
        self.assertEqual(broken['result_sets'],0)
        self.assertIn('无法读取站点',str(broken['notes']))
        module=self.invoke('assemble',site/'result-set.json','--plan')
        self.assertEqual(module['result_sets'],1)
        self.assertFalse(module['notes'])
        (site/'site.json').unlink()
        self.assertEqual(self.invoke('assemble',site,'--plan'),module)
