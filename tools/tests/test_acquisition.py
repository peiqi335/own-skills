"""Offline only. Replace the HTTP opener and fail on any unexpected socket access."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from shared import acquisition as acq
from tools.distribute import SKILLS_DIR


BLASTN = SKILLS_DIR / 'blastn'
EXAMPLE = BLASTN / 'examples/observations-xml2.xml'
REMOTE = dict(module='blastn', action='existing', id='DEMO_PRIVATE_ID')
PUBLIC = dict(module='gdv', action='public', id='GCF_000000000.1')
EXPORT = dict(module='primer-blast', action='export', file='saved.html')


def response(data, code=200, length=None):
    body = io.BytesIO(data)
    body.getcode = lambda: code
    body.headers = {'Content-Length': str(len(data) if length is None else length)}
    return body


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.skill = BLASTN
        self.request = self.base / 'request.json'
        self.export = self.base / EXPORT['file']
        self.export.write_bytes(b'<p>Fictional export</p>')
        self.out = self.base / 'private archive'
        self.history = self.out / '来源与登记' / '获取记录.json'
        self.links = self.out / '原始资料' / 'links.json'
        self.network = self.mock('urllib.request.build_opener').return_value.open
        self.network.side_effect = AssertionError('unplanned network request')
        self.mock('socket.socket.connect', side_effect=AssertionError('unexpected socket'))
        self.mock('socket.getaddrinfo', side_effect=AssertionError('unexpected DNS'))
        self.mock('shared.acquisition.time.sleep')

    def mock(self, path, **options):
        p = patch(path, **options)
        self.addCleanup(p.stop)
        return p.start()

    def invoke(self, *items, token=None, local=False):
        self.request.write_text(json.dumps({'items':items}), encoding='utf-8')
        args = SimpleNamespace(request=self.request, output=self.out, confirm=token, import_only=local)
        output = io.StringIO()
        with redirect_stdout(output):
            code = acq.run(args, self.skill)
        self.assertNotIn(REMOTE['id'], output.getvalue())
        return code, json.loads(output.getvalue())

    def execute(self, *items):
        code, plan = self.invoke(*items)
        self.assertEqual(code, 0)
        return self.invoke(*items, token=plan['confirmation'])

    def progress(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = acq.run(SimpleNamespace(request=None, output=self.out, progress=True), self.skill)
        self.assertEqual(code, 0)
        return json.loads(output.getvalue())

    def test_preflight_is_read_only_and_bound_to_scope(self):
        _, plan = self.invoke(REMOTE, EXPORT)
        self.assertEqual(plan['requests'], 1)
        token = plan['confirmation']
        with self.assertRaises(ValueError):
            self.invoke(REMOTE, EXPORT, local=True)
        with self.assertRaises(ValueError):
            self.invoke(dict(REMOTE, id='CHANGED'), EXPORT, token=token)
        with self.assertRaises(ValueError):
            self.invoke(REMOTE, PUBLIC, EXPORT, token=token)
        with patch('shared.acquisition.time.time', return_value=int(token[:10]) + 1801):
            with self.assertRaises(ValueError):
                self.invoke(REMOTE, EXPORT, token=token)
        self.export.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.invoke(REMOTE, EXPORT, token=token)
        self.network.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_disallow_credentials_arbitrary_urls_and_submissions(self):
        for item in [dict(REMOTE, url='https://example.invalid/'), dict(REMOTE, cookie='secret'),
                     dict(REMOTE, id='https://example.invalid/?foo=secret'),
                     dict(REMOTE, action='new'), dict(REMOTE, file='saved.html'),
                     dict(EXPORT, file='../saved.html'), dict(EXPORT, label={'token':'secret'})]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                self.invoke(item)
        self.network.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_handoff_cannot_submit_and_token_cannot_be_replayed(self):
        items = [dict(module='primer-blast', action='existing', id='DEMO_PRIVATE_ID'),
                 dict(module='gdv', action='view'), dict(module='primer-blast', action='new'),
                 dict(module='blastn', action='new')]
        _, plan = self.invoke(*items)
        self.assertEqual(plan['requests'], 0)
        code, done = self.invoke(*items, token=plan['confirmation'])
        self.assertEqual(code, 2)
        self.assertTrue(all(row['status'] == 'handoff' for row in done['items']))
        with self.assertRaises(ValueError):
            self.invoke(*items, token=plan['confirmation'])
        self.network.assert_not_called()
        self.assertFalse(self.links.exists())
        self.assertEqual(len(json.loads(self.history.read_bytes())['records']), len(items))

    def test_local_import_only_and_remote_failure_do_not_block_each_other(self):
        self.network.side_effect = OSError('fictional failure with private detail')
        code, done = self.execute(REMOTE, EXPORT)
        self.assertEqual(code, 2)
        self.assertEqual([i['status'] for i in done['items']], ['failed','received'])
        self.assertNotIn('private detail', str(done) + self.history.read_text(encoding='utf-8'))
        code, _ = self.invoke(EXPORT, local=True)
        self.assertEqual(code, 0)
        self.network.assert_called_once()
        rows = json.loads(self.links.read_bytes())['records']
        self.assertEqual(len(rows), 1)
        self.assertEqual((self.links.parent / rows[0]['file']).read_bytes(), self.export.read_bytes())

    def test_restricted_redirect_is_not_followed_and_stops_same_service(self):
        self.network.side_effect = HTTPError(acq.BLAST, 302, 'redirect',
                                             {'Location':'https://example.invalid/'}, io.BytesIO(b'blocked'))
        code, done = self.execute(REMOTE, dict(REMOTE, id='NEXT_PRIVATE_ID'), EXPORT)
        self.assertEqual(code, 2)
        self.assertEqual([i['status'] for i in done['items']], ['restricted','skipped','received'])
        self.network.assert_called_once()
        self.assertIsNone(acq._NoRedirect().redirect_request(None))

    def test_html_challenge_stops_gdv_only_even_with_http_success(self):
        challenge = b'<html><body><form>Please complete the CAPTCHA</form></body></html>'
        login = b"<html><form><input type='password'></form></html>"
        self.assertEqual(acq.classify('gdv', 200, login, PUBLIC['id']), 'restricted')
        denied = b"<!-- portal --> <html><title>Access Denied</title></html>"
        self.assertEqual(acq.classify('gdv', 200, denied, PUBLIC['id']), 'restricted')
        ordinary = json.dumps({'reports':[{'accession':PUBLIC['id'], 'note':'login, captcha'}]}).encode()
        self.assertEqual(acq.classify('gdv', 200, ordinary, PUBLIC['id']), 'received')
        xml = EXAMPLE.read_bytes().replace(b'Example A', b'Login required, captcha')
        self.assertEqual(acq.classify('blastn', 200, xml, REMOTE['id']), 'received')
        self.network.side_effect = [response(challenge), response(EXAMPLE.read_bytes())]
        code, done = self.execute(PUBLIC, dict(PUBLIC, id='GCA_000000000.2'), REMOTE, EXPORT)
        self.assertEqual(code, 2)
        self.assertEqual([i['status'] for i in done['items']],
                         ['restricted', 'skipped', 'received', 'received'])
        self.assertEqual(self.network.call_count, 2)
        self.assertTrue(self.network.call_args_list[1].args[0].full_url.startswith(acq.BLAST+'?'))

    def test_partial_download_legacy_recheck_and_offline_completion(self):
        complete = EXAMPLE.read_bytes()
        partial = complete.replace(b'<query-len>20</query-len>', b'', 1)
        self.assertNotEqual(partial, complete)
        self.network.side_effect = [response(partial)]
        code, done = self.execute(REMOTE)
        item = done['items'][0]
        self.assertEqual((code, item['validation'], done['pending']), (2, 'partial', 1))
        self.assertEqual(self.invoke(REMOTE)[1]['requests'], 1)

        # Simulate an archive from 2.0.0, which only recorded reception.
        history = json.loads(self.history.read_bytes())
        history['records'][0].pop('validation')
        self.history.write_text(json.dumps(history), encoding='utf-8')
        before = self.history.read_bytes(), self.links.read_bytes()
        progress = self.progress()
        self.assertEqual((progress['items'][0]['status'], progress['pending']), ('partial', 1))
        self.assertEqual(self.invoke(REMOTE)[1]['requests'], 1)
        self.assertEqual(before, (self.history.read_bytes(), self.links.read_bytes()))

        (self.base/'complete.xml').write_bytes(complete)
        export = dict(module='blastn', action='export', file='complete.xml', resume=item['ticket'])
        code, fixed = self.invoke(export, local=True)
        self.assertEqual((code, fixed['items'][0]['validation'], self.progress()['pending']), (0, 'ready', 0))
        old, new = json.loads(self.links.read_bytes())['records']
        self.assertFalse(old['selected'])
        self.assertTrue(new.get('selected', True))
        self.assertEqual((self.links.parent/old['file']).read_bytes(), partial)
        self.assertEqual((self.links.parent/new['file']).read_bytes(), complete)
        self.assertEqual(self.invoke(REMOTE)[1]['requests'], 0)
        with self.assertRaises(ValueError):
            self.invoke(export, local=True)
        self.network.assert_called_once()

    def test_cached_download_rechecks_file_digest(self):
        data = EXAMPLE.read_bytes()
        self.network.side_effect = [response(data)]
        code, done = self.execute(REMOTE)
        self.assertEqual(code, 0)
        self.assertEqual(done['items'][0]['status'], 'received')
        request = self.network.call_args.args[0]
        self.assertEqual(request.get_method(), 'GET')
        self.assertIsNone(request.data)
        self.assertNotIn(REMOTE['id'], self.links.read_text(encoding='utf-8'))
        row = json.loads(self.links.read_bytes())['records'][0]
        raw = self.links.parent / row['file']
        self.assertEqual(raw.read_bytes(), data)
        _, cached = self.invoke(REMOTE)
        self.assertEqual(cached['requests'], 0)
        _, result = self.invoke(REMOTE, token=cached['confirmation'])
        self.assertEqual(result['items'][0]['status'], 'cached')
        raw.write_bytes(b'corrupt copy')
        _, plan = self.invoke(REMOTE)
        self.assertEqual(plan['requests'], 1)
        self.network.assert_called_once()

    def test_unknown_restricted_expired_waiting_and_truncated_responses(self):
        for code, data, expected in [
                (200,b'<html>not a report</html>','unknown'), (200,b'<BlastXML2>','unknown'),
                (200,b'<html>captcha</html>','restricted'), (202,b'','waiting'),
                (410,b'','expired'), (403,b'','restricted'), (429,b'','restricted')]:
            with self.subTest(code=code, data=data):
                self.assertEqual(acq.classify('blastn', code, data, REMOTE['id']), expected)
        self.network.side_effect = [response(EXAMPLE.read_bytes(), length=90000)]
        code, done = self.execute(REMOTE)
        self.assertEqual(code, 2)
        self.assertEqual(done['items'][0]['status'], 'failed')
        self.network.assert_called_once()
        self.assertFalse(self.links.exists())

    def test_public_data_must_match_requested_version(self):
        for ident, status in [(PUBLIC['id'],'received'), ('other','unknown')]:
            body = json.dumps({'reports':[{'accession':ident}]}).encode()
            self.assertEqual(acq.classify('gdv', 200, body, PUBLIC['id']), status)
        self.network.side_effect = [response(b'{"reports":[]}')]
        code, done = self.execute(PUBLIC)
        self.assertEqual(code, 2)
        self.assertEqual(done['items'][0]['status'], 'unknown')
        row = json.loads(self.links.read_bytes())['records'][0]
        self.assertFalse(row['selected'])
        self.assertEqual((self.links.parent / row['file']).read_bytes(), b'{"reports":[]}')

    def test_xml_envelope_alone_cannot_establish_success(self):
        for data in (b'<BlastXML2/>', b'<BlastOutput/>', b'<BlastOutput2><error/></BlastOutput2>'):
            with self.subTest(data=data):
                self.assertNotEqual(acq.classify('blastn', 200, data, REMOTE['id']), 'received')
