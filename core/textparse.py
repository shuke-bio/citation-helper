# -*- coding: utf-8 -*-
"""粘贴文本 → 文献记录：整篇参考文献列表的切分与多格式本地解析。

支持一次粘贴多条混排（常见于从 Word / 网页复制整份参考文献汇总）：
- 作者-年制（Plant / Springer 等）：He Y, Yang B (2019) Title. Plant J 97(6):1089-1104.
- APA 7：Chen, Z. C., Yamaji, N., & Ma, J. F. (2017). Title. Plant Physiology, 174(3), 1837-1849. https://doi.org/...
- 国标 GB/T 7714（中文）：作者.（2019）. 题名[J]. 刊名，31(6)：1-6.
- PubMed NLM / Vancouver：Authors. Title. Journal. 2023 Aug 31;51(4):1473-1483. doi: ...
- 单独一行 DOI 或文献题目

本模块只做「切分 + 本地结构化解析」；联网查 Crossref 在 pipeline.build_from_text 里做。
"""
from __future__ import annotations

import html
import re

from . import crossref, nlm, openalex
from .journaldb import CN_JOURNALS, abbreviate_journal
from .models import Author, Reference

__all__ = ["split_records", "parse_local", "process_record", "extract_doi", "clean_doi"]


# ---------------------------------------------------------------- 文本规整

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff\u00ad]")
_DASH_RE = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")


