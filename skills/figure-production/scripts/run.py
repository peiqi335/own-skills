"""Public quick checks and editable examples. Existing checker flags are forwarded."""
import argparse
from importlib import metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SKILL = "figure-production"
CHECK = "verify_figure.py"
DEMO = "draw.py"
STYLES = ('journal', 'panels', 'dense', 'talk')
PACKAGES = {'Pillow': 'PIL.Image', 'pypdf': 'pypdf'}
TOOLS = ('inkscape', 'pdffonts', 'pdfinfo', 'pdfimages', 'pdftoppm', 'pdftocairo', 'pdftohtml', 'fc-match', 'bwrap')


def doctor(machine):
    packages, missing = {}, []
    for package, module in PACKAGES.items():
        try:
            __import__(module)
            packages[package] = metadata.version(package)
        except (metadata.PackageNotFoundError, ImportError, OSError):
            missing.append(package)
    commands = {name: shutil.which(name) for name in TOOLS}
    ready = sys.version_info >= (3, 10) and not missing
    details = dict(skill=SKILL, ready=ready, python=sys.executable,
                   python_version=sys.version.split()[0], packages=packages, missing=missing,
                   optional_tools=commands, visual_review="not_performed")
    if not ready:
        details["repair"] = f'请在 Python 3.10+ 的独立环境中安装依赖，使用 "{sys.executable}" -m pip install -r "{ROOT / "requirements.txt"}"'
    if machine:
        print(json.dumps(details, ensure_ascii=False))
    else:
        print(f"{SKILL} · Python {details['python_version']} · {sys.executable}")
        print("本地示例及基础检查依赖已就绪。" if ready else details["repair"])
        for name in missing:
            print(f"缺少或无法导入 {name}")
        for name, command in commands.items():
            print(f"可选工具 {name}　{command or '未找到'}")
        print("仅检查本地依赖。请另行确认当前助手能读取材料，并能打开最终文件检查显示效果。")
    return 0 if ready else 1


def main():
    cli = argparse.ArgumentParser(description="检查环境，试做示例，或只读核验已有文件。")
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("doctor", help="检查依赖").add_argument("--json", action="store_true")
    demo = commands.add_parser("demo", help="在全新目录生成可编辑示例")
    demo.add_argument("--input", type=Path, help="UTF-8 CSV 或 TSV")
    demo.add_argument("--output", type=Path, help="新建目录，省略时在当前工作区自动命名")
    demo.add_argument("--style", choices=STYLES, default=STYLES[0])
    check = commands.add_parser("check", help="按原有检查器选项检查 FILE")
    check.add_argument("file", type=Path)
    check.add_argument("options", nargs=argparse.REMAINDER)
    args = cli.parse_args()
    if args.action == "doctor":
        return doctor(args.json)
    base = [sys.executable, "-X", "utf8", "-B"]
    if args.action == "check":
        return subprocess.call([*base, ROOT / "scripts" / CHECK, args.file, *args.options])
    folder = args.output or Path.cwd() / f"{SKILL}-demo-{uuid4().hex[:8]}"
    if folder.exists() or folder.is_symlink():
        cli.error("为保护已有文件，请使用尚不存在的输出目录。")
    source = args.input or ROOT / "examples/records.csv"
    cmd = [*base, ROOT / "examples" / DEMO, source, folder, "--style", args.style]
    if args.input is None:
        cmd.extend(["--title", "Readings (mm)"])
    if subprocess.call(cmd):
        return 1
    output = folder / (args.style + ".svg")
    result = subprocess.call([*base, ROOT / "scripts" / CHECK, output])
    print(f"示例文件　{output.absolute()}")
    return result


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8")
    sys.exit(main())
