"""作者姓名格式化。

引用格式里最容易出错的就是作者名。不同期刊的差异集中在：
姓名先后、名的缩写是否带点、姓是否全大写、分隔符、末位连接词、
超过 N 位是否用 et al. 截断。这里把这些差异参数化。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict

from .models import Author


@dataclass
class AuthorStyle:
    name_order: str = "family_first"   # family_first | given_first
    initial_dot: str = "none"          # none(JA) | space(J A) | dot(J.A.) | dot_space(J. A.)
    family_upper: bool = False         # 姓是否全大写（GB/T 7714 用）
    given_upper: bool = False
    sep: str = ", "                    # 作者之间
    last_sep: str = ""                 # 末位连接词，如 " and "
    oxford_comma: bool = False         # 末位连接词前是否加逗号
    max_count: int = 0                 # 0 = 全部；否则截断后保留前 N 位
    min_count: int = 0                 # 达到该人数才启用 et al.；0 表示 max_count+1
    use_last: bool = False             # 截断后补出最后一位作者（PCE 等）
    et_al: str = "et al."              # 英文截断后缀
    et_al_cjk: str = "等"              # 中文截断后缀
    cjk_sep: str = ", "                # 中文作者分隔
    cjk_last_sep: str = ""             # 中文末位连接词，如 "和"
    no_et_al_below: int = 0            # 作者数不超过该值时不用 et al.

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "AuthorStyle":
        if not d:
            return cls()
        allowed = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in allowed})

    @classmethod
    def preset(cls, name: str) -> "AuthorStyle":
        return cls(**PRESETS.get(name, PRESETS["default"]))


PRESETS: dict[str, dict] = {
    # 默认：Smith JA, Jones B, Wang C
    "default": dict(name_order="family_first", initial_dot="none", sep=", "),
    # ASPB（Plant Cell / Plant Physiology）：Smith, J.A., Jones, B., and Wang, C.
    "aspb": dict(name_order="family_first", initial_dot="dot", sep=", ",
                 last_sep=" and ", oxford_comma=True),
    # Wiley（Plant J / PBJ / PCE / JIPB）：Smith, J.A., Jones, B. and Wang, C.
    "wiley": dict(name_order="family_first", initial_dot="dot", sep=", ", last_sep=" and "),
    # Springer（TAG / Planta / Rice）：Smith, J.A., Jones, B., Wang, C.
    "springer": dict(name_order="family_first", initial_dot="dot", sep=", "),
    # Elsevier（Crop J / HPJ）：Smith JA, Jones B, Wang C
    "elsevier": dict(name_order="family_first", initial_dot="none", sep=", "),
    # Nature：Smith, J. A., Jones, B. & Wang, C.
    "nature": dict(name_order="family_first", initial_dot="dot_space", sep=", ",
                   last_sep=" & ", oxford_comma=True),
    # Science：J. A. Smith, B. Jones, and C. Wang
    "science": dict(name_order="given_first", initial_dot="dot_space", sep=", ",
                    last_sep=", and "),
    # Oxford（JXB / Ann Bot）：Smith, J.A., Jones, B. and Wang, C.
    "oxford": dict(name_order="family_first", initial_dot="dot", sep=", ", last_sep=" and "),
    # Frontiers：Smith, J. A., Jones, B. and Wang, C.
    "frontiers": dict(name_order="family_first", initial_dot="dot_space", sep=", ",
                      last_sep=" and "),
    # Cell Press（Mol Plant / Trends）：Smith, J.A., Jones, B., and Wang, C.
    "cell": dict(name_order="family_first", initial_dot="dot", sep=", ",
                 last_sep=", and "),
    # GB/T 7714-2015：SMITH J A, JONES B, WANG C
    "gbt7714": dict(name_order="family_first", initial_dot="none", family_upper=True,
                    sep=", ", max_count=3, et_al="et al."),
    # 中文期刊：张三, 李四, 王五
    "cn": dict(name_order="family_first", sep="，", max_count=3, et_al="等",
               cjk_sep=", ", cjk_last_sep=""),
    # 中文期刊全作者：张三, 李四, 王五, 赵六
    "cn_all": dict(name_order="family_first", sep=", ", max_count=0, et_al="等"),
}


def _format_given(given: str, mode: str) -> str:
    """把名整理成缩写形式。"""
    given = (given or "").strip().replace(".", " ").replace("-", " ")
    parts = [p for p in re.split(r"\s+", given) if p]
    if not parts:
        return ""
    # 处理连续大写缩写，如 "JAM" -> J A M
    letters: list[str] = []
    for p in parts:
        if len(p) <= 3 and p.isupper():
            letters.extend(list(p))
        else:
            letters.append(p[0].upper())
    if mode == "none":
        return "".join(letters)
    if mode == "space":
        return " ".join(letters)
    if mode == "dot":
        return ".".join(letters) + "."
    return ". ".join(letters) + "."


def _format_one(a: Author, st: AuthorStyle) -> str:
    if a.is_cjk:
        # 中文作者：全名，姓在前
        whole = (a.family + a.given).strip() or a.given
        whole = re.sub(r"\s+", "", whole)
        return whole
    family = a.family.strip()
    given = a.given.strip()
    if st.family_upper:
        family = family.upper()
    if st.given_upper and given:
        given = given.upper()
    gi = _format_given(given, st.initial_dot) if given else ""
    if st.name_order == "given_first":
        return f"{gi} {family}".strip()
    if not gi:
        return family
    if st.initial_dot in ("none", "space"):
        return f"{family} {gi}".strip()
    return f"{family}, {gi}".strip()


def format_authors(authors: list[Author], st: AuthorStyle, max_count: int | None = None,
                   index: int = 0) -> str:
    """按样式输出作者串。index>0 时以该位开始计数（用于「前十位作者」这类选项）。

    max_count 为 None 时使用期刊规则（st.max_count / min_count / no_et_al_below）；
    max_count 显式传入时表示用户选择了「前 N 位」固定标签，必须严格只保留前 N 位，
    不能再被期刊的 no_et_al_below 或 min_count 阈值放行成全部作者。
    """
    if not authors:
        return ""
    explicit_limit = max_count is not None
    n = max_count if explicit_limit else st.max_count
    subset = authors[index:] if index else authors
    truncated = False
    last_author = None
    if n and n > 0:
        if explicit_limit:
            if len(subset) > n:
                subset = subset[:n]
                truncated = True
        elif not (st.no_et_al_below and len(subset) < st.no_et_al_below):
            trigger = st.min_count or st.no_et_al_below or (n + 1)
            if len(subset) >= trigger:
                if n < len(subset):
                    if st.use_last and n >= 1:
                        last_author = subset[-1]
                        subset = subset[:n]
                    else:
                        subset = subset[:n]
                    truncated = True

    names = [_format_one(a, st) for a in subset]
    names = [x for x in names if x]
    if not names:
        return ""

    is_cjk = any(a.is_cjk for a in subset)
    sep = st.cjk_sep if is_cjk else st.sep
    last_sep = st.cjk_last_sep if is_cjk else st.last_sep

    if len(names) == 1:
        out = names[0]
    elif last_sep and not truncated:
        head = sep.join(names[:-1])
        if st.oxford_comma and len(names) > 2:
            out = f"{head}, {last_sep.strip()} {names[-1]}"
        else:
            out = f"{head}{last_sep}{names[-1]}"
    else:
        out = sep.join(names)

    if truncated:
        etal = st.et_al_cjk if is_cjk else st.et_al
        if st.use_last and last_author is not None:
            tail = _format_one(last_author, st)
            if tail:
                out += f"{sep}... {sep}{tail}"
        elif etal:
            out += f"{st.cjk_sep if is_cjk else sep}{etal}"
    return out
