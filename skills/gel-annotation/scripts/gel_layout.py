"""Lay out supplied records on a copy. No pixel-based identity inference."""
from __future__ import annotations

import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from gel_fonts import font, resolve_fonts

LAYOUTS = Path(__file__).resolve().parents[1] / "assets/layouts.json"


def orient(image, rotate, mirror):
    if rotate:
        image = image.transpose({90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180,
                                 270: Image.Transpose.ROTATE_90}[rotate])
    return image.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if mirror else image


def layout_config(name, override):
    themes = json.loads(LAYOUTS.read_text(encoding="utf-8"))
    theme = themes[name]
    if override is not None:
        settings = json.loads(override.read_text(encoding="utf-8") if isinstance(override, Path) else override)
        if not isinstance(settings, dict) or set(settings) - set(theme):
            raise ValueError("自定义版式包含未知设置，请对照 assets/layouts.json。")
        theme.update(settings)
    if not (isinstance(theme["size"], (int, float)) and .005 <= theme["size"] <= .1):
        raise ValueError("字号占宽比例需在 0.005 至 0.1 之间。")
    for k in ("keyed", "details"):
        if type(theme[k]) is not bool:
            raise ValueError(f"{k} 应为布尔值。")
    for k in ("marker", "sample", "text", "background", "control", "muted"):
        if not re.fullmatch(r"#[a-fA-F0-9]{6}", str(theme[k])):
            raise ValueError(f"{k} 应为 #RRGGBB 颜色。")
    return theme


