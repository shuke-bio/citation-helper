"""Crossref 元数据客户端：自带限速、重试、标题相似度校验。"""
from __future__ import annotations

import difflib
import html
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .models import Author, Reference
from .journaldb import abbreviate_journal

API = "https://api.crossref.org/works"
UA = "CiteForge/1.0 (desktop reference builder; mailto:citeforge@example.com)"

_lock = threading.Lock()
_last_call = [0.0]
_pause_until = [0.0]        # 收到 429 后全体线程一起冷静到该时刻
MIN_INTERVAL = 0.45         # 秒，Crossref 礼貌速率（多线程共享此间隔）
RETRY_CODES = (429, 500, 502, 503, 504)


def _throttle() -> None:
    with _lock:
        now = time.time()
        wait = max(_last_call[0] + MIN_INTERVAL, _pause_until[0]) - now
        if wait > 0:
            time.sleep(min(wait, 15.0))
        _last_call[0] = time.time()


def _request(url: str, timeout: int = 25, retries: int = 6) -> dict | None:
    for attempt in range(retries):
        _throttle()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code not in RETRY_CODES:
                return None
            delay = min(8.0, 0.8 * (2 ** attempt))
            try:
                ra = (e.headers or {}).get("Retry-After")
                if ra and str(ra).strip().replace(".", "", 1).isdigit():
                    delay = max(delay, min(float(ra), 10.0))
            except Exception:
                pass
            delay += 0.15 * ((attempt * 7) % 5)      # 简单错峰，避免线程同时重试
            if e.code == 429:
                # 被限流：所有线程一起暂停，而不是各自继续挤
                with _lock:
                    _pause_until[0] = max(_pause_until[0], time.time() + delay)
            else:
                time.sleep(delay)
            continue
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError,
                ConnectionError, OSError):
            time.sleep(1.0 * (attempt + 1))
            continue
    return None


def _clean_name(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(s or "").replace("\u00ad", "")).strip()


def _clean_text(s: str) -> str:
    """去 HTML 标签 + 反转义实体（Crossref 的标题/刊名里常有 &amp; 等）。"""
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_authors(msg: dict) -> list[Author]:
    out: list[Author] = []
    for a in msg.get("author", []) or []:
        fam = _clean_name(a.get("family", ""))
        giv = _clean_name(a.get("given", ""))
        if not fam and not giv and a.get("name"):
            fam = _clean_name(a["name"])
        out.append(Author(family=fam, given=giv, sequence=a.get("sequence", "")))
    return out


def _pick_date(msg: dict) -> tuple[str, str, str]:
    for key in ("published-print", "published", "issued", "published-online", "created"):
        dp = (msg.get(key) or {}).get("date-parts") or []
        if dp and dp[0]:
            parts = list(dp[0]) + [None, None]
            y = str(parts[0]) if parts[0] else ""
            m = str(parts[1]).zfill(2) if parts[1] else ""
            d = str(parts[2]).zfill(2) if parts[2] else ""
            if y:
                return y, m, d
    return "", "", ""


def _first(lst) -> str:
    if isinstance(lst, list) and lst:
        return str(lst[0])
    return str(lst) if isinstance(lst, str) else ""


TYPE_MAP = {
    "journal-article": "J",
    "book-chapter": "C",
    "book": "M",
    "monograph": "M",
    "proceedings-article": "C",
    "dissertation": "D",
    "report": "R",
    "posted-content": "P",
    "edited-book": "M",
    "reference-book": "M",
    "book-part": "C",
    "book-section": "C",
    "proceedings": "C",
}


def to_reference(msg: dict) -> Reference:
    y, m, d = _pick_date(msg)
    page = _clean_name(msg.get("page", ""))
    pfirst = plast = ""
    if page:
        page = page.replace("–", "-").replace("—", "-")
        if "-" in page:
            pfirst, _, plast = page.partition("-")
            pfirst, plast = pfirst.strip(), plast.strip()
        else:
            pfirst = page.strip()
    journal = _clean_text(_first(msg.get("container-title")))
    abbr = _clean_text(_first(msg.get("short-container-title")))
    title = _clean_text(_first(msg.get("title")))
    subs = msg.get("subtitle") or []
    if isinstance(subs, list) and subs:
        sub = _clean_text(_first(subs))
        if sub and sub.lower() not in title.lower():
            title = f"{title}: {sub}" if title else sub
    ref = Reference(
        title=title,
        authors=_parse_authors(msg),
        journal=journal,
        journal_abbr=abbreviate_journal(journal, abbr),
        year=y, month=m, day=d,
        volume=_clean_name(msg.get("volume", "")),
        issue=_clean_name(msg.get("issue", "")),
        page_first=pfirst, page_last=plast,
        article_number=_clean_name(msg.get("article-number", "")),
        doi=_clean_name(msg.get("DOI", "")),
        type=TYPE_MAP.get(msg.get("type", ""), "J"),
        publisher=_clean_name(msg.get("publisher", "")),
        language="zh" if re.search(r"[\u4e00-\u9fff]", _first(msg.get("title"))) else "en",
        source="crossref",
        confidence="high",
        raw={"crossref": {"type": msg.get("type"), "ISSN": msg.get("ISSN")}},
    )
    return ref.clean()


def lookup_doi(doi: str) -> Reference | None:
    doi = (doi or "").strip()
    if not doi:
        return None
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi, flags=re.I)
    url = f"{API}/{urllib.parse.quote(doi, safe='/')}"
    msg = _request(url)
    if not msg or "message" not in msg:
        return None
    try:
        return to_reference(msg["message"])
    except Exception:
        return None


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", (s or "").lower()).strip()


def search_by_title(title: str, author: str = "", year: str = "") -> Reference | None:
    """按标题检索，返回相似度最高且通过阈值的结果。"""
    title = (title or "").strip()
    if len(title) < 8:
        return None
    q = title
    if author:
        q += " " + author.split()[-1]
    url = (f"{API}?query.bibliographic={urllib.parse.quote(q)}&rows=5"
           f"&select=DOI,title,subtitle,author,container-title,short-container-title,volume,issue,page,"
           f"article-number,published,published-print,issued,type,publisher")
    msg = _request(url)
    if not msg:
        return None
    items = (msg.get("message") or {}).get("items") or []
    best, best_score = None, 0.0
    for it in items:
        cand = _first(it.get("title"))
        if not cand:
            continue
        score = difflib.SequenceMatcher(None, _norm(title), _norm(cand)).ratio()
        cy, _, _ = _pick_date(it)
        if year and cy and year != cy:
            score -= 0.08
        if score > best_score:
            best, best_score = it, score
    if best is None or best_score < 0.82:
        return None
    ref = to_reference(best)
    ref.confidence = "high" if best_score > 0.92 else "medium"
    ref.raw["match_score"] = round(best_score, 3)
    return ref
