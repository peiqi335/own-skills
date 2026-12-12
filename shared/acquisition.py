"""Only this entry may access HTTPS. No form submission, arbitrary URL or plug-in."""
from datetime import datetime, timezone
from collections import Counter
import hashlib
import hmac
import http.client
import json
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import urllib.error
from xml.etree import ElementTree as ET

from . import PRODUCERS
from .archive import Archive, _labels
from .contract import digest, encode, local, read, require, safe

BLAST = 'https://blast.ncbi.nlm.nih.gov/Blast.cgi'
DATASETS = 'https://api.ncbi.nlm.nih.gov/datasets/v2/genome/accession/'
WEB = {'primer-blast':'https://www.ncbi.nlm.nih.gov/tools/primer-blast/',
       'blastn':BLAST, 'gdv':'https://www.ncbi.nlm.nih.gov/gdv/'}
LIMIT = 32 * 1024 * 1024
EXPORTS = {'primer-blast': {'.html','.htm','.csv','.tsv','.txt'},
           'blastn': {'.xml','.xml2'},
           'gdv': {'.svg','.pdf','.png','.tif','.tiff','.jpg','.jpeg','.json'}}
HANDOFF = '官方网页交接，本程序不访问或提交。取得文件后用 export 接收。'
DELIVERIES = {'primer-blast':'离线详情及有明确登记的矩阵', 'blastn':'离线报告', 'gdv':'图册或资料齐备时的证据图'}


def options(parser):
    parser.add_argument('request', type=Path, nargs='?', help='当次清单 JSON，省略时仅安排本技能的一次网页交接')
    parser.add_argument('-o','--output', type=Path, required=True, help='私人档案根目录，与离线网站分开')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--plan', action='store_true', help='仅展示清单，不联网、不写入')
    group.add_argument('--confirm', help='得到用户对清单的明确授权后传入当次确认码')
    group.add_argument('--import-only', action='store_true', help='仅接收本地导出，不联网')
    group.add_argument('--progress', action='store_true', help='只读查看当前档案已登记的获取进度，不联网')


