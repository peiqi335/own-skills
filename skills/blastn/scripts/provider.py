"""BLASTN provider for the shared offline result-set interface."""
from __future__ import annotations

import shutil
from pathlib import Path

import blastn_view as view
import blastn_xml as xml

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "assets" / "viewer.css"
EXAMPLE = ROOT / "examples" / "observations.xml"


def add_options(parser):
    parser.add_argument("--query", help="一份 XML 中唯一的完整查询标题，严格限定导出范围")


def doctor() -> list[str]:
    return [f"缺少 {p.relative_to(ROOT).as_posix()}" for p in (CSS, EXAMPLE) if not p.is_file()]


def demo() -> list[Path]:
    return [EXAMPLE]


def check_export(path, label):
    try:
        root, rows = xml.read_report(path.read_bytes())
    except ValueError:
        return 'incomplete'
    valid = 0
    for row in rows:
        try:
            xml.parse_iteration(root, row, path.stem, single=len(rows)==1)
            valid += 1
        except ValueError:
            continue
    if valid == len(rows):
        return 'ready'
    return 'partial' if valid else 'incomplete'


def _source(path: Path, number: int, title: str) -> dict:
    return dict(id=f"r{number}", type="blastn.query", title=title, source=str(path),
                entry=None, status="unknown", review={"source": "pending", "visual": "pending"},
                issues=[], summary={})


def _selection(root, rows, query):
    single = len(rows) == 1
    chosen = []
    for index, row in enumerate(rows, 1):
        label = xml.label(root, row, single=single)
        if query is None or label == query:
            chosen.append((index, row, label))
    if query is not None and len(chosen) != 1:
        raise ValueError("该查询标题不存在或重复，未导出任何记录")
    return chosen


def build(inputs: list[Path], out: Path, args) -> list[dict]:
    """Emit static query pages only. All paths in a returned page are relative."""
    query = getattr(args, "query", None)
    if query is not None and (not query.strip() or len(inputs) != 1):
        raise ValueError("--query 仅接受一份 XML 和一个非空、唯一的查询标题")
    if query is not None and getattr(args, "source_root", None):
        raise ValueError("限定导出单条查询时不能附加整份 XML 的原件链接，请移除 --source-root")
    if query is not None and any(Path(item).is_dir() for item in getattr(args, "inputs", [])):
        raise ValueError("--query 请直接指定单份 XML 文件")
    if not inputs:
        raise ValueError("未收到可读取的 BLASTN XML")
    records = []
    for path in inputs:
        if path.is_symlink() or not path.is_file():
            raise ValueError("输入必须是普通文件")
        labels = getattr(args, "labels", {}).get(str(path), {})
        if any(not isinstance(labels.get(k, ""), str) for k in ("title", "rid")):
            raise ValueError("登记的 title 和 rid 需为文本")
        title = labels.get("title") or path.stem
        try:
            root, rows = xml.read_report(path.read_bytes())
        except (OSError, ValueError) as exc:
            reason = "无法读取 XML 文件" if isinstance(exc, OSError) else str(exc)
            if query is not None:
                raise ValueError("无法核对指定查询，未输出报告。 " + reason) from None
            record = _source(path, len(records) + 1, title)
            record.update(status="error", issues=[reason])
            records.append(record)
            continue

        single = len(rows) == 1
        for index, row, label in _selection(root, rows, query):
            heading = title if single else f"{title} · {index}"
            record = _source(path, len(records) + 1, heading)
            records.append(record)
            if label:
                record["summary"]["query"] = label
            if db := root.findtext("BlastOutput_db"):
                record["summary"]["database"] = db
            try:
                data = xml.parse_iteration(root, row, heading, single=single)
            except ValueError as exc:
                record["issues"].append(str(exc))
                continue

            if data["db"]:
                record["summary"]["database"] = data["db"]
            record["summary"].update(length=data["qlen"], hits=len(data["hits"]))
            record["status"] = "results" if data["hits"] else "empty"
            record["entry"] = f"reports/{record['id']}.html"
            page = view.page_html(data, rid=labels.get("rid") or "", has_index=True,
                                  css_href="../assets/viewer.css", nav_href="../index.html")
            (out / "reports").mkdir(exist_ok=True)
            with (out / record["entry"]).open("x", encoding="utf-8", newline="\n") as fp:
                fp.write(page)

    if any(record["entry"] for record in records):
        (out / "assets").mkdir(exist_ok=True)
        with CSS.open("rb") as src, (out / "assets/viewer.css").open("xb") as dest:
            shutil.copyfileobj(src, dest)
    return records
