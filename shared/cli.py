"""One invocation for a native result, a collection of results or a mixed workspace."""
import argparse
import ast
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from . import PRODUCERS, PROTOCOL, SITE_VERSION
from .contract import local, require, read, write, package, validate, digest, check_delivery
from .intake import IMAGES, inspect
from .website import publish

ERRORS = (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError, ImportError, subprocess.SubprocessError)


@lru_cache(maxsize=8)
def _provider_api(source):
    """Inspect sibling code without importing it, including pre-release packages."""
    functions = {f.name: f.args for f in ast.parse(source).body if isinstance(f, ast.FunctionDef)}
    for name, count in (('add_options', 1), ('build', 3), ('check_export', 2)):
        args = functions.get(name)
        if not args or None in args.kw_defaults:
            return False
        total = len(args.posonlyargs) + len(args.args)
        if total - len(args.defaults) > count or (not args.vararg and total < count):
            return False
    return True


def _compatible(skill):
    # A checkout shares a single copy. An installation must supply its own.
    shared = Path(__file__).resolve().parent
    if skill.parent != shared.parent/'skills':
        shared = skill/'scripts/shared'
    def text(path):
        path = local(path)
        return path.read_text(encoding='utf-8') if path.is_file() else ''
    return (local(skill/'scripts/run.py').is_file()
            and f'\nname: {skill.name}\n' in text(skill/'SKILL.md')
            and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?', text(skill/'VERSION').strip())
            and re.search(r"""^PROTOCOL\s*=\s*['"]1\.\d+['"]\s*$""", text(shared/'__init__.py'), re.M)
            and re.search(r"""\.add_argument\(\s*['"]--from-stdin['"]""", text(shared/'cli.py'))
            and _provider_api(text(skill/'scripts/provider.py')))


def providers(root):
    # Never search the data directory or run programs named by a result manifest.
    peers = {}
    for name in PRODUCERS:
        p = root.parent/name
        if not p.is_dir() or p.is_symlink():
            continue
        try:
            if _compatible(p):
                peers[name] = p
        except (ValueError, OSError, SyntaxError, RecursionError):
            continue
    return peers


def _environments(skill):
    """Only look in installer-owned locations, never in the input tree or PATH."""
    envs = skill.parent.parent/'own-skills-env'
    if envs.is_dir() and not envs.is_symlink():
        for ready in sorted(envs.glob(skill.name+'-*/READY'),reverse=True):
            try:
                if (not ready.is_symlink() and not ready.parent.is_symlink() and ready.is_file()
                        and ready.read_text(encoding='utf-8').splitlines()==
                        [skill.name,(skill/'VERSION').read_text(encoding='utf-8').strip()]):
                    yield ready.parent
            except (OSError, UnicodeError):
                continue
    yield None  # Current interpreter, after the project's pinned installation.
    home = Path.home()/'.local/share/own-skills'
    if home.is_dir() and not home.is_symlink():
        for folder in sorted(home.glob('[0-9]*'),reverse=True):
            if not folder.is_symlink() and (folder/'pyvenv.cfg').is_file():
                yield folder


