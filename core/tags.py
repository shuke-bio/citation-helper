"""标签体系：定义可拖拽的引用字段与标点，并负责渲染。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .authors import AuthorStyle, format_authors
from .journaldb import CN_JOURNALS, journal_meta
from .models import Reference

ITALIC_START, ITALIC_END = "\x01", "\x02"
BOLD_START, BOLD_END = "\x03", "\x04"


@dataclass
class TagDef:
    id: str
    label: str
    group: str
    kind: str = "field"        # field / punct / special
    default: str = ""
    hint: str = ""
    editable_text: bool = False


def T(id: str, label: str, group: str, kind: str = "field", default: str = "",
      hint: str = "", editable_text: bool = False) -> TagDef:
    return TagDef(id, label, group, kind, default, hint, editable_text)


TAGS: list[TagDef] = [
    # ---------- 题录 ----------
    T("title", "题目", "题录", hint="文献标题（中文文献取中文题）"),
    T("title_en", "英文题目", "题录", hint="中英文对照期刊常用；中文文献此标签留空"),
    T("journal", "期刊全称", "题录", hint="英文刊用全称；中文期刊固定输出中文全称"),
    T("journal_abbr", "期刊缩写", "题录", hint="英文刊按 ISO-4 标准缩写；中文期刊仍输出中文全称"),
    T("year", "年份", "题录", hint="如 2023"),
    T("month", "月份", "题录"),
    T("day", "日", "题录"),
    T("date", "年月日", "题录", hint="YYYY-MM-DD"),
    T("date_cn", "年月日（中文）", "题录", hint="2023年5月12日"),
    T("volume", "卷号", "题录"),
    T("volume_or_year", "卷号（缺则用年份）", "题录", hint="Plant Phenomics 等用年份当卷"),
    T("issue", "期号", "题录"),
    T("volume_issue", "卷(期)", "题录", hint="46(3) 组合写法"),
    T("pages", "页码", "题录", hint="起止页 123-130"),
    T("page_first", "起始页", "题录"),
    T("page_last", "终止页", "题录"),
    T("article_number", "文章号", "题录", hint="无页码的电子刊用"),
    T("e_page", "电子附页号", "题录", hint="Cell 等页码后的 e12/e21，自动带前导句点；不加此标签则不显示"),
    T("publisher", "出版者", "题录"),
    T("place", "出版地", "题录"),

    # ---------- 作者 ----------
    T("authors", "作者（期刊规则）", "作者", hint="按期刊规则输出，超过规定人数自动 et al."),
    T("authors_all", "作者（全部）", "作者", hint="列出全部作者，不用 et al. 截断"),
    T("authors_n", "作者（前 N 位）", "作者", hint="N 可在设置中调整"),
    T("authors_3", "作者（前 3 位）", "作者", hint="固定只列前 3 位，超过 3 位补 et al./等"),
    T("authors_10", "作者（前 10 位）", "作者"),
    T("author_first", "第一作者", "作者"),
    T("author_last", "通讯作者", "作者", hint="无标记时取末位作者"),

    # ---------- 标识 ----------
    T("doi", "DOI", "标识", hint="10.xxxx/xxxxx"),
    T("doi_url", "DOI 链接", "标识", hint="https://doi.org/..."),
    T("type", "文献类型", "标识", hint="J / M / C / D"),
    T("type_mark", "类型标识", "标识", hint="[J]"),
    T("language", "语种", "标识"),
    T("index", "序号", "标识", hint="顺序编码制用"),
    T("count", "文献总数", "标识"),
    T("filename", "文件名", "标识"),

    # ---------- 中文标点 ----------
    T("comma", "逗号 + 空格", "标点", "punct", ", "),
    T("comma_ns", "逗号", "标点", "punct", ","),
    T("comma_cn", "顿号/中文逗号", "标点", "punct", "，"),
    T("dot", "句点", "标点", "punct", "."),
    T("period", "句点 + 空格", "标点", "punct", ". "),
    T("semicolon", "分号 + 空格", "标点", "punct", "; "),
    T("semicolon_cn", "中文分号", "标点", "punct", "；"),
    T("colon", "冒号 + 空格", "标点", "punct", ": "),
    T("colon_ns", "冒号", "标点", "punct", ":"),
    T("colon_cn", "中文冒号", "标点", "punct", "："),
    T("space", "空格", "标点", "punct", " "),
    T("lparen", "左圆括号", "标点", "punct", "("),
    T("rparen", "右圆括号", "标点", "punct", ")"),
    T("lparen_cn", "左圆括号（中文）", "标点", "punct", "（"),
    T("rparen_cn", "右圆括号（中文）", "标点", "punct", "）"),
    T("lbracket", "左方括号", "标点", "punct", "["),
    T("rbracket", "右方括号", "标点", "punct", "]"),
    T("hyphen", "连字符", "标点", "punct", "-"),
    T("endash", "短横线", "标点", "punct", "–"),
    T("slash", "斜杠", "标点", "punct", "/"),
    T("quote", "引号", "标点", "punct", "\u201c\u201d"),
    T("and_cn", "和（中文）", "标点", "punct", "和"),
    T("etal", "et al.", "标点", "punct", "et al."),
    T("etal_cn", "等（中文）", "标点", "punct", "等"),

    # ---------- 结构 ----------
    T("newline", "换行", "结构", "special", "\n"),
    T("tab", "制表符", "结构", "special", "\t"),
    T("text", "自定义文字", "结构", "special", "", "可输入固定文字", True),
]

TAG_MAP: dict[str, TagDef] = {t.id: t for t in TAGS}
GROUPS = ["题录", "作者", "标识", "标点", "结构"]

# 同一语义字段的互斥组：序列里只能留一个，加新的自动替换旧的。
# 故意拆细，让「起始页 + 终止页」「年份 + 月份 + 日」这类合法组合不被误伤。
CONFLICT_GROUPS: list[set[str]] = [
    {"title", "title_en"},
    {"journal", "journal_abbr"},
    {"year", "date"},
    {"year", "date_cn"},
    {"date", "date_cn"},
    {"month", "date"},
    {"day", "date"},
    {"month", "date_cn"},
    {"day", "date_cn"},
    {"volume", "volume_or_year"},
    {"volume", "volume_issue"},
    {"volume_or_year", "volume_issue"},
    {"issue", "volume_issue"},
    {"pages", "page_first"},
    {"pages", "page_last"},
    {"authors", "authors_all", "authors_n", "authors_3", "authors_10", "author_first", "author_last"},
]


def conflicting_ids(tag_id: str) -> set[str]:
    """与 tag_id 语义互斥的标签 id（不含自身）。"""
    out: set[str] = set()
    for grp in CONFLICT_GROUPS:
        if tag_id in grp:
            out |= grp
    out.discard(tag_id)
    return out


@dataclass
class RenderContext:
    author_style: AuthorStyle = field(default_factory=AuthorStyle)
    authors_n: int = 3
    index: int = 1
    total: int = 0
    date_format: str = "iso"
    cn_journal_abbr: bool = False  # 中文期刊是否允许输出英文缩写
    index_suffix: str = ". "


def _get_pages(ref: Reference) -> str:
    return ref.pages


def _has_han(s: str) -> bool:
    return bool(re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", s or ""))


def _cn_journal_name(ref: Reference) -> str:
    """中文文献的期刊名：始终返回中文全称。
    journal 已是中文名直接用；若解析得到的是中文刊的英文名，按内置期刊库反查回中文名。"""
    journal = (ref.journal or "").strip()
    if _has_han(journal):
        return journal
    for cn, meta in CN_JOURNALS.items():
        if (meta.get("en") or "").lower() == journal.lower() and journal:
            return cn
    return journal


def _journal_name(ref: Reference, tag_id: str, cn_abbr: bool = False) -> str:
    """中文文献默认输出中文全称（全称/缩写标签都一样）；
    勾选「中文刊名用英文缩写」后，中文文献在「期刊缩写」标签下输出英文缩写，
    库里没有英文缩写的刊名仍回退中文全称。英文文献按标签输出全称或 ISO-4 缩写。"""
    is_cn = ref.language == "zh" or _has_han(ref.title) or _has_han(ref.journal)
    if is_cn:
        cn_name = _cn_journal_name(ref)
        if cn_abbr and tag_id == "journal_abbr":
            abbr = journal_meta(cn_name or ref.journal).get("abbr", "")
            if abbr and not _has_han(abbr):
                return abbr
            if ref.journal_abbr and not _has_han(ref.journal_abbr):
                return ref.journal_abbr
        return cn_name
    if tag_id == "journal":
        return ref.journal
    return ref.journal_abbr or ref.journal


def render_tag(tag_id: str, ref: Reference, ctx: RenderContext,
               text: str = "") -> str:
    """把一个标签渲染为纯文本。空值返回空串。"""
    ad = ctx.author_style
    if tag_id in ("comma", "comma_ns", "comma_cn", "dot", "period", "semicolon",
                  "semicolon_cn", "colon", "colon_ns", "colon_cn", "space",
                  "lparen", "rparen", "lparen_cn", "rparen_cn", "lbracket",
                  "rbracket", "hyphen", "endash", "slash", "quote", "and_cn",
                  "etal", "etal_cn", "newline", "tab", "text"):
        if tag_id == "text":
            return text or ""
        return TAG_MAP[tag_id].default

    if tag_id == "authors":
        return format_authors(ref.authors, ad)
    if tag_id == "authors_all":
        return format_authors(ref.authors, ad, max_count=0)
    if tag_id in ("authors_n",):
        return format_authors(ref.authors, ad, max_count=ctx.authors_n)
    if tag_id == "authors_3":
        return format_authors(ref.authors, ad, max_count=3)
    if tag_id == "authors_10":
        return format_authors(ref.authors, ad, max_count=10)
    if tag_id == "author_first":
        a = ref.first_author
        if not a:
            return ""
        return format_authors([a], ad, max_count=1)
    if tag_id == "author_last":
        a = ref.corr_author
        if not a:
            return ""
        return format_authors([a], ad, max_count=1)

    if tag_id == "title":
        return ref.title or ref.title_en
    if tag_id == "title_en":
        # 中文文献没有英文题名时退回中文题名，避免整条没题名
        return ref.title_en or ref.title
    if tag_id in ("journal", "journal_abbr"):
        return _journal_name(ref, tag_id, ctx.cn_journal_abbr)
    if tag_id == "year":
        return ref.year
    if tag_id == "month":
        return str(int(ref.month)) if ref.month.isdigit() else ref.month
    if tag_id == "day":
        return str(int(ref.day)) if ref.day.isdigit() else ref.day
    if tag_id == "date":
        if ctx.date_format == "cn":
            y, m, d = ref.year, ref.month, ref.day
            if y and m and d:
                return f"{y}年{int(m)}月{int(d)}日"
            if y and m:
                return f"{y}年{int(m)}月"
            return y
        return ref.date_full
    if tag_id == "date_cn":
        return _date_cn(ref)
    if tag_id == "volume":
        return ref.volume
    if tag_id == "volume_or_year":
        return ref.volume or ref.year
    if tag_id == "issue":
        return ref.issue
    if tag_id == "volume_issue":
        if ref.volume and ref.issue:
            return f"{ref.volume}({ref.issue})"
        return ref.volume or (f"({ref.issue})" if ref.issue else "")
    if tag_id == "pages":
        return _get_pages(ref)
    if tag_id == "page_first":
        # 电子刊无页码范围时以文章号充当起始页，与 pages 的回退行为一致，
        # 否则「起始页」为空且「文章号」又被去重跳过，两头都不显示。
        return ref.page_first_main or ("" if ref.page_last_main else ref.article_number)
    if tag_id == "page_last":
        return ref.page_last_main
    if tag_id == "e_page":
        ep = ref.e_page_full
        return f".{ep}" if ep else ""
    if tag_id == "article_number":
        return ref.article_number
    if tag_id == "publisher":
        return ref.publisher
    if tag_id == "place":
        return ref.place
    if tag_id == "doi":
        return ref.doi
    if tag_id == "doi_url":
        return f"https://doi.org/{ref.doi}" if ref.doi else ""
    if tag_id == "type":
        return ref.type
    if tag_id == "type_mark":
        return f"[{ref.type}]" if ref.type else ""
    if tag_id == "language":
        return ref.language
    if tag_id == "index":
        return str(ctx.index) if ctx.total else ""
    if tag_id == "count":
        return str(ctx.total) if ctx.total else ""
    if tag_id == "filename":
        return ref.filename
    return ""


def _date_cn(ref: Reference) -> str:
    y, m, d = ref.year, ref.month, ref.day
    if y and m and d:
        return f"{y}年{int(m)}月{int(d)}日"
    if y and m:
        return f"{y}年{int(m)}月"
    return y


# ---------------- 清理 ----------------
_EMPTY_PAREN = re.compile(r"[（(][\s\x01-\x04]*[)）]")
_EMPTY_BRACKET = re.compile(r"\[[\s\x01-\x04]*\]")


def tidy(s: str) -> str:
    """清理因字段缺失产生的多余标点与空格。"""
    if not s:
        return s
    s = s.replace("\u00a0", " ")
    for _ in range(3):
        s = _EMPTY_PAREN.sub("", s)
        s = _EMPTY_BRACKET.sub("", s)
    # 连续相同标点
    s = re.sub(r"([,;:])\s*\1+", r"\1", s)
    s = re.sub(r"(?<!\.)\.\s*\.(?!\.)", ".", s)
    # 标点前空格
    s = re.sub(r"[ \t]+([,.;:!?\)\]）])", r"\1", s)
    # 冒号/分号后直接接句号（字段为空造成）
    s = re.sub(r"([,;:])\s*\.", ".", s)
    # 行尾悬空的逗号/分号/冒号
    s = re.sub(r"([,;:])\s*$", "", s)
    # 标点后多余空格
    s = re.sub(r"([,.;:!?\(\[（])([ \t]){2,}", r"\1 ", s)
    # 连续空格
    s = re.sub(r"[ \t]{2,}", " ", s)
    # 行首多余标点
    s = re.sub(r"(?m)^[ \t]*[,.;:]+[ \t]*", "", s)
    # 中文标点两侧空格
    s = re.sub(r"[ \t]+([，。；：、（）])", r"\1", s)
    s = re.sub(r"([，。；：、（])[ \t]+", r"\1", s)
    # 去掉分隔符残留
    s = re.sub(r"([,;:])\s*([,;:])", r"\1", s)
    s = s.strip()
    s = re.sub(r"[ \t]+\n", "\n", s)
    return s


def render_template(template: list[dict], ref: Reference, ctx: RenderContext) -> str:
    """template: [{"tag": "...", "lead": " ", "prefix": "(", "suffix": ")",
                   "italic": bool, "bold": bool, "strip_periods": bool, "text": "..."}]"""
    pieces: list[str] = []
    # 序列里已经有 pages 类标签时，无页码文献的 pages 会顶上文章号，
    # 此时再单列一次 article_number 就重复了，直接跳过。
    has_pages_tag = any(t.get("tag") in ("pages", "page_first", "page_last") for t in template)
    for tok in template:
        tid = tok.get("tag", "")
        if (tid == "article_number" and has_pages_tag
                and not (ref.page_first or ref.page_last)):
            continue
        raw = render_tag(tid, ref, ctx, tok.get("text", ""))
        if not raw:
            continue
        if tok.get("strip_periods"):
            raw = raw.replace(".", "")
        body = tok.get("prefix", "") + raw + tok.get("suffix", "")
        lead = tok.get("lead", "")
        if lead and pieces:
            pieces.append(lead)
        if tok.get("italic") and tok.get("bold"):
            pieces.append(ITALIC_START + BOLD_START + body + BOLD_END + ITALIC_END)
        elif tok.get("italic"):
            pieces.append(ITALIC_START + body + ITALIC_END)
        elif tok.get("bold"):
            pieces.append(BOLD_START + body + BOLD_END)
        else:
            pieces.append(body)
    return tidy("".join(pieces))


def split_styles(marked: str) -> list[tuple[str, bool, bool]]:
    """把带标记的字符串解析为 (text, italic, bold) 段。"""
    out: list[tuple[str, bool, bool]] = []
    buf = []
    it = bd = False
    for ch in marked:
        if ch == ITALIC_START:
            if buf:
                out.append(("".join(buf), it, bd))
                buf = []
            it = True
        elif ch == ITALIC_END:
            if buf:
                out.append(("".join(buf), it, bd))
                buf = []
            it = False
        elif ch == BOLD_START:
            if buf:
                out.append(("".join(buf), it, bd))
                buf = []
            bd = True
        elif ch == BOLD_END:
            if buf:
                out.append(("".join(buf), it, bd))
                buf = []
            bd = False
        else:
            buf.append(ch)
    if buf:
        out.append(("".join(buf), it, bd))
    return out
