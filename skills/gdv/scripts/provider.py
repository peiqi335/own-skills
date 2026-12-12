"""GDV provider. Input bytes stay outside the website, including strict runs."""
from html import escape
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import gallery
import render_gdv as strict

ROOT = Path(__file__).resolve().parents[1]
ERRORS = (ValueError, OSError, ImportError, KeyError, TypeError, ET.ParseError,
          subprocess.SubprocessError, ArithmeticError)


def add_options(parser):
    parser.add_argument('--mode', choices=('auto', 'gallery', 'strict', 'archive', 'check'), default='auto')
    parser.add_argument('--style', choices=tuple(gallery.LAYOUT), help='普通图册版式')
    parser.add_argument('--font', help='显式指定字体')
    parser.add_argument('--font-sha256', help='锁定字体文件摘要，需 fc-match')
    parser.add_argument('--width', type=int, help='严格版当次画布宽度，1000–10000 px')
    parser.add_argument('--profile', type=Path, help='严格证据图的本地版式文件')
    parser.add_argument('--audit-linux', action='store_true', help='仅严格版，记录 Linux 深度环境检查')


def doctor():
    issues = []
    for file in ('assets/gdv.css', 'assets/layouts.json', 'assets/render_profile.json',
                 'examples/synthetic/spec.json', 'examples/synthetic/tracks.svg',
                 'examples/synthetic/metadata.json'):
        if not (ROOT / file).is_file():
            issues.append('缺少 GDV 资源 ' + file)
    for name in ('PIL', 'tinycss2', 'cairosvg'):
        try:
            __import__(name)
        except (ImportError, OSError):
            issues.append('无法加载 ' + name + '，制图请检查 requirements.txt 与系统 Cairo。仍可单独归档。')
    if shutil.which('fc-match'):
        try:
            if gallery.font_check(gallery.DEFAULT, '轨道图').get('missing'):
                issues.append('默认字体不覆盖中文，请配置中文字体或指定 --font')
        except ERRORS:
            issues.append('请检查系统字体和 Fontconfig')
    return issues


def demo():
    return [ROOT / 'examples/synthetic/spec.json']


def check_export(path, label):
    try:
        (w, h), _ = gallery.inspect_file(path)
    except (ValueError, OSError, ET.ParseError, ArithmeticError):
        return 'incomplete'
    return 'ready' if w*h <= 32000000 and max(w,h) <= 16000 else 'incomplete'


def _text(value):
    """Do not publish workstation file locations copied into titles or notes."""
    text = str(value)
    text = re.sub(r'(?i)(?:file:/+|[a-z]:[\\/]|\\\\|(?<![:/\w])/(?:home|Users|tmp|var|mnt|media|private|opt)/)\S*',
                  '[本地路径省略]', text)
    return text


def _html(value):
    return escape(_text(value))


def _public_info(value):
    """Remove local locations even when they occur in optional audit metadata."""
    if isinstance(value, dict):
        return {k: _public_info(v) for k, v in value.items()
                if k not in {'path', 'system_root_relative', 'executable', 'directory'}
                and not re.match(r'^(?:[/\\]|[a-zA-Z]:[/\\])', k)}
    if isinstance(value, list):
        return [_public_info(item) for item in value]
    if isinstance(value, str):
        if re.match(r'^(?:[/\\]|[a-zA-Z]:[/\\])', value):
            return '[本地路径省略]'
        return _text(value)
    return value


def _problem(exc):
    if isinstance(exc, ImportError):
        return '缺少图形依赖，请在本技能解释器中安装 requirements.txt 并核对 Cairo。'
    if isinstance(exc, (OSError, subprocess.SubprocessError)):
        return '图件、字体或系统渲染库不可用，请检查文件和本机环境。'
    return _text(str(exc))[:220] or '图形解析失败，请检查来源格式。'


def _write_artifacts(out, folder, svg):
    target = out / 'assets' / folder
    target.mkdir(parents=True, exist_ok=True)
    paths = []
    for ext in ('svg', 'png', 'pdf'):
        p = target / ('figure.' + ext)
        p.write_bytes(svg if ext == 'svg' else strict.convert_svg(svg, ext))
        paths.append(p.relative_to(out).as_posix())
    return paths


def _text_nodes(root):
    return ''.join(''.join(n.itertext()) for n in root.iter()
                   if n.tag.rsplit('}', 1)[-1] in {'text', 'tspan'})


def _font_warnings(font):
    return ['字体可能缺字，请核对标题和坐标。'] if font.get('missing') else []


