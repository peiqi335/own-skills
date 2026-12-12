"""Render query data with the approved Graphic Summary, Descriptions and Alignments."""
from __future__ import annotations

import html as htmlmod
import json

EMPTY_QUERY_DEF = {"", "No definition line", "None"}


def score_color(bits: float) -> str:
    if bits >= 200:
        return "#ff0000"
    if bits >= 80:
        return "#cc00cc"
    if bits >= 50:
        return "#00cc00"
    if bits >= 40:
        return "#0000ff"
    return "#000000"


def scale_ticks(qlen: int) -> list[int]:
    if qlen <= 1:
        return [1]
    ticks = [1]
    for i in range(1, 5):
        ticks.append(max(1, int(round(qlen * i / 5))))
    ticks.append(qlen)
    out: list[int] = []
    for t in ticks:
        if t not in out:
            out.append(t)
    return out


def fmt_e(v: float) -> str:
    if v == 0:
        return "0.0"
    if v >= 0.001:
        return f"{v:.3g}"
    return f"{v:.2e}".replace("e-0", "e-").replace("e+0", "e+")


def fmt_ident(hsp: dict) -> str:
    if not hsp["alen"]:
        return ""
    return f"{100.0 * hsp['ident'] / hsp['alen']:.2f}%"


def fmt_cover(hsps: list[dict], qlen: int) -> str:
    intervals = sorted((min(h["qfrom"], h["qto"]), max(h["qfrom"], h["qto"])) for h in hsps)
    covered, last = 0, 0
    for start, end in intervals:
        covered += max(0, end - max(start, last + 1) + 1)
        last = max(last, end)
    return f"{100.0 * covered / qlen:.0f}%"


def aln_pre(hsp: dict) -> str:
    q, m, s = hsp["qseq"], hsp["mid"], hsp["hseq"]
    qpos, hpos = hsp["qfrom"], hsp["hfrom"]
    qdir = 1 if hsp["qto"] >= hsp["qfrom"] else -1
    hdir = 1 if hsp["strand"].endswith("Plus") else -1
    chunks = []
    for i in range(0, max(len(q), 1), 60):
        qq, mm, ss = q[i : i + 60], m[i : i + 60], s[i : i + 60]
        q_end = qpos + (len(qq.replace("-", "")) - 1) * qdir
        h_nongap = len(ss.replace("-", ""))
        h_end = hpos + (h_nongap - 1) * hdir
        w = max(len(str(qpos)), len(str(hpos)), len(str(q_end)), len(str(h_end)), 1)
        chunks.append(
            f"Query  {qpos:>{w}}  {qq}  {q_end}\n"
            f"       {' ' * w}  {mm}\n"
            f"Sbjct  {hpos:>{w}}  {ss}  {h_end}"
        )
        qpos = q_end + qdir
        hpos = h_end + hdir
    return "\n\n".join(chunks)