def _normalise(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = _ZERO_WIDTH_RE.sub("", text)
    text = text.replace("\xa0", " ").replace("\u3000", " ")
    if "&" in text:
        text = html.unescape(text)
    return text


def _tidy(record: str) -> str:
    s = _normalise(record).replace("\n", " ")
    s = _DASH_RE.sub("-", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = _strip_numbering(s)
    return s


# ---------------------------------------------------------------- 切分

_DOI_LINE_RE = re.compile(
    r"^\s*(?:https?://(?:dx\.)?doi\.org/|doi\s*[:：]\s*)?10\.\d{4,9}/\S+\s*$", re.I)
_YEAR_PAREN_RE = re.compile(r"[（(]\s*(?:19|20)\d{2}[a-z]?\s*[)）]")
_GBT_MARK_RE = re.compile(
    r"\[(?:J|M|D|C|R|S|N|P|A|G|Z|EB/OL|J/OL|M/OL|D/OL|C/OL|R/OL)\]")
_CONT_START_RE = re.compile(
    r"^(?:Epub\b|PMID\b|PMCID\b|doi\s*[:：]|DOI\s*[:：]|https?://|Available\s+from\b|"
    r"Erratum\b|Comment\b|Conflict\b|Copyright\b|©|Retracted\b)", re.I)
_TERMINAL = tuple(".。?!？！)）]】")
_NUMBERING_RE = re.compile(
    r"^\s*(?:\[\d{1,3}\]\s*|\(\d{1,3}\)\s*|（\d{1,3}）\s*|\d{1,3}[.．]\s+|\d{1,3}[、)）]\s*)")


def _strip_numbering(rec: str) -> str:
    m = _NUMBERING_RE.match(rec or "")
    if not m:
        return (rec or "").strip()
    rest = rec[m.end():].strip()
    return rest if rest else (rec or "").strip()


def _looks_like_new_record(line: str, prev: str) -> bool:
    """块内逐行判断：这一行是不是下一条文献的开头。"""
    if _DOI_LINE_RE.match(line):
        return True
    if _CONT_START_RE.match(line):
        return False
    if _NUMBERING_RE.match(line) and len(line) > 6:
        return True
    head = line[:400]
    if _YEAR_PAREN_RE.search(head) or _GBT_MARK_RE.search(head):
        return True
    if line[0].islower():
        return False
    p = prev.rstrip()
    if re.search(r"(?:PMID|PMCID)\s*[:：]\s*(?:PMC)?\d+\.?\s*$", p, re.I):
        return True
    if p.endswith(_TERMINAL):
        return len(line) >= 20 and (
            line[0].isupper() or "\u4e00" <= line[0] <= "\u9fff")
    # 上一行没有句末标点：只有「大写开头 + 至少 5 个词 + 以句末标点收尾」才当作新记录，
    # 否则视为折行续写（PubMed 折行常见）
    return len(line.split()) >= 5 and line.rstrip().endswith(_TERMINAL)


def split_records(text: str) -> list[str]:
    """把粘贴的整段文字切成「一条文献一个字符串」。

    - 空行分块；
    - 块内按行判断：行首小写 / 续行标记（Epub、PMID、doi:、http 等）并入上一条；
    - 带 (年份) 或 [J] 标记、PMID 结束后的新行、句末标点后的大写新行 → 另起一条。
    """
    text = _normalise(text)
    if not text.strip():
        return []
    blocks = re.split(r"\n[ \t]*\n+", text.strip())
    records: list[str] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        if len(lines) > 1 and not any(ln.rstrip().endswith(_TERMINAL) for ln in lines):
            # 整块每行都没有句末标点：按「每行一条」处理（常见于题目列表 / DOI 列表）
            records.extend(lines)
            continue
        cur = lines[0]
        for ln in lines[1:]:
            if _looks_like_new_record(ln, cur):
                records.append(cur)
                cur = ln
            else:
                cur = cur + " " + ln
        records.append(cur)
    out: list[str] = []
    for rec in records:
        rec = _DASH_RE.sub("-", rec)
        rec = re.sub(r"\s+", " ", _strip_numbering(rec)).strip()
        if rec:
            out.append(rec)
    return out


# ---------------------------------------------------------------- DOI

_DOI_URL_RE = re.compile(r"https?://(?:dx\.)?doi\.org/(10\.\d{4,9}/[^\s]+)", re.I)
_DOI_PREFIX_RE = re.compile(r"\bdoi\s*[:：]\s*(10\.\d{4,9}/[^\s]+)", re.I)
_DOI_BARE_RE = re.compile(r"(?<![\w./])(10\.\d{4,9}/[^\s]+)", re.I)

_PMID_RE = re.compile(r"\bPMID\s*[:：]?\s*\d+\.?", re.I)
_PMCID_RE = re.compile(r"\bPMCID\s*[:：]?\s*PMC\d+\.?", re.I)


def clean_doi(d: str) -> str:
    """去掉 DOI 末尾粘上的标点 / 不配对的右括号。"""
    d = (d or "").strip().strip("<>")
    d = d.replace("&amp;", "&")
    while d and d[-1] in ".,;:，。；、":
        d = d[:-1]
    for lch, rch in (("(", ")"), ("[", "]"), ("（", "）")):
        while d.endswith(rch) and d.count(rch) > d.count(lch):
            d = d[:-1].rstrip(".,;:，。；")
    return d


def extract_doi(text: str) -> str:
    for rx in (_DOI_URL_RE, _DOI_PREFIX_RE, _DOI_BARE_RE):
        m = rx.search(text or "")
        if m:
            d = clean_doi(m.group(1))
            if d:
                return d
    return ""


def _strip_ids(s: str) -> str:
    s = _DOI_URL_RE.sub(" ", s)
    s = _DOI_PREFIX_RE.sub(" ", s)
    s = _DOI_BARE_RE.sub(" ", s)
    s = _PMID_RE.sub(" ", s)
    s = _PMCID_RE.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- 通用小工具

def _norm_issue(issue: str) -> str:
    issue = (issue or "").strip()
    if issue.isdigit():
        return str(int(issue))
    return issue


def _split_pages(pages: str) -> tuple[str, str]:
    p = (pages or "").strip().strip(".").replace("~", "-")
    p = re.sub(r"\s*[,，;；]\s*", ",", p).strip(",")
    if not p:
        return "", ""
    if "-" in p:
        a, _, b = p.partition("-")
        return a.strip().strip(","), b.strip()
    return p, ""


def _looks_like_journal(s: str) -> bool:
    s = (s or "").strip().strip(".,;:")
    if not s or len(s) > 80:
        return False
    words = s.replace("&", " & ").split()
    if not words or len(words) > 12:
        return False
    for w in words:
        core = w.strip(".,;:()")
        if not core:
            continue
        if core.lower() in {"of", "and", "the", "in", "on", "for", "with", "&",
                            "de", "la", "le", "et", "al", "des", "du", "und",
                            "der", "di", "da", "del"}:
            continue
        if not (core[0].isupper() or core[0].isdigit() or core.isupper()):
            return False
    return True


def _cn_journal_abbr(journal: str) -> str:
    # 中文期刊不使用英文缩写名：journal_abbr 也存中文全称
    return journal or ""


# ---------------------------------------------------------------- 中文 GB/T 7714

_GBT_HEAD_RE = re.compile(
    r"^(?P<auth>.+?)\s*[.．。]\s*[（(](?P<year>(?:19|20)\d{2})[A-Za-z]?[)）]\s*[.．。]?\s*(?P<rest>.+)$")
_GBT_TYPE_RE = re.compile(r"\[(?P<t>[A-Za-z]{1,2}(?:/[A-Za-z]{1,2})?)\]")
_GBT_TAIL_RE = re.compile(
    r"^(?:(?:19|20)\d{2}\s*[，,]\s*)?(?P<vol>[^（(:：]+?)\s*"
    r"(?:[（(](?P<issue>[^()（）]+)[)）])?\s*"
    r"(?:[：:]\s*(?P<pages>.+))?$")


def _parse_cn_authors(raw: str) -> list[Author]:
    raw = re.sub(r"[\d*†‡§¶#]+", "", raw or "")
    raw = re.sub(r"(?:等|et\s+al\.?)", "", raw, flags=re.I)
    parts = [p.strip() for p in re.split(r"[，,、;；]", raw) if p.strip()]
    out: list[Author] = []
    for p in parts:
        n = re.sub(r"\s+", "", p).strip(".")
        if 2 <= len(n) <= 8 and re.fullmatch(r"[\u4e00-\u9fff·•A-Za-z\-]+", n):
            out.append(Author(family=n, given="",
                              sequence="first" if not out else "additional"))
    return out


def _parse_gbt(body: str, doi: str) -> Reference | None:
    m = _GBT_HEAD_RE.match(body)
    if not m:
        return None
    auth = m.group("auth").strip().rstrip(".．。 ")
    year = m.group("year")
    rest = m.group("rest").strip()
    tm = _GBT_TYPE_RE.search(rest)
    if not tm:
        return None
    title = rest[:tm.start()].strip().rstrip(".．。 ")
    after = rest[tm.end():].strip().lstrip(".．。 ").strip().rstrip(".．。 ")
    if not title or not after:
        return None

    journal, tail = after, ""
    pm = re.match(r"^(?P<j>.+?)\s*[，,]\s*(?P<tail>.+)$", after)
    if pm:
        journal = pm.group("j").strip().rstrip(".")
        tail = pm.group("tail").strip()

    vol = issue = first = last = ""
    if tail:
        tm2 = _GBT_TAIL_RE.match(tail.rstrip(".．。 "))
        if tm2:
            vol = (tm2.group("vol") or "").strip().strip(".")
            issue = (tm2.group("issue") or "").strip()
            pages = (tm2.group("pages") or "").strip().rstrip(".．。 ")
            first, last = _split_pages(pages)

    ref_type = (tm.group("t") or "J").split("/")[0].upper() or "J"
    if ref_type == "EB":
        ref_type = "EB/OL"
    ref = Reference(
        title=title,
        authors=_parse_cn_authors(auth),
        journal=journal,
        journal_abbr=_cn_journal_abbr(journal),
        year=year,
        volume=vol,
        issue=_norm_issue(issue),
        page_first=first,
        page_last=last,
        doi=doi,
        type=ref_type,
        language="zh" if re.search(r"[\u4e00-\u9fff]", title) else "en",
        source="text",
        confidence="high" if (title and journal and year) else "medium",
    )
    return ref.clean()


# ---------------------------------------------------------------- APA / 作者-年制

_YEAR_HEAD_RE = re.compile(
    r"^(?P<auth>.+?)\s*[（(](?P<year>(?:19|20)\d{2})(?P<ysuf>[a-z]?)[)）]\s*[.．]?\s*(?P<rest>.+)$")

_APA_TAIL_RE = re.compile(
    r"^(?P<journal>.+?)\s*,\s*(?P<vol>[0-9]{1,4}[A-Za-z]?)\s*"
    r"(?:\((?P<issue>[^()]+)\))?\s*,\s*"
    r"(?P<pages>[A-Za-z0-9][A-Za-z0-9.,\-]*)\s*\.?$")

_PLANT_TAIL_RE = re.compile(
    r"^(?P<journal>.+?)[\s,]+(?P<vol>\d{1,4}[A-Za-z]?)\s*"
    r"(?:\((?P<issue>[^()]*)\))?\s*"
    r"(?::\s*(?P<pages>[A-Za-z0-9][A-Za-z0-9.,\-]*))?\.?$")

_APA_BOOK_TAIL_RE = re.compile(r"^(?P<place>[^:]{2,30}):\s*(?P<pub>.+?)\.?$")


def _parse_apa_authors(raw: str) -> list[Author]:
    s = raw.strip()
    s = re.sub(r"[&＆]", " ", s)
    s = re.sub(r"\s*,\s*", ", ", s).strip(" ,")
    parts = [p.strip() for p in s.split(",") if p.strip()]
    out: list[Author] = []
    for tok in parts:
        t = tok.strip().strip(".;")
        if not t:
            continue
        if re.fullmatch(r"et\s+al", t, re.I):
            continue
        if re.fullmatch(r"(?:[A-Z]\.\s*-?\s*)+", tok.strip()) and out:
            giv = re.sub(r"\s+", " ", tok.strip())
            out[-1].given = (out[-1].given + " " + giv).strip()
            continue
        # 名缩写（无句点，如 "JA"）
        if re.fullmatch(r"[A-Z]{1,3}", t) and out and out[-1].given == "" \
                and len(out[-1].family.split()) >= 1 and out[-1].family[:1].isupper():
            out[-1].given = t
            continue
        out.append(Author(family=t, given="",
                          sequence="first" if not out else "additional"))
    return out


def _parse_plant_authors(raw: str) -> list[Author]:
    s = raw.strip().rstrip(".")
    parts = [p.strip() for p in re.split(r"\s*[,;]\s*", s) if p.strip()]
    out: list[Author] = []
    for p in parts:
        if re.fullmatch(r"et\s+al\.?", p, re.I):
            continue
        toks = p.split()
        if len(toks) >= 2 and re.fullmatch(r"[A-Z]{1,4}", toks[-1]):
            family, given = " ".join(toks[:-1]), toks[-1]
        elif len(toks) >= 2 and re.fullmatch(r"(?:[A-Z]\.\s*-?\s*)+", " ".join(toks[1:])):
            family, given = toks[0], " ".join(toks[1:])
        else:
            family, given = p, ""
        out.append(Author(family=family.strip(), given=given,
                          sequence="first" if not out else "additional"))
    return out


def _parse_apa_tail(tail: str) -> dict | None:
    t = tail.strip()
    m = _APA_TAIL_RE.match(t)
    if m:
        first, last = _split_pages(m.group("pages") or "")
        return {
            "journal": m.group("journal").strip().strip(",").strip("."),
            "volume": (m.group("vol") or "").strip(),
            "issue": (m.group("issue") or "").strip(),
            "page_first": first, "page_last": last, "type": "J",
        }
    mb = _APA_BOOK_TAIL_RE.match(t)
    if mb and len(t) <= 90:
        return {
            "journal": "", "volume": "", "issue": "",
            "page_first": "", "page_last": "",
            "place": mb.group("place").strip(),
            "publisher": mb.group("pub").strip().rstrip("."),
            "type": "M",
        }
    j = t.strip().rstrip(".")
    if j and len(j) <= 90 and _looks_like_journal(j):
        return {"journal": j, "volume": "", "issue": "",
                "page_first": "", "page_last": "", "type": "J"}
    return None


def _split_apa_rest(rest: str) -> tuple[str, dict]:
    rest = rest.strip()
    for mm in re.finditer(r"[.?!](?=\s)", rest):
        title = rest[:mm.end()].strip()
        tail = rest[mm.end():].strip()
        if not title or not tail:
            continue
        meta = _parse_apa_tail(tail)
        if meta:
            return title.rstrip(" ."), meta
    return rest.strip(" ."), {}


def _split_plant_rest(rest: str) -> tuple[str, dict]:
    rest = rest.strip()
    for mm in re.finditer(r"[.?!](?=\s)", rest):
        title = rest[:mm.end()].strip()
        tail = rest[mm.end():].strip()
        if not title or not tail:
            continue
        tm = _PLANT_TAIL_RE.match(tail)
        if not tm:
            continue
        journal = tm.group("journal").strip().strip(",").strip()
        if not _looks_like_journal(journal):
            continue
        first, last = _split_pages(tm.group("pages") or "")
        return title.rstrip(" ."), {
            "journal": journal,
            "volume": (tm.group("vol") or "").strip(),
            "issue": (tm.group("issue") or "").strip(),
            "page_first": first, "page_last": last, "type": "J",
        }
    return rest.strip(" ."), {}


def _parse_year_paren(body: str, doi: str) -> Reference | None:
    m = _YEAR_HEAD_RE.match(body)
    if not m:
        return None
    auth = m.group("auth").strip().rstrip(".． ").strip()
    year = m.group("year")
    ysuf = m.group("ysuf") or ""
    rest = m.group("rest").strip()
    if not auth or not rest:
        return None

    is_apa = (bool(re.search(r"[A-Z]\.", auth)) or "&" in auth
              or bool(re.search(r"\bet al\.?", auth, re.I))
              or bool(re.search(r"\([A-Za-z][A-Za-z&.\s]{1,12}\)\s*$", auth)))
    if is_apa:
        authors = _parse_apa_authors(auth)
        title, meta = _split_apa_rest(rest)
        journal = meta.get("journal", "")
        abbr = abbreviate_journal(journal) if journal else ""
    else:
        authors = _parse_plant_authors(auth)
        title, meta = _split_plant_rest(rest)
        journal = meta.get("journal", "")
        abbr = journal
    if not title:
        return None

    ref = Reference(
        title=title,
        authors=authors,
        journal=journal,
        journal_abbr=abbr,
        year=year,
        volume=meta.get("volume", ""),
        issue=_norm_issue(meta.get("issue", "")),
        page_first=meta.get("page_first", ""),
        page_last=meta.get("page_last", ""),
        doi=doi,
        type=meta.get("type", "J") or "J",
        publisher=meta.get("publisher", ""),
        place=meta.get("place", ""),
        language="zh" if re.search(r"[\u4e00-\u9fff]", title) else "en",
        source="text",
    )
    if ysuf:
        ref.raw["year_suffix"] = ysuf
    full = bool(title and authors and year and journal and (ref.volume or ref.page_first))
    ref.confidence = "high" if full else "medium"
    return ref.clean()


# ---------------------------------------------------------------- 单条入口

def _is_plain_article_number(x: str) -> bool:
    """e2023981118 / 1065334 / 37 这类纯数字（或 e+数字）文章号本身就是页码，不必再查 OpenAlex。"""
    return bool(re.fullmatch(r"e?\d+", (x or "").strip()))


def parse_local(record: str, doi: str = "") -> Reference | None:
    """本地解析一条文献（不联网）。识别不了返回 None。"""
    s = _tidy(record)
    if not s:
        return None
    if not doi:
        doi = extract_doi(s)
    body = _strip_ids(s).strip().rstrip(" .;。；")
    if not body:
        return None
    try:
        r = _parse_gbt(body, doi)
        if r:
            return r
        return _parse_year_paren(body, doi)
    except Exception:
        return None


def _merge_local(r: Reference, local: Reference | None) -> None:
    """把本地解析出来的字段补到 Crossref 结果里（只补空缺，不覆盖权威值）。"""
    if local is None:
        return
    if not r.authors and local.authors:
        r.authors = local.authors
    if not r.journal and local.journal:
        r.journal = local.journal
    if not r.journal_abbr and local.journal_abbr:
        r.journal_abbr = local.journal_abbr
    if not r.year and local.year:
        r.year = local.year
    if not r.volume and local.volume:
        r.volume = local.volume
    if not r.issue and local.issue:
        r.issue = local.issue
    if not r.page_first and not r.article_number and local.page_first:
        r.page_first, r.page_last = local.page_first, local.page_last
    if not r.page_last and r.page_first and local.page_last and local.page_first == r.page_first:
        r.page_last = local.page_last
    if not r.publisher and local.publisher:
        r.publisher = local.publisher
    if not r.place and local.place:
        r.place = local.place
    if r.type == "J" and local.type and local.type != "J" and not r.journal:
        r.type = local.type
    # Crossref 偶尔缺副标题（如 "…: Main report"），本地有完整标题时补上
    if local.title and r.title and len(local.title) > len(r.title) + 3 \
            and local.title.lower().startswith(r.title.lower()[:40].rstrip()):
        r.title = local.title
    elif not r.title and local.title:
        r.title = local.title


def process_record(record: str, use_network: bool = True,
                   title_search: bool = True) -> Reference | None:
    """解析一条文献：先本地结构化解析，再按需联网用 Crossref 取权威题录。"""
    s = _tidy(record)
    if not s:
        return None
    doi = extract_doi(s)

    local: Reference | None = None
    try:
        if nlm.looks_like_nlm(s) and not _YEAR_PAREN_RE.search(s[:400]):
            local = nlm.parse_one(s)
        if local is None:
            local = parse_local(s, doi=doi)
    except Exception:
        local = None
    if local is not None:
        if doi and not local.doi:
            local.doi = doi
        local.clean()

    if not use_network:
        return local

    # 1) 有 DOI：Crossref 精确查询
    if doi:
        # 中文文献（本地已完整解析）的 DOI 大多不在 Crossref，省掉一次必然 404 的请求
        skip_lookup = bool(local is not None and local.language == "zh"
                           and local.confidence == "high"
                           and local.journal and local.page_first)
        r = None if skip_lookup else crossref.lookup_doi(doi)
        if r:
            _merge_local(r, local)
            if not r.page_first and r.doi and not _is_plain_article_number(r.article_number):
                try:
                    openalex.fill_pages(r)      # Crossref 只给文章号/缺页码时用 OpenAlex 补页码
                except Exception:
                    pass
            r.source = "crossref"
            r.clean()
            return r
        # DOI 查不到（多为中文 DOI），回退本地解析

    # 2) 无 DOI：标题检索（中文条目跳过）
    q_title = ""
    author = ""
    year = ""
    if local is not None:
        q_title = local.title
        author = local.authors[0].family if local.authors else ""
        year = local.year
    elif not doi:
        q_title = s   # 整行就是一条题目

    q_title = (q_title or "").strip().rstrip(" .")
    if title_search and q_title and len(q_title) >= 12 \
            and not re.search(r"[\u4e00-\u9fff]", q_title):
        r = crossref.search_by_title(q_title, author, year)
        if r and (not year or not r.year or r.year == year):
            _merge_local(r, local)
            if r.doi and not r.page_first and not _is_plain_article_number(r.article_number):
                try:
                    openalex.fill_pages(r)
                except Exception:
                    pass
            r.source = "crossref"
            r.clean()
            return r
    return local