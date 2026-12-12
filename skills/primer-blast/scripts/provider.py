"""Render saved reports only. Called by the shared local runner."""
import csv
import hashlib
from html import escape
from pathlib import Path
import re
import shutil
from string import Template

from primer_reader import FIELDS, read_html

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'assets/templates/report.html'
STYLE = ROOT / 'assets/primer-report.css'
STATE = {'results':'报告列有产物','empty':'未报告产物','unknown':'无结果信息',
         'error':'原页返回错误','waiting':'原页尚在等待'}


def add_options(parser):
    pass


def doctor():
    return [f'缺少 {path.name}' for path in (TEMPLATE, STYLE, *demo()) if not path.is_file()]


def demo():
    return [ROOT/'examples'/x for x in ('north.html', 'south.html')]


def check_export(path, label):
    try:
        report = read_html(path.read_bytes(), label)
    except (ValueError, AssertionError):
        return 'incomplete'
    if report['info'].get('identity_conflict'):
        return 'mismatch'
    if report['info'].get('partial') or report['info'].get('no_primers'):
        return 'partial'
    return 'ready' if report['status'] in ('results', 'empty') else 'incomplete'


def remote_link(url, label):
    return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>'


def table(rows):
    body = []
    for i, row in enumerate(rows):
        cells = []
        for j, value in enumerate(row):
            tag = 'th' if not i or not j else 'td'
            cells.append(f'<{tag}>{escape(str(value))}</{tag}>')
        body.append('<tr>' + ''.join(cells) + '</tr>')
    return '<table>' + ''.join(body) + '</table>'


def pair_html(pair):
    title = f'<h2>{escape(pair["title"])}</h2>' if pair['title'] else ''
    grid = ''
    if pair['table']:
        cols = '<colgroup>'+'<col>'*7+'</colgroup>' if len(pair['table'][0])==7 else ''
        grid = '<div class="overflow">'+table(pair['table']).replace('<table>', '<table>'+cols,1)+'</div>'
    groups = []
    for heading, parts in pair['groups']:
        if heading:
            groups.append(f'<div class="prPairTl"><b>{escape(heading)}</b></div>')
        groups.append('<div class="prPairDtl">')
        for kind, text, url in parts:
            if kind == 'pre':
                # Preserve even a leading line feed (browsers otherwise consume one after <pre>).
                groups.append('<pre><span></span>'+escape(text)+'</pre>')
            elif kind == 'anchor' and url:
                groups.append(remote_link(url,text))
            elif kind == 'break':
                groups.append('<br>')
            else:
                groups.append(escape(text))
        groups.append('</div>')
    return '<article lang="en" class="pair prPairInfo">'+title+grid+''.join(groups)+'</article>'


def make_downloads(pairs, folder, name):
    if not any(len(p['table'])>1 for p in pairs):
        return ''
    folder.mkdir(exist_ok=True)
    links = []
    for suffix, label in [('txt','Text'),('csv','CSV'),('tsv','Tabular')]:
        path = folder/f'{name}.{suffix}'
        with path.open('x', encoding='utf-8-sig' if suffix!='txt' else 'utf-8', newline='') as fp:
            writer = csv.writer(fp, delimiter=',' if suffix=='csv' else '\t', lineterminator='\n')
            for pair in pairs:
                if not pair['table']:
                    continue
                if suffix == 'txt':
                    fp.write(pair['title']+'\n')
                    for row in pair['table']:
                        fp.write('\t'.join(row)+'\n')
                    fp.write('\n')
                else:
                    # Spreadsheet imports must treat formula-like cells as literal text.
                    for row in [[pair['title']],*pair['table'],[]]:
                        writer.writerow(["'"+v if v.lstrip().startswith(('=','+','-','@')) else v for v in row])
        links.append(f'<a download href="../downloads/{path.name}">{label}</a>')
    return ('<details class="download" lang="en"><summary>Download primer pairs</summary>'
            '<div class="menu">'+''.join(links)+'</div></details>')


def stats_html(params):
    if not params:
        return ''
    rawrows = ''.join('<tr>'+''.join(f'<td>{escape(val)}</td>' for val in row)+'</tr>' for row in params)
    return ('<details id="search-summary" class="stats" lang="en"><summary>'
            '<span class="other">Other reports</span><span class="link">Search Summary</span></summary>'
            '<div class="canvas"><table id="params" class="searchInfo">'
            '<caption>Search parameters and other details</caption>'+rawrows+'</table></div></details>')


