"""总调度：文件 -> 文献记录。"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Callable

from . import crossref, openalex, nlm, textparse
from .models import Author, Reference
from .pdfmeta import read_pdf
from .ris import load_reference_file


@dataclass
class BuildOptions:
    use_network: bool = True          # 是否查询 Crossref
    title_search: bool = True         # 无 DOI 时是否按标题检索
    max_pages: int = 2


def _strip_sup(s: str) -> str:
    s = re.sub(r"[\d\*†‡§¶]+", "", s)
    s = s.replace("∗", "").replace("*", "").replace("，", ",").replace("；", ";")
    s = re.sub(r"\s+", " ", s)
    return s.strip(" ,;.")


def _split_cn_names(raw: str) -> list[str]:
    """中文作者行切分：支持逗号分隔、多空格分隔（含两字姓名中间的空格）。"""
    s = re.sub(r"[\d*†‡§¶#]+", "", raw)
    s = s.replace("，", ",").replace("、", ",").replace("；", ";")
    chunks = [c for c in re.split(r"[,;]", s) if c.strip()]
    if len(chunks) >= 2:
        names = []
        for c in chunks:
            n = re.sub(r"\s+", "", c).strip(" .")
            if len(n) >= 2:
                names.append(n)
        return names
    toks = [t for t in re.split(r"\s{2,}|\s+", s) if t.strip()]
    merged: list[str] = []
    i = 0
    while i < len(toks):
        t = toks[i].strip(" .,*")
        if len(t) == 1 and i + 1 < len(toks):
            nxt = toks[i + 1].strip(" .,*")
            if 1 <= len(nxt) <= 2:
                merged.append(t + nxt)
                i += 2
                continue
        if len(t) >= 2:
            merged.append(t)
        i += 1
    return merged


def parse_author_string(raw: str, lang: str = "") -> list[Author]:
    """从一行作者文本里尽力拆分作者。"""
    if not raw:
        return []
    raw = re.sub(r"(?i)\bet al\.?|\u7b49", "", raw)
    raw = _strip_sup(raw)
    raw = re.sub(r"[\u4e00-\u9fff]{0,4}(大学|学院|研究所|实验室)[^\s,;]*", "", raw)
    if re.search(r"[\u4e00-\u9fff]", raw):
        names = _split_cn_names(raw)
        if names:
            return [Author(family=n, given="",
                           sequence="first" if i == 0 else "additional")
                    for i, n in enumerate(names)]
    parts = [p.strip() for p in re.split(r"[;,]\s*| and (?=[A-Z])", raw) if p.strip()]
    if not parts:
        return []
    cjk = bool(re.search(r"[\u4e00-\u9fff]", raw))
    out: list[Author] = []
    for i, p in enumerate(parts):
        p = p.strip(" .")
        if not p or len(p) > 60:
            continue
        seq = "first" if i == 0 else "additional"
        if cjk:
            out.append(Author(family=re.sub(r"\s+", "", p), given="", sequence=seq))
            continue
        if "," in p:
            fam, _, giv = p.partition(",")
            out.append(Author(family=fam.strip(), given=giv.strip(), sequence=seq))
            continue
        toks = p.split()
        if len(toks) == 1:
            out.append(Author(family=toks[0], given="", sequence=seq))
        elif all(t.isupper() and len(t) <= 3 for t in toks[1:]) or re.fullmatch(r"[A-Z]{2,4}", toks[-1]):
            # "SMITH JA" / "Smith J A"
            out.append(Author(family=toks[0], given=" ".join(toks[1:]), sequence=seq))
        else:
            out.append(Author(family=toks[-1], given=" ".join(toks[:-1]), sequence=seq))
    return out


def _ref_from_guess(info) -> Reference:
    g = info.guess or {}
    lang = "zh" if re.search(r"[\u4e00-\u9fff]", (g.get("title") or info.text[:300])) else "en"
    ref = Reference(
        title=g.get("title", ""),
        authors=parse_author_string(g.get("authors_raw", ""), lang),
        journal=g.get("journal", ""),
        journal_abbr=g.get("journal_abbr", ""),
        year=g.get("year", ""),
        volume=g.get("volume", ""),
        issue=g.get("issue", ""),
        page_first=g.get("page_first", ""),
        page_last=g.get("page_last", ""),
        doi=info.doi,
        language=lang,
        filename=info.filename,
        source="pdf",
    )
    ref.confidence = "low"
    if info.metadata.get("title") and len(info.metadata["title"]) > 15:
        ref.confidence = "medium"
    return ref.clean()


def _text_preview(rec: str, n: int = 34) -> str:
    s = re.sub(r"\s+", " ", rec or "").strip()
    return s if len(s) <= n else s[:n].rstrip() + "…"


def build_from_text(text: str, use_network: bool = True,
                    on_item: Callable[[Reference], None] | None = None,
                    should_stop: Callable[[], bool] | None = None,
                    on_progress: Callable[[int, int, str], None] | None = None,
                    workers: int = 6,
                    title_search: bool = True) -> tuple[list[Reference], list[str]]:
    """识别粘贴的文本：整篇参考文献列表一次粘贴多条（APA / 国标 GB/T 7714 /
    作者-年制 / PubMed NLM 可混排），也支持逐行粘贴 DOI / 题目。

    每条先做本地结构化解析，再按需用 Crossref 取权威题录（多线程并发）。
    返回 (按输入顺序排列的文献列表, 未识别的条目)。检索不到的不编造题录。
    """
    text = (text or "").strip()
    refs: list[Reference] = []
    failures: list[str] = []
    if not text:
        return refs, failures

    records = textparse.split_records(text)
    total = len(records)
    if not total:
        return refs, failures

    def _work(rec: str):
        if use_network:
            return textparse.process_record(rec, use_network=True, title_search=title_search)
        return textparse.process_record(rec, use_network=False)

    if not use_network or workers <= 1:
        done = 0
        for rec in records:
            if should_stop and should_stop():
                break
            try:
                r = _work(rec)
            except Exception:
                r = None
            done += 1
            if r:
                refs.append(r)
                if on_item:
                    on_item(r)
            else:
                failures.append(rec)
            if on_progress:
                on_progress(done, total, _text_preview(rec))
        return refs, failures

    from concurrent.futures import ThreadPoolExecutor, as_completed

    order: dict[int, Reference] = {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futures = {ex.submit(_work, rec): i for i, rec in enumerate(records)}
        done = 0
        for fut in as_completed(futures):
            idx = futures[fut]
            rec = records[idx]
            try:
                r = fut.result()
            except Exception:
                r = None
            done += 1
            if r:
                order[idx] = r
                if on_item:
                    on_item(r)
            else:
                failures.append(rec)
            if on_progress:
                on_progress(done, total, _text_preview(rec))
            if should_stop and should_stop():
                for f in futures:
                    f.cancel()
                break
    refs = [order[i] for i in sorted(order)]
    return refs, failures


def build_reference(path: str, opt: BuildOptions | None = None) -> Reference:
    opt = opt or BuildOptions()
    low = path.lower()

    if low.endswith((".ris", ".nbib", ".enw", ".txt")):
        refs = load_reference_file(path)
        if refs:
            r = refs[0]
            r.filename = os.path.basename(path)
            return r

    info = read_pdf(path, max_pages=opt.max_pages)
    base = _ref_from_guess(info)
    base.filename = info.filename

    if info.error:
        base.warnings.append(info.error)
        base.confidence = "low"
        return base

    if not info.has_text_layer:
        base.warnings.append("扫描版 PDF：无文本层，请手动补全字段")
        base.confidence = "low"
        return base

    # 1) DOI 精确查询
    if opt.use_network and info.doi:
        r = crossref.lookup_doi(info.doi)
        if r:
            r.filename = info.filename
            if re.search(r"[\u4e00-\u9fff]", base.title) and base.title:
                r.title_en = r.title
                r.title = base.title
            r.language = "zh" if re.search(r"[\u4e00-\u9fff]", r.title or "") else "en"
            _merge_cn_page(r, base)
            _fill_pages_from_openalex(r)
            if not r.page_first and not r.article_number:
                r.warnings.append("未获取到页码/文章号，可点「校对」手填起止页")
            return r.clean()
        base.warnings.append("DOI 未能从 Crossref 取回元数据，已使用本地解析")

    # 2) 标题检索（中文期刊命中率低，跳过）
    is_cn = base.language == "zh" or bool(base.journal)
    if opt.use_network and opt.title_search and not info.doi and base.title \
            and len(base.title) > 12 and not is_cn:
        r = crossref.search_by_title(base.title, base.first_author.family if base.first_author else "",
                                     base.year)
        if r:
            r.filename = info.filename
            _fill_pages_from_openalex(r)
            return r.clean()

    base.source = "pdf"
    if not base.year:
        base.warnings.append("未识别到出版年份")
    if not base.authors:
        base.warnings.append("未识别到作者")
    return base


def _fill_pages_from_openalex(ref: Reference) -> None:
    """Crossref 缺终止页/页码时，用 OpenAlex 的 biblio 权威补全（只补空缺，不覆盖）。"""
    openalex.fill_pages(ref)


def _merge_cn_page(ref: Reference, local: Reference) -> None:
    """中文文献补页码/卷期（Crossref 常缺）。"""
    if not ref.page_first and local.page_first:
        ref.page_first, ref.page_last = local.page_first, local.page_last
    if not ref.volume and local.volume:
        ref.volume = local.volume
    if not ref.issue and local.issue:
        ref.issue = local.issue


def build_paths(paths: list[str], opt: BuildOptions | None = None,
                on_item: Callable[[Reference], None] | None = None,
                on_progress: Callable[[int, int, str], None] | None = None,
                should_stop: Callable[[], bool] | None = None,
                workers: int = 4) -> list[Reference]:
    """并发处理，返回按输入顺序排列的结果。"""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    opt = opt or BuildOptions()
    total = len(paths)
    if total == 0:
        return []
    order: dict[int, Reference] = {}
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futures = {ex.submit(_safe_build, p, opt): i for i, p in enumerate(paths)}
        for fut in as_completed(futures):
            idx = futures[fut]
            ref = fut.result()
            order[idx] = ref
            done += 1
            if on_item:
                on_item(ref)
            if on_progress:
                on_progress(done, total, os.path.basename(paths[idx]))
            if should_stop and should_stop():
                for f in futures:
                    f.cancel()
                break
    return [order[i] for i in sorted(order)]


def _safe_build(path: str, opt: BuildOptions) -> Reference:
    try:
        return build_reference(path, opt)
    except Exception as e:  # 单篇失败不影响整批
        ref = Reference(filename=os.path.basename(path), source="pdf", confidence="low")
        ref.warnings.append(f"解析异常：{e}")
        return ref
