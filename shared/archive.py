"""Private, append-only source material. This module never opens a network connection."""
from datetime import datetime, timezone
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from . import PRODUCERS
from .contract import digest, encode, local, read, require, safe


def _source(value):
    """The URL is provenance, never a request. Discard queries and fragments."""
    require(isinstance(value, str) and value and not re.search(r'[\x00-\x1f\\]|^\s*bearer\s', value, re.I),
            '无效的来源说明')
    if re.fullmatch(r'[\w .-]{1,80}', value):
        return value
    url = urlsplit(value)
    require(url.scheme == 'https' and re.fullmatch(r'(?:[a-z0-9-]+\.)*ncbi\.nlm\.nih\.gov', url.netloc)
            and re.fullmatch(r'[\w./-]*', url.path), '来源须为本地说明或不含凭据的官方地址')
    return url._replace(query='', fragment='').geturl()


def _labels(label):
    if label is None:
        return {'selected': False}
    allowed = {'namespace', 'subject', 'subjects', 'label', 'title', 'dataset', 'database',
               'assay', 'organism', 'species_code', 'species_label', 'is_target',
               'source_version', 'source_date', 'provenance'}
    require(isinstance(label, dict) and label.keys() <= allowed, '关联登记含未知字段或不可外发的字段')
    for key, value in label.items():
        if key == 'is_target':
            require(type(value) is bool, '目标登记须为布尔值')
            continue
        values = value if key == 'subjects' else [value]
        require(isinstance(values, list) and all(isinstance(v, str) and
                not re.search(r'://|[\x00-\x1f?&=]|\b(?:bearer|cookie|authorization)\b', v, re.I)
                for v in values), '无效的关联登记')
    return dict(label)


def _registry(path, kind):
    if not local(path).exists():
        return {'kind': kind, 'version': 1, 'records': []}
    require(path.is_file(), '登记位置已占用')
    body = read(path)
    require(isinstance(body, dict) and body.get('kind') == kind and body.get('version') == 1
            and isinstance(body.get('records'), list) and all(isinstance(r, dict) for r in body['records']),
            '现有登记无法确认由本技能管理，请指定独立的归档目录')
    return body


def _distinct(left, right, previous_id, current_id):
    """Separate explicit sources/objects. A changed version alone never suffices."""
    if previous_id and current_id:
        return previous_id != current_id
    def objects(row):
        names = row.get('subjects') or [row.get('subject')]
        return {(row['namespace'], name) for name in names if row.get('namespace') and name}
    a, b = objects(left), objects(right)
    if a and b and a.isdisjoint(b):
        return True
    return (left.get('namespace') == right.get('namespace') and
            all(left.get(k) and right.get(k) for k in ('assay','organism')) and
            any(left[k] != right[k] for k in ('assay','organism')))


def _publish(changes):
    """Stage all manifests first, rolling back completed replacements on write failure."""
    staged, committed = {}, []
    try:
        for path, value in changes.items():
            staged[path] = []
            for data in [encode(value).encode('utf-8')] + ([path.read_bytes()] if path.exists() else []):
                with NamedTemporaryFile(dir=path.parent, delete=False, prefix='.archive-') as stream:
                    staged[path].append(Path(stream.name))
                    stream.write(data)
        for path, files in staged.items():
            os.replace(files[0], path)
            committed.append(path)
    except BaseException:
        for path in reversed(committed):
            if len(staged[path]) > 1:
                os.replace(staged[path][1], path)
            else:
                path.unlink()
        raise
    finally:
        for files in staged.values():
            for file in files:
                file.unlink(missing_ok=True)


