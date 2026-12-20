# -*- coding: utf-8 -*-
"""OpenAlex 页码补全。

Crossref 的部分记录只给首页（page="1618"），缺终止页；
OpenAlex 的 biblio 含独立 first_page / last_page，可用于权威补全。
仅按 DOI 精确查询，不做标题模糊匹配，避免补错文献。
"""
from __future__ import annotations

import json
import urllib.request

API = "https://api.openalex.org/works/doi:"


def fetch_biblio(doi: str) -> dict:
    """返回 {"volume":…, "issue":…, "first_page":…, "last_page":…}；失败返回空 dict。"""
    if not doi:
        return {}
    try:
        req = urllib.request.Request(
            API + doi,
            headers={"User-Agent": "CitationAssistant/1.8"},
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.load(resp)
        return data.get("biblio") or {}
    except Exception:
        return {}


def fill_pages(ref) -> None:
    """Crossref 缺终止页/页码时，用 OpenAlex 的 biblio 权威补全（只补空缺，不覆盖）。"""
    if ref.page_first and ref.page_last:
        return
    if not ref.doi:
        return
    b = fetch_biblio(ref.doi)
    if not ref.volume and (b.get("volume") or ""):
        ref.volume = str(b["volume"])
    if not ref.issue and (b.get("issue") or ""):
        ref.issue = str(b["issue"])
    first = (b.get("first_page") or "").strip()
    last = (b.get("last_page") or "").strip()
    if not first:
        return
    if first == last:
        # 电子刊文章号（如 e16180、26），不是页码范围
        if not ref.page_first and not ref.article_number:
            ref.article_number = first
        return
    if not ref.page_first:
        ref.page_first = first
    if not ref.page_last and last:
        ref.page_last = last
