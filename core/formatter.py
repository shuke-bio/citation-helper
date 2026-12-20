"""把文献渲染成引用文本，并导出纯文本 / RTF / HTML。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from .authors import AuthorStyle
from .models import Reference
from .tags import RenderContext, render_template, split_styles, tidy


@dataclass
class OutputOptions:
    italic_journal: bool = True       # 期刊名自动斜体
    bold_volume: bool = False         # 卷号自动加粗
    blank_line_between: bool = False  # 条目间空行
    hanging: bool = False             # 是否输出悬挂缩进提示（仅界面预览用）
    date_format: str = "iso"
    cn_journal_abbr: bool = False  # 勾选后：中文期刊在「期刊缩写」标签下输出英文缩写


def _apply_auto_style(template: list[dict], opt: OutputOptions) -> list[dict]:
    out = []
    for tok in template:
        t = dict(tok)
        if t.get("tag") in ("journal", "journal_abbr"):
            # 显式覆盖模板自带的 italic，否则取消勾选后仍斜体
            t["italic"] = bool(opt.italic_journal)
        if opt.bold_volume and t.get("tag") == "volume":
            t["bold"] = True
        out.append(t)
    return out


def render_ref(ref: Reference, template: list[dict], style: AuthorStyle,
               index: int = 1, total: int = 0, opt: OutputOptions | None = None,
               authors_n: int = 3, tpl_options: dict | None = None) -> str:
    opt = opt or OutputOptions()
    if tpl_options and tpl_options.get("italic_journal") is False:
        opt = replace(opt, italic_journal=False)
    ctx = RenderContext(author_style=style, index=index, total=total,
                        authors_n=authors_n, date_format=opt.date_format,
                        cn_journal_abbr=opt.cn_journal_abbr)
    return render_template(_apply_auto_style(template, opt), ref, ctx)


def render_list(refs: list[Reference], template: list[dict], style: AuthorStyle,
                opt: OutputOptions | None = None, authors_n: int = 3,
                numbered: bool = False) -> list[str]:
    opt = opt or OutputOptions()
    total = len(refs)
    out = []
    for i, r in enumerate(refs, 1):
        line = render_ref(r, template, style, i, total, opt, authors_n)
        if not line:
            continue
        if numbered:
            line = f"[{i}] {line}"
        out.append(line)
    return out


def build_text(lines: list[str], opt: OutputOptions | None = None) -> str:
    opt = opt or OutputOptions()
    sep = "\n\n" if opt.blank_line_between else "\n"
    return sep.join(lines)


# ---------------- 富文本 ----------------
def to_html(lines: list[str]) -> str:
    """把带样式标记的行转成 Word 可识别的 HTML。"""
    rows = []
    for line in lines:
        seg = []
        for text, italic, bold in split_styles(line):
            esc = (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                   .replace("\n", "<br>"))
            if italic:
                esc = f"<i>{esc}</i>"
            if bold:
                esc = f"<b>{esc}</b>"
            seg.append(esc)
        rows.append('<p style="margin:0">' + "".join(seg) + "</p>")
    return ("<html><head><meta charset='utf-8'></head><body>"
            + "".join(rows) + "</body></html>")


def _rtf_escape(text: str) -> str:
    out = []
    for ch in text:
        if ch in ("\\", "{", "}"):
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\par ")
        elif ch == "\t":
            out.append("\\tab ")
        elif ord(ch) < 128:
            out.append(ch)
        else:
            code = ord(ch)
            out.append(f"\\u{code}?")
    return "".join(out)


def to_rtf(lines: list[str], font: str = "宋体", size_halfpt: int = 24) -> str:
    body = []
    for line in lines:
        segs = []
        for text, italic, bold in split_styles(line):
            esc = _rtf_escape(text)
            if bold:
                esc = "{\\b " + esc + "}"
            if italic:
                esc = "{\\i " + esc + "}"
            segs.append(esc)
        body.append("".join(segs) + "\\par")
    head = ("{\\rtf1\\ansi\\ansicpg936\\deff0"
            "{\\fonttbl{\\f0\\fnil\\fcharset134 " + font + ";}}"
            "\\viewkind4\\uc1\\pard\\f0\\fs" + str(size_halfpt) + " ")
    return head + "\n".join(body) + "}"


def to_plain(lines: list[str]) -> str:
    out = []
    for line in lines:
        out.append("".join(t for t, _, _ in split_styles(line)))
    return "\n".join(out)


# ---------------- 排序 / 去重 ----------------
def _has_han(s: str) -> bool:
    return bool(re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", s or ""))


def _is_chinese_ref(r: Reference) -> bool:
    """中文文献判定：题名含汉字即算中文（中文刊的英文摘要不算中文文献）。"""
    return r.language == "zh" or _has_han(r.title) or _has_han(r.journal)


def _year_key(r: Reference) -> str:
    return r.year or "9999"


def _family_key(r: Reference) -> str:
    family = (r.first_author.family if r.first_author else "").lower()
    # 机构作者常带 "(FAO)" 等缩写，排序时去掉括号避免被排到字母序列之外
    return re.sub(r"[()（）]", "", family).strip()


def _pinyin_key(name: str) -> str:
    """中文姓名转拼音排序键（王才林→wangcailin，巫明明→wumingming）。
    按姓+名逐字拼接比较，与「中文按姓氏笔画/拼音」的常用顺序一致。
    缺 pypinyin 时退回 Unicode。"""
    name = (name or "").strip()
    if not name:
        return ""
    try:
        from pypinyin import Style, lazy_pinyin
        return "".join(lazy_pinyin(name, style=Style.NORMAL,
                                   neutral_tone_with_five=True, errors="default")).lower()
    except Exception:
        return name.lower()


def sort_refs(refs: list[Reference], mode: str = "input") -> list[Reference]:
    if mode == "author":
        return sorted(refs, key=lambda r: (_family_key(r), _year_key(r)))
    if mode == "author_pinyin":
        # 全部第一作者按拼音/字母混排（王=Wang、巫=Wu，与 Wang 同序列比较）
        return sorted(refs, key=lambda r: (_pinyin_key(_family_key(r)), _year_key(r)))
    if mode == "cn_first":
        # 中文文献在前、英文在后；中文组按第一作者姓名拼音，英文组按第一作者姓氏字母，
        # 同作者再按年份，同年保持原顺序。
        return sorted(refs, key=lambda r: (
            0 if _is_chinese_ref(r) else 1,
            _pinyin_key(_family_key(r)) if _is_chinese_ref(r) else _family_key(r),
            _year_key(r)))
    if mode == "en_first":
        # 英文文献在前、中文在后，组内规则同上
        return sorted(refs, key=lambda r: (
            1 if _is_chinese_ref(r) else 0,
            _pinyin_key(_family_key(r)) if _is_chinese_ref(r) else _family_key(r),
            _year_key(r)))
    if mode == "year":
        return sorted(refs, key=lambda r: (_year_key(r), _family_key(r)))
    if mode == "title":
        return sorted(refs, key=lambda r: (r.title or "").lower())
    return list(refs)


def _ref_score(r: Reference) -> tuple:
    """去重时保留信息更全的那条：有 DOI / 权威来源 / 高置信度 / 字段齐全优先。"""
    filled = sum(1 for f in ("title", "journal", "year", "volume", "issue",
                             "page_first", "page_last", "article_number", "doi")
                 if getattr(r, f, ""))
    return (1 if r.doi else 0, 1 if r.source == "crossref" else 0,
            1 if r.confidence == "high" else 0, filled)


def dedupe(refs: list[Reference]) -> tuple[list[Reference], int]:
    """DOI 与规范化题名双键去重：一条有 DOI、另一条没 DOI 也能识别为重复。"""
    seen_doi: dict[str, int] = {}
    seen_title: dict[str, int] = {}
    out: list[Reference] = []
    removed = 0
    for r in refs:
        dkey = (r.doi or "").strip().lower()
        tkey = re.sub(r"\W+", "", (r.title or "").lower())[:60]
        idx = seen_doi.get(dkey) if dkey else None
        if idx is None and tkey:
            idx = seen_title.get(tkey)
        if idx is not None:
            removed += 1
            if _ref_score(r) > _ref_score(out[idx]):
                out[idx] = r          # 同一条文献保留信息更全的版本（位置不变）
            # 当前条和保留条的键都指向同一位置，处理后续链式重复
            for rr in (r, out[idx]):
                dk = (rr.doi or "").strip().lower()
                tk = re.sub(r"\W+", "", (rr.title or "").lower())[:60]
                if dk:
                    seen_doi[dk] = idx
                if tk:
                    seen_title[tk] = idx
            continue
        idx = len(out)
        out.append(r)
        if dkey:
            seen_doi[dkey] = idx
        if tkey:
            seen_title[tkey] = idx
    return out, removed
