"""Build a movable static site. Imported module code never controls the shell."""
from collections import Counter, defaultdict
import hashlib
from html import escape
from pathlib import Path
import shutil
from urllib.parse import urlencode

from . import SITE_VERSION, PROTOCOL, PRODUCERS
from .contract import digest, encode, require, write

ASSETS = Path(__file__).parent/'assets'
NAMES = {'primer-blast':'Primer-BLAST','blastn':'BLASTN','gdv':'GDV'}
STATES = {'ready':'已制作','results':'有结果','empty':'未报告产物','waiting':'等待中','error':'未完成','unknown':'无结果信息'}


def h(value):
    return escape(str(value),quote=True)


def brief(row):
    s = row['summary']
    if row['kind']=='blastn' and row['status']=='unknown' and not row.get('entry'):
        return '未展示详情'
    if row['kind']=='primer-blast':
        if s.get('no_primers') and row['status']=='unknown':
            return '未找到引物'
        if row['status'] in ('results','empty'):
            detail = '详情不全' if s.get('partial') else '分组见详情'
            if len(s.get('pairs',[]))>1:
                return f"同页 {len(s['pairs'])} 对 · {detail}"
            if s.get('partial'):
                return detail
    if row['status'] in ('waiting','error','unknown'):
        return STATES[row['status']]
    if row['kind']=='blastn':
        if 'hits' in s:
            return '1 hit' if s['hits']==1 else f"{s['hits']} hits"
        return STATES[row['status']]
    if row['kind']=='gdv':
        return s.get('assembly') or ('普通图册' if row['status']=='ready' else STATES[row['status']])
    lengths = s.get('lengths',[])
    if lengths:
        c = Counter(lengths)
        return ' / '.join(str(k) + (f' ×{n}' if n>1 else '') for k,n in c.items())+' bp'
    return STATES[row['status']]


def tags(row):
    s = row['summary']
    flags = []
    if row['status'] in ('unknown','waiting','error') or s.get('partial'):
        flags.append('incomplete')
    if s.get('unassigned'):
        return ' '.join(flags)
    if len(s.get('lengths',[]))>1:
        flags.append('multi')
    if s.get('is_target') is False and row['status']=='results':
        flags.append('cross')
    if s.get('is_target') is True and row['status']=='empty':
        flags.append('absent')
    return ' '.join(flags)


def search(row):
    sm = row['summary']
    values = [row['title'],row['name'],NAMES[row['kind']],brief(row),*row['identities']]
    values.extend(sm.get(k,'') for k in ('query','assay','database','organism','species_code','species_label','dataset','assembly','accession'))
    return h(' '.join(map(str,values)))


def anchor(row, prefix='', label=None):
    value = h(label if label is not None else row['title'])
    if not row.get('href'):
        return f'<span class="muted">{value}</span>'
    hint = ' · '.join([row['title'],brief(row)])
    return (f'<a class="open" href="{prefix}{h(row["href"])}" data-label="{h(row["title"])}" '
            f'title="{h(hint)}">{value}</a>')


def grid(rows, prefix='', sources=False):
    items = []
    for r in rows:
        s = r['summary']
        heading=anchor(r,prefix)
        if sources:
            name=h(r['name'])
            if r.get('original'):
                name=f'<a download href="{prefix}{h(r["original"])}">{name} ↧</a>'
            info = ' · '.join(h(v) for v in (r['file'].get('version'),r['file'].get('date'),s.get('date'),s.get('assembly')) if v)
            name += f'<details><summary>SHA-256</summary><code>{r["file"]["sha256"]}</code></details>'
            cells=[heading, name, h(NAMES[r['kind']])+' '+h(r['version'])+'<small>'+info+'</small>']
        else:
            spec = s.get('query') or s.get('organism') or s.get('locus') or r['name']
            if spec == 'No definition line':
                spec = r['name']
            cells=[heading+f'<small>{h(spec)}</small>',h(NAMES[r['kind']])+'<small>'+h(s.get('dataset') or s.get('database',''))+'</small>',
                   h(brief(r))]
        items.append(f'<tr data-search="{search(r)}" data-tags="{tags(r)}">'+''.join(f'<td>{v}</td>' for v in cells)+'</tr>')
    headers = ('报告 / 图件','源文件与摘要','制作版本 / 资料版本') if sources else ('结果名称','类型 / 数据库','记录摘要')
    return '<div class="scroll"><table class="records"><thead><tr>'+''.join('<th>'+v+'</th>' for v in headers)+'</tr></thead><tbody>'+''.join(items)+'</tbody></table></div>'


