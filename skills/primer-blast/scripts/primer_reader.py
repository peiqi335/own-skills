"""Read archived, inert Primer-BLAST HTML. Never use a live form or rerun a search."""
from collections import defaultdict
from html.parser import HTMLParser
import math
import re
from urllib.parse import parse_qs, urlsplit

VOID = set("area base br col embed hr img input link meta param source track wbr".split())
DROP = set("head script style iframe embed object svg noscript template nav footer header".split())
NON_RESULT = re.compile(r'(?:^|[\s_-])(?:help(?:box)?|examples?|sample|tooltip|navigation|menu|sr-only|d-none|invisible)(?=$|[\s_-])', re.I)
HIDDEN_STYLE = re.compile(r'(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))\s*(?:!\s*important\s*)?(?:;|$)', re.I)
FIELDS = {
    'PRIMER_LEFT_INPUT': 'Forward primer', 'PRIMER_RIGHT_INPUT': 'Reverse primer',
    'PCR_TEMPLATE': 'Input PCR template', 'ORGANISM': 'Organism',
    'PRIMER_SPECIFICITY_DATABASE': 'Database', 'PRIMER_PRODUCT_MIN': 'Product min',
    'PRIMER_PRODUCT_MAX': 'Product max', 'TOTAL_PRIMER_SPECIFICITY_MISMATCH': 'Total mismatches',
    'PRIMER_3END_SPECIFICITY_MISMATCH': "3' end mismatches",
    'MISMATCH_REGION_LENGTH': 'Mismatch region length', 'SEARCH_SPECIFIC_PRIMER': 'Specificity check',
    'GROUP_TARGET': 'Group targets', 'EVALUE': 'E value', 'TOTAL_MISMATCH_IGNORE': 'Mismatch cutoff',
    'RANGE_FROM': 'Range from', 'RANGE_TO': 'Range to', 'ENTREZ_QUERY': 'Entrez query',
}
DB_NAMES = {
    'refseq reference genome database': 'refseq_representative_genomes',
    'refseq representative genomes': 'refseq_representative_genomes',
    'refseq rna database': 'refseq_rna', 'ncbi transcript reference sequences': 'refseq_rna',
    'refseq representative rna (refseq_rna)': 'refseq_rna',
}
LABELS = {
    'assay': ['assay', 'assay id', 'assay name', 'primer pair', 'primer pair id',
              'primer pair name', 'pair id', 'pair name', '引物对', '引物对名称', '引物对编号', '成对记录名'],
    'organism': ['organism', 'species', '物种', '物种名称', '物种标识'],
    'database': ['database', '数据库'],
}
PRODUCT = re.compile(r'\bproduct length\s*=\s*(\d+)\b', re.I)
NO_TARGET = re.compile('no target templates were found|there are no targets', re.I)
STATUS_END = r'(?: in (?:the )?selected database:\s*.+)?[.!]?'
EMPTY_STATUS = re.compile(r'(?:'+NO_TARGET.pattern+r')'+STATUS_END, re.I)
NO_PRIMERS = re.compile(r'no primers were found'+STATUS_END, re.I)
ERROR = re.compile(r'job (?:has )?expired|invalid job|job not found|\berror\b|service unavailable|request failed', re.I)
WAIT = re.compile(r'still running|status:\s*waiting|please wait|refreshed automatically|\bqueued\b', re.I)


def compact(text):
    return ' '.join(text.split())


def norm(key, text):
    value = compact(str(text))
    if key in ('PRIMER_LEFT_INPUT', 'PRIMER_RIGHT_INPUT'):
        return value.upper()
    if key in ('database', 'PRIMER_SPECIFICITY_DATABASE'):
        return DB_NAMES.get(value.lower(), value)
    if key in ('organism', 'ORGANISM'):
        return re.sub(r'\s*\(taxid filter\)$', '', value, flags=re.I)
    return value