class Archive:
    """Opening the archive and checking progress are read-only."""
    def __init__(self, root: Path):
        self.root = local(root)
        require('.git' not in self.root.parts, '不能在版本库元数据目录内归档')
        self.raw = self.root / '原始资料'
        self.links = self.raw / 'links.json'
        self.history = self.root / '来源与登记' / '获取记录.json'
        self._load()

    def _load(self):
        for folder in (self.root, self.raw, self.history.parent, *(self.raw / s for s in PRODUCERS)):
            require(not local(folder).exists() or folder.is_dir(), '归档目录已被其他文件占用')
        for path in (self.root / 'site.json', self.root / 'result-set.json',
                     self.raw / 'links.csv', self.raw / '文件登记.csv'):
            require(not local(path).exists(), '不能在已发布网站或其他登记目录上直接归档')
        links = _registry(self.links, 'research-materials')
        names = [safe(r.get('file')) for r in links['records']]
        require(len(names) == len(set(names)), '文件登记重复，请先确认对应关系')
        return links, _registry(self.history, 'research-acquisitions')

    @contextmanager
    def _editing(self):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = self.root / '.acquisition.lock'
        try:
            lock.mkdir(mode=0o700)
        except FileExistsError:
            raise ValueError('归档正在写入，请勿同时运行') from None
        try:
            self.history.parent.mkdir(mode=0o700, exist_ok=True)
            yield self._load()
        finally:
            lock.rmdir()

    def start(self, tasks):
        """Register the agreed scope before the first transfer, even without any files."""
        if not tasks:
            return
        with self._editing() as (_, history):
            index = history.setdefault('tasks', {})
            require(isinstance(index, dict) and not index.keys() & tasks.keys(), '任务登记重复或无法读取')
            index.update(tasks)
            _publish({self.history: history})

    def progress(self, check_legacy=None):
        """A ticket is a local correspondence, never permission to access a service."""
        links, history = self._load()
        current = {r['file']:r for r in links['records']}
        tasks = history.get('tasks', {})
        require(isinstance(tasks, dict), '无法读取任务登记')
        latest = {e['ticket']:e for e in history['records'] if e.get('ticket')}
        rows = []
        for key, task in tasks.items():
            event = latest.get(key, {})
            status = event.get('status', 'interrupted')
            if status == 'received':
                path = local(self.raw / safe(event['file']))
                row = current.get(event['file'],{})
                if (not path.is_file() or digest(path) != event['sha256']
                        or row.get('sha256') != event['sha256'] or row.get('module') != task['module']):
                    status = 'changed'
                elif task['action']=='public':
                    pass  # A metadata receipt is complete without being a figure.
                elif not (event.get('selected') or event.get('reason') or event.get('validation')):
                    status = 'attachment'
                elif row.get('selected') is False and not row.get('selection_pending'):
                    # An explicit exclusion is terminal. Never rewrite the receipt.
                    status = 'archived'
                elif any(row.get(k)!=v for k,v in task.get('label',{}).items()):
                    status = 'unselected'
                else:
                    verdict = event.get('validation')
                    if check_legacy and verdict in (None,'ready'):
                        verdict = check_legacy(event,task)
                    if verdict and verdict!='ready':
                        status = verdict
                    elif (not row.get('selected',True) or
                          (event.get('reason') and row.get('selected') is not True)):
                        status = 'unselected'
            rows.append(dict(ticket=key, item=task['item'], module=task['module'],
                             action=task['action'], status=status))
        return rows

    def save(self, skill: str, name: str, data: bytes | None, *, source: str, origin: str,
             status: str, reference: str = '', version: str = '', label: dict | None = None,
             ticket: str | None = None, binding: dict | None = None,
             validation=None, reader_version=None, supersedes=()) -> dict:
        require(skill in PRODUCERS and (data is None or isinstance(data, bytes)), '归档类型或文件内容无效')
        require(all(isinstance(v, str) and re.fullmatch(r'[\w.-]{1,64}', v) for v in (status, origin))
                and isinstance(reference, str) and re.fullmatch(r'[\w.-]{0,256}', reference)
                and isinstance(version, str) and re.fullmatch(r'[\w .+-]{0,128}', version)
                and not re.match(r'\s*bearer\s', version, re.I),
                '来源标识、版本或状态无效，请勿提供网址、凭据或请求正文')
        source = _source(source)
        fields = _labels(label)
        if data is not None:
            require(isinstance(name, str) and not name.startswith('.') and not re.search(r'[/\\?&#=%]', name)
                    and name.casefold() not in {'links.json','links.csv','文件登记.csv','site.json','result-set.json'}
                    and safe(name) == name, '请使用普通文件名，不要加入路径、地址或链接参数')
        event = dict(module=skill, origin=origin, status=status, source=source, version=version,
                     acquired_at=datetime.now(timezone.utc).isoformat(), file=None, sha256=None)
        if validation:
            event['validation'] = validation
            if reader_version:
                event['reader_version'] = reader_version
            if validation not in ('ready','partial'):
                fields.update(selected=False, selection_pending=True)
        with self._editing() as (links, history):
            if ticket:
                task = history.get('tasks', {}).get(ticket, {})
                require(task.get('module') == skill, '交接编号与当前模块不符')
                # Remember a reference or a label supplied after the first handoff,
                # even if this event only archives a supporting attachment.
                for key, value in (('id', reference), ('version', version), ('label', _labels(binding or {}))):
                    if value:
                        require(not task.get(key) or task[key] == value, '交接登记有变化，未替换原登记')
                        task[key] = value
                event['ticket'] = ticket
                if validation=='ready' and supersedes:
                    event['supersedes'] = dict(supersedes)
            return self._store(name, data, fields, reference, event, links, history)

    def _destination(self, folder, name, sha, fields, reference, event, by_file, records):
        """Resolve the whole basename group, including earlier disambiguated copies."""
        path = local(folder / name)
        base = path.relative_to(self.raw).as_posix()
        related = {}
        for entry in records:
            key = entry.get('file')
            if (entry.get('module')==event['module'] and key in by_file and
                    entry.get('original_name',Path(key).name)==name):
                related.setdefault(key,entry.get('reference'))
        if not path.exists() and base not in by_file and not related:
            return path, None
        ambiguous = base not in related
        for key, source in related.items():
            old = by_file[key]
            if _distinct(old, fields, source, reference):
                continue
            existing = local(self.raw/safe(key))
            if old.get('sha256')==sha and existing.is_file() and digest(existing)==sha:
                return existing, old
            if key not in event.get('supersedes',()) and old.get('selected',True):
                ambiguous = True
        if ambiguous and fields.get('selected', True):
            fields.update(selected=False, selection_pending=True)
            event['reason'] = '同名资料的身份或版本需要确认，已另存，尚未选用'
        suffix = hashlib.sha256(encode([sha,reference,fields]).encode()).hexdigest()[:16]
        new = local(folder / f'{path.stem}-{suffix}{path.suffix}')
        require(not new.exists() and new.relative_to(self.raw).as_posix() not in by_file,
                '版本文件名冲突，请检查原件和登记')
        return new, None

    def _store(self, name, data, fields, reference, event, links, history):
        created = None
        try:
            changes = {self.history: history}
            if data is not None:
                self.raw.mkdir(mode=0o700, exist_ok=True)
                skill = event['module']
                folder = self.raw / skill
                folder.mkdir(mode=0o700, exist_ok=True)
                sha = hashlib.sha256(data).hexdigest()
                by_file = {r['file']: r for r in links['records']}
                event['original_name'] = name
                path, old = self._destination(folder, name, sha, fields, reference, event,
                                              by_file, history['records'])
                key = path.relative_to(self.raw).as_posix()
                if old is None:
                    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
                    with os.fdopen(os.open(path, flags, 0o600), 'wb') as stream:
                        created = path
                        stream.write(data)
                    require(digest(path) == sha, '原始文件归档校验失败')
                    links['records'].append(dict(file=key, module=skill, sha256=sha, **fields))
                    changes[self.links] = links
                elif key in event.get('supersedes',{}):
                    # A previously unavailable reader can now validate the same bytes.
                    old.pop('selection_pending', None)
                    old.update(fields, selected=True)
                    changes[self.links] = links
                elif {**old, **fields} != old or old.get('selected', True) != fields.get('selected', True):
                    event['reason'] = '已有同一文件的不同登记，保留原登记，请确认'
                    fields = {'selected': False}
                else:
                    fields = old

                prior = event.pop('supersedes', {})
                if prior and fields.get('selected', True):
                    for rel, expected in prior.items():
                        row = by_file.get(rel)
                        require(row and row.get('sha256')==expected and
                                digest(local(self.raw/safe(rel)))==expected and
                                all(r.get('ticket')==event['ticket'] for r in history['records']
                                    if r.get('file')==rel),
                                '原件已变化或由其他任务共用，未更改选用状态')
                        if rel != key:
                            row['selected'] = False
                            row.pop('selection_pending',None)
                    event['supersedes'] = list(prior)
                    changes[self.links] = links
                event.update(file=key, sha256=sha, size=len(data), selected=fields.get('selected', True))
            history['records'].append(dict(event, reference=reference))
            _publish(changes)
            return event
        except BaseException:
            if created:
                created.unlink(missing_ok=True)
            raise