def graphic_svg(rec: dict) -> str:
    qlen = rec["qlen"] or 1
    hits = rec["hits"]
    left = 118
    gw = 500
    query_bar_y = 58
    query_bar_h = 10
    tick_top = query_bar_y - 16
    bar_y0 = 84
    row_h = 16
    width = left + gw + 16
    height = bar_y0 + row_h * max(len(hits), 1) + 8
    ticks = scale_ticks(qlen)
    parts = [f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" width="{width}">']
    parts.append('<text x="8" y="16" font-size="11" fill="#222">Color key for alignment scores</text>')
    keys = [
        ("#000000", "&lt;40", 8),
        ("#0000ff", "40-50", 92),
        ("#00cc00", "50-80", 184),
        ("#cc00cc", "80-200", 276),
        ("#ff0000", "&gt;=200", 380),
    ]
    for color, lab, x in keys:
        parts.append(f'<rect x="{x}" y="22" width="28" height="8" fill="{color}"/>')
        parts.append(f'<text x="{x + 32}" y="30" font-size="10" fill="#222">{lab}</text>')
    parts.append(
        f'<text x="8" y="{query_bar_y + 9}" font-size="12" fill="#111" font-weight="600">Query</text>'
    )
    parts.append(
        f'<rect x="{left}" y="{query_bar_y}" width="{gw}" height="{query_bar_h}" fill="#000000">'
        f"<title>Query {qlen} bp</title></rect>"
    )
    for t in ticks:
        x = left + (t - 1) / max(qlen - 1, 1) * gw if qlen > 1 else left
        parts.append(
            f'<line x1="{x:.1f}" y1="{tick_top}" x2="{x:.1f}" y2="{query_bar_y}" stroke="#111" stroke-width="1"/>'
        )
        anchor = "start" if t == 1 else ("end" if t == qlen else "middle")
        parts.append(
            f'<text x="{x:.1f}" y="{tick_top - 2}" font-size="10" fill="#111" text-anchor="{anchor}">{t}</text>'
        )
    for i, h in enumerate(hits):
        b = h["best"]
        y = bar_y0 + i * row_h
        q0 = min(b["qfrom"], b["qto"])
        q1 = max(b["qfrom"], b["qto"])
        x = left + (q0 - 1) / qlen * gw
        w = max((q1 - q0 + 1) / qlen * gw, 2)
        color = score_color(b["bits"])
        title = htmlmod.escape(
            f"{h['def']}\nScore {b['bits']:.1f}  E {fmt_e(b['evalue'])}  {h['acc']}"
        )
        acc = htmlmod.escape(h["acc"])
        gi = htmlmod.escape(h["gi"])
        parts.append(
            f'<text x="8" y="{y + 9}" font-size="9" fill="#444" font-family="ui-monospace,Menlo,Consolas,monospace">{acc}</text>'
        )
        parts.append(
            f'<a href="#alnHdr_{gi}"><title>{title}</title>'
            f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="10" fill="{color}"/></a>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def job_title(query_def: str) -> str:
    text = (query_def or "").strip()
    if text in EMPTY_QUERY_DEF:
        return "Nucleotide Sequence"
    return text


def page_html(rec: dict, rid: str = "", has_index: bool = False, css_href: str = "viewer.css", nav_href: str = "index.html") -> str:
    hits = rec["hits"]
    stem = rec["stem"]
    desc_rows = []
    for i, h in enumerate(hits, 1):
        b = h["best"]
        desc_rows.append(
            "<tr>"
            f"<td>{i}</td>"
            f"<td><a href='#alnHdr_{htmlmod.escape(h['gi'])}'>{htmlmod.escape(h['def'])}</a></td>"
            f"<td>{b['bits']:.1f}</td>"
            f"<td>{h['total']:.1f}</td>"
            f"<td>{fmt_cover(h['hsps'], rec['qlen'])}</td>"
            f"<td>{fmt_e(b['evalue'])}</td>"
            f"<td>{fmt_ident(b)}</td>"
            f"<td>{h['len']}</td>"
            f"<td class='mono'>{htmlmod.escape(h['acc'])}</td>"
            "</tr>"
        )
    aln_blocks = []
    for h in hits:
        parts = []
        for hsp in h["hsps"]:
            ident_s = (
                f"{hsp['ident']}/{hsp['alen']} ({100.0 * hsp['ident'] / hsp['alen']:.0f}%)"
                if hsp["alen"]
                else ""
            )
            gaps_s = (
                f"{hsp['gaps']}/{hsp['alen']} ({100.0 * hsp['gaps'] / hsp['alen']:.0f}%)"
                if hsp["alen"]
                else "0"
            )
            parts.append(
                f"<div>Score = {hsp['bits']:.1f} bits ({hsp['score']:.0f}),  Expect = {fmt_e(hsp['evalue'])}<br>"
                f"Identities = {ident_s}, Gaps = {gaps_s}<br>"
                f"Strand={hsp['strand']}</div>"
                f"<pre>{htmlmod.escape(aln_pre(hsp))}</pre>"
            )
        aln_blocks.append(
            f"<section class='aln' id='alnHdr_{htmlmod.escape(h['gi'])}'>"
            f"<h3>&gt;{htmlmod.escape(h['acc'])} {htmlmod.escape(h['def'])}</h3>"
            f"<div class='meta'>Length={h['len']} <a class='back' href='#desc'>回到 Descriptions</a></div>"
            + "".join(parts)
            + "</section>"
        )
    kind = "BLASTN"
    nav = f'<nav class="top"><a href="{htmlmod.escape(nav_href)}">离线结果目录</a></nav>' if has_index else ""
    empty = '<p>无命中</p>' if not hits else ""
    rid_row = (
        f"<div><dt>RID</dt><dd>{htmlmod.escape(rid)}</dd></div>\n"
        if rid
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{htmlmod.escape(stem)} 离线 BLAST</title>
<link rel="stylesheet" href="{htmlmod.escape(css_href)}">
</head>
<body id="embedded">
<header>
{nav}
<h1>{htmlmod.escape(stem)}</h1>
<p class="sub">由已有 BLAST XML 生成。请携带整个网站目录。点击色条或 Description 查看逐位比对。</p>
<dl class="summary">
<div><dt>Job title</dt><dd>{htmlmod.escape(job_title(rec.get("query_def", "")))}</dd></div>
{rid_row}<div><dt>Query Length</dt><dd>{rec['qlen']}</dd></div>
<div><dt>Molecule type</dt><dd>nucleic acid</dd></div>
<div><dt>Database Name</dt><dd>{htmlmod.escape(rec['db'])}</dd></div>
<div><dt>Program</dt><dd>{htmlmod.escape(rec['version'])}</dd></div>
<div><dt>Expect</dt><dd>{htmlmod.escape(rec['expect'])}</dd></div>
<div><dt>Hits</dt><dd>{len(hits)}</dd></div>
<div><dt>类型</dt><dd>{htmlmod.escape(kind)}</dd></div>
</dl>
</header>
<main>
<h2>Graphic Summary</h2>
<p class="hint">Mouse over to see the title, click to show alignments。图示最佳 HSP；详细比对列出全部 HSP。</p>
{empty}
<div class="graph">
{graphic_svg(rec)}
</div>
<h2 id="desc">Descriptions</h2>
<table class="desc">
<thead><tr><th>#</th><th>Description</th><th>Max Score</th><th>Total Score</th><th>Query Cover</th><th>E value</th><th>Per. Ident</th><th>Acc. Len</th><th>Accession</th></tr></thead>
<tbody>
{''.join(desc_rows)}
</tbody>
</table>
<h2>Alignments</h2>
{''.join(aln_blocks)}
</main>
<script type="application/json" id="scientific-record">{json.dumps(rec, ensure_ascii=False, sort_keys=True).replace('<', chr(92) + 'u003c').replace('>', chr(92) + 'u003e').replace('&', chr(92) + 'u0026')}</script>
</body>
</html>
"""
