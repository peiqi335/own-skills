"""Published records and resources only. No executable entrypoints from input."""
import hashlib
import json
import os
import posixpath
import re
import unicodedata
from collections import defaultdict, deque
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, unquote
from xml.etree import ElementTree as ET

from . import PRODUCERS, PROTOCOL


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda: f.read(262144), b''):
            h.update(part)
    return h.hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n'


def write(path, data):
    with path.open('x', encoding='utf-8', newline='\n') as f:
        f.write(encode(data) if not isinstance(data, str) else data)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def local(path):
    p = Path(os.path.abspath(path))
    for part in (*p.parents, p):
        require(not part.is_symlink() and not getattr(part, 'is_junction', lambda: False)(),
                f'不跟随目录或文件链接 {part.name}')
    return p


def safe(name):
    require(isinstance(name, str) and len(name) <= 1024 and name and
            not re.search(r'[\\:\x00-\x1f<>|"?*#%]', name), '无效资源路径')
    p = PurePosixPath(name)
    require(p.parts and p.as_posix() == name and not p.is_absolute() and
            all(x not in ('.', '..') and not x.endswith((' ', '.')) and
                not re.fullmatch(r'(CON|NUL|AUX|PRN|COM\d|LPT\d)(\..*)?', x, re.I)
                for x in p.parts), f'不安全的相对路径 {name}')
    return name


def check_css(css):
    require(not re.search(r'@import|url\s*\(\s*(?!#)|\\|https?://', css, re.I), '样式中存在外部或未知资源')


def manual_url(url):
    p = urlsplit(url)
    return (p.scheme == 'https' and p.netloc == 'www.ncbi.nlm.nih.gov'
            and re.fullmatch(r'/tools/primer-blast/(?:index|primertool)\.cgi|/(?:nuccore|protein|nucleotide)/[\w.\-]+/?', p.path)
            and not re.search(r'[\\\s\x00-\x1f]', url))


def check_delivery(root, sets, source_root=None, *, output=None, source_links=None):
    """Check the staged static site before publishing. Never follow a network link."""
    root = local(root)
    final = local(output) if output else root
    if source_root:
        source_root = local(source_root)
    require(all(local(root/key).is_file() for key in ('checks.json', 'site.json')), '缺少站点或检查清单')
    files = read(root/'checks.json').get('files')
    site = read(root/'site.json')
    require(isinstance(files, dict) and {'index.html', 'site.json'} <= files.keys(),
            '交付清单缺少站点入口')
    counts = dict.fromkeys(PRODUCERS, 0)
    stats = dict(files=len(files), html=0, links=0, downloads=0, pages=0)
    modules, pages = [], set()
    # Each source table follows record order, including repeated queries in one file.
    # Only the producing CLI knows which exact input paths were authorized.
    originals = defaultdict(deque)
    verified = set()
    for folder, data in sets:
        base = local(folder).relative_to(root)
        manifest = (base/'result-set.json').as_posix()
        require(manifest in files, '交付清单缺少模块描述')
        modules.append(dict(manifest=manifest, sha256=files[manifest]))
        counts[data['producer']['skill']] += len(data['records'])
        for name, entry in data['files'].items():
            require(files.get((base/name).as_posix()) == entry['sha256'], '模块与站点文件摘要不符')
        for record in data['records']:
            ref = record['source_refs'][0]
            href = (source_links or {}).get((data['collection_id'], ref))
            if href:
                src = data['sources'][ref]
                originals['index.html'].append((href, src))
                for subject in set(record['subject_refs']):
                    originals[f'subjects/{subject}.html'].append(('../' + href, src))
            if record.get('entry'):
                pages.add((base/record['entry']).as_posix())
                stats['pages'] += 1
    require(site.get('modules') == modules and site.get('counts') == counts, '站点模块或记录数量不符')
    require(pages <= files.keys(), '交付清单缺少详情页')

    class Links(HTMLParser):
        def handle_starttag(self, tag, attrs):
            download = tag == 'a' and 'download' in dict(attrs)
            require(not download or dict(attrs).get('href'), '下载链接缺少目标')
            for key, value in attrs:
                if key not in ('href', 'xlink:href', 'src', 'poster') or not value:
                    continue
                if (tag, key, value) == ('iframe', 'src', 'about:blank'):
                    continue
                if tag == 'a' and key == 'href' and not download and manual_url(value):
                    continue
                parsed = urlsplit(value)
                path = unquote(parsed.path, errors='strict')
                require(not parsed.scheme and not parsed.netloc and not path.startswith('/')
                        and '\\' not in path and '\x00' not in path, '站点含非本地资源')
                if not path:  # In-page anchors and JS navigation.
                    continue
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
                if target.startswith('../'):
                    require(source_root and download and key == 'href' and originals.get(name),
                            '交付链接超出站点')
                    expected, src = originals[name].popleft()
                    require(value == expected, '原件链接与当前页面的来源登记不符')
                    original = local(final/target)
                    require(original.name == src['name'] and original.is_relative_to(source_root)
                            and original.is_file(),
                            '原件链接缺失或超出指定范围')
                    if (original, src['sha256']) not in verified:
                        require(digest(original) == src['sha256'], '原件内容与登记摘要不符')
                        verified.add((original, src['sha256']))
                else:
                    require(target in files, f'交付链接缺少目标文件 · {name}')
                    if name == 'index.html' and tag == 'a':
                        pages.discard(target)
                stats['links'] += 1
                stats['downloads'] += int(download)

    for name, sha in files.items():
        path = local(root/safe(name))
        require(path.is_file(), f'交付文件缺失 · {name}')
        if name.lower().endswith('.html'):
            raw = path.read_bytes()
            require(hashlib.sha256(raw).hexdigest() == sha, f'交付页面摘要不符 · {name}')
            parser = Links()
            parser.feed(raw.decode('utf-8-sig'))
            parser.close()
            stats['html'] += 1
        else:
            require(digest(path) == sha, f'交付文件摘要不符 · {name}')
    require(not pages, '站点入口未关联所有详情页')
    require(not any(originals.values()), '来源页缺少已登记的原件下载链接')
    return stats


