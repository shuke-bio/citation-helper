# -*- coding: utf-8 -*-
"""PubMed 网站「Cite」弹窗 NLM 格式引文解析。

典型输入（可直接复制粘贴，允许多条、允许换行）：
Tu H, Liu Q, ... Xiong L. An Oryza orphan gene confers trans-species drought
tolerance. Cell. 2026 Oct 15;189(21):6865-6881.e8. doi: 10.1016/j.cell.2026.07.005.
Epub 2026 Jul 23. PMID: 42492508.
"""
from __future__ import annotations

import re

from .models import Author, Reference

MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
     "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}

PMID_RE = re.compile(r"\bPMID:\s*(\d+)\.?", re.I)
PMCID_RE = re.compile(r"\bPMCID:\s*(PMC\d+)\.?", re.I)
DOI_RE = re.compile(r"\bdoi:\s*(10\.[^\s]+)", re.I)
EPUB_RE = re.compile(r"\bEpub(?:\s+ahead\s+of\s+print|\s+\d{4}(?:\s+[A-Za-z]{3,9}(?:\s+\d{1,2})?)?)?\.?", re.I)

# 尾部出处：刊名. 年[月 日][;卷(期):页码].
SOURCE_RE = re.compile(
    r"(?P<journal>[^.]+?)\.\s+"
    r"(?P<date>\d{4}(?:\s+[A-Za-z]{3,9}(?:\s+\d{1,2})?)?)"
    r"(?:\s*;\s*(?P<volume>[^:;()]+?)"
    r"(?:\((?P<issue>[^)]*)\))?"
    r"(?::(?P<pages>[\w][\w.,-]*))?)?"
    r"\s*\.?\s*$"
)


def looks_like_nlm(text: str) -> bool:
    """是否为 NLM 引文（含 PMID 或 doi: 标记，且有 刊名. 日期 结构）。"""
    if not (PMID_RE.search(text) or DOI_RE.search(text)):
        return False
    return bool(re.search(r"[^.]\.\s+\d{4}(\s+[A-Za-z]{3,9})?", text))


def split_records(text: str) -> list[str]:
    """按 PMID 结束位置切分多条；无 PMID 时按非空行逐条（每行一条引文）。"""
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    ends = [m.end() for m in PMID_RE.finditer(text)]
    if ends:
        out, start = [], 0
        for e in ends:
            out.append(text[start:e])
            start = e
        if text[start:].strip():
            out.append(text[start:])
        return [x.strip() for x in out if x.strip()]
    return [text]


def _parse_authors(s: str) -> list[Author]:
    out: list[Author] = []
    for part in s.split(","):
        part = part.strip().strip(".").strip()
        if not part or re.fullmatch(r"et al", part, re.I):
            continue
        toks = part.split()
        if len(toks) >= 2 and re.fullmatch(r"[A-Z][A-Za-z0-9]{0,3}", toks[-1]):
            given = toks[-1]
            family = " ".join(toks[:-1])
        else:
            family, given = part, ""
        out.append(Author(family=family, given=given,
                          sequence="first" if not out else "additional"))
    return out


def _parse_date(s: str) -> tuple[str, str, str]:
    parts = (s or "").split()
    year = parts[0] if parts else ""
    month = day = ""
    if len(parts) >= 2:
        key = parts[1][:3].title()
        if key in MONTHS:
            month = str(MONTHS[key]).zfill(2)
        elif parts[1].isdigit():
            month = parts[1].zfill(2)
    if len(parts) >= 3 and parts[2].isdigit():
        day = parts[2].zfill(2)
    return year, month, day


def parse_one(record: str) -> Reference | None:
    text = re.sub(r"\s+", " ", record or "").strip()
    if not text:
        return None
    doi = ""
    m = DOI_RE.search(text)
    if m:
        doi = m.group(1).rstrip(".")
    pmid = ""
    m = PMID_RE.search(text)
    if m:
        pmid = m.group(1)
    # 去掉 DOI / PMID / PMCID / Epub 段，留下 作者. 标题. 出处
    body = DOI_RE.sub(" ", text)
    body = PMID_RE.sub(" ", body)
    body = PMCID_RE.sub(" ", body)
    body = EPUB_RE.sub(" ", body)
    body = re.sub(r"\s+", " ", body).strip(" .;,。；，").strip()

    sm = SOURCE_RE.search(body)
    if not sm:
        return None
    prefix = body[:sm.start()].strip().rstrip(".").strip()
    # 作者段与标题以第一个 ". " 分界（NLM 作者名缩写不带句点）
    authors_str, sep, title = prefix.partition(". ")
    if not sep or not title.strip():
        return None
    journal = (sm.group("journal") or "").strip()
    year, month, day = _parse_date(sm.group("date"))
    ref = Reference(
        title=title.strip(),
        authors=_parse_authors(authors_str),
        journal=journal,
        journal_abbr=journal,     # NLM 给的就是 ISO 缩写（不带句点）
        year=year, month=month, day=day,
        volume=(sm.group("volume") or "").strip(),
        issue=(sm.group("issue") or "").strip(),
        page_first="", page_last="",
        doi=doi,
        language="zh" if re.search(r"[\u4e00-\u9fff]", title) else "en",
        source="nlm",
        confidence="high",
        raw={"pmid": pmid},
    )
    pages = (sm.group("pages") or "").strip().rstrip(".")
    if pages:
        pages = pages.replace("–", "-").replace("—", "-")
        if "-" in pages:
            ref.page_first, _, ref.page_last = pages.partition("-")
        else:
            ref.page_first = pages
    return ref.clean()


def parse_nlm(text: str) -> list[Reference]:
    out: list[Reference] = []
    for rec in split_records(text):
        r = parse_one(rec)
        if r:
            out.append(r)
    return out
