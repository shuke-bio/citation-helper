"""作者数量固定标签回归测试：前 3 位 / 前 N 位 / 前 10 位必须严格生效。"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.authors import AuthorStyle, format_authors
from core.formatter import OutputOptions, render_ref
from core.models import Author, Reference
from core.tags import RenderContext, render_tag


def make_ref(cn: bool, n: int) -> Reference:
    if cn:
        names = ["甲一", "乙二", "丙三", "丁四", "戊五", "己六", "庚七", "辛八", "壬九", "癸十", "子十一", "丑十二"]
        authors = [Author(family=names[i]) for i in range(n)]
        title = "水稻耐盐性研究"
        journal = "中国水稻科学"
        lang = "zh"
    else:
        names = [
            ("Smith", "John A"), ("Jones", "Barbara"), ("Wang", "Chun"), ("Taylor", "David"),
            ("Brown", "Emily"), ("Wilson", "Michael"), ("Davis", "Sarah"), ("Miller", "James"),
            ("Moore", "Linda"), ("Clark", "Robert"), ("Hall", "Patricia"), ("Young", "Thomas"),
        ]
        authors = [Author(family=names[i][0], given=names[i][1]) for i in range(n)]
        title = "Salt tolerance in rice"
        journal = "The Plant Cell"
        lang = "en"
    return Reference(title=title, authors=authors, journal=journal, year="2022",
                     volume="36", page_first="1", page_last="10", language=lang)


PLANT_CELL_STYLE = {
    "name_order": "family_first", "initial_dot": "none", "sep": ", ",
    "max_count": 10, "et_al": "et al.", "no_et_al_below": 11, "cjk_sep": ", ",
}

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = ""):
    print(("PASS " if cond else "FAIL ") + name + (f" -> {detail}" if detail else ""))
    if not cond:
        FAILS.append(name)


def main():
    st = AuthorStyle.from_dict(PLANT_CELL_STYLE)
    tpl = [{"tag": "authors_3"}, {"tag": "year", "lead": " ", "prefix": "(", "suffix": ")"},
           {"tag": "title", "lead": " "}]

    for cn in (True, False):
        for n in (3, 4, 6, 10, 11, 12):
            ref = make_ref(cn, n)
            out = format_authors(ref.authors, st, max_count=3)
            etal = "等" if cn else "et al."
            shown = min(n, 3)
            # 前 3 位标签：超过 3 位时只能出现前 3 位和 et al./等，不能漏出第 4 位
            hidden = ref.authors[3].family if n > 3 else ""
            ok = (out.count(etal) == (1 if n > 3 else 0)) and (not hidden or hidden not in out)
            if n > 3:
                ok = ok and all(a.family in out for a in ref.authors[:3]) and out.endswith(etal)
            if n <= 3:
                ok = ok and all(a.family in out for a in ref.authors)
            check(f"authors_3 strict cn={cn} n={n} shown={shown}", ok, out)

    # 模板端到端：Plant Cell 模板把 authors 换成 authors_3，中文 10 人、英文 6 人都应截断
    for cn, n in ((True, 10), (False, 6)):
        ref = make_ref(cn, n)
        line = render_ref(ref, tpl, st, 1, 1, OutputOptions())
        etal = "等" if cn else "et al."
        check(f"render authors_3 cn={cn} n={n}", etal in line and ref.authors[3].family not in line, line)

    # 期刊默认 authors 标签规则不受影响：Plant Cell 10 人全列，11 人截为前 10 + et al.
    ref6 = make_ref(False, 6)
    out6 = format_authors(ref6.authors, st)
    check("journal default keeps 6 authors", "et al." not in out6 and ref6.authors[5].family in out6, out6)
    ref10 = make_ref(True, 10)
    out10 = format_authors(ref10.authors, st)
    check("journal default keeps 10 chinese authors", "等" not in out10 and ref10.authors[9].family in out10, out10)
    ref11 = make_ref(False, 11)
    out11 = format_authors(ref11.authors, st)
    check("journal default truncates 11 to 10", out11.endswith("et al.") and ref11.authors[9].family in out11 and ref11.authors[10].family not in out11, out11)

    # 其他固定标签
    ref12 = make_ref(False, 12)
    out_all = render_tag("authors_all", ref12, RenderContext(author_style=st))
    check("authors_all keeps 12", all(a.family in out_all for a in ref12.authors), out_all)
    out_10 = format_authors(ref12.authors, st, max_count=10)
    check("authors_10 strict", out_10.endswith("et al.") and ref12.authors[9].family in out_10 and ref12.authors[10].family not in out_10, out_10)
    out_n = render_tag("authors_n", ref12, RenderContext(author_style=st, authors_n=4))
    check("authors_n strict N=4", out_n.endswith("et al.") and ref12.authors[3].family in out_n and ref12.authors[4].family not in out_n, out_n)

    # 中文期刊样式同样不能因 no_et_al_below 放行
    cn_style = AuthorStyle.from_dict({"sep": ", ", "cjk_sep": ", ", "max_count": 3,
                                      "et_al_cjk": "等", "no_et_al_below": 4})
    out_cn3 = format_authors(make_ref(True, 5).authors, cn_style, max_count=3)
    check("cn style explicit 3", out_cn3 == "甲一, 乙二, 丙三, 等", out_cn3)

    print(f"\n{'ALL PASS' if not FAILS else 'FAILED: ' + ', '.join(FAILS)}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())