def grid(image, path):
    grid_image = image.copy()
    draw = ImageDraw.Draw(grid_image, "RGBA")
    w, h = grid_image.size
    step = max(25, round(max(w, h) / 300) * 25)
    f = ImageFont.load_default(size=max(10, min(22, step // 4)))
    for x in range(step, w, step):
        draw.line((x, 0, x, h), (65, 220, 220, 125))
        draw.text((x, 2), str(x), anchor="mt", font=f, fill="white", stroke_width=1, stroke_fill="black")
    for y in range(step, h, step):
        draw.line((0, y, w, y), (255, 204, 65, 125))
        draw.text((2, y), str(y), anchor="lm", font=f, fill="white", stroke_width=1, stroke_fill="black")
    grid_image.save(path)


def split_lines(text, font, width):
    """Wrap by measured glyph width and respect intentional line breaks."""
    result = []
    for part in text.splitlines():
        line = ""
        for ch in part:
            if line and font.getlength(line + ch) > width:
                result.append(line)
                line = ""
            line += ch
        result.append(line)
    return result


def caption(item, details):
    kind = item["kind"]
    label = item.get("display_label") or item.get("sample_id") or item.get("role") or "未登记"
    if kind in ("pending", "unrecorded"):
        status = "待核" if kind == "pending" else "未登记"
        extra = item.get("display_label") or item.get("sample_id", "")
        known = ("待核", "待确认") if kind == "pending" else ("未登记",)
        label = extra if extra.startswith(known) else (status + " " + extra).strip()
    if details:
        parts = (item.get("group"), item.get("role") if kind in ("control", "other") else "")
        heading = " / ".join(dict.fromkeys(x for x in parts if x and x != label))
        if heading:
            label = heading + "\n" + label
    return label.strip()


def _blocked(box, item, lanes, labels, gap):
    l,t,r,b=box
    for lane in lanes:
        if lane is not item and lane["point"]:
            x,y=lane["point"]
            if l-gap <= x <= r+gap and t-gap <= y <= b+gap:
                return True
    return any(l<=right and r>=left and t<=bottom and b>=top
               for _,(left,top,right,bottom),_,_ in labels)


def place(image, lanes, guides, theme, issues, label_side="top"):
    """Short local leaders plus an external key when direct labels do not fit."""
    w, h = image.size
    fonts = resolve_fonts()
    size = max(13, min(48, round(w * theme["size"])))
    f = font(size, fonts=fonts)
    small = font(max(11, round(size * .8)), fonts=fonts)
    gap = max(4, size // 3)
    line_h = round(size * 1.55)
    stroke = max(1, size // 11)
    active = [d for d in lanes if d["point"] and d["kind"] != "empty"]
    # A mixed layout may put a key next to a real numeric ID. Reserve a
    # prefix not used by any displayed label; all-key layouts stay numeric.
    prefix = ""
    if not theme["keyed"]:
        prefix = "#"
        while any(caption(d, theme["details"]).startswith(prefix) for d in active):
            prefix += "#"
    groups = {}
    for item in active:
        groups.setdefault(item["row"], []).append(item)
    for row in groups.values():
        row.sort(key=lambda d: d["point"][int(label_side in ("left","right"))])
    labels, legend = [], []
    order = 0
    token_fonts = {}
    for row in groups.values():
        for i, item in enumerate(row):
            order += 1
            token = prefix + str(order)
            x, y = item["point"]
            # Publish a key only if the corresponding leader fits on the image.
            legend_entry = None
            if label_side in ("left", "right"):
                title = caption(item, theme["details"])
                wrap = split_lines(title, f, max(8*size,w//3))
                if theme["keyed"] or len(wrap) > 2:
                    legend_entry = f"{token}   {item['row']}/{item['well']}    {title.replace(chr(10), ' · ')}"
                    wrap = [token]
                bw = max(int(f.getlength(t)+.99) for t in wrap) + 2*gap
                bh = line_h*len(wrap)
                l = x-gap-size-bw if label_side=="left" else x+gap+size
                r,t,b = l+bw,y-bh//2,y+(bh+1)//2
                box=(min(x,l),t,max(x,r),b)
                if _blocked(box, item, lanes, labels, gap):
                    item["visible_text"]=[]
                    issues.append(f"{item['row']}/{item['well']} 侧面文字或引线过密，已略去，请复核。")
                    continue
                item["visible_text"]=wrap
                labels.append((item,box,(l,t,r,b),f))
                if legend_entry:
                    legend.append(legend_entry)
                continue
            left = (x + row[i-1]["point"][0]) // 2 if i else 0
            right = (x + row[i+1]["point"][0]) // 2 if i+1 < len(row) else w
            width = 2 * min(x-left, right-x) - 4*gap
            title = caption(item, theme["details"])
            wrap = split_lines(title, f, max(2*size, width))
            key = item["row"] + "/" + item["well"]
            chosen, pad = f, gap
            if theme["keyed"] or len(wrap) > 2 or any(f.getlength(t) > width for t in wrap):
                legend_entry = f"{token}   {key}    {title.replace(chr(10), ' · ')}"
                wrap = [token]
                pad = 1
                # A narrow physical pitch should affect just the compact key,
                # not shrink the entire photograph or all legend text.
                pitch = 2 * min(x-left if i else w, right-x if i+1 < len(row) else w)
                key_size = min(size, max(10, int((pitch-4)*size/max(1,f.getlength(token)))))
                if key_size not in token_fonts:
                    token_fonts[key_size] = font(key_size, fonts=fonts)
                chosen = token_fonts[key_size]
            item["visible_text"] = wrap
            bw = max(int(chosen.getlength(t)+.99) for t in wrap) + 2*pad
            bh = line_h * len(wrap)
            t = y + size + gap if label_side=="bottom" else y - size - gap - bh
            text_box=(x-bw//2,t,x+(bw+1)//2,t+bh)
            box=(text_box[0],min(t,y),text_box[2],max(t+bh,y))
            if _blocked(box, item, lanes, labels, gap):
                issues.append(f"{key} 的文字或引线过密，请按局部原图复核。已略去冲突标记。")
                item["visible_text"] = []
                continue
            labels.append((item,box,text_box,chosen))
            if legend_entry:
                legend.append(legend_entry)
    side_widths = [0, 0]
    vertical = [[], []]
    for d in guides:
        side = int(d["marker_x"] >= w/2)
        label = f"{d['row']}/{d['well']}  {d['display_label']}"
        if len(label.splitlines()) > 1 or small.getlength(label) > max(450,w):
            issues.append(f"{d['row']}/{d['well']} 标尺标签过长或有换行，本条未绘制。")
            d["drawn"] = False
            continue
        d["drawn"] = True
        side_widths[side] = max(side_widths[side], int(small.getlength(label))+5*gap)
        vertical[side].append((d["pixel"], label, d))
    top = max([0] + [gap-rect[1] for _, rect, _, _ in labels])
    bottom = max([0]+[rect[3]+gap-h for _,rect,_,_ in labels])
    for side in vertical:
        last = -line_h
        for y, text, d in sorted(side, key=lambda k:k[0]):
            # Ordered, spaced gutter lines permit distinct co-located measurements.
            pos = max(last+line_h, y, line_h//2)
            d["label_y"] = pos
            bottom = max(bottom, pos+line_h-h)
            last = pos
    dx = max([0] + [gap-rect[0] for _,rect,_,_ in labels]) + side_widths[0]
    right = max([w] + [rect[2]+gap for _,rect,_,_ in labels]) + side_widths[1]
    canvas_w = max(dx + right, 16*size if legend else 0)
    # Keep the key outside the photograph. Preserve even very long labels.
    cols = max(1, min(5, canvas_w // (16*size)))
    col_width = canvas_w//cols
    ybase = top+h+bottom
    entries = []
    for start in range(0,len(legend),cols):
        block = [split_lines(s, small, col_width-4*gap) for s in legend[start:start+cols]]
        for col,lines in enumerate(block):
            entries.extend((col*col_width+gap*2,ybase+gap+j*line_h,t) for j,t in enumerate(lines))
        ybase += gap+max(map(len,block))*line_h
    if canvas_w * ybase > 100_000_000:
        raise ValueError("画布过大，请缩短显示名或分区域复核。")
    out = Image.new("RGB", (canvas_w, ybase), theme["background"])
    out.paste(image, (dx, top))
    draw = ImageDraw.Draw(out)
    for item, _, (l,t,r,b), chosen in labels:
        px,y = item["point"]
        tx,ty = min(max(l,px),r),min(max(t,y),b)
        color = theme.get(item["kind"], theme["muted"])
        cx = dx + (l+r)//2
        draw.rounded_rectangle((l+dx, t+top, r+dx, b+top), gap, fill=theme["background"])
        for j,text in enumerate(item["visible_text"]):
            draw.text((cx,t+top+line_h*(j+.5)),text,font=chosen,fill=color,anchor="mm")
        draw.line((tx+dx,ty+top,px+dx,y+top),fill=theme["background"],width=stroke+2)
        draw.line((tx+dx,ty+top,px+dx,y+top),fill=color,width=stroke)
        draw.ellipse((px+dx-stroke,y+top-stroke,px+dx+stroke,y+top+stroke), fill=color)
        item["label_size"] = chosen.size
        item["label_box"] = (l+dx, t+top, r+dx, b+top)
    for side, rows in enumerate(vertical):
        direction = 1 if side else -1
        edge = dx + (w if side else 0)
        for y,label,d in rows:
            pos = d["label_y"]+top
            x = dx+d["marker_x"]
            draw.text((edge+direction*4*gap,pos),label,font=small,anchor="lm" if side else "rm",fill=theme["text"])
            draw.line((edge,top+y,edge+direction*3*gap,pos),fill=theme["control"],width=stroke)
            # The short tick stays by its own marker, never spanning intervening samples.
            draw.line((x+direction*gap,top+y,x+direction*2*gap,top+y),
                      fill=theme["control"],width=stroke+1)
    for x,y,text in entries:
        draw.text((x,y),text,font=small,fill=theme["text"],anchor="lt")
    return out, dict(origin=[dx,top], font_size=size, fonts=fonts, legend=legend)


def review_strips(image, drawn, lanes, style, folder):
    """Pair untouched and annotated strips at 1:1 in the same display orientation."""
    dx, dy = style["origin"]
    pad = max(30, style["font_size"] * 2)
    rows = {}
    for d in lanes:
        if d["point"] and not d.get("conflict"):
            rows.setdefault(d["row"], []).append(d)
    folder.mkdir()
    panels = []
    for number, (row, items) in enumerate(rows.items(), 1):
        # Split by width with overlap so the edge of one panel is visible on the next.
        y0 = max(0, min(i["point"][1] + dy - pad * 3 for i in items))
        y1 = min(drawn.height, max(i["point"][1] + dy + 3*pad for i in items))
        for left in range(0, dx + image.width, 1100):
            right = min(drawn.width, left + 1200)
            wells = [i["well"] for i in items if left <= i["point"][0] + dx < right]
            if not wells:
                continue
            cut = (left, y0, right, y1)
            region = (left-dx, y0-dy, right-dx, y1-dy)
            compare = Image.new("RGB", (right-left, 2*(y1-y0)+2), "#789093")
            compare.paste(image.crop(region), (0, 0))
            compare.paste(drawn.crop(cut), (0, y1-y0+2))
            path = folder / f"row-{number}-{left}.png"
            compare.save(path)
            panels.append(dict(row=row, wells=wells, path="review/"+path.name, canvas_box=cut, scale=1))
    return panels
