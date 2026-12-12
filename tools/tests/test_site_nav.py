"""Test matrix deep links with invented display names. No browser or network."""
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

from shared.website import ASSETS, publish


class Buttons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.groups = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == 'button' and 'data-group' in data:
            self.groups.append(dict(group=data['data-group'], groupId=data['data-group-id'],
                                    datasetName=data['data-dataset-name']))


class MatrixLinks(unittest.TestCase):
    def test_single_module_without_matrix_opens_its_index(self):
        key = 'e'*24
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            record = dict(title='Demo', source_refs=['file'], subject_refs=[key], issues=[],
                          status='empty', summary={'hits':0})
            module = dict(collection_id='example', records=[record],
                          producer=dict(skill='blastn',version='example'),
                          subjects={key:dict(namespace='demo', id='object', label='Sample')},
                          sources={'file':dict(name='sample.xml',sha256='0'*64)})
            (root/'result-set.json').write_text(json.dumps(module),encoding='utf-8')
            publish(root,[(root,module)],[],None)
            html = (root/'index.html').read_text(encoding='utf-8')
            self.assertIn('<nav><a href="#blastn">',html)
            self.assertIn('href="#objects"',html)
            self.assertNotIn('href="#matrix"',html)

    def sample(self, projects):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sets = []
            for project, dataset in projects:
                folder = root / project
                folder.mkdir()
                record = dict(title='Demo', source_refs=['file'], subject_refs=[], issues=[],
                              status='empty', namespace=project,
                              summary=dict(assay='Example', organism='Example', dataset=dataset))
                module = dict(collection_id='collection-'+project, records=[record], subjects={},
                              producer=dict(skill='primer-blast', version='example'),
                              sources={'file':dict(name='demo.html',sha256='0'*64)})
                (folder/'result-set.json').write_text(json.dumps(module), encoding='utf-8')
                sets.append((folder,module))
            publish(root,sets,[],None)
            html = (root/'index.html').read_text(encoding='utf-8')
            self.assertIn("connect-src 'none'",html)
            self.assertNotIn('https://',html)
            parser = Buttons()
            parser.feed(html)
            routes = json.loads((root/'site.json').read_text(encoding='utf-8'))['matrix_groups']
            self.assertEqual([r['id'] for r in routes],[b['groupId'] for b in parser.groups])
            return routes, parser.groups

    def test_routes_are_unique_portable_and_stable_on_reorder(self):
        projects = [('one','同名'), ('two','同名'), ('three','甲 & A+/"#b'), ('four','')]
        routes, buttons = self.sample(projects)
        self.assertEqual([b['datasetName'] for b in buttons],[name for _,name in projects])
        self.assertEqual(len(set(r['id'] for r in routes)),4)
        for item in routes:
            url = urlsplit(item['href'])
            self.assertEqual((url.scheme,url.netloc,url.path,url.fragment),('','','index.html','matrix'))
            expected = {'dataset':[projects[2][1]]} if item['namespace']=='three' else {'group':[item['id']]}
            self.assertEqual(parse_qs(url.query),expected)
        self.assertEqual(routes,self.sample(reversed(projects))[0][::-1])

    @unittest.skipUnless(shutil.which('node'),'无 Node 时只校验生成的分区链接')
    def test_offline_selection_switch_refresh_and_return(self):
        _, groups = self.sample([('a','East'), ('b','双名'), ('c','双名'), ('d','West')])
        # Run the shipped, unmodified script against only the navigation DOM.
        script = r"""
const assert = require('node:assert/strict');
const fake = () => ({value:'',addEventListener(){},dataset:{},setAttribute(){},classList:{toggle(){}},
                     querySelectorAll(){return []},firstChild:{textContent:''}});
const buttons = JSON.parse(process.argv[1]).map(dataset=>Object.assign(fake(),{dataset}));
const panes = buttons.map(b=>Object.assign(fake(),{dataset:{dataset:b.dataset.group}}));
const tabs = ['matrix','objects','search'].map(id=>Object.assign(fake(),{id}));
const links = tabs.map(v=>Object.assign(fake(),{hash:'#'+v.id}));
const lists = {'.view':tabs,'nav a':links,'[data-group]':buttons,'.dataset':panes};
global.document={body:fake(),addEventListener(){},querySelector:()=>fake(),
                 querySelectorAll:key=>lists[key]||[],getElementById:id=>tabs.find(t=>id===t.id)};
const events={};
global.window={addEventListener:(event,f)=>events[event]=f};
global.location={hash:'#matrix',search:'?dataset=West'};
global.history={pushState:(_a,_b,key)=>{assert.match(key,/^#/); location.hash=key}};
require(process.argv[2]);
const active = () => panes.map(p=>!p.hidden);
assert.deepEqual(active(),[false,false,false,true]);
buttons[1].onclick();
const switched = location.hash;
assert.equal(switched,'#matrix/'+buttons[1].dataset.groupId);
events.hashchange();
assert.deepEqual(active(),[false,true,false,false]);
location.hash='#subjects'; events.hashchange(); assert.equal(tabs[1].hidden,false);
links[0].onclick({preventDefault(){}});
assert.equal(location.hash,switched);
events.hashchange(); assert.deepEqual(active(),[false,true,false,false]);
location.hash='#matrix'; location.search='?group='+buttons[2].dataset.groupId;
events.hashchange(); assert.deepEqual(active(),[false,false,true,false]);
for (const name of ['unknown','双名']) {
  location.search='?dataset='+encodeURIComponent(name); events.hashchange();
  assert.deepEqual(active(),[true,false,false,false]);
}
"""
        subprocess.run(['node','--jitless','-e',script,json.dumps(groups),str(ASSETS/'site.js')],
                       check=True, timeout=10)


if __name__ == '__main__':
    unittest.main()
