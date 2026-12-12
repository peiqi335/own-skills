from pathlib import Path
import json
import subprocess
import tempfile
import sys
import unittest


class SideLabel(unittest.TestCase):
    def test_bottom_and_left(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp).resolve()
            table=folder/'label.csv'
            table.write_text('排号,孔号,登记名,pixel_x,pixel_y\n组甲,061,Left,70,199\n',encoding='utf-8')
            for side in ('left','bottom','right','top'):
                subprocess.run([sys.executable,root/'scripts/run.py','run',root/'examples/synthetic-input.png',
                                '--records',table,'--output',folder/side,'--label-side',side],check=True)
                audit=json.loads((folder/side/'annotation-manifest.json').read_text('utf-8'))
                label=audit['sample_mapping'][0]
                self.assertEqual((label['well'],label['display_label']),('061','Left'))
                x,y=audit['layout']['origin']
                l,t,r,b=label['label_box']
                self.assertTrue(dict(left=r<70+x,bottom=t>199+y,right=l>70+x,top=b<199+y)[side])

    def test_unknown_display_is_not_duplicated(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        from gel_layout import caption
        self.assertEqual(caption(dict(kind='unrecorded',display_label='未登记'),True),'未登记')
        self.assertEqual(caption(dict(kind='pending',sample_id='转录编号'),False),'待核 转录编号')