@lru_cache(maxsize=16)
def runtime(skill):
    """Select by capability. An old environment name does not identify the skill."""
    if skill.name != 'gdv':
        return sys.executable
    for folder in _environments(skill):
        if folder is None:
            try:
                import PIL.Image, tinycss2, cairosvg
                return sys.executable
            except (ImportError, OSError, RuntimeError):
                continue
        exe = folder/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        if str(exe)==sys.executable or not exe.is_file():
            continue
        try:
            test = subprocess.run([str(exe),'-I','-B','-c',
                'import sys; sys.version_info >= (3,10) or sys.exit(1); import PIL.Image, tinycss2, cairosvg'],
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
            if test.returncode==0:
                return str(exe)
        except (OSError,subprocess.TimeoutExpired):
            continue
    return sys.executable


def native(skill, paths, labels, out, args):
    import provider
    args.labels = labels
    frozen = {p:digest(p) for p in paths}
    for p,sha in frozen.items():
        registered = labels.get(str(p),{}).get('sha256')
        require(not registered or registered.lower()==sha,'输入与本次登记不一致，请重新盘点')
    records = provider.build(paths, out, args)
    require(all(digest(p)==value for p,value in frozen.items()), '运行中输入发生变化')
    if getattr(args,'mode','') in ('archive','check'):
        for r in records:
            r['source'] = Path(r['source']).name
        if args.mode == 'archive':
            write(out/'inventory.json',records)
        return records
    return package(out,skill,records,labels,paths)


def internal(skill, out, paths, labels, roots):
    # Pass selected files via stdin, isolated from the command line and OS argv limits.
    chosen = {str(p) for p in paths}
    if skill.name == 'gdv':
        for p in paths:
            if p.suffix.lower()=='.json':
                for item in read(p).get('panels',[]):
                    chosen.add(str(p.parent / item['file']))
    job = dict(roots={k:str(v) for k,v in roots.items() if k in chosen},paths=[str(p) for p in paths],labels={k:v for k,v in labels.items() if k in chosen})
    cmd = [runtime(skill),'-B','-X','utf8',str(skill/'scripts/run.py'),'run','--from-stdin','-o',str(out)]
    sub = subprocess.run(cmd,input=json.dumps(job),text=True,encoding='utf-8',capture_output=True,timeout=180)
    if sub.returncode not in (0,2):
        raise ValueError(sub.stderr.strip()[-350:] or '专业模块无法完成')
    return validate(out,read(out/'result-set.json'))


def produce_site(dest, groups, modules, labels, notes, peers, linked, roots):
    done = {}
    def add(src, data, owned=False):
        key = data['collection_id']
        if key in done:
            require(done[key][1]==data, '不同成果共用一个集合编号')
            return
        where = dest/'modules'/key
        where.parent.mkdir(exist_ok=True)
        if owned:
            src.rename(where)
        else:
            where.mkdir()
            for rel in data['files']:
                file = where/rel
                file.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(local(src/rel),file)
            write(where/'result-set.json', data)
            validate(where,data)
        done[key] = (where,data)
    for source in modules:
        try:
            data = validate(source,read(local(source/'result-set.json')))
        except ERRORS as e:
            print('未接入的模块', source.name, e, file=sys.stderr)
            notes.append('跳过不兼容或损坏的成果 · '+source.name)
            continue
        add(source,data)
    for name, paths in groups.items():
        if name not in peers:
            notes.append(f'缺少相邻安装的 {name} 技能，未处理 {len(paths)} 份输入')
            continue
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            target = Path(tmp)/'module'
            try:
                data = internal(peers[name], target, paths, labels, roots)
            except ERRORS as exc:
                # Do not include raw local file locations in the public site.
                print(name, exc, file=sys.stderr)
                notes.append(f'{name} 处理失败，请查看命令行诊断')
                continue
            if data['collection_id'] not in done:
                linked[data['collection_id']] = paths
            add(target,data,True)
    require(done, '未找到可组装的成果。'+'；'.join(notes))
    for folder,data in done.values():
        publish(folder,[(folder,data)], [], None)
    return list(done.values())


def parser(root):
    p = argparse.ArgumentParser(description='独立制作、本地组站与离线核查')
    actions = p.add_subparsers(dest='cmd',required=True)
    from . import acquisition
    online = actions.add_parser('acquire', help='仅访问已授权的既有资料，默认只列清单')
    online.add_argument('--json', action='store_true')
    acquisition.options(online)
    for cmd in ('doctor','demo','run','site','assemble'):
        x=actions.add_parser(cmd)
        x.add_argument('--json',action='store_true')
        if cmd=='doctor':
            continue
        x.add_argument('-o','--output',type=Path)
        if cmd!='demo':
            x.add_argument('inputs',nargs='*',type=Path)
            x.add_argument('--plan',action='store_true',help='只读盘点，不生成文件')
            x.add_argument('--labels',type=Path,help='相对于登记文件的 links.csv 或 links.json')
            x.add_argument('--source-root',type=Path,help='可选，共同移动的资料与网站根目录')
        if cmd=='run':
            x.add_argument('--from-stdin', action='store_true',help=argparse.SUPPRESS)
        if cmd in ('run','demo') and sys.argv[1:2]==[cmd]:
            import provider
            provider.add_options(x)
    return p


def archive_index(paths, out):
    """Add local shortcuts only for the default layout of a managed acquisition."""
    base = out.parent
    if paths != [base/'原始资料'] or out.name!='离线结果':
        return
    record=local(base/'来源与登记'/'获取记录.json')
    if not record.is_file() or read(record).get('kind')!='research-acquisitions':
        return
    pages = {
        'index.html': ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                       '<meta name="referrer" content="no-referrer">'
                       '<meta http-equiv="refresh" content="0;url=离线结果/index.html">'
                       '<title>本地成果</title><a href="离线结果/index.html">打开离线结果</a></html>'),
        'README.md': ('# 本地科研资料\n\n[打开离线网站](离线结果/index.html)\n\n'
                      '移动时复制完整的离线结果目录。原始资料和获取记录单独私存。'
                      '网站仍可能包含研究内容和手动访问入口，分享前请核对。\n')
    }
    for name,body in pages.items():
        if not local(base/name).exists():
            write(base/name,body)