def fingerprint(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def check_export(root, module, path, label):
    """Use the installed reader in isolation, without creating a report or rendering."""
    from .cli import providers, runtime
    skill = providers(root).get(module)
    if not skill:
        return 'unchecked'
    probe = """import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import provider
print(provider.check_export(Path(sys.argv[2]), json.load(sys.stdin)))"""
    try:
        result = subprocess.run([runtime(skill),'-I','-B','-X','utf8','-c',probe,
                                 str(skill/'scripts'),str(path)],input=json.dumps(label),
                                capture_output=True,text=True,encoding='utf-8',timeout=30)
        verdict = result.stdout.strip()
        if result.returncode==0 and verdict in ('ready','incomplete','mismatch','partial'):
            return verdict
    except (OSError,subprocess.TimeoutExpired,UnicodeError):
        pass
    return 'unchecked'


def reader_version(root, module):
    from .cli import providers
    skill = providers(root).get(module)
    return (skill/'VERSION').read_text(encoding='utf-8').strip() if skill else None


def receipt_check(root, archive, event, task):
    """A previous reader's 'ready' is not proof that report details survived."""
    verdict = event.get('validation')
    if verdict and (verdict!='ready' or task['module']=='gdv' or
                    (event.get('reader_version') and
                     event['reader_version']==reader_version(root,task['module']))):
        return verdict
    path = local(archive.raw / safe(event['file']))
    require(path.is_file() and digest(path)==event['sha256'], '先前接收的原件已变化，暂停该项')
    return check_export(root,task['module'],path,task.get('label',{}))


def check_response(root, name, data, label):
    """Probe the exact response with the same reader as a local handoff."""
    try:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / name
            path.write_bytes(data)
            return check_export(root, 'blastn', path, label)
    except OSError:
        return 'unchecked'


def prepare(request, archive, root):
    spec = read(request) if request else {
        'items':[dict(module=root.name, action='view' if root.name=='gdv' else 'new')]}
    require(isinstance(spec,dict) and set(spec)=={'items'} and isinstance(spec['items'],list)
            and 1<=len(spec['items'])<=100, '清单需包含 1 至 100 条 items')
    jobs, display, seen = [], [], set()
    register = read(archive.history) if archive.history.exists() else {}
    history = register.get('records', [])
    tasks = register.get('tasks', {})
    resuming = set()
    links = {r['file']:r for r in read(archive.links)['records']} if archive.links.exists() else {}
    for i,item in enumerate(spec['items'],1):
        require(isinstance(item,dict) and set(item)<={'module','action','id','file','label','version','resume'},
                '清单仅接受指定字段，禁止提供网址、请求正文或凭据')
        module, action = item.get('module'), item.get('action')
        require(module in PRODUCERS and action in ('existing','public','view','new','export'), '不支持的模块或操作')
        ref = item.get('id','')
        job = dict(item, label=_labels(item.get('label',{})))
        if 'resume' in item:
            key = item['resume']
            require(isinstance(key,str) and re.fullmatch(r'[0-9a-f]{16}-[0-9]{1,3}',key)
                    and key in tasks and key not in resuming, '无效或重复的交接编号')
            previous = dict(tasks[key])
            events = [r for r in history if r.get('ticket')==key]
            require(previous['module']==module and (
                    (action=='export' and previous['action']!='public') or
                    (ref and action=='existing' and previous['action'] in ('existing','new')) or
                    (ref and action==previous['action']=='public')),
                    '只接收同一模块的导出，或重新列明已有报告或公开摘要的编号')
            replaceable = {}
            for r in events:
                if r.get('status')!='received':
                    continue
                require(previous['action']!='public','该项已接收，请将新版本单独归档')
                current = links.get(r['file'], {})
                if (not r.get('selected') and not r.get('validation') and
                        not r.get('reason')):
                    # A supporting attachment does not close the handoff.
                    continue
                verdict = receipt_check(root,archive,r,previous)
                require(verdict!='unchecked' or r.get('validation')!='ready',
                        '无法复核旧版主文件，恢复对应检查器后再补交')
                require(action=='export' and verdict in ('incomplete','mismatch','partial','unchecked')
                        and (current.get('selected',True) or current.get('selection_pending')),
                        '该项已接收，请将新版本单独归档')
                replaceable[r['file']] = r['sha256']
            if replaceable:
                job['supersedes'] = sorted(replaceable.items())
            for field in ('id', 'version', 'label'):
                if previous.get(field):
                    require(not job.get(field) or job[field]==previous[field], '交接的标识、版本或对象登记有变化')
                    job[field] = previous[field]
            ref = job.get('id','')
            job['label'] = _labels(job['label'])
            resuming.add(key)
        version = job.get('version','')
        require(isinstance(ref,str) and re.fullmatch(r'[A-Za-z0-9_.-]{0,128}',ref)
                and isinstance(version,str) and re.fullmatch(r'[\w .+-]{0,128}',version)
                and not re.match(r'\s*bearer\s', version, re.I),
                '标识或版本无效，禁止提交私人链接或凭据')
        remote, target = False, WEB[module]
        if action=='export':
            p = local(request.parent/safe(item.get('file')))
            require('.git' not in p.parts and not any(p.is_relative_to(root.parent/k) for k in PRODUCERS)
                    and not re.search(r'[/\\?&#=%]',p.name) and p.name.casefold() not in
                    ('links.json','links.csv','文件登记.csv','site.json','result-set.json'), '请核对导出文件名和路径')
            require(p.suffix.lower() in EXPORTS[module] and p.is_file()
                    and 0<p.stat().st_size<=LIMIT and not p.is_relative_to(archive.raw),
                    '本地导出请提供清单旁未归档的受支持文件，最大 32 MiB')
            job.update(path=str(p), digest=digest(p))
            target, purpose = 'local', '接收本地文件，不外发'
        else:
            require('file' not in item,'在线操作不接受本地文件')
            if action=='existing' and module=='blastn':
                require(re.fullmatch('[A-Za-z0-9_-]{3,64}',ref), '仅接受已有 RID')
                purpose, remote = '取回已有报告，仅发送指定 RID、工具名和返回格式', True
            elif action=='public' and module=='gdv':
                require(re.fullmatch(r'GC[AF]_\d{9,15}\.\d{1,6}',ref), '仅接受明确版本的公开组装编号')
                target = DATASETS
                purpose, remote = '取得公开版本摘要，仅发送指定版本编号', True
            elif action=='new':
                require(module!='gdv' and not ref, '新任务只提供官方页面交接，不接受研究内容')
                purpose = '新任务。' + HANDOFF
            else:
                require((module,action) in [('primer-blast','existing'), ('gdv','view')], '该操作不受当前模块支持')
                purpose = '已有网页。' + HANDOFF
        if remote:
            require((module,ref) not in seen, '在线访问清单含重复项目')
            seen.add((module,ref))
            for e in reversed(history):
                # Only a verified replacement on the original ticket may stand
                # in for a downloaded report. An unrelated export never can.
                replacement = (module=='blastn' and e.get('origin')=='export' and e.get('supersedes')
                               and tasks.get(e.get('ticket'),{}).get('id')==ref)
                if (e.get('module')==module and e.get('reference')==ref and
                    (e.get('origin') in ('remote','public') or replacement)
                    and e.get('status')=='received' and e.get('file')):
                    p = local(archive.raw/safe(e['file']))
                    if p.is_file() and digest(p)==e.get('sha256'):
                        row = links.get(e['file'],{})
                        if module=='blastn':
                            if row.get('selected') is False:
                                continue
                            if receipt_check(root,archive,e,job)!='ready':
                                continue
                        require(row.get('sha256')==e['sha256'] and row.get('module')==module
                                and (not e.get('reason') or row.get('selected') is True)
                                and (not version or version==e.get('version'))
                                and (module=='gdv' or all(row.get(k)==v for k,v in job['label'].items())),
                                '已存资料的身份、版本或选用登记不符，保留原件，请核对该项')
                        job['cached'] = e['sha256']
                        job['cached_file'] = e['file']
                        purpose,remote = '已归档且摘要一致，复用本地原件，不联网',False
                        break
        handoff = not remote and not job.get('cached') and action!='export'
        job.update(remote=remote, source=target)
        display.append(dict(item=i,module=module,action=action,service=target,
                            reference=('…'+ref[-4:] if len(ref)>6 else '已指定') if ref else '',
                            scope=purpose,network=remote,handoff=handoff))
        jobs.append(job)
    return jobs, display


def task_plan(items, out):
    """Public, redacted facts for one consent prompt across installed skills."""
    transfers = [i for i in items if i['network']]
    manual = [i for i in items if i['handoff']]
    cached = sum(i['action']!='export' and not i['network'] and not i['handoff'] for i in items)
    exports = sum(i['action']=='export' for i in items)
    modules = Counter(i['module'] for i in items)
    actions = Counter((i['module'], i['action']) for i in transfers + manual)
    needs = {'existing':'已有报告','public':'公开版本摘要','view':'已有视图','new':'新任务本人交接'}
    scope = [f'{n} 个已有 RID、工具名和返回格式' if module=='blastn' else f'{n} 个公开版本编号'
             for module,n in Counter(i['module'] for i in transfers).items()]
    if manual:
        scope.extend(f'{n} 项{kind}' for kind,n in Counter(
            '本人新提交，程序不发送研究内容' if i['action']=='new' else
            '官方视图访问' if i['action']=='view' else '已有报告网页访问' for i in manual).items())
    personal = []
    if any(i['action']=='new' for i in manual):
        personal.append('新任务由本人提交')
    if transfers or manual:
        personal.append('如遇登录、验证由本人完成')
    products = [DELIVERIES[m] if any(i['module']==m and i['action']!='public' for i in items)
                else '公开版本摘要归档' for m in modules]
    return {
        '任务范围':'、'.join(f'{m} {n} 项' for m,n in modules.items()),
        '已有资料':f'清单内本地导出 {exports} 份，已归档可复用 {cached} 份',
        '需要取得':'、'.join(f'{m} {needs[a]} {n} 项' for (m,a),n in actions.items()) or '无需在线获取',
        '访问平台':'、'.join(dict.fromkeys(urllib.parse.urlsplit(i['service']).hostname
                                       for i in transfers + manual)) or '无',
        '外发内容':'。'.join(scope) or '无',
        '本人操作':'。'.join(personal) or '无',
        '预计交付':'、'.join(products) + ('，资料齐备后综合组站' if len(modules)>1 else ''),
        '保存位置':str(out)}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _download(job):
    # Never follow links in user data or redirected responses.
    if job['module']=='blastn':
        url = BLAST+'?'+urllib.parse.urlencode({'CMD':'Get','RID':job['id'],'FORMAT_TYPE':'XML2_S','tool':'own-skills-archive'})
    else:
        url = DATASETS+job['id']+'/dataset_report'
    headers = {'User-Agent':'own-skills-archive/2.0', 'Accept-Encoding':'identity'}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    try:
        response = opener.open(urllib.request.Request(url,headers=headers,method='GET'),timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        code = response.getcode()
        data = response.read(LIMIT+1)
        require(len(data)<=LIMIT,'响应过大')
        if code == 200 and response.headers.get('Content-Length'):
            require(len(data)==int(response.headers['Content-Length']), '响应长度异常')
    return code,data


def _access_page(body):
    """Only HTML responses can be interactive login or challenge pages."""
    header = body.removeprefix(b'\xef\xbb\xbf').lstrip()
    start = re.match(rb'(?:<\?xml[^>]*>\s*)?', header).end()
    while header.startswith(b'<!--', start):
        end = header.find(b'-->', start+4)
        if end < 0:
            return False
        start = end + 3
        while start < len(header) and header[start:start+1].isspace():
            start += 1
    if not re.match(rb'<(?:!doctype\s+html|html|head|body|title|form|input|div|h[1-6]|p)\b', header[start:]):
        return False
    return bool(re.search(
        rb"""captcha|<input\b[^>]*\btype\s*=\s*['"]?password\b|access denied|access restricted|"""
        rb"""(?:login|log in|sign in|authentication) required|please (?:log|sign) in|"""
        rb"""<(?:title|h[1-6]|form)\b[^>]*>[^<]{0,80}\b(?:login|log in|sign in)\b|"""
        rb"""verify (?:that )?you are (?:a )?human""",
        header))


def classify(module, code, data, ref):
    if code in (404,410):
        return 'expired' if code==410 else 'unavailable'
    if code in (401,403,407,429) or 300<=code<400:
        return 'restricted'
    if code==202:
        return 'waiting'
    if code!=200:
        return 'failed'
    body = data[:262144].lower()
    if _access_page(body):
        return 'restricted'
    if module=='gdv':
        try:
            reports=json.loads(data)['reports']
            if isinstance(reports,list) and any(r.get('accession')==ref for r in reports):
                return 'received'
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            pass
        return 'unknown'
    if b'<!ENTITY' not in data and b'<!DOCTYPE' not in data and b'\x00' not in data:
        try:
            root = ET.fromstring(data)
            for node in root.iter():
                node.tag = node.tag.removeprefix('{http://www.ncbi.nlm.nih.gov}')
            reports = list(root) if root.tag=='BlastXML2' else [root]
            if (reports and all(r.tag=='BlastOutput2' for r in reports)
                    and any(r.findtext('report/Report/program')=='blastn'
                            and r.find('report/Report/results/Results/search/Search') is not None
                            for r in reports)):
                return 'received'
            if (root.tag=='BlastOutput' and root.findtext('BlastOutput_program')=='blastn'
                    and root.find('BlastOutput_iterations/Iteration') is not None):
                return 'received'
        except (ET.ParseError,LookupError,ValueError):
            pass
    if re.search(rb'status\s*=\s*waiting\b',body):
        return 'waiting'
    if re.search(rb'\brid\b[^<>\n]{0,100}\bexpired\b',body):
        return 'expired'
    return 'unknown'


def _approve(archive, jobs, token):
    # Scope binding is not user authentication. Explicit consent must come from the host.
    scope = fingerprint([str(archive.root), jobs])
    if token is None:
        stamp = str(int(time.time()))+'-'+secrets.token_hex(10)
        return stamp+'-'+fingerprint([stamp,scope])
    stamp, _, check = token.rpartition('-')
    require(re.fullmatch(r'\d{10}-[0-9a-f]{20}',stamp) and 0<=time.time()-int(stamp[:10])<=1800
            and hmac.compare_digest(fingerprint([stamp,scope]),check),
            '确认码无效、超时或清单已变化，请重新展示并确认')
    folder = local(archive.history.parent/'.approved')
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    try:
        with (folder/fingerprint(token)).open('x') as handle:
            handle.write(scope)
    except FileExistsError:
        raise ValueError('该批确认码已使用，请重新预检') from None


def _throttle(archive, module, ref):
    if not archive.history.is_file():
        return
    now = datetime.now(timezone.utc)
    delay = 0
    for e in read(archive.history)['records']:
        if e['module']==module and e['origin'] in ('remote','public'):
            elapsed = (now-datetime.fromisoformat(e['acquired_at'])).total_seconds()
            interval = (60.1 if e.get('reference')==ref else 10.1) if module=='blastn' else 1.0
            delay = max(delay, interval-elapsed)
    require(delay<=61,'本地时钟与记录不一致')
    if delay:
        time.sleep(delay)


def run(args, root):
    request = local(args.request) if args.request else None
    out = local(args.output)
    require(not any(out.is_relative_to(root.parent/k) for k in PRODUCERS) and '.git' not in out.parts,
            '请检查归档目录')
    archive = Archive(out)
    if getattr(args,'progress',False):
        require(request is None, '查看进度只需指定档案目录')
        rows = archive.progress(lambda e,t: receipt_check(root,archive,e,t))
        print(encode(dict(items=rows, pending=sum(row['status'] not in ('received','archived') for row in rows),
                          output=str(out), notice='仅表示接收进度，不代表已制作或已核验。')))
        return 0
    if request:
        require(request.is_file() and request.stat().st_size<=1024*1024 and '.git' not in request.parts,
                '请检查任务清单')
    jobs, display = prepare(request, archive, root)
    handoffs = sum(i['handoff'] for i in display)
    requests = sum(j['remote'] for j in jobs)
    if not args.confirm and not args.import_only:
        preview = dict(items=display, requests=requests, handoffs=handoffs,
                       plan=task_plan(display,out), approval_required=bool(requests or handoffs),
                       output=str(out),notice=('先展示整批清单并获得确认。无自动提交，不上传文件，不跟随跳转。'
                                               if requests or handoffs else '只用本地资料，无需在线授权。'),
                       confirmation=_approve(archive,jobs,None))
        print(json.dumps(preview,ensure_ascii=False,indent=2))
        return 0
    if args.import_only:
        require(all(j['action']=='export' for j in jobs), '本地导入不接受在线任务')
    else:
        _approve(archive, jobs, args.confirm)
    # The job index survives an interruption before the first response. It is
    # private, carries no request body, and confers no authority to reconnect.
    tasks = {}
    batch = secrets.token_hex(8)
    for job, row in zip(jobs, display):
        if job.get('resume'):
            row['ticket'] = job['resume']
        elif row['handoff'] or row['network']:
            key = f"{batch}-{row['item']}"
            row['ticket'] = key
            tasks[key] = dict(item=row['item'], registered_at=datetime.now(timezone.utc).isoformat(),
                              **{k:job[k] for k in ('module','action','id','version','label') if k in job})
    archive.start(tasks)
    results, blocked = [], set()
    for job, public in zip(jobs,display):
        module, ref = job['module'], job.get('id','')
        ticket = public.get('ticket')
        status, origin, data, label = 'handoff', 'local', None, None
        validation = None
        name = 'item-'+fingerprint([module,ref])[:16]
        if job.get('cached') and not ticket:
            results.append({'item':public['item'],'status':'cached'})
            continue
        if job.get('cached'):
            p = local(archive.raw/safe(job['cached_file']))
            data = p.read_bytes()
            require(hashlib.sha256(data).hexdigest()==job['cached'], '已存文件发生变化')
            name, status, origin, label = p.name, 'received', 'cached', job['label']
            if module=='blastn':
                validation = 'ready'  # prepare() checked this exact digest.
        elif job['action']=='export':
            p = Path(job['path'])
            data = local(p).read_bytes()
            require(hashlib.sha256(data).hexdigest()==job['digest'],'本地文件发生变化')
            name, status, origin = p.name,'received','export'
            if p.suffix.lower() not in ('.pdf','.json','.csv','.txt','.tsv'):
                label = job['label']
                if ticket:
                    validation = check_export(root,module,p,label)
                    require(digest(local(p))==job['digest'], '核查期间导出文件发生变化')
        elif job['remote']:
            origin = 'remote' if module=='blastn' else 'public'
            status = 'skipped'
            if module not in blocked:
                try:
                    _throttle(archive,module,ref)
                    code,data = _download(job)
                    status = classify(module,code,data,ref)
                except (OSError,ValueError,EOFError,http.client.HTTPException):
                    status = 'failed'
                if status in ('restricted','failed'):
                    blocked.add(module)
            if status=='received':
                name += '.xml' if module=='blastn' else '.json'
                if module=='blastn':
                    label=job['label']
                    validation = check_response(root, name, data, label)
            else:
                name += '.bin'
        event=archive.save(module,name,data,source=job['source'],origin=origin,status=status,
                           reference=ref,version=job.get('version',''),label=label,ticket=ticket,
                           binding=job['label'], validation=validation,
                           reader_version=reader_version(root,module) if validation else None,
                           supersedes=job.get('supersedes',()))
        result = dict(item=public['item'], status=status)
        if ticket:
            result['ticket'] = ticket
        if validation:
            result['validation'] = validation
        if 'reason' in event:
            result['reason'] = event['reason']
        elif validation and validation!='ready':
            result['reason'] = {
                'unchecked':'已归档，无法调用对应检查器，请检查安装及依赖后续收',
                'partial':'部分记录可读，可先制作可用部分，完整文件可按原编号补交',
                'incomplete':'已归档，主文件不完整或不可读取，可按原编号补交',
                'mismatch':'已归档，身份与登记不符，请核对后按原编号补交',
            }[validation]
        elif ticket and status=='received' and not event.get('selected') and job['action']=='export':
            result['reason'] = '已收附件，尚缺可制作的主文件'
        elif status=='restricted':
            result['reason'] = '访问受限，本批已暂停该服务。需要登录或验证时由本人完成。'
        results.append(result)
    ready = sum(r['status'] in ('received','cached') and 'reason' not in r for r in results)
    print(encode(dict(items=results, output=str(out), received=ready, pending=len(results)-ready,
                      next=('先处理已接收部分，按交接编号续收缺项' if ready<len(results)
                            else '核对可制作的文件后离线制作，接收数量不代表成品数量'))))
    return 2 if any(r['status'] not in ('received','cached') or 'reason' in r for r in results) else 0