class Passive(HTMLParser):
    """Only allow static module pages. The site shell and JS always come from this package."""
    def __init__(self, name, files):
        super().__init__()
        self.name, self.files = name, files

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        require(len(a) == len(attrs), '属性重复')
        require(tag not in ('iframe', 'object', 'embed', 'base', 'link:import', 'style', 'form',
                            'foreignobject', 'animate', 'set', 'frame', 'frameset', 'applet') and
                not tag.startswith('animate'), '专业页面包含主动资源 ' + tag)
        if tag == 'meta':
            require(a.get('http-equiv', '').lower() in ('', 'content-security-policy'), '不接受刷新跳转')
        if tag == 'script':
            require(a.get('type') == 'application/json' and 'src' not in a, '不导入外部脚本')
        if tag == 'link':
            require(a.get('rel') == 'stylesheet', '不允许预取资源')
        for key, value in attrs:
            require(not key.startswith('on') and key not in ('srcdoc','srcset','ping','action','formaction','xml:base','background'),
                    '专业页面包含事件或未验证的资源')
            if key == 'style' or 'url(' in (value or '').lower():
                check_css(value or '')
            if key not in ('href', 'xlink:href', 'src', 'poster') or not value:
                continue
            if tag == 'a' and key == 'href' and manual_url(value):
                continue
            p = urlsplit(value)
            require(not p.netloc and not p.scheme and not p.path.startswith('/'), '存在隐式或不允许的外部资源')
            if not p.path:
                continue
            dest = safe(posixpath.normpath(posixpath.join(posixpath.dirname(self.name), unquote(p.path))))
            require(dest == 'index.html' or dest in self.files, f'资源未登记 {dest}')


def check_asset(root, name, files):
    path = local(root / safe(name))
    require(path.is_file() and name.split('/')[0] in ('assets', 'reports', 'records', 'downloads'),
            f'成果文件缺失或不在展示目录 {name}')
    ext = path.suffix.lower()
    if ext == '.html':
        checker = Passive(name, files)
        checker.feed(path.read_text(encoding='utf-8-sig'))
        checker.close()
    elif ext == '.css':
        check_css(path.read_text(encoding='utf-8-sig'))
    elif ext == '.svg':
        from .svg import static_svg
        static_svg(path.read_bytes())
    else:
        require(ext in ('.png','.jpg','.jpeg','.pdf','.csv','.tsv','.txt','.json'), '不支持的资源 ' + name)
    return digest(path)