def gallery(rows,prefix=''):
    cards=[]
    for r in rows:
        s=r['summary']
        img=f'<img loading="lazy" src="{prefix}{h(r["base"]+s["preview"])}" alt="">' if s.get('preview') else ''
        links=' '.join(f'<a download href="{prefix}{h(r["base"]+f)}">{h(Path(f).suffix[1:].upper())}</a>' for f in s.get('files',[]) if not f.endswith('.json'))
        cards.append(f'<article data-search="{search(r)}" data-tags="{tags(r)}">{img}<h3>{anchor(r,prefix)}</h3>'
                     f'<p>{h(brief(r))}　{h(s.get("accession",""))}</p><div class="downloads">{links}</div></article>')
    return '<div class="gallery">'+''.join(cards)+'</div>'


def group_key(r):
    s = r['summary']
    return (r['set'], r.get('namespace',''), s.get('dataset',''), s.get('database',''))


def matrix(rows,subjects,routes=None):
    groups=defaultdict(list)
    for r in rows:
        s=r['summary']
        if s.get('assay') and s.get('organism') and not s.get('unassigned'):
            key = group_key(r)
            groups[key].append(r)
    options, panes = [], []
    for n, ((collection,namespace,dataset,db),records) in enumerate(groups.items()):
        cols, cells, refs = {}, defaultdict(list), defaultdict(set)
        for r in records:
            s=r['summary']
            a,b=s['assay'],s['organism']
            cols.setdefault(b,s)
            cells[a,b].append(r)
            refs[a].update(r['subject_refs'])
        if len(refs)*len(cols)>10000:
            continue
        label = dataset or db or '未标明数据库'
        if dataset and sum(k[:3]==(collection,namespace,dataset) for k in groups)>1:
            label+=' · '+(db or '未标明数据库')
        if len({k[1] for k in groups})>1:
            label=(namespace or '未登记项目')+' · '+label
        if len({k[0] for k in groups})>1:
            label+=' · '+collection[-6:]
        # The visible label and iteration index may change when sites are joined.
        group_id = hashlib.sha256(encode([collection,namespace,dataset,db]).encode()).hexdigest()[:24]
        if routes is not None:
            routes.append(dict(id=group_id, dataset=dataset, namespace=namespace, database=db,
                               collection_id=collection, href='index.html?group='+group_id+'#matrix'))
        options.append(f'<button type="button" data-group="{n}" data-group-id="{group_id}" '
                       f'data-dataset-name="{h(dataset)}">{h(label)} <i>{len(records)}</i></button>')
        head = '<th scope="col" class="left">引物对 / 物种</th>'
        for organism,s in cols.items():
            head+=f'<th scope="col" title="{h(organism)}">{h(s.get("species_code") or organism)}<small>{h(s.get("species_label",""))}</small></th>'
        line=[]
        for assay, ids in refs.items():
            name=h(assay)
            if len(ids)==1:
                key=next(iter(ids))
                name=f'<a class="subject" href="subjects/{key}.html">{name} ↗</a>'
            tds=[f'<th scope="row" class="left">{name}</th>']
            for org in cols:
                group=cells[assay,org]
                parts=[]
                for r in group:
                    st, s=r['status'],r['summary']
                    typ='plain'
                    if st in ('empty','results') and 'is_target' in s:
                        typ = ('match' if s['is_target'] else 'extra') if st=='results' else ('missing' if s['is_target'] else 'empty')
                    val='—' if st=='empty' else brief(r).removesuffix(' bp')
                    parts.append(f'<div class="cell {typ}" data-search="{search(r)}" data-tags="{tags(r)}">{anchor(r,label=val)}</div>')
                tds.append('<td>'+(''.join(parts) or '<span class="none">缺件</span>')+'</td>')
            line.append('<tr>'+''.join(tds)+'</tr>')
        legend=''.join(f'<span><i class="{key}"></i>{name}</span>' for key,name in
            [('match','目标有产物'),('extra','非目标有产物'),('missing','目标未报告'),('empty','非目标未报告')])
        panes.append(f'<section class="dataset" data-dataset="{n}"><div class="meta"><b>{len(refs)} 对引物 × {len(cols)} 个物种</b>'
                     f' <span>{h(db)} · bp</span></div><div class="legend">{legend}<span>— 未报告产物</span></div>'
                     f'<div class="scroll"><table class="matrix"><thead><tr>{head}</tr></thead><tbody>{"".join(line)}</tbody></table></div></section>')
    if not panes:
        return ''
    if routes is not None:
        names = Counter(entry['dataset'] for entry in routes)
        for entry in routes:
            if entry['dataset'] and names[entry['dataset']] == 1:
                entry['href'] = 'index.html?'+urlencode({'dataset': entry['dataset']})+'#matrix'
    return ('<div class="groups">'+''.join(options)+'<input id="scope" type="search" placeholder="定位引物对或物种" aria-label="在矩阵中定位"></div>'+''.join(panes))


