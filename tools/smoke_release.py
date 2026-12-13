"""Check shipped bytes (including doctor and demo) without importing a skill from the checkout."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import zipfile

from distribute import SKILLS, SITE_SKILLS, verify_contents, version_for


def extract(folder, name, project):
    version = version_for(name)
    bundle = folder / f'{name}-{version}.skill'
    expected = f'{hashlib.sha256(bundle.read_bytes()).hexdigest()}  {bundle.name}'
    if expected not in (folder / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        raise ValueError(f'{bundle.name} 摘要不符')
    target = project / '.agents' / 'skills'
    with zipfile.ZipFile(bundle) as archive:
        seen = set()
        for info in archive.infolist():
            path = PurePosixPath(info.filename)
            if (len(path.parts) < 2 or path.parts[0] != name or '..' in path.parts
                    or str(path) != info.filename or info.filename.casefold() in seen
                    or re.search(r'[\\:*?"<>|]', info.filename) or info.is_dir()):
                raise ValueError(f'异常路径 {info.filename}')
            seen.add(info.filename.casefold())
            dest = target.joinpath(*path.parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as f:
                f.write(archive.read(info))
    skill = target / name
    if (skill / 'VERSION').read_text(encoding='utf-8').strip() != version:
        raise ValueError('发行包版本不符')
    verify_contents(name, version, {p.relative_to(skill).as_posix(): p.read_bytes()
                                    for p in skill.rglob('*') if p.is_file()})
    return skill


def smoke(folder, name):
    with tempfile.TemporaryDirectory(prefix='skill-') as tmp:
        project = Path(tmp).resolve() / '第一次 使用'
        skill = extract(folder, name, project)
        check_installed(skill, project, name)


def check_installed(skill, project, name):
    """Check one installed copy with its own empty output directory."""
    def run(*args):
        return subprocess.check_output(
            [sys.executable, '-E', '-B', '-X', 'utf8', skill/'scripts/run.py', *args],
            cwd=project, encoding='utf-8')
    checks = json.loads(run('doctor', '--json'))
    if not checks.get('ok', checks.get('ready')):
        raise RuntimeError(checks)
    run('demo', '--output', 'output')
    output = project/'output'
    if name in SITE_SKILLS:
        result = json.loads((output/'result-set.json').read_text(encoding='utf-8'))
        if (result['producer'] != {'skill': name, 'version': version_for(name)}
                or not (output/'index.html').is_file() or not (output/'site.json').is_file()
                or not any(r.get('entry') and (output/r['entry']).is_file()
                           for r in result['records'])):
            raise RuntimeError(f'{name} 缺少可阅读的独立成果')
    else:
        extensions = {'format-tables':'.xlsx', 'paper2ppt':'.pptx',
                      'figure-production':'.svg', 'gel-annotation':'.png'}
        if not any(f.stat().st_size for f in output.glob('*'+extensions[name])):
            raise RuntimeError(f'{name} 缺少演示成品')
    print(f'{name} {version_for(name)} OK')


def listed_skills(folder):
    """A release may contain just one subset of the reviewed skills."""
    known = {f'{name}-{version_for(name)}.skill': name for name in SKILLS}
    names = []
    for line in (folder/'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        file = line.partition('  ')[2]
        if file not in known or known[file] in names:
            raise ValueError(f'未知版本或重复的发行包 {file}')
        names.append(known[file])
    if not names:
        raise ValueError('发行包清单为空')
    return names


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--skill', choices=SKILLS, action='append')
    args = parser.parse_args()
    for item in dict.fromkeys(args.skill or listed_skills(args.folder)):
        smoke(args.folder.resolve(), item)
