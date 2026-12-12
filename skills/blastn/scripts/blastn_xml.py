"""Read classic and single-file XML2 BLASTN archives, without external resources."""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET


XML2_NS = "{http://www.ncbi.nlm.nih.gov}"
SEARCH = "report/Report/results/Results/search/Search"


def read_report(raw: bytes) -> tuple[ET.Element, list[ET.Element]]:
    """Read the document once, keeping per-query validation independent."""
    text = raw.decode("utf-8-sig")
    if "<!ENTITY" in text or re.search(r"<!DOCTYPE[^>]*\[", text):
        raise ValueError("不读取自定义 XML 实体或内部 DTD")
    # ElementTree does not fetch an external DTD referenced by classic NCBI exports.
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"XML 结构不完整或有误，第 {exc.position[0]} 行") from None
    if root.tag.removeprefix(XML2_NS) in ("BlastXML2", "BlastOutput2"):
        # XML2_S stores one complete Report per query. Never follow XML2 master
        # file links, load schemas, or resolve XInclude while reading the export.
        if "<!DOCTYPE" in text:
            raise ValueError("XML2 不接受 DTD")
        for node in root.iter():
            node.tag = node.tag.removeprefix(XML2_NS)
            if node.tag.startswith("{") or node.tag == "include":
                raise ValueError("不支持 XML2 外部引用或未知命名空间，请提供完整单文件")
        rows = list(root) if root.tag == "BlastXML2" else [root]
        if not rows or any(row.tag != "BlastOutput2" for row in rows):
            raise ValueError("XML2 缺少完整的 BlastOutput2 记录")
        return root, rows
    if root.tag != "BlastOutput":
        raise ValueError("仅支持经典 BlastOutput 或单文件 BLAST XML2")
    if root.findtext("BlastOutput_program") != "blastn":
        raise ValueError("BlastOutput_program 未声明为 blastn")
    rows = root.findall("BlastOutput_iterations/Iteration")
    if not rows:
        raise ValueError("未找到 Iteration 查询记录")
    return root, rows


def _query_identity(root: ET.Element, iteration: ET.Element, *, single: bool) -> tuple[str, str]:
    """Resolve the display label and retain the original ID for this query only."""
    if iteration.tag == "BlastOutput2":
        titles = [iteration.findtext(SEARCH + "/query-title")]
        ids = [iteration.findtext(SEARCH + "/query-id")]
    else:
        titles = [iteration.findtext("Iteration_query-def")]
        ids = [iteration.findtext("Iteration_query-ID")]
        # Top-level metadata may refer only to the first query in a multi-query file.
        if single:
            titles.append(root.findtext("BlastOutput_query-def"))
            ids.append(root.findtext("BlastOutput_query-ID"))
    title = next((v.strip() for v in titles if v and
                  " ".join(v.split()).casefold().rstrip(".") not in ("", "no definition line", "none")), "")
    query_id = next((v.strip() for v in ids if v and v.strip()), "")
    return title or query_id, query_id


def label(root: ET.Element, iteration: ET.Element, *, single: bool) -> str:
    return _query_identity(root, iteration, single=single)[0]


def _accession(identifier: str, accession: str) -> str:
    """Keep a version only when it belongs to the declared accession."""
    if not accession:
        match = re.search(r"(?:^|\|)(?:ref|gb|emb|dbj)\|([^|]+)", identifier)
        return match[1] if match else identifier
    base = re.sub(r"\.\d+$", "", accession)
    versioned = re.compile(re.escape(base) + r"\.\d+")
    versions = {part for part in identifier.split("|") if versioned.fullmatch(part)}
    if versioned.fullmatch(accession):
        versions.add(accession)
    if len(versions) > 1:
        raise ValueError("Hit_id 与 Hit_accession 含不同版本，请核对原始标识")
    return next(iter(versions), accession)