def shell(title, tabs, prefix='', intro='', selected='', subtitle=''):
    nav=''.join(f'<a href="#{key}">{h(label)} <i>{count}</i></a>' for key,label,count,_ in tabs)
    views=''.join(f'<section id="{k}" class="view">{body}</section>' for k,_,_,body in tabs)
    home = '<a class="back" href="../index.html#objects">← 全部对象</a>' if prefix else ''
    choices = [('','全部状态'),('incomplete','无完整结果'),('multi','多条产物'),
               ('cross','非目标有产物'),('absent','目标未报告')]
    has_pairs = any(key in ('primer-blast','matrix') for key, *_ in tabs)
    opts = ''.join(f'<option value="{k}">{v}</option>' for k,v in choices if not k or k=='incomplete' or has_pairs)
    source_note = '未报告产物不代表实验阴性。' if has_pairs else ''
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src 'self' about:; img-src 'self'; style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'; connect-src 'none'">
<meta name="referrer" content="no-referrer"><title>{h(title)}</title>
<link rel="stylesheet" href="{prefix}ui/site.css"><script defer src="{prefix}ui/site.js"></script></head>
<body data-start="{selected}"><header><div class="bar"><a class="brand" href="{prefix}index.html"><span class="icon">▦</span>科研结果库</a>
<span class="local">●　离线浏览</span>{home}<label class="find">⌕ <input id="term" type="search" autocomplete="off" aria-label="全站搜索" placeholder="搜索编号、物种、文件或查询"></label></div></header>
<main><div class="heading"><div><h1>{h(title)}</h1><p>{h(subtitle)}</p></div>{intro}</div>
<nav>{nav}</nav><div id="stage"><div class="controls"><strong id="caption"></strong><output></output><select id="filter" aria-label="筛选">{opts}</select>
<button id="reset">重置</button><button id="expand" title="全屏查看">⛶　全屏</button></div>{views}
<div id="empty" hidden>没有匹配记录，请更换检索词或筛选条件。</div></div>
<footer>报告内容来自已保存资料。{source_note}单击结果预览，按 Esc 关闭。　<a href="{prefix}site.json">站点清单</a></footer></main>
<dialog aria-labelledby="modal-title"><div class="toolbar"><strong id="modal-title"></strong><button id="prev">← 上一份</button><button id="next">下一份 →</button>
<a id="external" target="_blank" rel="noopener">独立打开 ↗</a><button id="close" aria-label="关闭">×</button></div>
<iframe title="专业结果预览" sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox allow-downloads" src="about:blank"></iframe></dialog>
</body></html>'''


def write_notes(root, rows, notes):
    """Group source details separately from the finished result pages."""
    notes = [note for note in notes if note.strip()]
    grouped = defaultdict(list)
    for r in rows:
        messages = [text for text in (*r['issues'], *r.get('annotations', [])) if text.strip()]
        if not messages and r['status'] in ('unknown','waiting','error'):
            messages.append(STATES[r['status']])
        for message in dict.fromkeys(messages):
            grouped[message].append(f"{r['title']}  ({r['name']})")
    if not (notes or grouped):
        return
    lines = ['本次整理说明', '', *notes]
    for message, names in grouped.items():
        lines.extend(['', f'{message}  ·  {len(names)} 项'])
        lines.extend('  '+name for name in names)
    write(root/'整理说明.txt', '\n'.join(lines)+'\n')


def publish(root, sets, notes, links):
    rows, subjects, modules = [], {}, []
    (root/'ui').mkdir()
    for name in ('site.css','site.js'):
        shutil.copyfile(ASSETS/name,root/'ui'/name)
    for folder, data in sets:
        rel=(folder/'result-set.json').relative_to(root).as_posix()
        modules.append(dict(manifest=rel,sha256=digest(root/rel)))
        base='' if folder==root else folder.relative_to(root).as_posix()+'/'
        for key, obj in data['subjects'].items():
            require(len(key)==24 and all(c in '0123456789abcdef' for c in key), '对象键无效')
            if key in subjects:
                require(all(subjects[key][k]==obj[k] for k in ('id','namespace')), '对象编号冲突')
            subjects.setdefault(key,obj)
        for r in data['records']:
            src=data['sources'][r['source_refs'][0]]
            identities=[subjects[k]['id'] for k in r['subject_refs']]
            rows.append(dict(r,kind=data['producer']['skill'],base=base,set=data['collection_id'],
                        href=base+r['entry'] if r.get('entry') else '', identities=identities,
                        version=data['producer']['version'],file=src,name=src['name'],
                        original=(links or {}).get((data['collection_id'],r['source_refs'][0]))))
    by={key:[r for r in rows if r['kind']==key] for key in PRODUCERS}
    matrix_groups=[]
    mat=matrix(by['primer-blast'],subjects,matrix_groups)
    tabs=[]
    if mat:
        matrix_count=sum(bool(r['summary'].get('assay') and r['summary'].get('organism') and not r['summary'].get('unassigned')) for r in by['primer-blast'])
        tabs.append(('matrix','检索矩阵',matrix_count,mat))
    if subjects:
        (root/'subjects').mkdir()
        cards=[]
        keys=list(subjects)
        for n,(key,obj) in enumerate(subjects.items()):
            found=[r for r in rows if key in r['subject_refs']]
            counts=Counter(r['kind'] for r in found)
            desc='　·　'.join(f'{NAMES[k]} {v}' for k,v in counts.items())
            name=obj['label']
            cards.append(f'<article data-search="{h(name+" "+obj["id"]+" "+obj["namespace"])}" data-tags=""><small>{h(obj["namespace"])}</small>'
                         f'<h3><a href="subjects/{key}.html">{h(name)} ↗</a></h3><p>{h(desc)}</p></article>')
            details=[]
            overview=''
            for k in PRODUCERS:
                subset=[r for r in found if r['kind']==k]
                if subset:
                    render=gallery if k=='gdv' else grid
                    pick=sorted(subset,key=lambda r:(r['summary'].get('is_target') is not True, r['status']!='results'))
                    overview+=f'<h2><a href="#{k}">{NAMES[k]} · 查看全部 {len(subset)} 项 →</a></h2>'+render(pick[:3],'../')
                    details.append((k,NAMES[k],len(subset),render(subset,'../')))
            details.insert(0,('overview','综合概览',len(found),overview))
            details.append(('sources','来源与版本',len(found),grid(found,'../',True)))
            intro=' '.join(f'<a class="step" href="{keys[m]}.html">{label}</a>'
                           for m,label in [(n-1,'← 上一对象'),(n+1,'下一对象 →')] if 0<=m<len(keys))
            write(root/'subjects'/f'{key}.html',shell(name,details,'../','<div>'+intro+'</div>',
                  subtitle=obj['namespace']+'　/　'+obj['id']+'　·　'+desc))
        tabs.append(('objects','研究对象',len(subjects),'<div class="gallery">'+''.join(cards)+'</div>'))
    if mat:
        by_pair=defaultdict(list)
        for r in by['primer-blast']:
            sm=r['summary']
            if sm.get('assay') and not sm.get('unassigned'):
                by_pair[group_key(r),sm['assay']].append(r)
        lines=[]
        collections = {key[0][0] for key in by_pair}
        for ((collection,namespace,dataset,database),assay),items in by_pair.items():
            db=' · '.join(v for v in [namespace,dataset,database] if v)
            if len(collections)>1:
                db=' · '.join(v for v in [db,collection[-6:]] if v)
            def list_reports(target):
                subset=[x for x in items if x['summary'].get('is_target') is target]
                if not subset:
                    return '未登记'
                linked=[anchor(x,label=x['summary'].get('species_label', x['summary'].get('organism',''))+' '+brief(x)) for x in subset if target or x['status']!='empty']
                return '　'.join(linked) or '未报告产物'
            terms=' '.join(search(r) for r in items)
            flags=' '.join(tags(r) for r in items)
            count=sum('is_target' not in x['summary'] for x in items)
            lines.append(f'<tr data-search="{terms}" data-tags="{flags}"><td>{h(assay)}<small>{h(db or "未登记")}</small></td><td>{list_reports(True)}</td><td>{list_reports(False)}</td><td>{len(items)} 份 · {count} 份未分组</td></tr>')
        tabs.append(('assays','引物汇总',len(lines),'<div class="scroll"><table class="records"><thead><tr><th>引物对 / 数据集</th><th>目标</th><th>非目标结果</th><th>报告数 / 身份</th></tr></thead><tbody>'+''.join(lines)+'</tbody></table></div>'))
    for key,records in by.items():
        if records:
            tabs.append((key,NAMES[key],len(records),(gallery if key=='gdv' else grid)(records)))
    if not mat and subjects:
        # In the absence of a matrix, open the first available professional view.
        tabs.append(tabs.pop(0))
    orphan=[r for r in rows if not r['subject_refs']]
    if len([v for v in by.values() if v])>1 and orphan:
        tabs.append(('unbound','未关联资料',len(orphan),grid(orphan)))
    write_notes(root,rows,notes)
    tabs.append(('sources','来源与版本',len(rows),grid(rows,sources=True)))
    tabs.append(('search','全部资料',len(rows),grid(rows)))
    heading='综合离线结果' if sum(bool(v) for v in by.values())>1 else NAMES[rows[0]['kind']]+' 离线结果'
    subtitle='　 /　 '.join(f'{NAMES[k]}　{len(v)}' for k,v in by.items() if v)
    write(root/'index.html',shell(heading,tabs,subtitle=subtitle,
          selected='open' if len(rows)==1 and rows[0]['kind']=='primer-blast' and rows[0]['href'] else ''))
    write(root/'site.json',dict(kind='research-site',schema_version=PROTOCOL,website=SITE_VERSION,
          modules=modules,subjects=subjects,notes=notes,matrix_groups=matrix_groups,
          counts={k:len(v) for k,v in by.items()}))
    write(root/'checks.json',dict(files={p.relative_to(root).as_posix():digest(p)
          for p in sorted(root.rglob('*')) if p.is_file()}, visual='pending',provenance='pending'))