def validate(root, data):
    require(isinstance(data, dict) and data.get('kind') == 'research-result-set', '不是标准成果描述')
    require(re.fullmatch(r'1\.\d+', str(data.get('schema_version'))) and not data.get('requires'),
            '成果协议版本或必需特性不兼容，请使用支持该协议的版本')
    producer = data['producer']['skill']
    require(producer in PRODUCERS and isinstance(data['producer']['version'], str), '不支持的生产模块')
    require(re.fullmatch('[a-z0-9-]+', data['collection_id']), '集合编号无效')
    files = data['files']
    require(isinstance(files, dict) and len({unicodedata.normalize('NFC', x).casefold() for x in files}) == len(files),
            '成果资源存在路径冲突')
    for name, value in files.items():
        require(check_asset(root, name, files) == value['sha256'], '内容摘要不一致 ' + name)
    sources = data['sources']
    require(isinstance(sources,dict) and isinstance(data['subjects'],dict), '缺少来源或对象表')
    for source in sources.values():
        require(re.fullmatch('[0-9a-f]{64}',source['sha256']) and isinstance(source['name'],str)
                and not any(c in source['name'] for c in '/\\'), '源摘要或文件名格式错误')
    for ref, subject in data['subjects'].items():
        require(bool(subject['namespace'] and subject['id']) and isinstance(subject['label'],str)
                and ref == hashlib.sha256(encode([subject['namespace'],subject['id']]).encode()).hexdigest()[:24],
                '对象登记键不一致')
    ids = set()
    require(isinstance(data['records'], list) and data['records'], '成果缺少记录')
    for r in data['records']:
        require(r['id'] not in ids and re.fullmatch(r'[A-Za-z0-9_.-]+',r['id']), '记录编号重复或不合法')
        ids.add(r['id'])
        require(r['type'].startswith(producer + '.') and isinstance(r['title'],str), '成果类型或标题错误')
        require(r['status'] in ('ready','results','empty','waiting','error','unknown'), '结果状态不合法')
        require(r['source_refs'] and all(s in sources for s in r['source_refs']), '缺少来源引用')
        require(isinstance(r['review'],dict) and isinstance(r['issues'],list) and isinstance(r['summary'],dict), '核查信息无效')
        require(all(ref in data['subjects'] for ref in r['subject_refs']), '对象引用不存在')
        require(isinstance(r['subject_refs'], list) and all(isinstance(v,str) for v in r['issues']), '记录字段无效')
        require(isinstance(r.get('annotations',[]),list) and all(isinstance(v,str) for v in r.get('annotations',[])),
                '归档说明格式无效')
        if r.get('entry'):
            require(r['entry'] in files and r['entry'].endswith('.html'), '找不到已登记详情页')
        summary = r['summary']
        require(isinstance(r.get('namespace',''),str) and all(isinstance(summary.get(k,''),str)
                for k in ('database','organism','dataset','assay','species_code','species_label')), '分组字段类型错误')
        require('is_target' not in summary or type(summary['is_target']) is bool, '目标标记无效')
        require(isinstance(summary.get('lengths',[]),list) and
                all(type(v) is int and v>0 for v in summary.get('lengths',[])), '记录长度字段无效')
        if producer=='primer-blast':
            if 'pairs' in summary:
                pairs = summary['pairs']
                require(isinstance(pairs,list) and len(pairs)>1 and not summary.get('lengths')
                        and summary.get('unassigned') is True
                        and all(isinstance(p,dict) and isinstance(p.get('title'),str)
                                and isinstance(p.get('lengths'),list)
                                and all(type(v) is int and v>0 for v in p['lengths']) for p in pairs),
                        '多对报告应按原页分组，不得作为单对汇总')
            if summary.get('partial'):
                require(summary.get('unassigned') is True, '不完整的结果不能作为完整单对汇总')
            if summary.get('no_primers'):
                require(r['status']=='unknown' and not summary.get('lengths'), '未找到引物不能判为产物结果')
        if summary.get('identity_conflict') or summary.get('unassigned'):
            require(not r['subject_refs'], '来源冲突时不得绑定对象')
        for ref in r['subject_refs']:
            require(r.get('namespace',data['subjects'][ref]['namespace'])==data['subjects'][ref]['namespace'],
                    '对象所属项目不符')
        for f in summary.get('files', []) + ([summary['preview']] if summary.get('preview') else []):
            require(f in files, '未登记的展示资源')
        if summary.get('preview'):
            require(summary['preview'].lower().endswith(('.png','.jpg','.jpeg')), '预览图格式不安全')
    if data.get('id_method')=='sha256-v1':
        content={k:v for k,v in data.items() if k!='collection_id'}
        expected=producer+'-'+hashlib.sha256(encode(content).encode()).hexdigest()[:16]
        require(data['collection_id']==expected,'成果记录摘要已变化')
    return data


