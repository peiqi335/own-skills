"""Expose the pinned CI fonts to both Pillow and Fontconfig for this job only."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


def configure(directory):
    fonts = {role: (directory / f'NotoSansCJKsc-{role}.otf').resolve(strict=True)
             for role in ('Regular', 'Bold')}
    root = Path(tempfile.mkdtemp(prefix='fonts-', dir=os.environ['RUNNER_TEMP']))
    config = root / 'fonts.conf'
    tree = ET.Element('fontconfig')
    ET.SubElement(tree, 'dir').text = directory.resolve().as_posix()
    ET.SubElement(tree, 'cachedir').text = root.as_posix()
    ET.ElementTree(tree).write(config, encoding='utf-8', xml_declaration=True)
    # Resolve the basename via the native search path, including Windows drive letters.
    settings = {'FONTCONFIG_FILE': config.name, 'FONTCONFIG_PATH': str(root)}
    if os.name == 'nt':
        if not Path(sys.executable).samefile(Path(os.environ['pythonLocation']) / 'python.exe'):
            raise RuntimeError(f'Unexpected CI interpreter: {sys.executable}')
        env = {**os.environ, **settings}
        for command in (['where.exe', 'fc-match'], ['fc-scan', '-f', '%{family}', fonts['Regular']],
                        ['fc-cache', '-f', '-v', directory.resolve()], ['fc-list']):
            subprocess.run(command, env=env, check=True, timeout=60)
    for role, font in fonts.items():
        settings[f'GEL_ANNOTATION_FONT_{role.upper()}'] = str(font)
        # Reject silent substitution, even when fc-match returns success.
        face = f'Noto Sans CJK SC:style={role}'
        match = subprocess.check_output(
            ['fc-match', '-f', '%{file}\n%{family}', face],
            env={**os.environ, **settings}, encoding='utf-8', timeout=30)
        file, _, family = match.partition('\n')
        if 'Noto Sans CJK SC' not in family.split(',') or not font.samefile(file):
            raise RuntimeError(f'{face} resolved to {match!r}, expected {font}')
        print(f'{face} -> {file}')
    with open(os.environ['GITHUB_ENV'], 'a', encoding='utf-8') as out:
        for key, value in settings.items():
            print(f'{key}={value}', file=out)


if __name__ == '__main__':
    configure(Path(sys.argv[1]))