def _record(number, kind, path, title):
    return dict(id=f'g{number:04d}', type='gdv.' + kind, title=_text(title), source=str(path),
                entry=None, status='ready', issues=[], summary={},
                review={'source': 'pending', 'visual': 'pending', 'scientific': 'pending'})


def _page(out, record, facts, notes, tracks=(), *, sources=(), coordinates=(), limit=''):
    """Every standalone page works from a local file URL, with no script."""
    key = record['id']
    record['entry'] = f'reports/{key}.html'
    summary = record['summary']
    rows = ''.join(f'<div><dt>{_html(k)}</dt><dd>{_html(v)}</dd></div>'
                   for k, v in facts if v is not None and v != '')

    def reading_text(value, label):
        # Retain the complete source note separately when it contains an internal
        # review state. Never turn a pending clause into an affirmative statement.
        text = _text(value).strip()
        parts = re.split(r'(?<=[。；;])', text)
        visible = [part for part in parts if not re.search(r'\bpending\b', part, re.I | re.ASCII)]
        if len(visible) != len(parts):
            record.setdefault('annotations', []).append(f'{_text(label)} · {text}')
            return escape(''.join(visible).strip().rstrip('；;'))
        return escape(''.join(visible).strip())

    def paragraphs(values, label):
        texts = dict.fromkeys(reading_text(v, label) for v in values if v)
        return ''.join(f'<p>{text}</p>' for text in texts if text)

    def fold(title, body):
        return f'<details><summary>{title}</summary>{body}</details>' if body else ''

    source_info = paragraphs(sources, '数据来源')
    if tracks:
        states = {'loaded': '已显示', 'available_empty': '窗口内无数据',
                  'unavailable': '不可用', 'source_unverified_excluded': '来源未确认，已排除'}
        evidence, body = {}, []
        for t in tracks:
            name, state = t.get('title') or t['role'], t['status']
            source = reading_text(t['evidence'], name)
            reference = f'[{evidence.setdefault(source, len(evidence)+1)}]' if source else ''
            content = reading_text(t.get('content_evidence') or '', name)
            state_text, state_code = states[state], state
            if t.get('_unmatched_empty'):
                state_text, state_code = '原图未匹配标题', '仅登记为空'
                content = '登记说明　' + content
            body.append(f'<tr><th scope="row">{_html(name)}</th>'
                        f'<td>{state_text}<small>{_html(state_code)}</small></td>'
                        f'<td>{content} {reference}</td></tr>')
        source_info += ('<div class="tracks"><table><thead><tr><th>轨道</th><th>状态</th>'
                        '<th>内容与来源</th></tr></thead><tbody>' + ''.join(body) + '</tbody></table></div>')
        source_info += ''.join(f'<p>[{n}] {text}</p>' for text, n in evidence.items())
    details = (fold('轨道信息与数据来源' if tracks else '图册信息与数据来源', source_info)
               + fold('坐标及版本说明', paragraphs(coordinates, '坐标及版本'))
               + fold('原始资料附注', paragraphs(notes, '原始资料附注')))
    if details:
        details = f'<section aria-label="来源说明">{details}</section>'
    links = []
    for file in summary['files']:
        ext = Path(file).suffix[1:].upper()
        label = ('图册 ' if file.startswith('assets/gallery/') else '') + ext
        if ext == 'JSON':
            label = '来源及渲染记录'
        links.append(f'<a href="../{file}" download>{label}</a>')
    preview = summary['preview']
    title = _html(record['title'])
    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'">
