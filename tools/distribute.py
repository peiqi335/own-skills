"""Install or package only the reviewed files, using the Python standard library."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import venv
from pathlib import Path, PurePosixPath
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / 'skills'
SITE_SKILLS = ('primer-blast', 'blastn', 'gdv')
SKILLS = ('gel-annotation', *SITE_SKILLS, 'figure-production', 'format-tables', 'paper2ppt')


def version_for(name):
    """Each skill owns its release series, including those that share code."""
    if name not in SKILLS:
        raise ValueError(f'Unknown skill: {name}')
    path = SKILLS_DIR / name / 'VERSION'
    if path.resolve() != path or not path.is_file():
        raise ValueError(f'缺少独立版本记录 {name}')
    version = path.read_text(encoding='utf-8').strip()
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?', version):
        raise ValueError(f'无效的技能版本 {name}')
    return version


def inputs(name):
    version = version_for(name)
    files = {}
    skill_source = (SKILLS_DIR / name).relative_to(ROOT).as_posix()
    for line in (ROOT / 'tools/public-files.txt').read_text(encoding='utf-8').splitlines():
        # Map the same reviewed sources to each self-contained installation.
        if line.startswith(skill_source + '/'):
            source, prefix = skill_source, ''
        elif name in SITE_SKILLS and line.startswith('shared/'):
            source, prefix = 'shared', 'scripts/shared/'
        else:
            continue
        relative = PurePosixPath(line).relative_to(source).as_posix()
        key = prefix + relative
        src = ROOT / line
        if (line != source + '/' + relative or '..' in PurePosixPath(line).parts or '\\' in line
                or ':' in line or key in files or key == 'VERSION' or not src.is_file()
                or src.resolve() != src):
            raise ValueError(f'Invalid or missing distribution file: {line}')
        files[key] = src.read_bytes()
    if files.get('LICENSE') != (ROOT / 'LICENSE').read_bytes():
        raise ValueError(f'License differs: {name}')
    if f'\nname: {name}\n' not in files['SKILL.md'].decode('utf-8'):
        raise ValueError(f'Skill name mismatch: {name}')
    files['VERSION'] = (version + '\n').encode()
    # A non-adopting skill can still reproduce its frozen shared files. Keep
    # only superseded bytes in history, once per digest across all consumers.
    if name in SITE_SKILLS:
        record = _record_path(name, version)
        if record.is_file():
            saved = json.loads(record.read_text(encoding='utf-8'))
            if not isinstance(saved, dict) or not isinstance(saved.get('files_sha256'), dict):
                raise ValueError(f'定档清单无效 {name} {version}')
            locked = saved['files_sha256']
            for key, digest in locked.items():
                if (not key.startswith('scripts/shared/') or key not in files
                        or hashlib.sha256(files[key]).hexdigest() == digest):
                    continue
                if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
                    raise ValueError(f'无效的共享文件摘要 {name} {key}')
                previous = ROOT / 'shared' / 'history' / digest
                if previous.is_file() and previous.resolve() == previous:
                    data = previous.read_bytes()
                    if hashlib.sha256(data).hexdigest() != digest:
                        raise ValueError(f'历史共享文件摘要不符 {name} {key}')
                    files[key] = data
    return files


def _record_path(name, version):
    path = SKILLS_DIR / name / 'releases' / f'{version}.json'
    if path.resolve() != path or path.is_symlink():
        raise ValueError(f'定档清单路径不得使用链接：{path}')
    return path


def _hashes(files):
    return {key: hashlib.sha256(value).hexdigest() for key, value in sorted(files.items())}


def verify_contents(name, version, files):
    """Lock member paths and bytes, independent of platform-specific ZIP compression."""
    record = _record_path(name, version)
    if record.exists():
        saved = json.loads(record.read_text(encoding='utf-8'))
        if (not isinstance(saved, dict) or saved.get('skill') != name or saved.get('version') != version
                or saved.get('files_sha256') != _hashes(files)):
            raise ValueError(f'{name} {version} 与定档清单不符，请恢复该版源码或递增该技能版本')


def _checked_inputs(name, version):
    files = inputs(name)
    if files['VERSION'] != (version + '\n').encode():
        raise ValueError(f'操作期间 {name} 版本发生变化，请重试')
    verify_contents(name, version, files)
    return files


def _target(project, name):
    base = project.resolve(strict=True) / '.agents' / 'skills'
    target = base / name
    for path in (base.parent, base, target):
        if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
            raise ValueError(f'不跟随技能目录链接：{path}')
    return target


def status(project, name):
    available = version_for(name)
    target = _target(project, name)
    if not target.is_dir():
        return {'skill': name, 'installed': None, 'available': available}
    if any(path.is_symlink() for path in target.rglob('*')):
        raise ValueError('请先检查技能目录内的链接')
    version = target / 'VERSION'
    current = version.read_text(encoding='utf-8').strip() if version.exists() else 'unknown'
    public = inputs(name)
    actual = {p.relative_to(target).as_posix(): p.read_bytes() for p in target.rglob('*')
              if p.is_file() and '__pycache__' not in p.parts}
    return {'skill': name, 'installed': current, 'available': available,
            'differences': sorted(k for k in actual.keys() | public.keys()
                                  if actual.get(k) != public.get(k))}


def install(project, name, *, upgrade=False, with_deps=False, expected=None):
    version = version_for(name)
    if expected and expected != version:
        raise ValueError(f'{name} 当前版本是 {version}，请求的是 {expected}，请使用对应版本的发行文件')
    files = _checked_inputs(name, version)
    target = _target(project, name)
    base = target.parent
    if upgrade:
        if not target.is_dir() or not (target / 'SKILL.md').is_file():
            raise ValueError('目标尚未安装，请用 install')
        if (target / 'SKILL.md').is_symlink() or not re.search(
                rf'^name:\s*{re.escape(name)}\s*$', (target / 'SKILL.md').read_text(encoding='utf-8'), re.M):
            raise ValueError('目录名称与已安装技能不符')
    elif target.exists():
        raise FileExistsError(f'Already installed, retained: {target}')
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base.parent, prefix='.install-') as temp:
        stage = Path(temp) / name
        for rel, data in files.items():
            path = stage / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if with_deps and 'requirements.txt' in files:
            home = base.parent / 'own-skills-env'
            if home.is_symlink():
                raise ValueError('依赖目录不允许使用链接')
            home.mkdir(exist_ok=True)
            env = Path(tempfile.mkdtemp(prefix=f'{name}-{version}-', dir=home))
            venv.EnvBuilder(with_pip=True).create(env)
            python = env / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
            subprocess.run([str(python), '-m', 'pip', 'install', '-r', str(stage/'requirements.txt')], check=True)
            subprocess.run([str(python), '-X', 'utf8', '-B', str(stage/'scripts/run.py'), 'doctor'], check=True)
            print(f'本技能解释器 {python}')
            (env/'READY').write_text(name+'\n'+version+'\n', encoding='utf-8')
        backup = None
        if upgrade:
            store = base.parent / 'own-skills-backups'
            if store.is_symlink():
                raise ValueError('备份目录不允许使用链接')
            store.mkdir(exist_ok=True)
            backup = Path(tempfile.mkdtemp(dir=store, prefix=name+'-')) / name
            target.rename(backup)
            print(f'已保存完整旧目录 {backup}')
        try:
            if target.exists() or target.is_symlink():
                raise FileExistsError(target)
            stage.rename(target)
        except BaseException:
            if backup and not target.exists() and not target.is_symlink():
                backup.rename(target)
            raise
    return target


def package(output, names, *, freeze=False):
    names = list(dict.fromkeys(names))
    if not names or (freeze and len(names) != 1):
        raise ValueError('每次只能定档一个技能')
    if output.exists() or output.is_symlink():
        raise FileExistsError(f'Choose a new output directory: {output}')
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp) / 'packages'
        folder.mkdir()
        checksums = []
        for name in names:
            version = version_for(name)
            files = _checked_inputs(name, version)
            dest = folder / f'{name}-{version}.skill'
            with zipfile.ZipFile(dest, 'x') as z:
                for rel, data in sorted(files.items()):
                    info = zipfile.ZipInfo(f'{name}/{rel}')
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
            digest = hashlib.sha256(dest.read_bytes()).hexdigest()
            checksums.append(f'{digest}  {dest.name}')
        (folder / 'SHA256SUMS').write_bytes(('\n'.join(checksums) + '\n').encode())
        if freeze:
            record = _record_path(name, version)
            record.parent.mkdir(exist_ok=True)
            data = dict(skill=name, version=version, package=dest.name, package_sha256=digest,
                        files_sha256=_hashes(files))
            # Exclusive creation protects the original record even if dist/ is later removed.
            with record.open('x', encoding='utf-8', newline='\n') as stream:
                stream.write(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
        folder.rename(output)
    return output


def freeze(name):
    output = ROOT / 'dist' / 'releases' / name / version_for(name)
    if output.resolve() != output:
        raise ValueError(f'定档目录不得使用链接：{output}')
    return package(output, [name], freeze=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='store_true', help='显示各技能独立版本')
    sub = parser.add_subparsers(dest='action')
    sub.add_parser('version').add_argument('skill', choices=SKILLS)
    for action in ('install', 'upgrade', 'status'):
        add = sub.add_parser(action)
        add.add_argument('skill', choices=SKILLS)
        add.add_argument('--project', required=True, type=Path)
        if action != 'status':
            add.add_argument('--with-deps', action='store_true')
            add.add_argument('--require-version')
    for action in ('package', 'freeze'):
        pack = sub.add_parser(action)
        if action == 'package':
            pack.add_argument('--output', required=True, type=Path)
        pack.add_argument('--skill', choices=SKILLS, action='append', required=True, help='指定一个技能')
    args = parser.parse_args()
    try:
        if args.version and not args.action:
            for name in SKILLS:
                print(name, version_for(name))
        elif args.version or not args.action:
            parser.error('请单独使用 --version 或指定一个子命令')
        elif args.action == 'version':
            print(version_for(args.skill))
        elif args.action == 'status':
            print(json.dumps(status(args.project, args.skill), ensure_ascii=False, indent=2))
        elif args.action in ('install','upgrade'):
            print(install(args.project, args.skill, upgrade=args.action == 'upgrade',
                          with_deps=args.with_deps, expected=args.require_version))
        elif len(args.skill) != 1:
            parser.error('每次只能指定一个技能')
        elif args.action == 'freeze':
            print(freeze(args.skill[0]))
        else:
            print(package(args.output, args.skill))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
