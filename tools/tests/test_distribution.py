"""Exercise precisely what a single-skill installation contains."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools import distribute
from tools.distribute import ROOT, SKILLS_DIR, SITE_SKILLS, SKILLS, freeze, inputs, install, package, status, version_for


class Distribution(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='独立 安装 ')
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()

    def test_public_archives(self):
        folder = package(self.base / 'a', SKILLS)
        again = package(self.base / 'b', SKILLS)
        self.assertEqual((folder / 'SHA256SUMS').read_bytes(), (again / 'SHA256SUMS').read_bytes())
        for name in SKILLS:
            with self.subTest(skill=name):
                data = inputs(name)
                version = version_for(name)
                self.assertEqual(data['VERSION'].decode().strip(), version)
                archive = folder / f'{name}-{version}.skill'
                self.assertIn(hashlib.sha256(archive.read_bytes()).hexdigest(),
                              (folder / 'SHA256SUMS').read_text(encoding='utf-8'))
                with zipfile.ZipFile(archive) as z:
                    self.assertEqual({name + '/' + k: v for k, v in data.items()},
                                     {n: z.read(n) for n in z.namelist()})
                for rel, raw in data.items():
                    self.assertNotRegex(rel, '(^|/)(maintenance|personal|local|private|tests|cat1-standard|fetch_and_prepare.py)(/|$)')
                    if rel.endswith(('.md', '.py', '.json', '.yaml')):
                        text = raw.decode('utf-8')
                        self.assertNotRegex(text, r'(?<![\w.-])/(?:home|Users)/[^/\s]+/|/tmp/opencode/')
                    if rel.endswith('.md') and not rel.startswith('assets/'):
                        # test_seasonal verifies the actual output names of this builder.
                        generated = set()
                        if (name, rel) == ('figure-production', 'examples/seasonal/README.md'):
                            self.assertIn('examples/seasonal/build.py', data)
                            generated = {f'results/Seasonal.{ext}' for ext in ('svg', 'png', 'pdf', 'tiff')}
                        for target in re.findall(r'\]\(([^)]+)\)', text):
                            target = unquote(target.split('#')[0])
                            if not target or '://' in target:
                                continue
                            if target in generated:
                                generated.remove(target)
                                continue
                            file = (SKILLS_DIR / name / Path(rel).parent / target).resolve()
                            self.assertIn(file.relative_to(SKILLS_DIR / name).as_posix(), data, rel)
                        self.assertFalse(generated, f"Missing output links in {rel}: {generated}")

    def test_shared_assets_and_independent_versions(self):
        expected = {'__init__.py', 'acquisition.py', 'archive.py', 'cli.py', 'contract.py', 'intake.py', 'svg.py', 'website.py',
                    'assets/site.js', 'assets/site.css', 'INTERFACE.md'}
        for name in SKILLS:
            with self.subTest(skill=name):
                data = inputs(name)
                version = (SKILLS_DIR/name/'VERSION').read_text(encoding='utf-8').strip()
                self.assertEqual(status(self.base, name)['available'], version)
                install(self.base, name, expected=version)
                self.assertEqual(status(self.base, name)['differences'], [])
                self.assertEqual(status(self.base, name)['installed'], version)
                shared = {k.removeprefix('scripts/shared/'):v for k,v in data.items()
                          if k.startswith('scripts/shared/')}
                if name not in SITE_SKILLS:
                    self.assertFalse(shared)
                    continue
                self.assertEqual(set(shared), expected)
                for key, value in shared.items():
                    if value != (ROOT/'shared'/key).read_bytes():
                        self.assertEqual(value, (ROOT/'shared/history'/hashlib.sha256(value).hexdigest()).read_bytes())

    def test_selected_release(self):
        args = [sys.executable, '-B', ROOT/'tools/distribute.py']
        versions = subprocess.check_output([*args, '--version'], encoding='utf-8')
        self.assertEqual(dict(line.split() for line in versions.splitlines()),
                         {n: version_for(n) for n in SKILLS})
        name = 'blastn'
        query = subprocess.check_output([*args, 'version', name], encoding='utf-8')
        self.assertEqual(query.strip(), version_for(name))
        folder = self.base/'single'
        build = [*args, 'package', '--output', folder]
        for options in ([], ['--skill', name, '--skill', 'gdv']):
            self.assertNotEqual(subprocess.run(build+options, capture_output=True).returncode, 0)
            self.assertFalse(folder.exists())
        subprocess.run([*build, '--skill', name], check=True, capture_output=True)
        self.assertEqual({p.name for p in folder.iterdir()},
                         {f'{name}-{version_for(name)}.skill', 'SHA256SUMS'})
        self.assertEqual(len((folder/'SHA256SUMS').read_text().splitlines()), 1)

    def test_independent_bumps_and_release_lock(self):
        repo = self.base/'checkout'
        for directory in ('skills', 'shared'):
            shutil.copytree(ROOT/directory, repo/directory,
                            ignore=shutil.ignore_patterns('releases', 'history', 'tests', '__pycache__'))
        (repo/'tools').mkdir()
        for path in ('LICENSE', 'tools/public-files.txt'):
            shutil.copyfile(ROOT/path, repo/path)
        with patch.multiple(distribute, ROOT=repo, SKILLS_DIR=repo/'skills'):
            baseline = {name: inputs(name) for name in SKILLS}
            for name in SKILLS:
                with self.subTest(skill=name):
                    version = repo/'skills'/name/'VERSION'
                    original = version.read_bytes()
                    version.write_bytes(b'99.99.99-test.1\n')
                    try:
                        self.assertEqual(inputs(name)['VERSION'], version.read_bytes())
                        for other in SKILLS:
                            if other != name:
                                self.assertEqual(inputs(other), baseline[other])
                    finally:
                        version.write_bytes(original)
            name = 'blastn'
            version = version_for(name)
            output = freeze(name)
            self.assertEqual(output, repo/'dist/releases'/name/version)
            record = repo/'skills'/name/'releases'/f'{version}.json'
            saved = record.read_bytes()
            bundle = output/f'{name}-{version}.skill'
            self.assertEqual(json.loads(saved)['package_sha256'], hashlib.sha256(bundle.read_bytes()).hexdigest())
            again = package(self.base/'rebuild', [name])
            self.assertEqual(bundle.read_bytes(), (again/bundle.name).read_bytes())
            output.rename(self.base/'outside')
            with self.assertRaises(FileExistsError):
                freeze(name)
            install(self.base, name)
            (repo/'shared/cli.py').write_bytes(b'# Changed shared code')
            self.assertIn('scripts/shared/cli.py', status(self.base, name)['differences'])
            with self.assertRaisesRegex(ValueError, '定档清单不符'):
                package(self.base/'conflict', [name])
            with self.assertRaisesRegex(ValueError, '定档清单不符'):
                install(self.base, name, upgrade=True)
            self.assertFalse((self.base/'conflict').exists())
            self.assertEqual(record.read_bytes(), saved)
            old = baseline[name]['scripts/shared/cli.py']
            history = repo/'shared/history'/hashlib.sha256(old).hexdigest()
            history.parent.mkdir(exist_ok=True)
            history.write_bytes(old)
            self.assertEqual(inputs(name), baseline[name])
            self.assertEqual((package(self.base/'pinned', [name])/bundle.name).read_bytes(),
                             (again/bundle.name).read_bytes())
            (repo/'skills'/name/'VERSION').write_bytes(b'99.99.99-test.2\n')
            self.assertEqual(inputs(name)['scripts/shared/cli.py'], b'# Changed shared code')
            self.assertTrue(freeze(name).is_dir())
            self.assertEqual(record.read_bytes(), saved)

    def test_install_existing_directory_untouched(self):
        dest = install(self.base, 'paper2ppt')
        (dest / 'SKILL.md').write_bytes(b'my changes')
        with self.assertRaises(FileExistsError):
            install(self.base, 'paper2ppt')
        self.assertEqual((dest / 'SKILL.md').read_bytes(), b'my changes')

    def test_only_installed_files(self):
        for name in SKILLS:
            with self.subTest(skill=name):
                work = self.base / name
                work.mkdir()
                skill = install(work, name)
                def run(script, *args):
                    completed = subprocess.run([sys.executable, '-X', 'utf8', '-B', skill / script, *args],
                                               cwd=work, capture_output=True, encoding='utf-8')
                    self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
                    return completed.stdout
                if name in SITE_SKILLS:
                    info = json.loads(run('scripts/run.py', 'doctor', '--json'))
                    self.assertTrue(info['ready'])
                    self.assertEqual(info['available'], [name])
                    self.assertEqual(info['version'], version_for(name))
                elif name == 'gel-annotation':
                    run('examples/run_example.py', 'demo')
                    self.assertTrue((work / 'demo/comparison.png').read_bytes().startswith(b'\x89PNG'))
                elif name == 'paper2ppt':
                    result = run('scripts/preflight.py', skill / 'examples/paper.md', '--output', '.', '--json')
                    self.assertTrue(json.loads(result)['source']['available'])
                elif name == 'figure-production':
                    run('examples/make_figure.py', 'demo')
                    run('scripts/verify_figure.py', 'demo/example.pdf', '--size-mm', '50.8', '30.48')
                elif name == 'format-tables':
                    run('examples/make_workbook.py', 'demo')
                    run('scripts/verify_table.py', 'demo/Measurements.xlsx', '--template',
                        'demo/Example template.xlsx', '--template-range', 'Records!A1:C1')

    def test_upgrade_backup_and_version(self):
        with self.assertRaises(ValueError):
            install(self.base, 'paper2ppt', expected='wrong-version')
        dest = install(self.base, 'paper2ppt', expected=version_for('paper2ppt'))
        (dest/'mine').write_bytes(b'preserve')
        self.assertIn('mine', status(self.base,'paper2ppt')['differences'])
        install(self.base, 'paper2ppt', upgrade=True)
        self.assertEqual(status(self.base,'paper2ppt')['differences'], [])
        backup = next((self.base/'.agents/own-skills-backups').glob('*/paper2ppt/mine'))
        self.assertEqual(backup.read_bytes(), b'preserve')

    def test_issued_artifacts(self):
        folder = package(self.base/'frozen', SKILLS)
        for name in SKILLS:
            path = self.base/'试装'/name
            path.mkdir(parents=True)
            with zipfile.ZipFile(folder/f'{name}-{version_for(name)}.skill') as z:
                self.assertFalse(any('behavior-cases' in item for item in z.namelist()))
                z.extractall(path)
            self.assertTrue((path/name/'README.md').is_file())
            for args in [('doctor','--json'),('demo','--output',str(path/'output'))]:
                r=subprocess.run([sys.executable,'-X','utf8','-B',str(path/name/'scripts/run.py'),*args],
                                 cwd=path,capture_output=True,encoding='utf-8')
                self.assertEqual(r.returncode,0,(name,r.stdout,r.stderr))
                if args[0]=='doctor':
                    self.assertIsInstance(json.loads(r.stdout),dict)
            self.assertTrue(any(p.suffix in ('.png','.html','.xlsx','.svg','.pptx') for p in (path/'output').iterdir()))
            if name in SITE_SKILLS:
                result = json.loads((path/'output/result-set.json').read_bytes())
                self.assertEqual(result['producer']['skill'], name)
                self.assertTrue(any(row.get('entry') for row in result['records']))
                self.assertTrue((path/'output/index.html').is_file())