def _xml2_iteration(row: ET.Element) -> tuple[ET.Element, ET.Element]:
    """Map one XML2 report to the existing per-query checks and display fields."""
    def one(node, path):
        matches = node.findall(path)
        if len(matches) != 1:
            raise ValueError(f"XML2 缺少或重复 {path}")
        return matches[0]

    def copy_text(dest, key, src, field):
        values = src.findall(field)
        if len(values) > 1 or (values and len(values[0])):
            raise ValueError(f"XML2 字段结构异常 {field}")
        if values:
            ET.SubElement(dest, key).text = values[0].text

    if row.find("error") is not None:
        raise ValueError("XML2 包含服务错误，无法判断命中情况")
    report = one(row, "report/Report")
    if one(report, "program").text != "blastn":
        raise ValueError("XML2 Report 未声明为 blastn")
    search = one(row, SEARCH)
    root, query = ET.Element("BlastOutput"), ET.Element("Iteration")
    for name, field in (("program", "program"), ("version", "version"),
                        ("db", "search-target/Target/db")):
        copy_text(root, "BlastOutput_" + name, report, field)
    params = ET.SubElement(ET.SubElement(root, "BlastOutput_param"), "Parameters")
    copy_text(params, "Parameters_expect", report, "params/Parameters/expect")
    copy_text(root, "BlastOutput_query-len", search, "query-len")
    for name, field in (("query-ID", "query-id"), ("query-def", "query-title"),
                        ("query-len", "query-len"), ("message", "message")):
        copy_text(query, "Iteration_" + name, search, field)
    hits = one(search, "hits")
    if (hits.text or "").strip() or any(hit.tag != "Hit" for hit in hits):
        raise ValueError("XML2 hits 含未识别内容")
    target = ET.SubElement(query, "Iteration_hits")
    for source in hits:
        hit = ET.SubElement(target, "Hit")
        descriptions = one(source, "description")
        if not len(descriptions) or any(item.tag != "HitDescr" for item in descriptions):
            raise ValueError("XML2 缺少可读的命中描述")
        for tag in ("id", "accession"):
            copy_text(hit, "Hit_" + tag, descriptions[0], tag)
        # Extra descriptors identify aliases of the same hit, not new hits.
        titles = [descriptions[0].findtext("title") or ""]
        for other in descriptions[1:]:
            identifier = other.findtext("id") or other.findtext("accession") or ""
            titles.append((identifier + " " + (other.findtext("title") or "")).strip())
        ET.SubElement(hit, "Hit_def").text = " >".join(titles)
        copy_text(hit, "Hit_len", source, "len")
        hsps = ET.SubElement(hit, "Hit_hsps")
        for original in one(source, "hsps"):
            if original.tag != "Hsp":
                raise ValueError("XML2 hsps 含未识别记录")
            segment = ET.SubElement(hsps, "Hsp")
            for tag in ("bit-score", "score", "evalue", "query-from", "query-to",
                        "hit-from", "hit-to", "identity", "align-len", "gaps",
                        "qseq", "midline", "hseq", "query-strand", "hit-strand"):
                copy_text(segment, "Hsp_" + tag, original, tag)
    return root, query