class Node:
    """Only a temporary read tree. No original tags, attributes or scripts are serialized."""
    def __init__(self, tag, attributes=()):
        self.tag = tag
        self.a = dict(attributes)
        self.classes = set((self.a.get('class') or '').split())
        self.children = []
        self.closed = tag in VOID
        self.ignored = (tag in DROP or self.a.get('id') == 'account_info_content'
                        or bool(self.classes & {'reanlz', 'account-panel', 'usa-sr-only'}))
        self.hidden = (
            self.ignored or 'hidden' in self.a
            or (self.a.get('aria-hidden') or '').strip().lower() == 'true'
            or (self.a.get('role') or '').lower() in ('navigation','tooltip','menu')
            or tag in ('aside','blockquote','code','samp','q','button','select','textarea')
            or bool(HIDDEN_STYLE.search(self.a.get('style') or ''))
            or ('hidden' in self.classes and 'shown' not in self.classes)
            or bool(NON_RESULT.search((self.a.get('class') or '')+' '+(self.a.get('id') or '')))
        )
        self.excluded = self.hidden or 'ncbi-live-bar' in self.classes

    def walk(self, *tags, view='result'):
        for child in self.children:
            if not isinstance(child, Node) or child.ignored:
                continue
            if (view=='result' and child.excluded) or (view=='links' and child.hidden):
                continue
            if not tags or child.tag in tags:
                yield child
            yield from child.walk(*tags, view=view)

    def text(self, *, blocks=False):
        return ''.join(text_chunks(self, blocks))


def text_chunks(node, blocks):
    if node.excluded:
        return
    if node.tag == 'br':
        yield '\n'
    for child in node.children:
        if isinstance(child, str):
            yield child
        else:
            # The audit sees block boundaries, never "SYN_1product length" when
            # an accession and the next <pre> have no intervening whitespace.
            separate = blocks and child.tag in ('div', 'p', 'pre', 'tr', 'th', 'td', 'dd', 'dt', 'section')
            if separate:
                yield '\n'
            yield from text_chunks(child, blocks)
            if separate:
                yield '\n'


class Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = Node('root')
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        if len(self.stack) > 160:
            raise ValueError('报告嵌套过深')
        child = Node(tag, attrs)
        self.stack[-1].children.append(child)
        if not child.closed:
            self.stack.append(child)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack[i].closed = True
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack[-1].tag not in DROP:
            self.stack[-1].children.append(data)


def saved_link(url):
    """Accept only explicit, archived manual links. Never manufacture a submission URL."""
    if not isinstance(url, str) or not url or re.search(r'[\s\\\x00-\x1f\x7f]', url):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.netloc != 'www.ncbi.nlm.nih.gov' or parsed.fragment:
            return None
        fields = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=180)
    except ValueError:
        return None
    if re.fullmatch(r'/(nucleotide|nuccore|protein)/[A-Za-z0-9_.-]+/?', parsed.path):
        if set(fields) <= {'from', 'to', 'report', 'db', 'strand'}:
            return 'record'
        return None
    if parsed.path not in ('/tools/primer-blast/index.cgi', '/tools/primer-blast/primertool.cgi'):
        return None
    if set(fields) == {'job_key'} and len(fields['job_key']) == 1 and fields['job_key'][0]:
        return 'history'
    allowed = set(FIELDS) | {'LINK_LOC','PAGE_TYPE','USER_TYPE','CMD'}
    # Saved edit forms may explicitly include an empty library selector.
    if parsed.path.endswith('/index.cgi') and 'CMD' not in fields and fields.get('PRIMER_MISPRIMING_LIBRARY') == ['']:
        allowed.add('PRIMER_MISPRIMING_LIBRARY')
    if set(fields) - allowed:
        return None
    if not all(len(v) == 1 for v in fields.values()):
        return None
    if not all(fields.get(k, [''])[0] for k in ('PRIMER_LEFT_INPUT', 'PRIMER_RIGHT_INPUT')):
        return None
    if 'CMD' not in fields:
        return 'form'
    if fields['CMD'] == ['Put'] and parsed.path.endswith('/primertool.cgi'):
        return 'rerun'
    return None


