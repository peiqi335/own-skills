"""User-facing health check, editable example, assistant layout and validation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

from inspect_pptx import inspect_pptx
from preflight import detect_capabilities, find_renderer

ROOT = Path(__file__).resolve().parents[1]


def diagnostic():
    caps = detect_capabilities()
    messages = []
    ok = caps["pillow"] and caps["python_pptx"]
    if not ok:
        messages.append(f'制作与结构检查缺依赖，请在独立环境运行 "{sys.executable}" -m pip install -r "{ROOT / "requirements.txt"}"')
    if not caps["pymupdf"]:
        messages.append("本地 PDF 提取可选用 PyMuPDF 1.24+，也可由宿主读图和提取原文。")
    if not caps["renderer"]:
        messages.append("未发现 LibreOffice，请用可用的演示软件查看渲染页。")
    return dict(ok=bool(ok), python=sys.executable, capabilities=caps,
                renderer=find_renderer(), guidance=messages)


def output_path(path):
    if path is None:
        return Path(tempfile.mkdtemp(prefix="paper2ppt-", dir=Path.cwd()))
    # A newly created leaf prevents overwriting existing data, even for --output .
    path.mkdir(parents=True, exist_ok=False)
    return path.absolute()


def compose(args):
    source = ROOT / "examples/paper.md" if args.action == "demo" else args.source
    if not source.is_file() or source.suffix.lower() not in {".md", ".markdown", ".pdf", ".txt"}:
        raise ValueError("请提供已有的 Markdown、PDF 或文本文件。")
    if not diagnostic()["ok"]:
        raise ValueError("缺少制作依赖。请先运行 doctor 查看修复方法。")
    from layouts import make_deck, read_plan

    plan = read_plan(source, getattr(args, "outline", None))
    deck, pages = make_deck(plan, args.theme, args.font)
    directory = output_path(args.output)
    path = directory / "presentation.pptx"
    deck.save(path)
    check, _ = inspect_pptx(path, require_notes=True)
    report = dict(ok=check["ok"], file=str(path), theme=args.theme,
                  pages=pages, structure=check, visual_review="pending")
    (directory / "review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                           encoding="utf-8")
    if not check["ok"]:
        raise ValueError(f"结构检查失败，详见 {directory / 'review.json'}")
    return report


def main():
    parser = argparse.ArgumentParser(description="单篇论文的汇报辅助。阅读、选材与逐页复核由智能体完成。")
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("doctor", help="检查本地依赖").add_argument("--json", action="store_true")
    check = subs.add_parser("check", help="只读检查 PPTX")
    check.add_argument("file", type=Path)
    check.add_argument("--require-notes", action="store_true")
    check.add_argument("--json", action="store_true")
    for action, desc in [("demo", "制作随包示例"), ("compose", "排版已核对的材料和分页底稿")]:
        command = subs.add_parser(action, help=desc)
        if action == "compose":
            command.add_argument("source", type=Path)
            command.add_argument("--outline", type=Path, help="助手编写的逐页底稿")
        command.add_argument("--output", type=Path, help="未占用的新目录，默认在工作区新建")
        command.add_argument("--theme", choices=["seminar", "conference", "dense"], default="seminar")
        command.add_argument("--font", help="已安装且覆盖正文语言的字体名称")
        command.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "doctor":
            result = diagnostic()
            text = "可制作、检查本地示例。" if result["ok"] else "本地制作环境缺少依赖。"
            text += "\n" + "\n".join(result["guidance"])
        elif args.action == "check":
            result, _ = inspect_pptx(args.file, require_notes=args.require_notes)
            text = f'共 {result["slides"]} 页，备注 {result["notes_slides"]} 页。'
            text += "结构检查通过，需另看实际页面。" if result["ok"] else "结构检查未通过。"
            text += "\n" + "\n".join(result["warnings"] + result["errors"])
        else:
            result = compose(args)
            text = f'已生成 {result["file"]}\n结构检查通过，请逐页查看实际渲染和备注。记录见同目录 review.json。'
    except (OSError, ValueError, ImportError, TypeError, KeyError) as exc:
        text = f"无法完成请求。请核对输入和输出路径。{exc}"
        result = dict(ok=False, errors=[text])
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else text.strip())
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
