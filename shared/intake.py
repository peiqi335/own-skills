"""Recognize file content and explicit registrations, not naming conventions."""
import csv
import json
import os
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from . import PRODUCERS
from .contract import read, require, safe, local, digest

IMAGES = {'.svg','.png','.jpg','.jpeg','.tif','.tiff'}
REGISTERS = {'links.csv','文件登记.csv','links.json'}
# A standalone delivery contains both files. Its site includes input-level notes.
MANIFESTS = ('site.json','result-set.json')
ALIASES = dict(相对路径='file', 档案编号='assay', 类别='dataset', 登记物种='organism', 物种代码='species_code',
               中文名='species_label', 本次文件SHA256='sha256', 项目='namespace', 对象='subject', 目标='is_target')


def units(module, path):
    """Count physical query/report units, not hits or biological conclusions."""
    if module=='blastn':
        try:
            text = path.read_text(encoding='utf-8-sig')
            if '<!ENTITY' in text or re.search(r'<!DOCTYPE[^>]*\[', text):
                return None
            xml = ET.fromstring(text)
            if xml.tag=='BlastOutput':
                return len(xml.findall('BlastOutput_iterations/Iteration')) or None
            if xml.tag.split('}')[-1] in {'BlastOutput2','BlastXML2'}:
                return sum(n.tag.split('}')[-1]=='BlastOutput2' for n in xml.iter()) or None
        except (ValueError,ET.ParseError,LookupError):
            pass
        return None
    if module=='gdv' and path.suffix.lower()=='.json':
        data = read(path)
        if 'panels' in data and 'official_svg' not in data:
            return len(data['panels'])
    return 1


def labels_from(files, notes, allowed):
    labels = {}
    for src in sorted(files):
        require('.git' not in src.parts and src.suffix.lower() in ('.json','.csv'), '不允许此登记文件')
        if src.suffix.lower() == '.csv':
            with src.open(encoding='utf-8-sig',newline='') as handle:
                rows = list(csv.DictReader(handle))
        else:
            raw = read(src)
            rows = raw['records'] if isinstance(raw,dict) else raw
        require(isinstance(rows,list),'登记文件需要逐项列出 records')
        for row in rows:
            require(isinstance(row,dict),'登记记录必须是对象')
            data = {ALIASES.get(k,k):v for k,v in row.items() if v is not None and v != ''}
            name = safe(data.pop('file'))
            p = src.parent/name
            if p not in allowed or '.git' in p.parts:
                notes.append('登记项不在输入范围内，未读取 · '+p.name)
                continue
            p = local(p)
            issue = None
            if not p.is_file():
                notes.append('登记缺件 · '+p.name)
                continue
            if data.get('sha256') and digest(p) != data['sha256'].lower():
                issue = '登记摘要不一致'
            if 'selected' in data:
                if src.suffix.lower()=='.csv':
                    require(data['selected'] in ('true','false','1','0','是','否'),'登记的选用状态无效')
                    data['selected'] = data['selected'] in ('true','1','是')
                require(type(data['selected']) is bool,'selected 应为布尔值')
            if 'is_target' in data:
                flag = str(data['is_target']).casefold()
                if flag not in ('true','false','1','0','是','否'):
                    issue = '目标属性未确认'
                else:
                    data['is_target'] = flag in ('true','1','是')
            for k in ('registered','subjects'):
                if k in data and isinstance(data[k],str):
                    data[k] = json.loads(data[k])
            require(isinstance(data.get('registered',{}),dict) and isinstance(data.get('subjects',[]),list),
                    '登记的参数或对象列表格式无效')
            require(all(isinstance(data.get(k,''),str) for k in (
                'assay','namespace','subject','label','organism','database','species_code','species_label','dataset')),
                '标识或名称请使用文字并保留前导零')
            if str(p) in labels and labels[str(p)] != data:
                issue = '同一文件有不同登记'
            if issue:
                data = {'mapping_issue':issue, 'module':data.get('module'), 'selected':False}
            labels[str(p)] = data
    return labels