def rows(table):
    if table is None:
        return []
    return [[compact(cell.text()) for cell in row.walk('th', 'td')] for row in table.walk('tr')]


def content(node):
    """Return ordered (kind, text, href) items from a results block, without active HTML."""
    for child in node.children:
        if isinstance(child, str):
            yield ('text', child, '')
        elif child.excluded:
            continue
        elif child.tag == 'pre':
            yield ('pre', child.text(), '')
        elif child.tag == 'a':
            href = child.a.get('href')
            yield ('anchor', child.text(), href if saved_link(href) == 'record' else '')
        elif child.tag == 'br':
            yield ('break', '\n', '')
        elif child.tag not in DROP and child.tag not in ('button', 'select'):
            yield from content(child)


def has_alignment(text):
    """Check visible row structure only. Keep original whitespace for display."""
    labels = []
    for line in text.splitlines():
        row = re.match(r'((?:forward|reverse) primer|template) \S+ \S+ \S+', compact(line), re.I)
        if row:
            labels.append(row[1].lower().split()[-1])
    return len(labels)>=4 and labels==['primer','template']*(len(labels)//2)


def read_pair(node, notes):
    heading = next(node.walk('h2', 'h3'), None)
    table = next((t for t in node.walk('table') if t.a.get('id') not in ('statInfo','params')
                  and 'searchInfo' not in t.classes), None)
    if node.tag != 'root' and not node.closed:
        notes.append('引物对区域未闭合')
    if table is not None and not table.closed:
        notes.append('属性表未闭合')
    cells = rows(table)
    missing = []
    attributes = {row[0].casefold():len(row) for row in cells if len(row)>1 and row[1]}
    if (not {'forward primer','reverse primer'}.issubset(attributes)
            or attributes['forward primer'] != attributes['reverse primer']
            or attributes['forward primer'] < len(cells[0])):
        missing.append('引物对属性表')
    groups, lengths = [], []
    title = ''
    for sub in node.walk('div','section','h3','h4'):
        if 'prPairTl' in sub.classes:
            title = compact(sub.text())
        if 'prPairDtl' not in sub.classes:
            continue
        if not sub.closed or any(not p.closed for p in sub.walk('pre')):
            notes.append('比对区域未闭合')
        if not sub.text().strip():
            continue
        parts = list(content(sub))
        groups.append((title, parts))
        # Never let a complete block mask a second, truncated product.
        body = '\n'.join(value for kind, value, _ in parts if kind=='pre')
        if any(not has_alignment(block) for block in PRODUCT.split(body)[2::2]):
            missing.append('逐项比对正文')
        header = ''
        prior_template = ''
        for kind, text, _ in parts:
            if kind != 'pre':
                header += text
                continue
            # A template heading can introduce several consecutive pre blocks.
            # Inherit it only across whitespace in the same prPairDtl. Different
            # intervening text, a new heading, or a new group resets the binding.
            if not header.strip():
                header = prior_template
            prior_template = ''
            for line in text.splitlines():
                if line.lstrip().startswith('>'):
                    header = line
                    prior_template = ''
                for value in PRODUCT.findall(line):
                    if not re.search(r'>\s*[A-Za-z0-9_.|-]+', header) or len(value) > 18 or int(value) < 1:
                        notes.append('记录缺少可核对的模板标识或长度')
                    else:
                        lengths.append(int(value))
                        prior_template = header
            header = ''
        title = ''
    return dict(title=compact(heading.text()) if heading else '', table=cells,
                groups=groups, lengths=lengths, missing=list(dict.fromkeys(missing)))


def labels_from_text(line, values):
    for key, names in LABELS.items():
        match = re.fullmatch('(?:'+'|'.join(map(re.escape, names))+r')\s*[:：]\s*(.+)', line, re.I)
        if match and match[1].casefold() not in {'unknown','n/a','?','-','—','待核','未登记','未提供','未知'}:
            values[key].add(norm(key, match[1]))


def saved_parameters(root, notes):
    # Hidden form values and the collapsible Search Summary are archive
    # metadata. Neither contributes text to result-state recognition.
    echoed, params = defaultdict(set), []
    for n in root.walk('input', 'table', view='metadata'):
        if n.tag == 'input' and n.a.get('name') in FIELDS and n.a.get('value'):
            echoed[n.a['name']].add(n.a['value'])
        elif n.tag == 'table' and (n.a.get('id') == 'params' or 'searchInfo' in n.classes):
            for row in n.walk('tr'):
                cells = [compact(c.text()) for c in row.walk('td')]
                if cells:
                    params.append(cells)
            if not n.closed:
                notes.append('摘要表未闭合')
    return echoed, params


def status_messages(nodes):
    """Accept explicit, visible statements. Never mine a whole page for status words."""
    for node in nodes:
        region = (node.a.get('role') in ('alert', 'status')
                  or bool(node.classes & {'msg','error','waiting','status','alert','result-status'}))
        heading = node.tag in ('h1','h2','h3','h4')
        simple = node.tag in ('p','div','span') and all(isinstance(c,str) for c in node.children)
        if not node.closed or not (region or heading or simple or node.tag=='p'):
            continue
        text = compact(node.text())
        if not text or len(text) > 500 or '://' in text:
            continue
        if NO_PRIMERS.fullmatch(text) and (region or heading):
            yield 'no_primers', text
        elif EMPTY_STATUS.fullmatch(text):
            # A bare paragraph can contradict an alignment but cannot
            # establish an empty result by itself.
            yield ('empty' if region or heading else 'denial'), text
        elif ERROR.fullmatch(text.rstrip(' .!')) or (region and ERROR.match(text)):
            yield 'error', text
        elif WAIT.fullmatch(text.rstrip(' .!…')) or (region and WAIT.match(text)):
            yield 'waiting', text


def read_html(raw, labels):
    tree = Tree()
    tree.feed(raw.decode('utf-8-sig'))
    tree.close()
    root = tree.root
    nodes = list(root.walk())
    notes, malformed, annotations = [], [], []
    fields, links = defaultdict(set), defaultdict(set)
    echoed, params = saved_parameters(root, notes)
    summary = {}
    # The archive toolbar supplies manual links only, never result text.
    for anchor in root.walk('a', view='links'):
        url = anchor.a.get('href')
        purpose = saved_link(url)
        if purpose in ('rerun', 'history', 'form'):
            links[purpose].add(url)
    for n in nodes:
        if n.tag == 'table' and n.a.get('id') != 'params' and 'searchInfo' not in n.classes:
            for row in rows(n):
                if len(row)==2:
                    labels_from_text(': '.join(row), fields)
        elif n.tag == 'dl':
            key = ''
            for elem in n.walk('dt','dd'):
                text = compact(elem.text())
                if elem.tag == 'dt':
                    key = text.rstrip(':：')
                elif key.lower() in ('input pcr template', 'specificity of primers'):
                    if key.lower() == 'specificity of primers':
                        if not n.closed or not elem.closed:
                            malformed.append('特异性结果字段未闭合')
                        if key.lower() in summary and summary[key.lower()] != text:
                            malformed.append('存在不一致的特异性结果字段')
                    summary[key.lower()] = text
                    key = ''
                elif key:
                    labels_from_text(key+': '+text, fields)
                    key = ''
        elif n.tag in ('p', 'li', 'div', 'pre', 'span') and not n.classes.intersection({'hidden','reanlz','ncbi-live-bar'}):
            if n.tag in ('p', 'pre') or all(isinstance(c,str) or c.tag in ('b','strong','span','br') for c in n.children):
                for line in n.text().splitlines():
                    labels_from_text(compact(line), fields)
    specificity = summary.get('specificity of primers', '')
    match = re.search(r'selected database:\s*(.+?)(?:\s*\(Organism limited to\s+(.+)\))?\s*$', specificity, re.I)
    if match:
        fields['database'].add(norm('database',match[1]))
        if match[2]:
            fields['organism'].add(norm('organism', match[2]))
    for key, echo in [('database','PRIMER_SPECIFICITY_DATABASE'), ('organism','ORGANISM')]:
        for val in echoed.get(echo, []):
            if key == 'organism' and val.isdigit():
                if not fields['organism'] and not labels.get('organism'):
                    notes.append('只保存了物种编号，缺少物种名称')
                continue
            fields[key].add(norm(key,val))
    pairs = [read_pair(n,malformed) for n in nodes if 'prPairInfo' in n.classes]
    if not pairs and any('prPairDtl' in n.classes for n in nodes):
        pairs = [read_pair(root,malformed)]
    lengths = [length for pair in pairs for length in pair['lengths']]
    messages = list(status_messages(nodes))
    states = {key for key, _ in messages}
    empty = bool(EMPTY_STATUS.fullmatch(specificity)) or 'empty' in states
    no_primers = (specificity if NO_PRIMERS.fullmatch(specificity) else
                  next((text for kind,text in messages if kind=='no_primers'), ''))
    # Preserve the orphan-block integrity check, independent of status wording.
    if len(PRODUCT.findall(root.text(blocks=True))) != len(lengths):
        malformed.append('网页中的结果数量与可核对的比对块不一致')
    # Read an explicit result in the supplied summary. Do not infer a result
    # from a blank table, a help paragraph, or a historical expectation.
    saved_tables = [n for n in nodes if n.tag == 'table' and n.a.get('id') == 'statInfo']
    reconstructed = (not pairs and bool(saved_tables)) or labels.get('provenance') == 'reconstructed_display_no_raw_response'
    saved_result = ''
    if reconstructed:
        titles = [n for box in nodes if 'resBox' in box.classes and box.closed
                  and 'hidden' not in box.a and not any(t in saved_tables for t in box.walk('table'))
                  for n in box.walk('h2','h3','h4') if n.closed and 'hidden' not in n.a]
        if (not pairs and not lengths and len(saved_tables)==1 and saved_tables[0].closed
                and any(len(row)==2 and all(row) for row in rows(saved_tables[0]))
                and len(titles)==1 and (NO_TARGET.fullmatch(compact(titles[0].text()).rstrip('.'))
                                         or NO_PRIMERS.fullmatch(compact(titles[0].text())))):
            saved_result = compact(titles[0].text())
            if not NO_PRIMERS.fullmatch(saved_result):
                empty = True
        else:
            malformed.append('保存的汇总页没有可独立读取的完整结果')
    if 'error' in states or ERROR.match(specificity):
        status = 'error'
    elif 'waiting' in states or WAIT.match(specificity):
        status = 'waiting'
    elif no_primers:
        if empty or lengths or re.match('target templates were found', specificity, re.I):
            malformed.append('未找到引物的声明与其他结果矛盾')
        status = 'unknown'
    elif ((empty or 'denial' in states) and lengths) or (
            empty and re.match('target templates were found', specificity, re.I)):
        malformed.append('无目标声明与现有结果矛盾')
        status = 'unknown'
    elif malformed:
        status = 'unknown'
    elif lengths:
        status = 'results'
    elif empty:
        status = 'empty'
    else:
        status = 'unknown'
    notes.extend(malformed)
    no_primers = no_primers if status=='unknown' and not malformed else ''
    if no_primers:
        notes.append('原页未找到引物，不能作为已核对引物对的无产物记录')
    elif status not in ('results','empty'):
        notes.append({'error':'原网页报告错误','waiting':'原网页尚在等待','unknown':'无法确认报告终态'}[status])
    if saved_result and (status=='empty' or no_primers):
        annotations.append('按本次保存的汇总页原文展示。来源是整理页，未保留原始响应。')
    elif not params:
        notes.append('未留存完整 Search Summary')
    if not pairs and not no_primers and not (saved_result and status=='empty'):
        notes.append('详细结果区未留存或格式不支持')
    for row in params:
        if len(row) != 2:
            notes.append('摘要表存在不规则行')
            continue
        if re.fullmatch(r'(?:Min|Max|Opt) (?:Tm|Primer size)|Max Tm difference', row[0],re.I):
            try:
                value = float(row[1])
            except ValueError:
                continue
            if not math.isfinite(value) or abs(value)>1e8 or 0<abs(value)<1e-100:
                annotations.append('Search Summary 中部分数值的数量级异常，已按网页原文保留。')
    info, conflicts = {}, []
    for key in LABELS:
        vals = fields[key] - {''}
        if len(vals)>1 or (labels.get(key) and vals and norm(key,labels[key]) not in vals):
            conflicts.append(key)
            notes.append('报告字段与其他记录不一致，未自动归组：'+key)
        if len(vals)==1:
            info[key]=next(iter(vals))
        elif not vals and not labels.get(key) and key in ('assay','organism'):
            notes.append('缺少明确的' + ('引物对名称' if key=='assay' else '物种') + '，保留单页')
    registered = {k:str(v) for k,v in (labels.get('registered') or {}).items() if k in FIELDS and v is not None}
    identity_keys = {'assay','organism','database','PRIMER_LEFT_INPUT','PRIMER_RIGHT_INPUT',
                     'ORGANISM','PRIMER_SPECIFICITY_DATABASE'}
    for k,values in echoed.items():
        # Keep a numeric taxon echo for viewing without comparing it to a species name.
        comparable = [v for v in values if not (k=='ORGANISM' and v.isdigit()
                      and not registered.get(k,'').isdigit())]
        if not comparable:
            continue
        distinct = {norm(k,v) for v in comparable}
        if len(distinct)>1 or (k in registered and norm(k,registered[k]) not in distinct):
            conflicts.append(k)
            if k in identity_keys:
                notes.append('表单登记与返回字段存在差异：'+k)
            else:
                annotations.append(f"{k}  表单登记 {registered.get(k,'未登记')}，网页返回 {' / '.join(sorted(values))}。两项分别保留。")
    manual = {}
    for k, kind in [('form_url','form'), ('result_url','rerun'), ('terminal_result_url','history')]:
        url = labels.get(k)
        if url and saved_link(url) == kind:
            if all(parse_qs(urlsplit(x).query) == parse_qs(urlsplit(url).query) for x in links[kind]):
                links[kind] = {url}
            else:
                links[kind].add(url)
    for purpose,collection in links.items():
        if len(collection)>1:
            notes.append('同类在线地址不唯一，已省略入口')
        else:
            manual[purpose]=next(iter(collection))
    if reconstructed:
        info['result_source'] = 'saved_summary'
    if no_primers:
        info['no_primers'] = True
    if len(pairs)>1:
        # A page-level assay is not a binding for any individual pair.
        info['pairs'] = [dict(title=p['title'], lengths=p['lengths'] if status=='results' else [])
                         for p in pairs]
        info['unassigned'] = True
        notes.append('同页包含多对引物，已分组保留详情。需逐对提供明确登记和对应单对材料后再纳入矩阵')
    if status=='results':
        for i,pair in enumerate(pairs,1):
            missing = pair['missing'] if pair['lengths'] else [*pair['missing'], '结果正文']
            if missing:
                info.update(partial=True, unassigned=True)
                notes.append(f'第 {i} 个结果区缺少完整的{"、".join(missing)}，保留可读部分，可按原编号补交')
    info.update(lengths=lengths if status=='results' and len(pairs)==1 else [],conflict=bool(conflicts),
                identity_conflict=bool(set(conflicts) & identity_keys))
    if info['identity_conflict'] or labels.get('mapping_issue'):
        manual.clear()
        notes.append('身份未核对，已停用在线入口')
    fallback = [] if pairs or summary else list(dict.fromkeys(t for k,t in messages if k==status))
    if no_primers and no_primers!=specificity:
        fallback = [no_primers]
    return dict(status=status,info=info,summary=summary,params=params,pairs=pairs,manual=manual,
                annotations=list(dict.fromkeys(annotations)),saved_result=saved_result if status=='empty' or no_primers else '',
                echoed=echoed,registered=registered,conflicts=conflicts,notes=list(dict.fromkeys(notes)),
                fallback=fallback)
