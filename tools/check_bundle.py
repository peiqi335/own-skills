"""Verify a single release ZIP, then exercise its installer outside the checkout."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from bundle import verify
from distribute import SKILLS
from smoke_release import check_installed


def check(folder, with_deps):
    # Verify all names, modes and bytes against the checkout before extraction.
    archive = verify(folder)
    print('ZIP SHA-256', hashlib.sha256(archive.read_bytes()).hexdigest(), flush=True)
    with tempfile.TemporaryDirectory(prefix='own-') as tmp:
        base = Path(tmp).resolve()
        with zipfile.ZipFile(archive) as z:
            z.extractall(base)
        root = base / archive.stem
        project = base / '中文 项目'
        project.mkdir()
        target = project / '.agents' / 'skills'
        manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))

        def run(action, *args):
            subprocess.run([sys.executable, '-X', 'utf8', '-B', root / 'install.py',
                            action, '--project', project, *args], cwd=project, check=True)

        one = 'format-tables'
        run('install', '--skill', one, *([] if with_deps else ['--no-deps']))
        if with_deps:
            ready = list((target.parent / 'own-skills-env').glob(f'{one}-*/READY'))
            if len(ready) != 1 or ready[0].read_text(encoding='utf-8').splitlines() != [
                    one, manifest['skills'][one]['version']]:
                raise ValueError('未创建与技能版本相符的独立环境')
        if set(target.iterdir()) != {target / one}:
            raise ValueError('按需安装写入了未选技能')
        run('install', '--no-deps', *[arg for name in SKILLS if name != one
                                      for arg in ('--skill', name)])
        # Exercise the platform launcher even when the ZIP extractor lost POSIX mode bits.
        if sys.platform == 'win32':
            launcher = ['cmd.exe', '/d', '/c', '安装-Windows.bat']
        else:
            launcher = ['sh', '安装-macOS.command' if sys.platform == 'darwin' else '安装-Linux.sh']
        subprocess.run([*launcher, 'status', '--project', project], cwd=root, check=True)
        run('doctor')
        for name in SKILLS:
            skill = target / name
            files = {p.relative_to(skill).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in skill.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
            if files != manifest['skills'][name]['files']:
                raise ValueError(f'{name} 安装内容与总包清单不同')
            work = project / name
            work.mkdir()
            check_installed(skill, work, name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--with-deps', action='store_true', help='为附表技能联网安装隔离依赖')
    args = parser.parse_args()
    check(args.folder.resolve(), args.with_deps)