def render(item, path, digest, labels, title, downloads):
    manual = item['manual']
    controls = ''.join(remote_link(manual[k], label) for k,label in
        [('form','打开参数表单 ↗'),('rerun','按原参数重新查询（发起新查询）↗'),('history','历史在线结果 ↗')]
        if k in manual)
    summary = ''.join(f'<dt>{key}</dt><dd>{escape(item["summary"][key.lower()])}</dd>'
                      for key in ('Input PCR template','Specificity of primers') if key.lower() in item['summary'])
    state = ''
    if item['saved_result']:
        for k, label in [('organism','Organism'), ('database','Database')]:
            if k in item['info']:
                summary += f'<dt>{label}</dt><dd>{escape(item["info"][k])}</dd>'
        summary += '<dt>保存页结果</dt><dd>'+escape(item['saved_result'])+'</dd>'
    elif item['info'].get('partial'):
        state = '<div class="state">本页仅保留部分详情</div>'
    elif item['status'] not in ('results','empty') or not item['summary']:
        label = '未找到引物' if item['info'].get('no_primers') else STATE[item['status']]
        state = ('<div class="state">'+escape(label)+' '+
                 escape(' '.join(item['fallback']))+'</div>')
    data = [['字段','表单登记','报告返回字段']]
    for key, label in FIELDS.items():
        if key not in item['registered'] and key not in item['echoed']:
            continue
        data.append([label+' · '+key, item['registered'].get(key,'未登记'),
                     ' / '.join(sorted(item['echoed'].get(key,()))) or '未返回'])
    params = table(data) if len(data)>1 else '<p>此页没有保存表单字段。</p>'
    source = f'<p>来源文件　{escape(path.name)}<br>SHA-256　<code>{digest}</code></p>'
    if item['info'].get('result_source')=='saved_summary':
        source += '<p>结果来源　保存的汇总页</p>'
    identity = [['字段','独立登记','报告标识']]
    for k, label in [('assay','引物对'),('organism','物种'),('database','数据库')]:
        identity.append([label, labels.get(k,'未登记'),item['info'].get(k,'未识别')])
    source += table(identity)
    return Template(TEMPLATE.read_text(encoding='utf-8')).substitute(
        title=escape(title), actions=controls, summary=summary, state=state,
        statistics=stats_html(item['params']), parameters=params,
        details=('<details class="report" open><summary lang="en">Detailed primer reports</summary>'
                 '<div class="results">'+downloads+''.join(pair_html(pair) for pair in item['pairs'])+
                 '</div></details>') if item['pairs'] else '',
        source=source)


def build(inputs, out, args):
    (out/'assets').mkdir(exist_ok=True)
    (out/'reports').mkdir(exist_ok=True)
    shutil.copyfile(STYLE, out/'assets'/STYLE.name)
    results = []
    for i, path in enumerate(inputs,1):
        name = f'r{i}'
        rec = dict(id=name, type='primer-blast.report', title=path.stem, source=str(path), entry=None,
                   status='unknown', review={'source':'pending','visual':'pending'}, issues=[], summary={})
        labels = args.labels.get(str(path),{})
        raw = path.read_bytes()
        try:
            item = read_html(raw, labels)
        except (ValueError,AssertionError) as exc:
            rec['issues'] = ['无法可靠读取已存网页，请检查编码和文件完整性']
            results.append(rec)
            continue
        fields = item['info']
        title = ' → '.join(str(v) for v in [labels.get('assay') or fields.get('assay'),
                        labels.get('species_label') or labels.get('organism') or fields.get('organism')] if v)
        if any(k in item['conflicts'] for k in ('assay','organism','database')):
            title = path.stem
        rec.update(status=item['status'],summary=fields,title=title or path.stem,
                   issues=item['notes'],annotations=item['annotations'],entry=f'reports/{name}.html')
        downloads = make_downloads(item['pairs'], out/'downloads', name)
        html = render(item, path, hashlib.sha256(raw).hexdigest(), labels, rec['title'], downloads)
        (out/rec['entry']).write_text(html, encoding='utf-8', newline='')
        results.append(rec)
    return results
