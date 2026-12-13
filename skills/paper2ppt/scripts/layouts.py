"""Compose checked page content; reading and scientific decisions stay with the agent."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import unicodedata

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt

# Units are typographic points on a 16:9 canvas.
THEMES = {
    "seminar": ("123854", "08786B", "E6F3F0", 24),
    "conference": ("132753", "A0441C", "FAEEE6", 28),
    "dense": ("222E3F", "445EA4", "EAF0FA", 19),
}
FONT = {"win32": "Microsoft YaHei", "darwin": "PingFang SC"}.get(sys.platform, "Noto Sans CJK SC")


def markdown_pages(text):
    """Read simple, already sectioned Markdown without deciding what to omit."""
    chunks = re.split(r"(?m)^(#{1,2})[ \t]+(.+?)\s*$", text.strip())
    if chunks[0].strip() or len(chunks) < 4 or chunks[1] != "#" or "#" in chunks[4::3]:
        raise ValueError("自动分节需一个 # 题名和若干 ## 小节。其他材料请由助手整理分页底稿。")
    pages = []
    for index in range(1, len(chunks), 3):
        _, title, prose = chunks[index:index + 3]
        lines, table, spoken = [], [], []
        in_table = False
        table_line = 0
        for line in prose.splitlines():
            line = line.strip()
            if not line:
                in_table = False
                continue
            if not line.startswith("|"):
                in_table = False
            if line.startswith("> "):
                spoken.append(line[2:])
            elif line.startswith("|") and line.endswith("|"):
                if table and not in_table:
                    raise ValueError("同页多表请拆分，不能合并成一张表。")
                in_table = True
                table_line += 1
                fields = [x.strip() for x in line[1:-1].split("|")]
                if table_line == 2 and all(re.fullmatch(r":?-{3,}:?", x) for x in fields):
                    if len(fields) != len(table[0]):
                        raise ValueError("表头与分隔行的列数不一致，请核对来源。")
                    continue
                table.append(fields)
            elif line.startswith("#") or "![" in line or line.startswith("|"):
                raise ValueError("复杂章节、图片和表格请用逐页底稿明确指定。")
            else:
                lines.append(line)
        body = "\n".join(lines)
        if not body and not table:
            raise ValueError(f"小节缺少内容，请核对 {title}")
        if index == 1 and table:
            raise ValueError("表格请置于独立小节。")
        notes = "\n".join(spoken) or body or "按列核对表头、单位和各项记录。"
        pages.append(dict(title=title, locator=title, body=body, notes=notes,
                          layout="cover" if index == 1 else "content", table=table))
    return pages


def read_plan(source, outline):
    data = source.read_bytes()
    source_hash = sha256(data).hexdigest()
    if not data:
        raise ValueError("原始材料为空。")
    if outline is None:
        if source.suffix.lower() not in {".md", ".markdown"}:
            raise ValueError("请先阅读正文，再由助手提供带来源和备注的 --outline 底稿。")
        slides = markdown_pages(data.decode("utf-8-sig"))
    else:
        plan = json.loads(outline.read_text(encoding="utf-8-sig"))
        if not isinstance(plan, dict):
            raise ValueError("分页底稿须为含 source_sha256 和 slides 的对象。")
        if plan.get("source_sha256") != source_hash:
            raise ValueError("底稿缺少 source_sha256 或来源已变化，请核实本次材料。")
        slides = plan["slides"]
    if not isinstance(slides, list) or not slides:
        raise ValueError("至少需要一页已核对的内容。")
    for number, page in enumerate(slides, 1):
        if not isinstance(page, dict) or page.keys() - {"title", "body", "layout", "locator", "notes", "images", "table"}:
            raise ValueError(f"第 {number} 页包含未知字段，无法无损排版。")
        for key in ("title", "locator", "notes"):
            if not isinstance(page.get(key), str) or not page[key].strip():
                raise ValueError(f"第 {number} 页缺少 {key}")
        body = page.get("body", "")
        if not isinstance(body, str):
            raise ValueError("body 应为文字。")
        layout = page.get("layout", "content")
        if not isinstance(layout, str) or layout not in {"cover", "content", "discussion"}:
            raise ValueError("layout 可选 cover、content 或 discussion。")
        images = page.get("images", [])
        table = page.get("table", [])
        if not isinstance(images, list) or len(images) > 2 or not isinstance(table, list):
            raise ValueError("images 支持一至两张原图，table 支持一张二维文字表。")
        if images and table or layout != "content" and (table or images):
            raise ValueError("图或表请各自置于 content 页。")
        if not (body.strip() or images or table) and layout != "cover":
            raise ValueError(f"第 {number} 页缺少正文、原图或表格。")
        if table and isinstance(table[0], list) and len(table[0]) > 24:
            raise ValueError("表格过宽，请保留原表并制作局部放大页。")
        if table and (not all(isinstance(row, list) and row and all(isinstance(v, str) for v in row)
                              for row in table) or len({len(row) for row in table}) != 1):
            raise ValueError("表格行宽不一致或含未格式化的非文本值。")
        page["pictures"] = []
        for name in images:
            if not isinstance(name, str) or not name.strip() or Path(name).is_absolute():
                raise ValueError("原图须使用底稿目录内相对路径。")
            base = outline.resolve().parent
            path = (base / name).resolve(strict=True)
            if not path.is_relative_to(base) or not path.is_file():
                raise ValueError("原图超出底稿目录或不是文件。")
            blob = path.read_bytes()
            with Image.open(BytesIO(blob)) as im:
                if im.format not in {"JPEG", "PNG"}:
                    raise ValueError("请提供经核对的原图 PNG 或 JPEG。")
                im.verify()
            page["pictures"].append((name, blob))
    return dict(source=source.name, sha256=source_hash, slides=slides)


def units(text):
    return sum(1 if unicodedata.east_asian_width(ch) in "FW" else 0.59 for ch in text)


def size_for(text, w, h, size, minimum):
    for pt in range(size, minimum - 1, -1):
        rows = sum(max(1, int(units(line) * pt / (w * .94)) + 1) for line in text.splitlines())
        if rows * pt * 1.55 <= h:
            return pt
    raise ValueError(f"文字过密，请拆页或改布局。涉及文字「{text[:28]}」")


def style_text(tf, text, font, pt, color, bold=False, align=PP_ALIGN.LEFT):
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_top = tf.margin_bottom = tf.margin_left = tf.margin_right = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.text = text
    for par in tf.paragraphs:
        par.alignment = align
        par.space_before = par.space_after = Pt(0)
        par.line_spacing = 1.17
        for run in par.runs:
            run.font.name = font
            run.font.size = Pt(pt)
            run.font.bold = bold
            run.font.color.rgb = RGBColor.from_string(color)
            props = run._r.get_or_add_rPr()
            east = OxmlElement("a:ea")
            east.set("typeface", font)
            props.append(east)


def make_deck(plan, theme, font=None):
    font = font or FONT
    ink, accent, light, body_size = THEMES[theme]
    prs = Presentation()
    prs.slide_width, prs.slide_height = Pt(960), Pt(540)
    prs.core_properties.title = plan["slides"][0]["title"]
    prs.core_properties.author = ""
    pages = []
    for number, page in enumerate(plan["slides"], 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        title, body = page["title"], page.get("body", "")
        layout = page.get("layout", "content")
        pictures, table = page["pictures"], page.get("table", [])

        def text(s, x, y, w, h, size, min_size=16, color=ink, bold=False):
            if not s:
                return
            pt = size_for(s, w, h, size, min_size)
            tf = slide.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h)).text_frame
            style_text(tf, s, font, pt, color, bold)

        def bar(x, y, w, h, color):
            box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(x), Pt(y), Pt(w), Pt(h))
            box.fill.solid()
            box.fill.fore_color.rgb = RGBColor.from_string(color)
            box.line.fill.background()
            box.shadow.inherit = False

        if layout == "cover":
            dark = theme == "conference"
            slide.background.fill.solid()
            slide.background.fill.fore_color.rgb = RGBColor.from_string(ink if dark else light)
            col = "FFFFFF" if dark else ink
            bar(64, 105, 80, 6, "F6AD76" if dark else accent)
            text(title, 64, 124, 832, 160, 43, 23, col, True)
            text(body, 64, 302, 825, 154, 21, 15, col)
        else:
            if theme == "seminar":
                bar(0, 0, 960, 88, ink)
                text(title, 43, 2, 874, 84, 30, 19, "FFFFFF", True)
            else:
                text(title, 43, 6, 874, 82, 34 if theme == "conference" else 27, 20, ink, True)
                bar(43, 89, 874 if theme == "dense" else 117, 3, accent)
            if pictures:
                height = 296 if body else 388
                width = (874 - 18 * (len(pictures) - 1)) / len(pictures)
                for j, (name, blob) in enumerate(pictures):
                    with Image.open(BytesIO(blob)) as im:
                        scale = min(width / im.width, height / im.height)
                        w, h = im.width * scale, im.height * scale
                    shape = slide.shapes.add_picture(BytesIO(blob), Pt(43 + j * (width + 18) + (width - w)/2),
                                                     Pt(111 + (height-h)/2), Pt(w), Pt(h))
                    shape.name = name
                text(body, 43, 413, 874, 104, body_size, 15)
            elif table:
                n, m = len(table), len(table[0])
                side = theme == "conference" and bool(body) and m <= 4
                w, h = (510, 341) if side else (874, 293 if body else 367)
                row_h = min(64, h/n)
                if row_h < 26:
                    raise ValueError(f"第 {number} 页表格过长，请分段保留表头或另附原表。")
                pos = 115 + (h - row_h*n)/2
                obj = slide.shapes.add_table(n, m, Pt(43), Pt(pos), Pt(w), Pt(row_h*n)).table
                for i, row in enumerate(table):
                    for j, value in enumerate(row):
                        cell = obj.cell(i, j)
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = RGBColor.from_string(ink if i == 0 else (light if i%2 else "F5F7F9"))
                        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                        cell.margin_top = cell.margin_bottom = Pt(0)
                        cell.margin_left = cell.margin_right = Pt(4)
                        pt = size_for(value, w/m-8, row_h, 19 if theme!="dense" else 16, 12)
                        style_text(cell.text_frame, value, font, pt, "FFFFFF" if i == 0 else ink,
                                   i == 0, PP_ALIGN.CENTER)
                if side:
                    text(body, 587, 124, 330, 319, 23, 16)
                else:
                    text(body, 43, 421, 874, 94, 21, 15)
            elif layout == "discussion":
                bar(43, 154, 6, 245, accent)
                text(body, 76, 121, 828, 323, body_size+2)
            else:
                paragraphs = body.splitlines()
                if 2 <= len(paragraphs) <= 4:
                    pitch = 356 / len(paragraphs)
                    for j, paragraph in enumerate(paragraphs):
                        y = 123 + j * pitch
                        if theme == "conference":
                            bar(45, y + 17, 5, pitch - 34, accent)
                            text(paragraph, 76, y, 825, pitch - 5, body_size)
                        else:
                            text(f"{j+1:02d}", 52, y, 50, pitch-4, 21, 16, accent, True)
                            text(paragraph, 125, y, 780, pitch-4, body_size)
                            if j:
                                bar(48, y, 862, 1, light)
                else:
                    text(body, 55, 127, 850, 350, body_size)
        slide.notes_slide.notes_text_frame.text = (
            f"{page['notes']}\n\n来源　{plan['source']} · {page['locator']}"
        )
        pages.append(dict(slide=number, title=title, source=plan["source"],
                          source_sha256=plan["sha256"], locator=page["locator"],
                          images=[dict(file=name, sha256=sha256(blob).hexdigest()) for name, blob in pictures],
                          table_rows=len(table), font=font))
    return prs, pages