def register_batch(folder, inputs, labels, sets):
    """Index only successfully delivered inputs. Never edit a user's CSV or legacy register."""
    target = local(folder/'links.json')
    if any((folder/name).exists() for name in ('links.csv','文件登记.csv')):
        return
    if target.exists() and (not isinstance((body:=read(target)),dict) or body.get('kind')!='research-materials'):
        return
    new = _registry(target,'research-materials')
    known = {r['file'] for r in new['records']}
    ready = set()
    for _,data in sets:
        for r in data['records']:
            if r.get('entry') and not r['issues'] and r['status'] not in ('error','unknown','waiting'):
                for key in r['source_refs']:
                    ref = data['sources'][key]
                    ready.add((ref['name'],ref['sha256']))
    extra = []
    for module, paths in inputs.items():
        for p in paths:
            name = p.relative_to(folder).as_posix()
            if name in known or str(p) in labels:
                continue
            sha = digest(p)
            if (p.name,sha) in ready:
                extra.append(dict(file=safe(name),module=module,sha256=sha))
    if not extra or (not target.exists() and len(extra)<2):
        return
    lock = folder/'.acquisition.lock'
    lock.mkdir(mode=0o700)
    try:
        require(new==_registry(target,'research-materials'),'登记在制作时发生变化，保留原文件')
        new['records'].extend(extra)
        _publish({target:new})
    finally:
        lock.rmdir()
