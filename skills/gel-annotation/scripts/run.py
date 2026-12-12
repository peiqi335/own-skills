#!/usr/bin/env python3
"""Standalone entry for image records; no changes to the supplied files."""
from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from itertools import count
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]


def report(value):
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)


def doctor(machine):
    checks = {"Python 3.10+": sys.version_info >= (3, 10)}
    try:
        from PIL import __version__
        checks["Pillow 10.1+"] = tuple(map(int, __version__.split(".")[:2])) >= (10, 1)
        from gel_fonts import resolve_fonts
        fonts = resolve_fonts()
        checks["中文字体"] = True
        detail = {k: str(f["path"]) for k,f in fonts.items()}
    except (ImportError, OSError, ValueError, SystemExit) as exc:
        checks["图像与中文字体"] = False
        detail = str(exc)
    try:
        import openpyxl
        excel = openpyxl.__version__
    except ImportError:
        excel = "未安装，仍可用 CSV、TSV 或 Markdown"
    ok = all(checks.values())
    fix = ("请安装 requirements.txt 的依赖和可用的中文字体，或指定 GEL_ANNOTATION_FONT_REGULAR "
           "与 GEL_ANNOTATION_FONT_BOLD。" if not ok else "标注环境就绪，实际看图能力需由助手核对。")
    if machine:
        print(report(dict(ok=ok, checks=checks, detail=detail, excel=excel, message=fix)))
    else:
        print(fix, detail, f"Excel 读取 {excel}", sep="\n")
    return 0 if ok else 1


def verify_inputs(digests):
    from gel_io import sha256
    if any(sha256(p) != h for p, h in digests.items()):
        raise ValueError("运行期间输入文件被修改，未提交成品。")


def save_pair(source, drawn, csv_bytes, digests):
    if source.resolve().is_relative_to(ROOT):
        raise ValueError("请将原图放在技能目录外再保存标注。")
    for version in count(1):
        suffix = "" if version == 1 else f"_v{version}"
        png = source.with_name(f"{source.stem}_标注{suffix}.png")
        table = source.with_name(f"{source.stem}_孔位{suffix}.csv")
        if any(p.exists() or p.is_symlink() for p in (png, table)):
            continue
        # Reserve both names exclusively, including when two runs start together.
        created = []
        try:
            with png.open("xb") as image:
                created.append(png)
                with table.open("xb") as stream:
                    created.append(table)
                    stream.write(csv_bytes)
                    drawn.save(image, format="PNG")
            verify_inputs(digests)
        except BaseException as exc:
            for path in created:
                path.unlink(missing_ok=True)
            if isinstance(exc, FileExistsError) and len(created) < 2:
                continue
            raise
        print(png, table, sep="\n")
        return


