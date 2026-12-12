"""Resolve this installation first. A checkout uses the same shared sources."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
if not (root / 'scripts/shared/cli.py').is_file():
    repo = root.parent.parent
    if (root.parent.name != 'skills' or not (repo / 'tools/distribute.py').is_file()
            or not (repo / 'shared/cli.py').is_file()):
        sys.exit('安装包缺少共享组件，请重新解压完整技能包。')
    sys.path.insert(0, str(repo))
from shared.cli import main

if __name__ == '__main__':
    raise SystemExit(main(root))