def package(root, skill, records, labels, inputs):
    require(records, '没有可交付的记录')
    # Source paths are strictly local and must not propagate into the exchange format.
    sources, subjects = {}, {}
    for record in records:
        path = local(record.pop('source'))
        require(path in inputs or (skill.name == 'gdv' and any(
            src.suffix.lower()=='.json' and path.is_relative_to(src.parent) for src in inputs)), '记录超出输入')
        label = labels.get(str(path), {})
        src = {'name': path.name, 'sha256': digest(path)}
        if label.get('source_version'):
            src['version'] = label['source_version']
        if label.get('source_date'):
            src['date'] = label['source_date']
        sid = 'src-' + hashlib.sha256(encode(src).encode()).hexdigest()[:24]
        sources[sid] = src
        record.update(source_refs=[sid],subject_refs=[])
        record.setdefault('review', {}).setdefault('visual','pending')
        record['review'].setdefault('source','pending')
        record.setdefault('issues', [])
        sm = record.setdefault('summary', {})
        if label.get('namespace'):
            record['namespace'] = label['namespace']
        if skill.name == 'primer-blast':
            db=(label.get('registered') or {}).get('PRIMER_SPECIFICITY_DATABASE')
            if db and not sm.get('database'):
                sm['database']=str(db)
                sm['database_source']='registration'
            for key in ('assay','organism','database','dataset','species_code','species_label','is_target'):
                if key in label and label[key] != '':
                    sm.setdefault(key, label[key])
        if label.get('mapping_issue') or sm.get('identity_conflict'):
            record['issues'].append(label.get('mapping_issue') or '身份冲突，未关联')
            sm['unassigned'] = True
        if sm.get('unassigned'):
            # A document-level label cannot resolve multiple or incomplete pairs.
            continue
        # IDs are project scoped. A row name or a file prefix is never a join key.
        names = label.get('subjects') or ([label['subject']] if label.get('subject') else [])
        for name in names:
            namespace = label.get('namespace','')
            if not namespace:
                record['issues'].append('缺少项目标识，未跨模块关联')
                continue
            require(isinstance(name,str) and name.strip() and isinstance(namespace,str), '对象名称无效')
            key = hashlib.sha256(encode([namespace,name]).encode()).hexdigest()[:24]
            subjects[key] = dict(namespace=namespace,id=name,label=label.get('label') or name)
            record['subject_refs'].append(key)
            record['association'] = 'explicit-register'
    files = {}
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), '不允许发布符号链接')
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            files[rel] = dict(sha256=digest(path), role='page' if rel.endswith('.html') else 'asset')
    data = dict(kind='research-result-set',id_method='sha256-v1', schema_version=PROTOCOL, producer=dict(skill=skill.name,
        version=(skill/'VERSION').read_text().strip()), subjects=subjects, records=records, sources=sources, files=files)
    data['collection_id'] = skill.name + '-' + hashlib.sha256(encode(data).encode()).hexdigest()[:16]
    validate(root, data)
    write(root/'result-set.json', data)
    return data