<title>{title} · GDV</title><link rel="stylesheet" href="../assets/gdv.css"></head><body id="embedded">
<main><header><a href="../index.html">← 返回目录</a><span>GDV　/　离线图件</span></header>
<h1>{title}</h1><dl>{rows}</dl><nav aria-label="成品下载">{' '.join(links)}</nav>
<figure><a href="../{preview}"><img src="../{preview}" alt="{title}"></a>
<figcaption>点击图片查看原尺寸。{_html(limit)}</figcaption></figure>
{details}</main></body></html>"""
    target = out / record['entry']
    target.parent.mkdir(exist_ok=True)
    target.write_text(html, encoding='utf-8')


def _strict(path, rec, out, args):
    strict.require(not args.style, '严格证据图请用 --profile 指定版式')
    s, root = strict.load_spec(path, input_root=getattr(args,'input_roots',{}).get(str(path)))
    rec['type'] = 'gdv.evidence'
    rec['title'] = _text(s['locus_id'] + ' · ' + s['display_name'])
    rec['summary'].update(locus=s['locus_id'], assembly=s['_assembly'], organism=_text(s['organism']),
                          accession=_text(s['_accession']), date=s['retrieved_date'],
                          synthetic=s.get('synthetic', False))
    unmatched = [t['role'] for t in s['tracks'] if t.get('_unmatched_empty')]
    if unmatched:
        rec['issues'].append('、'.join(unmatched) + ' 仅登记为空，原图未匹配轨道标题，请核对同次来源。')
    registered = args.labels.get(str(path), {}).get('organism')
    if registered and str(registered).strip().casefold() != s['organism'].strip().casefold():
        rec['summary']['identity_conflict'] = True
        rec['issues'].append('登记物种与来源材料不同，保留原物种并暂停对象关联。')
    if args.mode == 'check':
        return
    hashes = [strict.sha(p) for p in s['_input_files']]
    profile = strict.load_profile(args.profile)
    if args.width is not None:
        profile['width']['canvas_width'] = args.width
    if args.font:
        profile['font_family'] = args.font
    audit = strict.linux_audit_inputs() if args.audit_linux else None
    svg = strict.compose(s, root, profile)
    font = gallery.font_check(profile['font_family'].split(',')[0].strip(),
                              _text_nodes(ET.fromstring(svg)), args.font_sha256)
    rec['issues'].extend(_font_warnings(font))
    rec['issues'].extend(s['_track_order_warnings'])
    # Only explicitly selected fields leave the source folder. Never publish
    # the input spec, raw capture, source paths, raw URL or source SVG.
    files = _write_artifacts(out, rec['id'], svg)
    environment = strict.environment_record(svg, linux_audit=audit)
    strict.require(hashes == [strict.sha(p) for p in s['_input_files']], '渲染时来源发生变化')
    info = dict(identity=rec['summary'].copy(), input_spec_sha256=hashes[0],
                source_svg_sha256=strict.sha(s['_official_svg']), input_sha256=hashes,
                visual_review='pending', track_content_review='pending',
                marker_validation=s['_marker_validation'], coordinate_observation=s['_coordinate_observation'],
                track_order_warnings=s['_track_order_warnings'], font=font, profile=profile,
                environment=environment, renderer='gdv.evidence')
    if unmatched:
        info['unmatched_empty_tracks'] = unmatched
    log = f'assets/{rec["id"]}/provenance.json'
    strict.write_json(out / log, _public_info(info))
    files.append(log)
    rec['summary'].update(files=files, preview=files[1])
    facts = [('材料', '虚构排版示例' if s.get('synthetic') else '已保存的轨道及来源记录'),
             ('组装', f"{s['assembly_name']} · {s['_assembly']}"),
             ('序列与窗口', f"{s['_accession']} · {s['_start']:,}–{s['_end']:,} bp"),
             ('取得日期', s['retrieved_date'])]
    sources = []
    if s.get('_exons'):
        e = s['_exons']
        sources.append(f"{e['transcript']} · {e['gene']} · {e['strand']} · {e['source']}")
    limit = '仅供版式演示。' if s.get('synthetic') else '公共参考轨道仅展示所选窗口。'
    if any(t['status'] in ('unavailable', 'source_unverified_excluded') for t in s['tracks']):
        limit += '部分轨道未展示，详见轨道信息。'
    if unmatched:
        limit += '部分空窗口只见于登记，未在原图中核实。'
    _page(out, rec, facts, s.get('notes', []), s['tracks'], sources=sources,
          coordinates=[s['_coordinate_observation']['note'], s['coordinate_note']], limit=limit)


def _items(inputs):
    for source in inputs:
        path = strict.lexical_path(source, kind='file')
        if path.suffix.lower() != '.json':
            yield path, {}, False
            continue
        data = strict.read_json(path)
        strict.require(isinstance(data, dict), 'GDV 清单需要 JSON 对象')
        if 'official_svg' in data:
            yield path, {}, True
            continue
        strict.require(isinstance(data.get('panels'), list) and data['panels'], '图册清单缺少 panels')
        for item in data['panels']:
            strict.require(isinstance(item, dict) and isinstance(item.get('file'), str), '图册项缺少 file')
            rel = Path(item['file'])
            strict.require(not rel.is_absolute() and '..' not in rel.parts, '图册只接受清单内的相对路径')
            yield strict.lexical_path(path.parent / rel, path.parent, 'file'), item, False


def _archive(path, rec, out):
    target = f'originals/{rec["id"]}.bin'
    (out / 'originals').mkdir(exist_ok=True)
    with path.open('rb') as src, (out / target).open('xb') as dst:
        shutil.copyfileobj(src, dst)
    strict.require(strict.sha(out / target) == strict.sha(path), '归档时来源发生变化')
    rec['type'] = 'gdv.archive'
    rec['summary'].update(files=[target], sha256=strict.sha(path))


def _gallery(panels, out, args):
    family = args.font or gallery.DEFAULT
    style = args.style or ('compare' if len(panels) > 1 else 'reading')
    text = ''.join(p['title'] + p['note'] + (_text_nodes(p['root']) if p['root'] is not None else '')
                   for p in panels)
    font = gallery.font_check(family, text, args.font_sha256)
    strict.require_cairo()
    svg = gallery.layout(panels, style, family)
    files = _write_artifacts(out, 'gallery', svg)
    info = dict(style=style, font=font, visual_review='pending',
                environment=strict.environment_record(svg),
                sources=[{'record': p['record']['id'], 'sha256': p['hash'], 'size': p['size']}
                         for p in panels])
    log = 'assets/gallery/provenance.json'
    strict.write_json(out / log, _public_info(info))
    files.append(log)
    for p in panels:
        rec = p['record']
        strict.require(p['hash'] == strict.sha(p['path']), '图册来源发生变化，请重新核对')
        rec['issues'].extend(_font_warnings(font))
        rec['summary'].update(files=[p['preview'], *files], preview=p['preview'], style=style)
        w, h = p['size']
        _page(out, rec, [('类别', '普通图册'), ('原有画面', f'{w} × {h} px'),
                         ('版式', style), ('物种', rec['summary'].get('organism'))],
              [p['note']] if p['has_note'] else [],
              sources=['独立预览与合图采用栅格画面。图册下载包含本组全部图件，原始文件留在资料目录。'],
              limit='各图独立缩放，不能直接比较屏幕距离。' if len(panels) > 1 else '仅展示已有画面。')


def build(inputs, out, args):
    records, panels = [], []
    if args.mode not in ('check', 'archive'):
        (out / 'assets').mkdir(exist_ok=True)
        shutil.copyfile(ROOT / 'assets/gdv.css', out / 'assets/gdv.css')
    for n, (path, item, is_spec) in enumerate(_items(inputs), 1):
        label = args.labels.get(str(path), {})
        title = item.get('title') or label.get('title') or path.stem
        rec = _record(n, 'gallery', path, title)
        records.append(rec)
        try:
            if args.mode == 'archive':
                strict.require(not is_spec and path.suffix.lower() in gallery.FORMATS,
                               '原件归档仅接受明示图片，请直接提供原图')
                _archive(path, rec, out)
                continue
            if is_spec:
                strict.require(args.mode != 'gallery', '整份严格 spec 不可降级，普通展示请另给图片')
                _strict(path, rec, out, args)
                continue
            strict.require(args.mode != 'strict', '严格版需要完整 spec，请提供明确来源记录')
            strict.require(not args.profile and args.width is None and not args.audit_linux, '普通图册不接收严格版配置')
            strict.require(path.suffix.lower() in gallery.FORMATS, '图册需要 SVG、PNG、JPEG 或单帧 TIFF')
            before = strict.sha(path)
            size, root = gallery.inspect_file(path)
            w, h = size
            strict.require(w*h <= 32000000 and max(w,h) <= 16000, '单图超过安全画布大小，请拆分后提交')
            rec['summary']['size'] = list(size)
            if label.get('organism'):
                rec['summary']['organism'] = _text(label['organism'])
            if args.mode == 'check':
                continue
            preview = f'assets/{rec["id"]}.png'
            (out / preview).write_bytes(gallery.preview(path, root, w, h))
            panels.append(dict(path=path, root=root, size=size, title=rec['title'], has_note=bool(item.get('note')),
                               note=_text(item.get('note') or '仅展示已有画面，来源待核'),
                               record=rec, preview=preview, hash=before))
        except ERRORS as exc:
            rec.update(status='error', entry=None)
            rec['issues'].append(_problem(exc))
    strict.require(records, '未收到可处理的 GDV 输入')
    if panels:
        _gallery(panels, out, args)
    if all(r['status'] == 'error' for r in records):
        raise ValueError('；'.join(r['issues'][0] for r in records[:3]))
    return records