def execute(root):
    if sys.version_info < (3,10):
        raise ValueError('请使用 Python 3.10 或更高版本')
    args = parser(root).parse_args()
    if args.cmd=='acquire':
        from .acquisition import run
        return run(args, root)
    if (root.name=='gdv' and args.cmd in ('doctor','demo','run')
            and not getattr(args,'plan',False) and getattr(args,'mode',None)!='archive'
            and not os.environ.get('OWN_SKILLS_GDV_RESTARTED')):
        exe = runtime(root)
        if exe != sys.executable:
            return subprocess.run([exe,'-B','-X','utf8',str(root/'scripts/run.py'),*sys.argv[1:]],
                                  env=dict(os.environ,OWN_SKILLS_GDV_RESTARTED='1')).returncode
    peers = providers(root)
    if args.cmd=='doctor':
        errors = []
        try:
            import provider
            errors.extend(provider.doctor())
        except ERRORS as e:
            errors.append(f'专业入口或依赖不可用 {e}')
        for name in ('site.js','site.css'):
            if not (Path(__file__).parent/'assets'/name).is_file():
                errors.append('缺少站点组件 '+name)
        if root.name not in peers:
            errors.append('安装路径、名称或版本不完整，请核对解压目录')
        report = dict(ready=not errors,skill=root.name,version=(root/'VERSION').read_text().strip(),
                      protocol=PROTOCOL, website=SITE_VERSION, available=list(peers), issues=errors)
        if root.name=='gdv':
            report['python'] = sys.executable
        print(json.dumps(report,ensure_ascii=False) if args.json else
              ('；'.join(errors) if errors else '就绪')+'。可用模块 '+', '.join(peers))
        return int(bool(errors))
    if args.cmd=='demo':
        import provider
        args.inputs=provider.demo()
        if not args.output:
            target=Path.cwd()/(root.name+'-demo')
            # The installation can be read-only. Never overwrite a previous example.
            if target.exists() or any(target.is_relative_to(peer) for peer in (*peers.values(),root)):
                target=Path(tempfile.mkdtemp(prefix=root.name+'-demo-'))/'site'
            args.output=target
    native_task = args.cmd in ('demo','run')
    pipe = getattr(args,'from_stdin',False)
    audit = {}
    args.input_roots = {}
    if pipe:
        job=json.load(sys.stdin)
        args.input_roots = {key:local(p) for key,p in job.get('roots',{}).items()}
        args.inputs=job['paths']
    paths = [local(x) for x in args.inputs]
    if not paths and args.plan and args.cmd in ('run','site'):
        print(json.dumps(dict(inputs={},available=list(peers),result_sets=0,registrations=0,
                              notes=['只有需求也可启动。由助手整理本次范围，缺资料时用 acquire 只读预检。'],
                              selection={}, next='acquire --plan'),ensure_ascii=False))
        return 0
    require(paths, '没有输入。新需求先整理任务清单，已有资料请指定材料或成果目录')
    register=local(args.labels) if getattr(args,'labels',None) else None
    if pipe:
        require(all(p.is_file() and '.git' not in p.parts for p in paths),'超出处理范围')
        groups,modules,labels,notes = {root.name:paths},[],job['labels'],[]
    else:
        groups,modules,labels,notes=inspect(paths,register,root.name if native_task else None,args.cmd=='assemble',audit)
        args.input_roots = {str(f): next((src for src in paths if src.is_dir() and f.is_relative_to(src)), f.parent)
                            for f in groups.get('gdv',[]) if f.suffix.lower()=='.json'}
    if args.cmd=='assemble' and (register or getattr(args,'source_root',None)):
        raise ValueError('合并现有成果时不改动原登记和附件范围。请在制作模块时指定登记或原件位置。')
    if getattr(args,'query',None):
        audit['expected'] = {'blastn':1}
    if getattr(args,'plan',False):
        print(json.dumps(dict(inputs={k:len(v) for k,v in groups.items()},available=list(peers),
                              result_sets=len(modules), registrations=len(labels),notes=notes,selection=audit),ensure_ascii=False,indent=2))
        return 0
    mode = getattr(args,'mode','auto')
    if native_task:
        require(groups.get(root.name), '没有当前模块可处理的原始材料。混合任务用 site，已有成果用 assemble。')
        if len(groups)>1 or modules:
            notes.append('仅制作当前专业材料，整合其余输入请用 site')
    if mode=='check':
        with tempfile.TemporaryDirectory() as tmp:
            rows=native(root,groups[root.name],labels,Path(tmp),args)
            print(json.dumps(rows,ensure_ascii=False))
            return 2 if any(r['issues'] for r in rows) else 0
    require(args.output, '请用 -o 指定新的输出目录')
    out=local(args.output)
    require(not out.exists() and '.git' not in out.parts, '输出目录已存在或受保护')
    for src in [*paths,*modules,*peers.values(),root]:
        require(not out.is_relative_to(src) and not src.is_relative_to(out), '请在材料与技能目录外创建新网站')
    source_root = getattr(args,'source_root',None)
    if source_root:
        source_root=local(source_root)
        require(out.is_relative_to(source_root) and all(p.is_relative_to(source_root) for p in paths),
                '资料和网站须位于已指定的共同根目录内')
    out.parent.mkdir(parents=True,exist_ok=True)
    verification = {}
    with tempfile.TemporaryDirectory(dir=out.parent,prefix='.offline-') as tmp:
        dest=Path(tmp)/'site'
        dest.mkdir()
        linked={}
        if native_task:
            data=native(root,groups[root.name],labels,dest,args)
            sets=[(dest,data)]
            if mode!='archive':
                linked[data['collection_id']] = groups[root.name]
        else:
            sets=produce_site(dest,groups,modules,labels,notes,peers,linked,args.input_roots)
        if mode=='archive':
            rows=data
        else:
            source_links = None
            if source_root:
                from urllib.parse import quote
                from collections import defaultdict
                source_links = {}
                for _, collection in sets:
                    key=collection['collection_id']
                    lookup=defaultdict(list)
                    for p in linked.get(key,[]):
                        lookup[p.name,digest(p)].append(p)
                    for ref, src in collection['sources'].items():
                        matches=lookup[src['name'],src['sha256']]
                        if len(matches)==1:
                            source_links[key,ref]=quote(Path(os.path.relpath(matches[0],out)).as_posix())
                        elif matches:
                            notes.append('原件同名同内容，未附加位置链接 · '+src['name'])
            # Child jobs return only their payload. The parent builds all navigation.
            if not pipe:
                expected = audit.get('expected',{})
                delivered = {}
                for _,data in sets:
                    name = data['producer']['skill']
                    delivered[name] = delivered.get(name,0)+sum(bool(r.get('entry')) for r in data['records'])
                if not modules:
                    for name,n in expected.items():
                        if n is not None and delivered.get(name,0)!=n:
                            notes.append(f'{name} 预计 {n} 项，可打开 {delivered.get(name,0)} 项')
                publish(dest,sets,notes,source_links)
                verification = check_delivery(dest,sets,source_root,output=out,source_links=source_links)
                # File names in acquisition manifests are private. Only totals leave the archive.
                check=dest/'checks.json'
                info=read(check)
                info['delivery'] = verification
                info['coverage'] = dict(selected=audit.get('selected',{}), expected=expected,
                                        pages=delivered, excluded=len(audit.get('excluded',[])),
                                        subjects=len(read(dest/'site.json')['subjects']))
                check.write_text(json.dumps(info,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
            rows=[r for _,d in sets for r in d['records']]
        require(not out.exists(), '目标已被占用')
        dest.rename(out)
    folders = [p for p in paths if p.is_dir()]
    if (args.cmd in ('site','run') and verification and not modules and not register
            and len(folders)==1 and all(p.is_relative_to(folders[0]) for p in paths)
            and not any(folders[0].is_relative_to(p) for p in (*peers.values(),root))):
        from .archive import register_batch
        try:
            folder = folders[0]
            if len(paths)==1 and not notes:
                register_batch(folder,groups,labels,sets)
            elif (folder/'links.json').is_file():
                # A user may add a specific picture to a managed input folder.
                # Unrelated unresolved files do not prevent recording that one.
                pictures = [p for p in groups.get('gdv',[]) if p in paths and p.suffix.lower() in IMAGES]
                if pictures:
                    register_batch(folder,{'gdv':pictures},labels,sets)
        except (ValueError,OSError):
            notes.append('材料登记未写入，原始资料保持不变。可使用已有清单或在可写的资料目录整理。')
    if args.cmd=='site':
        try:
            archive_index(paths,out)
        except (ValueError, OSError, AttributeError):
            notes.append('未添加档案快捷入口，请直接打开输出目录的 index.html')
    result=out/('inventory.json' if mode=='archive' else 'result-set.json' if pipe else 'index.html')
    review=sum(bool(r['issues']) or r['status'] in ('error','waiting','unknown') for r in rows)
    print(json.dumps(dict(output=str(result),records=len(rows),review=review,notes=notes,delivery=verification),ensure_ascii=False)
          if args.json else f'{result}\n{len(rows)} 条记录。'+
          ('附整理说明.txt' if (out/'整理说明.txt').is_file() else '；'.join(notes)))
    return 2 if notes or review else 0


def main(root):
    try:
        return execute(root)
    except ERRORS as e:
        print('无法交付 · '+str(e), file=sys.stderr)
        return 1
