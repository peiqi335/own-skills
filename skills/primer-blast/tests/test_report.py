"""Small synthetic checks for fidelity, weak evidence, and exports. No requests."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE/'scripts'))
from primer_reader import read_html, saved_link
import provider


class SavedReport(unittest.TestCase):
    def test_status_comes_from_visible_result_blocks_only(self):
        claim = '<h3>No target templates were found</h3>'
        field = '<dl><dt>Specificity of primers</dt><dd>No target templates were found</dd></dl>'
        for body in ['', '<p>Help example: "No target templates were found".</p>',
                     '<p hidden>No target templates were found</p>',
                     '<script>Invalid job</script>', '<nav>'+claim+'</nav>',
                     '<aside>'+field+'</aside>', '<div class="helpbox">'+claim+'</div>',
                     '<section id="help-panel">'+field+'</section>',
                     '<div class="example">'+field+'</div>', '<blockquote>'+claim+'</blockquote>',
                     '<p>Instructions: please wait, an error will be reported</p>',
                     '<div role="status">Example: No target templates were found</div>',
                     '<h3><span hidden>No target templates were found</span></h3>',
                     '<dl><dt>Specificity of primers</dt><dd>No target templates were found']:
            with self.subTest(body=body):
                result = read_html(body.encode(), {})
                self.assertEqual(result['status'], 'unknown')
                self.assertFalse(result['fallback'])
        for attr in ('hidden', 'class="hidden"', 'aria-hidden="true"', 'style="DISPLAY: none !important"',
                     'style="color:red; visibility: hidden;"'):
            fragment = f'<section {attr}><div>{claim}{field}<p>Invalid job</p></div></section>'
            self.assertEqual(read_html(fragment.encode(), {})['status'], 'unknown')
            self.assertEqual(read_html(provider.demo()[0].read_bytes()+fragment.encode(), {})['status'], 'results')
        for body, status in [(field, 'empty'), (claim, 'empty'), ('<p>Please wait</p>', 'waiting'),
                             ('<div>Please wait...</div>', 'waiting'),
                             ('<div role="alert">Invalid job</div>', 'error'),
                             ('<p class="msg">No target templates were found</p>', 'empty')]:
            self.assertEqual(read_html(body.encode(), {})['status'], status)

    def test_form_and_collapsed_parameters_are_not_status_text(self):
        markup = (b'<form hidden><input type="hidden" name="PRIMER_PRODUCT_MAX" value="42">'
                  b'<p>Invalid job</p></form><div class="helpbox"><table id="params">'
                  b'<tr><td>Note</td><td>No target templates were found</td></tr>'
                  b'</table></div><div class="ncbi-live-bar"><p>Please wait</p>'
                  b'<a href="https://www.ncbi.nlm.nih.gov/tools/primer-blast/primertool.cgi?job_key=test">History</a></div>')
        item = read_html(markup, {})
        self.assertEqual(item['status'], 'unknown')
        self.assertEqual(item['echoed']['PRIMER_PRODUCT_MAX'], {'42'})
        self.assertEqual(item['params'], [['Note','No target templates were found']])
        self.assertIn('history',item['manual'])

    def test_official_structure_and_empty(self):
        yes, no = [read_html(p.read_bytes(), {}) for p in provider.demo()]
        self.assertEqual([yes['status'], no['status']], ['results','empty'])
        self.assertEqual(yes['info']['lengths'],[96])
        self.assertEqual(yes['info']['assay'],'Example 07')
        self.assertEqual(yes['info']['organism'],'Example North')
        self.assertEqual(no['info']['database'],'Demo archive')
        self.assertEqual(no['params'][1],['Entrez query',''])
        self.assertEqual(no['pairs'][0]['groups'],[])
        self.assertFalse(yes['notes'] or no['notes'])

    def test_distinct_pairs_are_not_one_assay_or_repeated_products(self):
        source = provider.demo()[0].read_text('utf-8')
        pair = source[source.index('<div class="prPairInfo">'):source.index('</body>')]
        second = (pair.replace('Primer pair 1','Primer pair 2').replace('= 96','= 111')
                  .replace('Template        105','Template        120').replace('  89','  104')
                  .replace('XXXXX','PPPPP').replace('YYYYY','QQQQQ'))
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder/'two.html'
            path.write_text(source.replace('</body>',second+'</body>'),encoding='utf-8')
            self.assertEqual(provider.check_export(path,{}),'ready')
            rec, = provider.build([path],folder,SimpleNamespace(labels={}))
            info = rec['summary']
            self.assertTrue(info['unassigned'])
            self.assertFalse(info.get('partial'))
            self.assertEqual(info['lengths'],[])
            self.assertEqual(info['pairs'],[dict(title='Primer pair 1',lengths=[96]),
                                            dict(title='Primer pair 2',lengths=[111])])
            self.assertIn('逐对',str(rec['issues']))
            text = (folder/rec['entry']).read_text(encoding='utf-8')
            self.assertLess(text.index('length = 96'),text.index('Primer pair 2'))
            self.assertLess(text.index('Primer pair 2'),text.index('length = 111'))
            # One pair can instead have two fully readable blocks on the same template.
            block = pair[pair.index('<pre>'):pair.index('</pre>')+6]
            path.write_text(source.replace(block,block+'\n'+block),encoding='utf-8')
            self.assertEqual(provider.check_export(path,{}),'ready')
            info = read_html(path.read_bytes(),{})['info']
            self.assertEqual(info['lengths'],[96,96])
            self.assertNotIn('unassigned',info)

    def test_explicit_no_primers_is_not_an_empty_product_report(self):
        field = b'<dl><dt>Specificity of primers</dt><dd>No primers were found.</dd></dl>'
        title = b'<h3>No primers were found</h3>'
        saved = (b'<table id="statInfo"><tr><th>Organism</th><td>Example</td></tr></table>'
                 b'<div class="resBox">'+title+b'</div>')
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            paths = []
            for i,src in enumerate((field, title, saved)):
                path = folder/f'{i}.html'
                path.write_bytes(src)
                self.assertEqual(provider.check_export(path,{}),'partial')
                paths.append(path)
            records = provider.build(paths,folder,SimpleNamespace(labels={}))
            for rec in records:
                self.assertEqual(rec['status'],'unknown')
                self.assertTrue(rec['summary']['no_primers'])
                self.assertFalse(rec['summary']['lengths'])
                text = (folder/rec['entry']).read_text(encoding='utf-8')
                self.assertIn('No primers were found',text)
                self.assertNotIn('未报告产物',text)
            self.assertEqual(records[-1]['summary']['result_source'],'saved_summary')
        self.assertNotIn('no_primers', read_html(b'<aside>'+title+b'</aside>',{})['info'])
        self.assertEqual(read_html(provider.demo()[1].read_bytes(),{})['status'],'empty')

    def test_readable_length_does_not_complete_partial_details(self):
        source = provider.demo()[0].read_text('utf-8')
        attributes = source[source.index('<table>'):source.index('</table>',source.index('<table>'))+8]
        alignment = source[source.index('<pre>'):source.index('</pre>')+6]
        stub = '<pre>product length = 96</pre>'
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'report.html'
            for text, expected in [(source.replace(attributes,''),[96]),
                                   (source.replace('<td>0.00</td></tr>','</tr>',1),[96]),
                                   (source.replace(alignment,stub),[96]),
                                   (source.replace(attributes,'').replace(alignment,stub),[96]),
                                   (source.replace(alignment,alignment+'\n'+stub),[96,96])]:
                path.write_text(text,encoding='utf-8')
                self.assertEqual(provider.check_export(path,{}),'partial')
                entry = read_html(path.read_bytes(),{})
                self.assertEqual(entry['info']['lengths'],expected)
                self.assertTrue(entry['info']['partial'] and entry['info']['unassigned'])
                self.assertIn('补交',str(entry['notes']))
            path.write_text(source,encoding='utf-8')
            self.assertEqual(provider.check_export(path,{}),'ready')

    def test_ambiguity_and_stale_blocks(self):
        source = provider.demo()[0].read_text('utf-8')
        for msg,expected in [('Please wait','waiting'), ('Invalid job','error'),
                             ('No target templates were found','unknown')]:
            row = read_html((source+'<p>'+msg+'</p>').encode(),{'assay':'Changed'})
            self.assertEqual(row['status'],expected)
            self.assertEqual(row['info']['lengths'],[])
            self.assertTrue(row['info']['identity_conflict'])
        self.assertEqual(read_html(source.split('</pre>')[0].encode(),{})['status'],'unknown')
        corrupt = b'<p>No target templates were found</p><table id="statInfo"></table>'
        self.assertEqual(read_html(corrupt,{})['status'],'unknown')

    def test_repeated_lengths_all_kept(self):
        sample = b'<div class="prPairDtl">&gt;SYN_ 1<pre>product length = 90\n</pre>' \
                 b'&gt;SYN_ 2<pre>product length = 90\n</pre></div>'
        data = read_html(sample,{})
        self.assertEqual(data['info']['lengths'], [90,90])
        self.assertNotIn('assay',data['info'])
        self.assertEqual(data['pairs'][0]['groups'][0][1][1][1], 'product length = 90\n')
        stray = sample + b'<p>another template</p><pre>product length = 90</pre>'
        self.assertEqual(read_html(stray, {})['status'], 'unknown')
        sibling = (b'<div class="prPairDtl">&gt;<a>TEST_1.1</a> illustration'
                   b'<pre>product length = 84</pre>\n <pre>product length = 37</pre></div>')
        self.assertEqual(read_html(sibling, {})['info']['lengths'],[84,37])
        for gap in (b'unknown record', b'</div><div class="prPairDtl">', b'&gt; '):
            changed = sibling.replace(b'\n ',gap)
            self.assertEqual(read_html(changed, {})['status'],'unknown')

    def test_saved_result_is_distinct_from_original_response(self):
        summary = (b'<div class="resBox"><h2>Search Summary</h2><table id="statInfo">'
                   b'<tr><th>Organism</th><td>Example</td></tr></table></div>')
        result = b'<div class="resBox"><h3>No target templates were found</h3></div>'
        label = dict(provenance='reconstructed_display_no_raw_response',assay='Demo',organism='Example')
        row = read_html(summary+result, label)
        self.assertEqual(row['status'],'empty')
        self.assertEqual(row['info']['result_source'], 'saved_summary')
        self.assertTrue(row['annotations'])
        self.assertFalse(row['notes'])
        for text, expected in [(summary, 'unknown'), (summary+result[:-6], 'unknown'),
                               (summary+b'<section hidden>'+result+b'</section>', 'unknown'),
                               (summary+result+b'<p>Please wait</p>', 'waiting'),
                               (summary+result+b'<p>Invalid job</p>', 'error'),
                               (summary+result+b'<pre>product length = 86</pre>', 'unknown')]:
            self.assertEqual(read_html(text, label)['status'],expected)

    def test_parameter_conflicts_keep_both_values(self):
        fields = {'registered':{'PRIMER_PRODUCT_MAX':'41'}}
        html = b'<input name="PRIMER_PRODUCT_MAX" value="42">'
        row = read_html(html,fields)
        self.assertTrue(row['info']['conflict'])
        self.assertFalse(row['info']['identity_conflict'])
        self.assertEqual(row['echoed']['PRIMER_PRODUCT_MAX'],{'42'})
        self.assertEqual(row['registered']['PRIMER_PRODUCT_MAX'],'41')

    def test_inert_downloads(self):
        with TemporaryDirectory() as root:
            root = Path(root)
            path = root/'single.html'
            path.write_bytes(provider.demo()[0].read_bytes().replace(b'XXXXX-XXXXX-XXXXX',b'=TEXT')+
                 b'<input name="MYNCBI_USER" value="account-value"><script>private()</script>'
                 b'<div class="hidden reanlz"><p>invalid job</p></div>'
                 b'<img src="https://invalid.test/img"><a href="https://invalid.test">test</a>')
            folder = root/'site'
            folder.mkdir()
            rec, = provider.build([path], folder, SimpleNamespace(labels={}))
            text = (folder/rec['entry']).read_text('utf-8')
            self.assertEqual(rec['status'],'results')
            self.assertIn('<pre><span></span>\n\nproduct length = 96', text)
            self.assertNotIn('invalid.test', text)
            self.assertNotIn('account-value', text)
            self.assertNotIn('private()',text)
            self.assertNotIn('<form',text)
            self.assertIn("'=TEXT",(folder/'downloads/r1.csv').read_text('utf-8-sig'))
            self.assertIn('=TEXT',(folder/'downloads/r1.txt').read_text('utf-8'))
            self.assertEqual(len(list((folder/'downloads').iterdir())),3)

    def test_link_whitelist(self):
        base = 'https://www.ncbi.nlm.nih.gov/tools/primer-blast/primertool.cgi'
        address = base+'?PRIMER_LEFT_INPUT=XXX&PRIMER_RIGHT_INPUT=YYY'
        self.assertEqual(saved_link(address),'form')
        edit = address.replace('primertool.cgi','index.cgi')+'&PRIMER_MISPRIMING_LIBRARY='
        self.assertEqual(saved_link(edit),'form')
        self.assertIsNone(saved_link(edit+'&MYNCBI_USER=blocked'))
        self.assertEqual(saved_link(address+'&CMD=Put'),'rerun')
        self.assertEqual(saved_link(base+'?job_key=illustration'),'history')
        for unsafe in [address+'&CMD=Other',address+'&MYNCBI_USER=foo',
                       address.replace('.gov/','.gov.invalid/'),'javascript:alert(1)']:
            self.assertIsNone(saved_link(unsafe))
