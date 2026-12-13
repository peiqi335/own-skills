"""构建和核验统一发行包，按已验收的 ZIP 定档。"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
import zipfile

if __package__:
    from . import distribute
else:
    import distribute

ROOT = distribute.ROOT
RESOURCES = {
    'LICENSE': 'LICENSE',
    'README.md': 'docs/bundle-readme.md',
    'CHANGELOG.md': 'docs/bundle-changelog.md',
    'install.py': 'tools/install.py',
    '安装-Windows.bat': 'tools/安装-Windows.bat',
    '安装-Linux.sh': 'tools/安装-Linux.sh',
    '安装-macOS.command': 'tools/安装-macOS.command',
}


def _text(relative):
    path = ROOT / relative
    if path.resolve() != path or not path.is_file():
        raise ValueError(f'总包资源缺失或使用链接 {path}')
    return path.read_text(encoding='utf-8')


def version():
    value = _text('VERSION').strip()
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?', value):
        raise ValueError('无效的总包版本')
    return value


def _json(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + '\n').encode()


def _contents(release, require_frozen):
    files = {'VERSION': (release + '\n').encode()}
    for name, source in RESOURCES.items():
        text = _text(source)
        if name.endswith('.bat'):
            text = text.replace('\n', '\r\n')
        files[name] = text.encode()
    skills = {}
    for name in distribute.SKILLS:
        current = distribute.version_for(name)
        if require_frozen and not distribute._record_path(name, current).is_file():
            raise ValueError(f'请先定档 {name} {current}')
        members = distribute._checked_inputs(name, current)
        skills[name] = dict(version=current, files=distribute._hashes(members))
        files.update({f'skills/{name}/{rel}': raw for rel, raw in members.items()})
    files['manifest.json'] = _json(dict(version=release, skills=skills))
    return files, {name: item['version'] for name, item in skills.items()}


def _artifact(*, require_frozen=False):
    release = version()
    prefix = f'own-skills-v{release}'
    record = ROOT / 'releases' / f'{release}.json'
    if record.resolve() != record or record.is_symlink():
        raise ValueError(f'总包定档路径不得使用链接 {record}')
    files, versions = _contents(release, require_frozen or record.exists())
    # Stored members keep this small archive identical even across zlib versions.
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w', compression=zipfile.ZIP_STORED) as archive:
        for rel, raw in sorted(files.items()):
            info = zipfile.ZipInfo(f'{prefix}/{rel}')
            info.create_system = 3
            info.external_attr = (0o100755 if rel.endswith(('.command', '.sh')) else 0o100644) << 16
            archive.writestr(info, raw)
    raw = data.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    filename = prefix + '.zip'
    metadata = dict(version=release, skills=versions, package=filename, package_sha256=digest,
                    files_sha256=distribute._hashes(files))
    if record.exists() and json.loads(record.read_text(encoding='utf-8')) != metadata:
        raise ValueError(f'总包 {release} 与定档清单不符，请恢复源码或递增总包版本')
    artifacts = {filename: raw, 'SHA256SUMS': f'{digest}  {filename}\n'.encode()}
    return artifacts, record, metadata


def build(output):
    if output.exists() or output.is_symlink():
        raise FileExistsError(f'请指定新的输出目录 {output}')
    artifacts, _, _ = _artifact()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / 'bundle'
        stage.mkdir()
        for name, raw in artifacts.items():
            (stage / name).write_bytes(raw)
        stage.rename(output)
    return output


def verify(folder, *, freeze=False):
    # Rebuild from the reviewed input instead of trusting or extracting the supplied ZIP.
    artifacts, record, metadata = _artifact(require_frozen=freeze)
    for name, raw in artifacts.items():
        path = folder / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != len(raw) or path.read_bytes() != raw:
            raise ValueError(f'{path} 缺失或与当前发行输入不符')
    if freeze:
        record.parent.mkdir(exist_ok=True)
        with record.open('xb') as stream:
            stream.write(_json(metadata))
        return record
    return folder / metadata['package']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    try:
        release = version()
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')
    parser.add_argument('--version', action='version', version=release)
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('build', help='试构建总包').add_argument('--output', type=Path, required=True)
    for action, help_text in [('verify', '对照当前发行输入检查总包'), ('freeze', '检查并定档已验收的总包')]:
        actions.add_parser(action, help=help_text).add_argument('folder', type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'build':
            print(build(args.output))
        else:
            print(verify(args.folder, freeze=args.action == 'freeze'))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