def walk(root):
    if root.is_file():
        yield root
        return
    require(root.is_dir(), f'找不到输入 {root.name}')
    for folder, dirs, names in os.walk(root, onerror=lambda e: (_ for _ in ()).throw(e)):
        base = Path(folder)
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d != '.git' and not (base/d).is_symlink())
        for key in MANIFESTS:
            if key in names:
                dirs[:] = []
                # A finished site inside a raw input tree belongs to a separate
                # delivery. Only read it when named explicitly as an input.
                if base == root:
                    yield local(base/key)
                break
        else:
            for name in sorted(names):
                if not name.startswith('.') and not (base/name).is_symlink() and (base/name).is_file():
                    yield local(base/name)


def inspect(inputs, register=None, native=None, packages_only=False, audit=None):
    notes, modules, files, configs, used = [], [], [], [], set()
    for path in inputs:
        require('.git' not in path.parts, '受保护的输入位置')
        if packages_only:
            if path.is_dir():
                for key in MANIFESTS:
                    candidate = local(path/key)
                    if candidate.exists():
                        path = candidate
                        break
            require(path.name in MANIFESTS and path.is_file(),
                    'assemble 只接受已有标准成果或站点目录')
        files.extend(walk(path))
    files = list(dict.fromkeys(files))
    registers = {register} if register else {p for p in files if p.name in REGISTERS}
    groups = {name:[] for name in PRODUCERS}
    labels = labels_from(registers,notes,set(files)-registers)
    managed = set()
    for reg in registers:
        if reg.name=='links.json':
            body = read(reg)
            if isinstance(body,dict) and body.get('kind')=='research-materials':
                require(body.get('version')==1,'材料登记版本不兼容')
                managed.add(reg.parent)
    held = sum(1 for row in labels.values() if row.get('selection_pending') is True
               and row.get('selected') is False)
    if held:
        notes.append(f'另有 {held} 份归档材料尚未选用，请核对交接进度或同名文件登记')
    order = {path:n for n,path in enumerate(labels)}
    files.sort(key=lambda p:order.get(str(p),len(order)))
    versions, counts, excluded, unavailable = {}, {}, [], set()

    def add(module,path):
        counts[module] = counts.get(module,0)+1
        row = labels.get(str(path),{})
        rel = next((path.relative_to(p).as_posix() for p in inputs if p.is_dir() and path.is_relative_to(p)),path.name)
        if row.get('mapping_issue') or (row.get('module') and row['module']!=module):
            notes.append((row.get('mapping_issue') or '登记与文件类型不符')+'，未采用 · '+path.name)
            excluded.append(dict(file=rel, reason='登记不一致'))
        elif row.get('selected') is False:
            excluded.append(dict(file=rel, reason='不作为本次主输入'))
        else:
            groups[module].append(path)

    for path in files:
        if path in registers or path.suffix.lower() != '.json':
            continue
        row = labels.get(str(path),{})
        if row.get('selected') is False or row.get('mapping_issue'):
            if row.get('module')=='gdv' and (row.get('subject') or row.get('mapping_issue')):
                add('gdv',path)
            elif row.get('mapping_issue'):
                notes.append(row['mapping_issue']+'，未采用 · '+path.name)
            unavailable.add(path)
            continue
        if path.name == 'result-set.json':
            modules.append(path.parent)
            continue
        if path.name == 'site.json':
            try:
                obj = read(path)
                require(isinstance(obj,dict) and obj.get('kind')=='research-site'
                        and re.fullmatch(r'1[.]\d+',str(obj.get('schema_version','')))
                        and not obj.get('requires') and isinstance(obj.get('modules'),list) and obj['modules']
                        and isinstance(obj.get('notes',[]),list)
                        and all(isinstance(issue,str) for issue in obj.get('notes',[])),
                        '无法识别站点协议')
                for issue in obj.get('notes',[]):
                    if issue.strip():
                        clean = re.sub(r'(?i)(?:file:/+|[a-z]:[\\/]|/(?:home|Users|tmp|mnt|input|work)/)\S*','[路径省略]',issue)
                        notes.append(clean if clean.startswith('原站提示 · ') else '原站提示 · '+clean)
                for item in obj['modules']:
                    try:
                        key = safe(item['manifest'])
                        require('.git' not in Path(key).parts, '受保护位置')
                        doc = local(path.parent/key)
                        require(doc.name=='result-set.json' and digest(doc)==item['sha256'],'站点描述已变化')
                        modules.append(doc.parent)
                    except (ValueError, OSError, KeyError, TypeError):
                        notes.append('原站模块损坏或缺失，未接入 · '+path.parent.name)
            except (ValueError, OSError, KeyError, TypeError):
                notes.append('无法读取站点或协议不兼容 · '+path.parent.name)
            continue
        try:
            info = read(path)
        except (ValueError,UnicodeError):
            notes.append('JSON 无法读取 · '+path.name)
            continue
        if not isinstance(info, dict):
            continue
        if 'official_svg' in info:
            configs.append(path)
            if info.get('locus_id'):
                versions.setdefault((labels.get(str(path),{}).get('namespace',''),str(info['locus_id'])),[]).append(path)
            used.update(Path(os.path.abspath(path.parent/info[k])) for k in ['official_svg','chromosome_metadata','product_report','assembly_info']
                        if isinstance(info.get(k),str))
            for key in ('titleless_export','primer_evidence'):
                obj = info.get(key, {})
                if isinstance(obj,dict):
                    item = obj.get('page_capture') or (obj.get('source') or {}).get('path')
                    if isinstance(item,str):
                        used.add(Path(os.path.abspath(path.parent/item)))
        elif isinstance(info.get('panels'),list):
            configs.append(path)
            used.update(path.parent/v['file'] for v in info['panels'] if isinstance(v,dict) and isinstance(v.get('file'),str))
        elif path.name in ('manifest.json','status.json') and not managed:
            notes.append('旧格式仅作参考，请用文件登记表明确对应关系 · ' + path.name)
    for options in versions.values():
        chosen = [p for p in options if labels.get(str(p),{}).get('selected') is True]
        ambiguous = [p for p in options if labels.get(str(p),{}).get('selected') is not False]
        if len(ambiguous)>1:
            if len(chosen)!=1 or any(str(p) not in labels for p in ambiguous):
                notes.append('同一对象有多个未明确取舍的 GDV 版本 · '+', '.join(p.name for p in ambiguous))
            for path in ambiguous:
                if len(chosen)!=1 or path!=chosen[0]:
                    labels[str(path)] = dict(labels.get(str(path),{}),selected=False)
    notes[:] = list(dict.fromkeys(notes))
    for path in files:
        if path in used or path in registers or path in unavailable:
            continue
        ext = path.suffix.lower()
        if path in configs:
            add('gdv',path)
        elif ext in IMAGES:
            row = labels.get(str(path),{})
            if ((native=='gdv' and not any(path.is_relative_to(p) for p in managed))
                    or path in inputs or row.get('module')=='gdv' or row.get('mapping_issue')):
                add('gdv',path)
            elif row.get('selected') is not False:
                notes.append('未确认图片用途，未自动归类为 GDV · '+path.name)
        elif ext in ('.html','.htm'):
            with path.open('rb') as f:
                chunk = f.read(1024*512).lower()
            if path.name=='index.html' and b'http-equiv="refresh"' in chunk and path not in inputs:
                continue
            if native=='primer-blast' or labels.get(str(path),{}).get('module')=='primer-blast' or any(k in chunk for k in (b'primer-blast',b'prpairinfo',b'prpairdtl',b'primer blast')):
                add('primer-blast',path)
            else:
                notes.append('未识别的网页 · '+path.name)
        elif ext in ('.xml','.xml2'):
            add('blastn',path)
        elif ext not in ('.json',) and (path in inputs or ext in ('.asn','.zip','.mht','.mhtml')):
            notes.append('未知格式 · '+path.name)
    if audit is not None:
        expected = {}
        for name, paths in groups.items():
            if paths:
                sizes = [units(name,p) for p in paths]
                expected[name] = sum(sizes) if None not in sizes else None
        audit.update(candidates=counts, excluded=excluded,
                     expected=expected,
                     selected={k:len(v) for k,v in groups.items() if v},
                     subjects=len({(row['namespace'],s) for paths in groups.values() for p in paths
                                   for row in [labels.get(str(p),{})] if row.get('namespace')
                                   for s in (row.get('subjects') or [row.get('subject')]) if isinstance(s,str) and s}))
    return {k:v for k,v in groups.items() if v}, list(dict.fromkeys(modules)), labels, notes