def run(args):
    from PIL import Image
    import gel_records as records
    import gel_layout as layout
    from gel_io import check_write_path, input_file, sha256, manifest_path

    if args.command == "demo":
        args.input = ROOT / "examples/synthetic-input.png"
        args.records = ROOT / "examples/records.csv"
    inputs = [input_file(p) for p in (args.input, args.records, args.positions, args.scales, args.custom_style)
              if p is not None]
    digests = {p: sha256(p) for p in inputs}
    rows = records.load(args.records, args.sheet) if args.records else []
    coords = records.load(args.positions) if args.positions else []
    scales = records.load(args.scales) if args.scales else []
    custom = args.custom_style.read_text(encoding="utf-8") if args.custom_style else None
    for table in (rows, coords):
        saved = records.saved_settings(table, digests[inputs[0]])
        if saved:
            angle, mirror, style, side, overrides = saved
            if args.rotate not in (None, angle) or args.mirror not in (None, mirror):
                raise ValueError("孔位表与本次图片方向不一致，请核对旋转和镜像。")
            args.rotate, args.mirror = angle, mirror
            if table is rows:
                if not args.custom_style and not args.style:
                    custom = overrides
                if not args.scales:
                    scales = records.saved_scales(rows)
                args.style = args.style or style
                args.label_side = args.label_side or side
    args.rotate, args.mirror = args.rotate or 0, bool(args.mirror)
    args.style = args.style or ("simple" if args.save_pair else "standard")
    args.label_side = args.label_side or "top"
    with Image.open(inputs[0]) as raw:
        if getattr(raw, "n_frames", 1) != 1 or raw.mode.startswith(("I", "F")):
            raise ValueError("请为多帧或高位深图片提供已确认的单帧 8 位展示副本，原始数据另存。")
        image = layout.orient(raw.convert("RGB"), args.rotate, args.mirror)
    if args.row:
        rows, coords, scales = ([x for x in table if x["row"] == args.row] for table in (rows, coords, scales))
    lanes, guides, conflicts, issues = records.merge(rows, coords, scales, image.size)
    if not lanes and not args.save_pair:
        issues.append("尚无孔位记录，已生成坐标网格供核对。")
    if args.row and not lanes:
        raise ValueError(f"找不到指定排号 {args.row}")
    if args.save_pair:
        for lane in lanes:
            if lane["kind"] == "marker":
                lane.setdefault("display_label", "M")
            elif lane["kind"] == "sample" and lane.get("sample_id"):
                lane.setdefault("display_label", lane["sample_id"])
            elif lane["kind"] == "control":
                role = lane["role"].upper()
                label = role if role in ("PC", "NTC", "NC") else lane.get("sample_id", lane["role"])
                lane.setdefault("display_label", label)
    theme = layout.layout_config(args.style, custom)
    render = not args.locate and any(l["point"] and l["kind"] != "empty" for l in lanes)
    target = "annotated.png" if render else "grid.png"
    drawn, style = (layout.place(image, lanes, guides, theme, issues, args.label_side) if render else (None, None))
    if drawn and not any(d.get("visible_text") for d in lanes):
        target = "grid.png"
        drawn = None
    if args.save_pair:
        if drawn is None:
            issues.append("没有可标注的孔位，请核对记录与坐标。")
        if issues:
            print("未生成文件。需核对 " + "；".join(issues))
            return 2
        table = records.wells_csv(lanes, guides, digests[inputs[0]], args.rotate, args.mirror,
                                  args.style, args.label_side, custom)
        save_pair(inputs[0], drawn, table, digests)
        return 0

    work = Path.cwd()
    if work.resolve().is_relative_to(ROOT):
        work = Path(tempfile.gettempdir()).resolve()
    out = (args.output or work / ("gel-" + uuid4().hex[:10])).absolute()
    check_write_path(out)
    if out.exists():
        raise ValueError("输出目录已存在，请选择新的目录以保留原结果。")
    if out.resolve().is_relative_to(ROOT):
        raise ValueError("请在技能安装目录以外的新目录生成结果。")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".gel-") as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        layout.grid(image, stage / "grid.png")
        image.save(stage / "view.png")
        panels = []
        if drawn:
            drawn.save(stage / target)
            panels = layout.review_strips(image, drawn, lanes, style, stage / "review")
        audit = dict(schema_version=2, status="needs_review" if issues else "ready_for_visual_review",
                     visual_status="not_reviewed", panels=panels, issues=issues, style=args.style, layout=style,
                     effective_theme=theme, label_side=args.label_side,
                     source_sha256=digests[inputs[0]], sources=[dict(path=manifest_path(p,out), sha256=h)
                                                             for p,h in digests.items()],
                     coordinates="display_pixels_after_clockwise_rotation_then_horizontal_mirror",
                     rotate=args.rotate, mirror=args.mirror, view_size=image.size, sheet=args.sheet,
                     row=args.row, gel=args.gel, sample_mapping=lanes, conflicts=conflicts,
                     scale_entries=guides, original_scale_records=scales,
                     output=dict(path=target, sha256=sha256(stage / target)))
        (stage / "annotation-manifest.json").write_text(report(audit)+"\n", encoding="utf-8")
        verify_inputs(digests)
        if out.exists() or out.is_symlink():
            raise ValueError("目标已被占用，请选择新目录。")
        stage.rename(out)
    print(out / target)
    print("需核对 " + "；".join(issues) if issues else "请查看本轮成图或定位网格。")
    return 2 if issues and not args.locate else 0


def main():
    from gel_records import STYLES, SIDES
    parser = argparse.ArgumentParser(description="已有图片与上样记录的离线标注")
    sub = parser.add_subparsers(dest="command", required=True)
    doc = sub.add_parser("doctor", help="检查字体和依赖")
    doc.add_argument("--json", action="store_true")
    for task in ("demo", "run"):
        p = sub.add_parser(task, help="运行合成示例" if task=="demo" else "标注已有图片或查看网格")
        dest = p.add_mutually_exclusive_group()
        dest.add_argument("--output", type=Path, help="尚不存在的完整输出目录")
        p.add_argument("--style", choices=STYLES, help="新图双文件默认 simple，完整目录默认 standard")
        p.add_argument("--custom-style", type=Path, help="覆盖公共样式的 JSON 文件")
        if task == "run":
            p.add_argument("input", type=Path)
            dest.add_argument("--save-pair", action="store_true", help="只在原图旁保存标注 PNG 和可复用孔位 CSV")
            p.add_argument("--records", "--lanes", type=Path, help="记录表 CSV/TSV/XLSX/Markdown")
            p.add_argument("--sheet", help="Excel 记录工作表名")
            p.add_argument("--positions", type=Path, help="可选的独立孔位表")
            p.add_argument("--rotate", type=int, choices=[0,90,180,270], help="已确认的顺时针旋转角度")
            p.add_argument("--mirror", action="store_true", default=None, help="旋转后按已确认方向水平镜像")
            p.add_argument("--scales", type=Path, help="本图已核实的标尺记录")
            p.add_argument("--locate", action="store_true", help="仅输出定位网格及清单")
            p.add_argument("--row", help="仅标注给定排号")
            p.add_argument("--gel", help="胶型说明，不设定孔数")
        else:
            p.set_defaults(positions=None, rotate=0, mirror=False, scales=None, locate=False, row=None, save_pair=False,
                           gel="合成示例", sheet=None)
        p.add_argument("--label-side", choices=SIDES,
                       help="文字相对孔位的方向，不旋转底图")
    args = parser.parse_args()
    if args.command == "doctor":
        return doctor(args.json)
    if args.save_pair and args.locate:
        parser.error("--save-pair 不能和 --locate 同时使用。")
    try:
        return run(args)
    except (ImportError, ValueError, OSError, SystemExit, RuntimeError, BadZipFile, csv.Error) as exc:
        parser.exit(1, f"无法完成标注。{exc}\n请检查图片、记录或运行 doctor。\n")


if __name__ == "__main__":
    sys.exit(main())