def parse_iteration(root: ET.Element, iteration: ET.Element, stem: str, *, single: bool) -> dict:
    """Build the display fields of this query only."""
    if iteration.tag == "BlastOutput2":
        root, iteration = _xml2_iteration(iteration)
        single = True

    def number(node, field, cast=int):
        value = node.findtext(field)
        try:
            result = cast(value)
            if not math.isfinite(result):
                raise ValueError()
            return result
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"缺少或无法读取 {field}") from None

    qlen = number(iteration, "Iteration_query-len")
    if qlen <= 0:
        raise ValueError("Iteration_query-len 应为正数")
    if single and number(root, "BlastOutput_query-len") != qlen:
        raise ValueError("Iteration_query-len 与 BlastOutput_query-len 不一致")
    hit_lists = iteration.findall("Iteration_hits")
    if len(hit_lists) != 1 or any(child.tag != "Hit" for child in hit_lists[0]):
        raise ValueError("缺少或无法识别 Iteration_hits，无法判断命中情况")
    message = (iteration.findtext("Iteration_message") or "").strip()
    if message and (message.lower() != "no hits found" or len(hit_lists[0])):
        raise ValueError("报告含异常或与记录冲突的 Iteration_message，请查阅原文件")
    if not len(hit_lists[0]) and (hit_lists[0].text or "").strip():
        raise ValueError("Iteration_hits 中存在未识别内容")
    query_def, query_id = _query_identity(root, iteration, single=single)
    rec = {
        "stem": stem,
        "program": root.findtext("BlastOutput_program") or "",
        "version": root.findtext("BlastOutput_version") or "",
        "db": root.findtext("BlastOutput_db") or "",
        "qlen": qlen,
        "query_def": query_def,
        "query_id": query_id,
        "expect": root.findtext("BlastOutput_param/Parameters/Parameters_expect") or "",
        "hits": [],
    }
    used_ids = set()
    for hit in iteration.findall("Iteration_hits/Hit"):
        hid = (hit.findtext("Hit_id") or "").strip()
        gi = ""
        source_acc = (hit.findtext("Hit_accession") or "").strip()
        m = re.search(r"gi\|(\d+)\|", hid)
        if m:
            gi = m.group(1)
        if not source_acc and not hid:
            raise ValueError("命中缺少 Hit_id 和 Hit_accession")
        acc = _accession(hid, source_acc)
        hlen = number(hit, "Hit_len")
        if hlen <= 0:
            raise ValueError("Hit_len 应为正数")
        anchor = re.sub(r"[^A-Za-z0-9_.-]", "_", gi or acc) or "hit"
        original_anchor = anchor
        suffix = 2
        while anchor in used_ids:
            anchor = f"{original_anchor}_{suffix}"
            suffix += 1
        used_ids.add(anchor)
        hsps = []
        segments = hit.findall("Hit_hsps/Hsp")
        for hsp in segments:
            missing = [k for k in ("Hsp_qseq", "Hsp_midline", "Hsp_hseq") if not hsp.findtext(k)]
            if missing:
                raise ValueError("缺少 " + "、".join(missing) + "，无法复核逐位比对")
            hsps.append(
                {
                    "bits": number(hsp, "Hsp_bit-score", float),
                    "score": number(hsp, "Hsp_score", float),
                    "evalue": number(hsp, "Hsp_evalue", float),
                    "qfrom": number(hsp, "Hsp_query-from", int),
                    "qto": number(hsp, "Hsp_query-to", int),
                    "hfrom": number(hsp, "Hsp_hit-from", int),
                    "hto": number(hsp, "Hsp_hit-to", int),
                    "ident": number(hsp, "Hsp_identity", int),
                    "alen": number(hsp, "Hsp_align-len", int),
                    "gaps": number(hsp, "Hsp_gaps", int),
                    "qseq": hsp.findtext("Hsp_qseq") or "",
                    "mid": hsp.findtext("Hsp_midline") or "",
                    "hseq": hsp.findtext("Hsp_hseq") or "",
                }
            )
        if not hsps:
            raise ValueError("命中缺少 HSP")
        for h, original in zip(hsps, segments):
            for field, limit in (("qfrom", qlen), ("qto", qlen), ("hfrom", hlen), ("hto", hlen)):
                if not 1 <= h[field] <= limit:
                    raise ValueError(f"{field} 超出 1..{limit}")
            if h["alen"] <= 0 or any(len(h[k]) != h["alen"] for k in ("qseq", "hseq", "mid")):
                raise ValueError("Hsp_align-len 与逐位比对内容长度不一致")
            for seq, start, end in (("qseq", "qfrom", "qto"), ("hseq", "hfrom", "hto")):
                if len(h[seq].replace("-", "")) != abs(h[end] - h[start]) + 1:
                    raise ValueError(f"{seq} 与声明的坐标范围不一致")
            if not 0 <= h["ident"] <= h["alen"] or not 0 <= h["gaps"] <= h["alen"] or h["evalue"] < 0:
                raise ValueError("Hsp_identity、Hsp_gaps 或 Hsp_evalue 异常")
            if h["ident"] + h["gaps"] > h["alen"]:
                raise ValueError("Hsp_identity 与 Hsp_gaps 之和超过 Hsp_align-len，请核对原记录")
            if h["gaps"] != h["qseq"].count("-") + h["hseq"].count("-"):
                raise ValueError("Hsp_gaps 与逐位文本的间隙数不一致，请核对原记录")
            # Do not interpret other conventions or reconstruct the original statistics.
            if not h["mid"].strip(" |") and h["mid"].count("|") != h["ident"]:
                raise ValueError("Hsp_identity 与 Hsp_midline 的一致标记数不符，请核对原记录")
            directions = []
            for axis, prefix in (("query", "q"), ("hit", "h")):
                start, end = h[prefix + "from"], h[prefix + "to"]
                direction = "Plus" if start <= end else "Minus"
                declared = original.findtext(f"Hsp_{axis}-strand", direction)
                if declared not in ("Plus", "Minus") or (start != end and declared != direction):
                    raise ValueError(f"{axis}-strand 与坐标不符")
                directions.append(declared)
            h["strand"] = "/".join(directions)
        rec["hits"].append(
            {
                "gi": anchor,
                "acc": acc,
                "source_id": hid,
                "source_accession": source_acc,
                "def": hit.findtext("Hit_def") or "",
                "len": hlen,
                "hsps": hsps,
                "best": max(hsps, key=lambda x: x["bits"]),
                "total": sum(x["bits"] for x in hsps),
            }
        )
    return rec
