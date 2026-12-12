"""General local gallery. Never promote a partial collection into a verified spec."""
import base64
import io
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET

import render_gdv as strict

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = strict.read_json(ROOT/'assets/layouts.json')
FORMATS = {'.svg', '.png', '.jpg', '.jpeg', '.tif', '.tiff'}
DEFAULT = 'Noto Sans CJK SC'


def font_check(family, text, lock=None):
    """Report the matched face and its advertised codepoints, not guessed fallback."""
    strict.require(re.fullmatch(r'[\w .-]{1,100}', family), '字体名称不合法')
    tool = shutil.which('fc-match')
    if not tool:
        strict.require(not lock, '锁定字体需要 fc-match，请安装 Fontconfig')
        return dict(request=family, status='未核实字体映射，需目检')
    raw = subprocess.check_output([tool, '-f', '%{file}\n%{index}\n%{family}\n%{charset}', family],
                                  text=True, encoding='utf-8', timeout=15)
    strict.require(raw.count('\n') >= 3, '未发现可用字体')
    path, index, resolved, chars = raw.split('\n', 3)
    digest = strict.sha(path)
    strict.require(not lock or digest == lock, '实际字体文件与锁定摘要不同')
    ranges = [[int(x,16) for x in r.split('-')] for r in chars.split()]
    missing = sorted({c for c in text if not c.isspace() and
                      not any(r[0] <= ord(c) <= r[-1] for r in ranges)})
    strict.require(not lock or not missing, '锁定字体缺少所需字符')
    return dict(request=family, matched=resolved, face=index, sha256=digest,
                missing=missing, substituted=family.casefold() not in resolved.casefold().split(','),
                status='缺字，请核对' if missing else '已核对请求字体的字符表')


def inspect_file(source):
    from PIL import Image
    if source.suffix.lower() == '.svg':
        root = strict.safe_svg(source)
        vb = root.get('viewBox')
        if vb:
            _, _, w, h = map(float, re.split(r'[,\s]+', vb.strip()))
        else:
            w,h = (float(root.get(k,'').removesuffix('px')) for k in ('width','height'))
        strict.require(0 < w <= 100000 and 0 < h <= 100000 and 0.01 < w/h < 500, '画布尺寸异常')
        return (max(1,round(w)), max(1,round(h))), root
    with Image.open(source) as im:
        strict.require(getattr(im,'n_frames',1)==1, '多帧图像请先提供需显示的单帧')
        strict.require(im.format in {'PNG', 'JPEG', 'TIFF'}, '栅格格式须为 PNG、JPEG 或单帧 TIFF')
        size = im.size
        im.verify()
        return size,None


def preview(path, root, width, height):
    if root is not None:
        # Separate surfaces keep nested CSS and duplicate SVG identifiers local to each input.
        from cairosvg.surface import PNGSurface
        return PNGSurface.convert(bytestring=ET.tostring(root, encoding='utf-8'),
                                  output_width=width, output_height=height, url_fetcher=strict.offline_fetch)
    from PIL import Image
    with Image.open(path) as im:
        thumb = im.convert('RGBA')
        thumb.info.clear()
        thumb.thumbnail((width,height), Image.Resampling.LANCZOS)
        buf=io.BytesIO()
        thumb.save(buf,format='PNG')
        return buf.getvalue()


def lines(text, limit):
    current, used = '', 0
    for c in text:
        size = 1 if unicodedata.east_asian_width(c) in 'WF' else 0.68
        if used + size > limit or c == '\n':
            yield current
            current, used = '', 0
        if c != '\n':
            current += c
            used += size
    if current:
        yield current


def layout(panels, style, family):
    cfg = LAYOUT[style]
    margin, cols, font = cfg['margin'], min(len(panels),cfg['columns']), cfg['font']
    width = cfg['width'] or max(x['size'][0] for x in panels) + 2 * margin
    width = max(width, 420)
    cell = (width - (cols+1)*margin)//cols
    root = ET.Element('{%s}svg'%strict.NS)
    bg = ET.SubElement(root,'rect',fill='white',width=str(width))
    y = margin
    for start in range(0,len(panels),cols):
        bottom = y
        for index,panel in enumerate(panels[start:start+cols]):
            x = margin + index*(cell+margin)
            y0 = y
            for label,color in [(panel['title'],'#133c48'),(panel['note'],'#426764')]:
                for value in lines(label,cell/font-1):
                    y0 += int(font*1.46)
                    ET.SubElement(root,'text',x=str(x), y=str(y0),fill=color,
                                  **{'font-family':family,'font-size':str(font)}).text=value
            y0 += font
            w,h = panel['size']
            if style!='original':
                w,h=cell,max(1,round(h*cell/w))
            strict.require(width*(y0+h+margin)<=40000000 and width<=16000 and y0+h<=16000,
                           '画布过大，请分成多组或选用紧凑版')
            png=preview(panel['path'],panel['root'],w,h)
            ET.SubElement(root,'image',x=str(x),y=str(y0),width=str(w),height=str(h),
                          **{'{http://www.w3.org/1999/xlink}href':'data:image/png;base64,'+base64.b64encode(png).decode()})
            bottom=max(bottom,y0+h)
        y=bottom+margin
    root.attrib.update(width=str(width), height=str(y), viewBox=f'0 0 {width} {y}')
    bg.set('height',str(y))
    return ET.tostring(root,encoding='utf-8')
