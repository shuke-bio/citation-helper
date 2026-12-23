"""主窗口。"""
from __future__ import annotations

import os
import re

from PySide6.QtCore import Qt, QSize, QTimer, QPointF, QRectF
from PySide6.QtGui import (QColor, QPainter, QPen, QFont, QIcon, QAction,
                           QDragEnterEvent, QDropEvent, QPixmap, QBrush,
                           QFontMetrics)
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                               QLabel, QPushButton, QListWidget, QListWidgetItem,
                               QComboBox, QTextEdit, QSplitter, QFrame,
                               QStyledItemDelegate, QStyle, QListView,
                               QAbstractItemView, QCheckBox, QMessageBox,
                               QFileDialog, QApplication, QMenu, QTabBar,
                               QScrollArea, QSizePolicy, QDialog, QDialogButtonBox,
                               QGraphicsDropShadowEffect, QInputDialog)

from core.authors import AuthorStyle
try:                                  # python-docx 缺失时不让整个程序起不来
    from core.docxexport import to_docx
except Exception:                     # pragma: no cover
    to_docx = None
from core.paths import resource_path
from core.formatter import (OutputOptions, build_text, dedupe, render_list,
                            sort_refs, to_html, to_plain, to_rtf)
from core.models import Author, Reference
from core.pipeline import BuildOptions
from core.tags import TAG_MAP, TAGS, GROUPS, RenderContext, conflicting_ids
from core.templatelib import TemplateLibrary

from .about_dialog import AboutDialog
from .dialogs import QProgressBarLite, SimpleInputDialog, TagEditDialog
from .edit_dialog import EditDialog
from .theme import PALETTES, GROUP_TINTS, build_qss
from .widgets import Card, DropZone, PasteZone
from .worker import ImportWorker, TextImportWorker

APP_NAME = "文献引用助手"
APP_VERSION = "2.6"


# ---------------------------------------------------------------- delegate
class TagDelegate(QStyledItemDelegate):
    """标签 chip：按分组着色，让「题录/作者/标点/结构」一眼可辨。"""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def sizeHint(self, option, index):
        text = str(index.data(Qt.DisplayRole) or "")
        fm = QFontMetrics(option.font)
        return QSize(fm.horizontalAdvance(text) + 30, 34)

    def paint(self, painter: QPainter, option, index):
        c = PALETTES[self.owner.theme_mode]
        tok = index.data(Qt.UserRole) or {}
        t = TAG_MAP.get(tok.get("tag", ""))
        grp = t.group if t else "结构"
        bg, fg, bd = GROUP_TINTS[self.owner.theme_mode].get(
            grp, (c["panel"], c["text"], c["border_strong"]))
        r = QRectF(option.rect).adjusted(2, 2, -2, -2)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if selected:
            painter.setBrush(QBrush(QColor(c["primary"])))
            painter.setPen(QPen(QColor(c["primary"]), 1))
        else:
            painter.setBrush(QBrush(QColor(bg)))
            painter.setPen(QPen(QColor(c["primary"] if hovered else bd), 1))
        painter.drawRoundedRect(r, 8, 8)
        f = QFont(option.font)
        f.setPointSizeF(10.2)
        # 标签只是字段名，不用斜体表达输出样式，避免与「刊名斜体」开关混淆
        f.setItalic(False)
        f.setBold(bool(tok.get("bold")))
        painter.setFont(f)
        painter.setPen(QColor("#FFFFFF" if selected else fg))
        painter.drawText(r, Qt.AlignCenter, str(index.data(Qt.DisplayRole) or ""))
        painter.restore()


class RefDelegate(QStyledItemDelegate):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    def sizeHint(self, option, index):
        return QSize(0, 62)

    def paint(self, painter: QPainter, option, index):
        c = PALETTES[self.owner.theme_mode]
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(3, 3, -3, -3)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        painter.setBrush(QColor(c["primary_soft"] if selected else c["panel"]))
        pen_color = c["primary"] if selected else (c["border_strong"] if hovered else c["border"])
        painter.setPen(QPen(QColor(pen_color), 1))
        painter.drawRoundedRect(r, 9, 9)

        data = index.data(Qt.UserRole) or {}
        conf = data.get("confidence", "high")
        dot = {"high": c["success"], "medium": c["warning"], "low": c["danger"]}.get(conf, c["text_faint"])
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(dot))
        painter.drawEllipse(QPointF(r.left() + 15, r.top() + 17), 4.2, 4.2)

        # 题名
        font = QFont(option.font)
        font.setPointSizeF(10.2)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor(c["text"]))
        title_rect = QRectF(r.left() + 28, r.top() + 7, r.width() - 62, 20)
        title = data.get("title") or "（未识别标题）"
        fm = painter.fontMetrics()
        painter.drawText(title_rect, Qt.AlignLeft | Qt.AlignVCenter,
                         fm.elidedText(title, Qt.ElideRight, int(title_rect.width())))

        # 元信息
        font.setPointSizeF(8.8)
        painter.setFont(font)
        painter.setPen(QColor(c["text_muted"]))
        meta_rect = QRectF(r.left() + 28, r.top() + 28, r.width() - 62, 18)
        meta = data.get("meta", "")
        fm2 = painter.fontMetrics()
        painter.drawText(meta_rect, Qt.AlignLeft | Qt.AlignVCenter,
                         fm2.elidedText(meta, Qt.ElideRight, int(meta_rect.width())))

        # 右上角序号
        if data.get("index"):
            painter.setPen(QColor(c["text_faint"]))
            idx_rect = QRectF(r.right() - 34, r.top() + 7, 24, 16)
            painter.drawText(idx_rect, Qt.AlignRight | Qt.AlignVCenter, str(data["index"]))
        painter.restore()


# ---------------------------------------------------------------- 主窗口
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setMinimumSize(1024, 700)

        self.theme_mode = "light"
        self.lib = TemplateLibrary()
        self.refs: list[Reference] = []
        self.uid_seq = 0
        self.worker: ImportWorker | TextImportWorker | None = None
        self.current_template_id = self.lib.items[0]["id"] if self.lib.items else ""
        self._pending_select_uid: str | None = None

        self._build_ui()
        self._apply_theme()
        self._load_first_template()
        self._refresh_empty_state()
        self._fit_to_screen()

    def _fit_to_screen(self):
        """按屏幕可用区域取合适尺寸并居中，避免高 DPI 下超出屏幕。"""
        screen = QApplication.primaryScreen()
        if not screen:
            self.resize(1320, 860)
            return
        avail = screen.availableGeometry()
        w = min(1380, max(1024, int(avail.width() * 0.86)))
        h = min(920, max(700, int(avail.height() * 0.88)))
        self.resize(w, h)
        self.move(avail.x() + (avail.width() - w) // 2,
                  avail.y() + (avail.height() - h) // 2)

    # ------------------------------------------------------------ 布局
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 14, 18, 12)
        outer.setSpacing(12)

        header = self._build_header()
        outer.addWidget(header)

        left = self._build_left()
        right = self._build_right()
        body = QSplitter(Qt.Horizontal)
        body.setChildrenCollapsible(False)
        body.addWidget(left)
        body.addWidget(right)
        body.setSizes([380, 900])
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        outer.addWidget(body, 1)

        self._shadow_targets = [header, left, right]
        self._sync_shadows()

        self.status = QLabel("拖入 PDF 或 RIS 开始；也可以直接选一个期刊格式看看示例。")
        self.status.setObjectName("StatusText")
        outer.addWidget(self.status)

        self.setAcceptDrops(True)

    def _build_header(self) -> QWidget:
        hero = QFrame()
        hero.setObjectName("Hero")
        lay = QHBoxLayout(hero)
        lay.setContentsMargins(18, 14, 16, 14)
        lay.setSpacing(14)

        mark = QLabel()
        mark.setObjectName("LogoImg")
        mark.setFixedSize(48, 48)
        mark.setAlignment(Qt.AlignCenter)
        _pix = QPixmap(resource_path("assets/app_64.png"))
        if not _pix.isNull():
            mark.setPixmap(_pix.scaled(48, 48, Qt.KeepAspectRatio,
                                       Qt.SmoothTransformation))
        self.logo_mark = mark
        lay.addWidget(mark)

        col = QVBoxLayout()
        col.setSpacing(1)
        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        sub = QLabel("拖入 PDF · 选引用格式 · 一键生成参考文献")
        sub.setObjectName("AppSubtitle")
        col.addWidget(title)
        col.addWidget(sub)
        lay.addLayout(col)
        lay.addStretch(1)

        actions = QFrame()
        actions.setObjectName("HeroActions")
        act = QHBoxLayout(actions)
        act.setContentsMargins(4, 4, 4, 4)
        act.setSpacing(2)

        self.btn_theme = QPushButton("深色")
        self.btn_theme.setObjectName("Ghost")
        self.btn_theme.setToolTip("切换浅色/深色主题")
        self.btn_theme.clicked.connect(self._toggle_theme)

        self.btn_help = QPushButton("使用说明")
        self.btn_help.setObjectName("Ghost")
        self.btn_help.clicked.connect(self._show_help)

        self.btn_about = QPushButton("关于")
        self.btn_about.setObjectName("Ghost")
        self.btn_about.clicked.connect(self._show_about)

        act.addWidget(self.btn_theme)
        act.addWidget(self.btn_help)
        act.addWidget(self.btn_about)
        lay.addWidget(actions)
        return hero

    # ---------------- 左栏
    def _build_left(self) -> QWidget:
        card = Card()
        card.setMinimumWidth(330)
        card.setMaximumWidth(460)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 14, 14, 12)
        lay.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("文献")
        t.setObjectName("SectionTitle")
        self.lbl_count = QLabel("0 篇")
        self.lbl_count.setObjectName("PillMuted")
        head.addWidget(t)
        head.addStretch(1)
        head.addWidget(self.lbl_count)
        lay.addLayout(head)

        self.drop = DropZone()
        self.drop.files_dropped.connect(self.on_files)
        lay.addWidget(self.drop)

        self.paste_zone = PasteZone()
        self.paste_zone.clicked.connect(self._paste_import)
        self.paste_zone.text_dropped.connect(self._import_text)
        self.paste_zone.setToolTip("DOI 每行一个、题目每行一条（自动联网检索）；\n"
                                   "PubMed 网站 Cite 弹窗选 NLM 后 Copy 的整段文字可直接粘贴，可多条")
        lay.addWidget(self.paste_zone)

        self.list = QListWidget()
        self.list.setItemDelegate(RefDelegate(self))
        self.list.setMouseTracking(True)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.itemDoubleClicked.connect(lambda _: self._edit_selected())
        self.list.itemSelectionChanged.connect(self._on_select)
        lay.addWidget(self.list, 1)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.btn_edit = QPushButton("校对")
        self.btn_edit.setToolTip("修改选中文献的字段（双击条目也可）")
        self.btn_edit.clicked.connect(self._edit_selected)
        self.btn_remove = QPushButton("删除")
        self.btn_remove.clicked.connect(self._remove_selected)
        self.btn_clear = QPushButton("清空")
        self.btn_clear.clicked.connect(self._clear_all)
        for b in (self.btn_edit, self.btn_remove, self.btn_clear):
            b.setObjectName("Ghost")
            bar.addWidget(b)
        bar.addStretch(1)
        lay.addLayout(bar)

        self.progress = QProgressBarLite()
        lay.addWidget(self.progress)
        return card

    # ---------------- 右栏
    def _build_right(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        split = QSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        split.addWidget(self._build_format_card())
        split.addWidget(self._build_preview_card())
        split.setSizes([420, 360])
        lay.addWidget(split, 1)
        return w

    def _build_format_card(self) -> QWidget:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("引用格式")
        t.setObjectName("SectionTitle")
        head.addWidget(t)
        head.addStretch(1)
        self.combo_tpl = QComboBox()
        self.combo_tpl.setMinimumWidth(230)
        self.combo_tpl.currentIndexChanged.connect(self._on_template_changed)
        head.addWidget(self.combo_tpl)
        self.btn_save_tpl = QPushButton("另存为自定义")
        self.btn_save_tpl.setObjectName("Ghost")
        self.btn_save_tpl.clicked.connect(self._save_custom_template)
        head.addWidget(self.btn_save_tpl)
        lay.addLayout(head)

        self.lbl_note = QLabel("")
        self.lbl_note.setObjectName("NoteText")
        self.lbl_note.setWordWrap(True)
        lay.addWidget(self.lbl_note)

        row = QHBoxLayout()
        row.setSpacing(6)
        lab = QLabel("标签顺序")
        lab.setObjectName("SubTitle")
        row.addWidget(lab)
        row.addStretch(1)
        self.btn_tag_edit = QPushButton("编辑标签")
        self.btn_tag_edit.setObjectName("Ghost")
        self.btn_tag_edit.clicked.connect(self._edit_tag)
        self.btn_del_tag = QPushButton("移除")
        self.btn_del_tag.setObjectName("Ghost")
        self.btn_del_tag.clicked.connect(self._remove_tag)
        self.btn_reset_tpl = QPushButton("还原")
        self.btn_reset_tpl.setObjectName("Ghost")
        self.btn_reset_tpl.clicked.connect(self._reset_template)
        for b in (self.btn_tag_edit, self.btn_del_tag, self.btn_reset_tpl):
            row.addWidget(b)
        lay.addLayout(row)

        self.flow = QListWidget()
        self.flow.setObjectName("TagFlow")
        self.flow.setFlow(QListView.LeftToRight)
        self.flow.setWrapping(True)
        self.flow.setResizeMode(QListView.Adjust)
        self.flow.setDragDropMode(QAbstractItemView.InternalMove)
        self.flow.setDefaultDropAction(Qt.MoveAction)
        self.flow.setSelectionMode(QAbstractItemView.SingleSelection)
        self.flow.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.flow.setMinimumHeight(92)
        self.flow.setMaximumHeight(150)
        self.flow.model().rowsMoved.connect(lambda *_: self._on_template_edited())
        self.flow.itemDoubleClicked.connect(lambda _: self._edit_tag())
        self.flow.setItemDelegate(TagDelegate(self))
        lay.addWidget(self.flow)

        # 标签库
        lib_head = QHBoxLayout()
        h2 = QLabel("标签库")
        h2.setObjectName("SubTitle")
        lib_head.addWidget(h2)
        lib_head.addStretch(1)
        self.tablib = QTabBar()
        for g in GROUPS:
            self.tablib.addTab(g)
        self.tablib.setExpanding(False)
        self.tablib.currentChanged.connect(self._refresh_taglib)
        lib_head.addWidget(self.tablib)
        lay.addLayout(lib_head)

        self.taglib = QListWidget()
        self.taglib.setObjectName("TagLib")
        self.taglib.setFlow(QListView.LeftToRight)
        self.taglib.setWrapping(True)
        self.taglib.setResizeMode(QListView.Adjust)
        self.taglib.setMinimumHeight(64)
        self.taglib.setMaximumHeight(110)
        self.taglib.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.taglib.itemClicked.connect(self._add_tag_from_lib)
        lay.addWidget(self.taglib)
        self._refresh_taglib()

        return card

    def _build_preview_card(self) -> QWidget:
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("生成结果")
        t.setObjectName("SectionTitle")
        head.addWidget(t)
        self.lbl_ready = QLabel("0 条")
        self.lbl_ready.setObjectName("PillMuted")
        head.addWidget(self.lbl_ready)
        head.addStretch(1)

        self.chk_number = QCheckBox("加序号")
        self.chk_number.setChecked(False)
        self.chk_number.stateChanged.connect(lambda _: self._refresh_preview())
        head.addWidget(self.chk_number)

        self.combo_sort = QComboBox()
        self.combo_sort.addItem("按导入顺序", "input")
        self.combo_sort.addItem("按第一作者", "author")
        self.combo_sort.addItem("中文在前·英文在后", "cn_first")
        self.combo_sort.addItem("英文在前·中文在后", "en_first")
        self.combo_sort.addItem("全部按第一作者拼音/字母", "author_pinyin")
        self.combo_sort.addItem("按年份", "year")
        self.combo_sort.addItem("按标题", "title")
        self.combo_sort.currentIndexChanged.connect(lambda _: self._refresh_preview())
        head.addWidget(self.combo_sort)

        self.chk_italic = QCheckBox("刊名斜体")
        self.chk_italic.setChecked(True)
        self.chk_italic.stateChanged.connect(lambda _: self._on_italic_toggle())
        head.addWidget(self.chk_italic)

        self.chk_cn_abbr = QCheckBox("中文刊名用英文缩写")
        self.chk_cn_abbr.setChecked(False)
        self.chk_cn_abbr.setToolTip("默认中文期刊始终输出中文全称；勾选后，仅在「期刊缩写」标签下输出英文缩写，"
                                    "没有英文缩写的中文刊仍保留中文全称")
        self.chk_cn_abbr.stateChanged.connect(lambda _: self._refresh_preview())
        head.addWidget(self.chk_cn_abbr)
        lay.addLayout(head)

        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setAcceptRichText(True)
        self.preview.setObjectName("Preview")
        self.preview.document().setDocumentMargin(12)
        self.preview.setPlaceholderText("导入文献后，这里会实时显示最终的参考文献列表。")
        lay.addWidget(self.preview, 1)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.btn_copy_plain = QPushButton("复制纯文本")
        self.btn_copy_plain.clicked.connect(self.copy_plain)
        self.btn_copy_rich = QPushButton("复制带格式")
        self.btn_copy_rich.setObjectName("Primary")
        self.btn_copy_rich.setToolTip("粘贴到 Word 会保留刊名斜体")
        self.btn_copy_rich.clicked.connect(self.copy_rich)
        self.btn_export = QPushButton("导出")
        self.btn_export.clicked.connect(self._show_export_menu)
        bar.addWidget(self.btn_copy_plain)
        bar.addWidget(self.btn_copy_rich)
        bar.addStretch(1)
        bar.addWidget(self.btn_export)
        lay.addLayout(bar)

        return card

    # ------------------------------------------------------------ 主题
    def _sync_shadows(self):
        """切主题时同步卡片阴影强度（深色下减弱）。"""
        c = PALETTES[self.theme_mode]
        for w in getattr(self, "_shadow_targets", []):
            if not w:
                continue
            eff = w.graphicsEffect()
            if not isinstance(eff, QGraphicsDropShadowEffect):
                eff = QGraphicsDropShadowEffect(w)
                eff.setBlurRadius(32)
                eff.setOffset(0, 6)
                w.setGraphicsEffect(eff)
            col = QColor(c["shadow"])
            col.setAlpha(c["shadow_alpha"])
            eff.setColor(col)

    def _apply_theme(self):
        app = QApplication.instance()
        qss = build_qss(self.theme_mode, resource_path("assets/check_white.png"))
        # 设在 app 级：QDialog / QMessageBox 才会一起变，不会在系统深色下变黑底
        if app:
            app.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)
        self.btn_theme.setText("深色" if self.theme_mode == "light" else "浅色")
        self.drop.set_theme(self.theme_mode)
        self.paste_zone.set_theme(self.theme_mode)
        widgets = app.allWidgets() if app else self.findChildren(QWidget)
        for w in widgets:
            if w.style():
                w.style().unpolish(w)
                w.style().polish(w)
            w.update()
        self.list.viewport().update()
        self.preview.viewport().update()
        self._sync_shadows()
        self._refresh_preview()

    def _toggle_theme(self):
        self.theme_mode = "dark" if self.theme_mode == "light" else "light"
        self._apply_theme()

    # ------------------------------------------------------------ 模板
    def _load_first_template(self):
        self.combo_tpl.blockSignals(True)
        self.combo_tpl.clear()
        last_group = None
        for t in self.lib.items:
            g = t.get("group", "其他")
            if g != last_group:
                self.combo_tpl.addItem(f"— {g} —", None)
                idx = self.combo_tpl.count() - 1
                li = self.combo_tpl.model().item(idx)
                li.setEnabled(False)
                last_group = g
            label = t.get("name", "")
            if t.get("name_cn"):
                label = f"{label}"
            self.combo_tpl.addItem("   " + label, t["id"])
        self.combo_tpl.blockSignals(False)
        if self.current_template_id:
            self._select_template(self.current_template_id)
        else:
            self.combo_tpl.setCurrentIndex(1)
            self._on_template_changed(1)

    def _select_template(self, tid: str):
        for i in range(self.combo_tpl.count()):
            if self.combo_tpl.itemData(i) == tid:
                self.combo_tpl.blockSignals(True)
                self.combo_tpl.setCurrentIndex(i)
                self.combo_tpl.blockSignals(False)
                self._on_template_changed(i)
                return

    def _on_template_changed(self, idx: int):
        tid = self.combo_tpl.itemData(idx)
        if not tid:
            return
        self.current_template_id = tid
        tpl = self.lib.get(tid) or {}
        self.lbl_note.setText(tpl.get("note", ""))
        self._fill_flow(tpl.get("template", []))
        self._refresh_preview()

    def _fill_flow(self, template: list[dict]):
        self.flow.clear()
        for tok in template:
            self.flow.addItem(self._make_tag_item(tok))
        self._dedupe_flow()

    def _make_tag_item(self, tok: dict) -> QListWidgetItem:
        tag = tok.get("tag", "")
        label = TAG_MAP.get(tag).label if tag in TAG_MAP else tag
        if tag == "text":
            label = tok.get("text") or "文字"
        item = QListWidgetItem(label)
        item.setData(Qt.UserRole, dict(tok))
        tip = label
        if tok.get("prefix") or tok.get("suffix"):
            tip += f"｜前缀「{tok.get('prefix', '')}」后缀「{tok.get('suffix', '')}」"
        if tok.get("lead"):
            tip += f"｜分隔「{tok['lead']}」"
        if tok.get("italic"):
            tip += "｜斜体"
        if tok.get("bold"):
            tip += "｜加粗"
        item.setToolTip(tip)
        return item

    def _current_template(self) -> list[dict]:
        """兜底过滤：即使界面上残留重复或同义标签，渲染也不会重复输出。"""
        out: list[dict] = []
        kept: list[str] = []
        for i in range(self.flow.count()):
            tok = dict(self.flow.item(i).data(Qt.UserRole) or {})
            tid = tok.get("tag", "")
            t = TAG_MAP.get(tid)
            if t and t.kind == "field":
                if tid in kept or any(tid in conflicting_ids(k) for k in kept):
                    continue
                kept.append(tid)
            out.append(tok)
        return out

    def _on_template_edited(self):
        removed = self._dedupe_flow()
        if removed:
            self._status(f"已自动移除 {removed} 个重复标签（同一字段只能出现一次）")
        self._refresh_preview()

    def _dedupe_flow(self) -> int:
        """同一字段只留一个；同义标签（题目/英文题目、卷号/卷(期)…）也互斥。"""
        kept: list[str] = []
        removed = 0
        i = 0
        while i < self.flow.count():
            tid = (self.flow.item(i).data(Qt.UserRole) or {}).get("tag", "")
            t = TAG_MAP.get(tid)
            if t and t.kind == "field":
                if tid in kept or any(tid in conflicting_ids(k) for k in kept):
                    self.flow.takeItem(i)
                    removed += 1
                    continue
                kept.append(tid)
            i += 1
        return removed

    def _edit_tag(self):
        item = self.flow.currentItem()
        if not item:
            return
        tok = dict(item.data(Qt.UserRole) or {})
        dlg = TagEditDialog(tok, self)
        if dlg.exec() == QDialog.Accepted:
            tok.update(dlg.result_token())
            new_item = self._make_tag_item(tok)
            row = self.flow.row(item)
            self.flow.takeItem(row)
            self.flow.insertItem(row, new_item)
            self.flow.setCurrentRow(row)
            self._refresh_preview()

    def _remove_tag(self):
        row = self.flow.currentRow()
        if row >= 0:
            self.flow.takeItem(row)
            self._refresh_preview()

    def _reset_template(self):
        tpl = self.lib.get(self.current_template_id) or {}
        self._fill_flow(tpl.get("template", []))
        self._refresh_preview()
        self._status("已还原为该期刊的默认标签顺序")

    def _add_tag_from_lib(self, item: QListWidgetItem):
        tok = item.data(Qt.UserRole)
        if not tok:
            return
        tag_id = tok.get("tag", "")
        t = TAG_MAP.get(tag_id)
        if t and t.kind == "field":
            conflicts = conflicting_ids(tag_id)
            exact, hits = -1, []
            for i in range(self.flow.count()):
                cid = (self.flow.item(i).data(Qt.UserRole) or {}).get("tag", "")
                if cid == tag_id:
                    exact = i
                    break
                if cid in conflicts:
                    hits.append(i)
            if exact >= 0:
                self.flow.setCurrentRow(exact)
                self._status(f"「{t.label}」已在序列中，已定位到第 {exact + 1} 位")
                return
            if hits:
                pos = min(hits)
                # 继承原位的分隔符与括号，否则换完标签标点会丢
                old = dict(self.flow.item(pos).data(Qt.UserRole) or {})
                new_tok = dict(tok)
                for k in ("lead", "prefix", "suffix"):
                    if old.get(k):
                        new_tok[k] = old[k]
                for i in sorted(hits, reverse=True):
                    self.flow.takeItem(i)
                self.flow.insertItem(pos, self._make_tag_item(new_tok))
                self.flow.setCurrentRow(pos)
                self._status(f"「{t.label}」替换了同组的 {len(hits)} 个标签")
                self._refresh_preview()
                return
        row = self.flow.currentRow()
        if row < 0:
            row = self.flow.count() - 1
        new_tok = dict(tok)
        # 终止页紧跟在起始页后面时自动补连字符，否则会拼成 2727
        if tag_id == "page_last" and row >= 0:
            prev = (self.flow.item(row).data(Qt.UserRole) or {}).get("tag", "")
            if prev == "page_first" and not new_tok.get("lead"):
                new_tok["lead"] = "-"
        self.flow.insertItem(row + 1, self._make_tag_item(new_tok))
        self.flow.setCurrentRow(row + 1)
        self._refresh_preview()

    def _refresh_taglib(self, *_):
        group = GROUPS[self.tablib.currentIndex()] if self.tablib.count() else GROUPS[0]
        self.taglib.clear()
        for t in TAGS:
            if t.group != group:
                continue
            item = QListWidgetItem(t.label)
            item.setData(Qt.UserRole, {"tag": t.id, "lead": "", "prefix": "", "suffix": ""})
            item.setToolTip(t.hint or t.label)
            self.taglib.addItem(item)

    def _save_custom_template(self):
        name, ok = SimpleInputDialog.get_text(self, "另存为自定义格式", "格式名称", "")
        if not ok or not name.strip():
            return
        tpl = self.lib.get(self.current_template_id) or {}
        import copy
        new_item = copy.deepcopy(tpl)
        new_item["id"] = "custom-" + re.sub(r"\W+", "-", name.strip().lower())[:20] + f"-{len(self.lib.items)}"
        new_item["name"] = name.strip()
        new_item["name_cn"] = ""
        new_item["group"] = "自定义"
        new_item["template"] = self._current_template()
        new_item["note"] = "自定义格式"
        self.lib.add(new_item)
        try:
            self.lib.save(os.path.join(os.path.expanduser("~"), ".citeforge", "templates.json"))
        except Exception:
            pass
        self._load_first_template()
        self._select_template(new_item["id"])
        self._status(f"已保存自定义格式：{name.strip()}")

    # ------------------------------------------------------------ 导入
    def dragEnterEvent(self, e: QDragEnterEvent):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e: QDropEvent):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.on_files(paths)

    def on_files(self, paths: list[str]):
        files = self._expand_paths(paths)
        if not files:
            self._status("没有找到可解析的文件（支持 PDF / RIS / TXT）")
            return
        if self.worker and self.worker.isRunning():
            self._status("上一批还在解析，稍等一下")
            return
        self.status.setText(f"正在解析 {len(files)} 个文件…")
        self.progress.start(len(files))
        opt = BuildOptions(use_network=True, title_search=True)
        self.worker = ImportWorker(files, opt, workers=4)
        self.worker.progress.connect(self._on_progress)
        self.worker.one_done.connect(self._on_one)
        self.worker.finished_all.connect(self._on_all_done)
        self.worker.start()

    def _expand_paths(self, paths: list[str]) -> list[str]:
        exts = (".pdf", ".ris", ".nbib", ".enw")
        out: list[str] = []
        for p in paths:
            if os.path.isdir(p):
                for root, _dirs, files in os.walk(p):
                    for f in files:
                        if f.lower().endswith(exts):
                            out.append(os.path.join(root, f))
            elif p.lower().endswith(exts):
                out.append(p)
            elif p.lower().endswith(".txt"):
                out.append(p)
        seen = set()
        uniq = []
        for p in out:
            k = os.path.abspath(p).lower()
            if k in seen:
                continue
            seen.add(k)
            uniq.append(p)
        return uniq

    def _on_progress(self, done: int, total: int, name: str):
        self.progress.set_value(done, total)
        self.status.setText(f"正在解析 {done}/{total}：{name}")

    def _on_one(self, ref: Reference):
        self.uid_seq += 1
        ref.uid = f"r{self.uid_seq}"
        self.refs.append(ref)
        self._add_list_item(ref)

    def _on_all_done(self, refs: list[Reference]):
        self.progress.stop()
        self.refs, removed = dedupe(self.refs)
        if removed:
            self._rebuild_list()
        self._update_count()
        self._refresh_preview()
        self._status(f"完成：本次导入 {len(refs)} 篇，当前共 {len(self.refs)} 篇" +
                    (f"（自动去掉 {removed} 篇重复）" if removed else ""))

    def _add_list_item(self, ref: Reference):
        self.list.addItem(self._make_list_item(ref, len(self.refs)))
        self._update_count()

    def _make_list_item(self, ref: Reference, index: int) -> QListWidgetItem:
        title = ref.title or ref.filename
        meta = self._meta_line(ref)
        item = QListWidgetItem()
        item.setData(Qt.UserRole, {
            "uid": ref.uid, "title": title, "meta": meta,
            "confidence": ref.confidence or "medium", "index": index,
        })
        item.setToolTip(f"{title}\n{meta}")
        return item

    @staticmethod
    def _meta_line(ref: Reference) -> str:
        who = ""
        if ref.authors:
            who = ref.authors[0].family + (" 等" if len(ref.authors) > 1 else "")
        bits = [b for b in (who, ref.journal or "", ref.year or "") if b]
        if ref.volume:
            bits.append(f"{ref.volume}({ref.issue})" if ref.issue else ref.volume)
        return "  ·  ".join(bits) or "字段待补全"

    def _rebuild_list(self):
        self.list.clear()
        for i, ref in enumerate(self.refs, 1):
            self.list.addItem(self._make_list_item(ref, i))
        if self.list.count() and self.list.currentRow() < 0:
            self.list.setCurrentRow(0)   # 导入后默认选中第一篇，校对/删除立即可用
        self._update_count()

    def _update_count(self):
        n = len(self.refs)
        good = sum(1 for r in self.refs if r.confidence in ("high",))
        need = sum(1 for r in self.refs if r.confidence in ("medium", "low"))
        self.lbl_count.setText(f"{n} 篇" + (f" · {need} 篇待校对" if need else ""))

    def _refresh_empty_state(self):
        self._update_count()
        self._refresh_selection_buttons()

    # ------------------------------------------------------------ 列表操作
    def _on_select(self):
        self._refresh_preview()
        self._refresh_selection_buttons()

    def _refresh_selection_buttons(self):
        # 始终可点：未选中时给出状态提示，而不是禁用后"点了没反应"
        for b in (self.btn_edit, self.btn_remove):
            b.setEnabled(True)

    def _selected_ref(self) -> Reference | None:
        item = self.list.currentItem()
        if not item:
            return None
        uid = (item.data(Qt.UserRole) or {}).get("uid")
        return next((r for r in self.refs if r.uid == uid), None)

    def _paste_import(self):
        text, ok = QInputDialog.getMultiLineText(
            self, "粘贴识别",
            "可一次粘贴多条，支持整篇参考文献列表（几种格式混排也行）：\n"
            "• 参考文献列表：APA、国标 GB/T 7714、作者-年制（Plant 等）、"
            "PubMed NLM 引文，逐条粘贴整段文字即可\n"
            "• DOI：每行一个（10.xxxx/...），自动取权威题录\n"
            "• 文献题目：每行一条，自动联网检索")
        if ok and text.strip():
            self._import_text(text)

    def _import_text(self, text: str):
        if not (text or "").strip():
            return
        if self.worker and self.worker.isRunning():
            self._status("上一批还在解析，稍等一下")
            return
        self.status.setText("正在识别粘贴内容…")
        self.progress.start(1)
        self.worker = TextImportWorker(text, use_network=True, workers=6)
        self.worker.count_ready.connect(self._on_text_count)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_all.connect(self._on_text_done)
        self.worker.start()

    def _on_text_count(self, total: int):
        self.progress.start(total)
        self.status.setText(f"正在识别 {total} 条（DOI / 题目需联网，请稍候）…")

    def _on_text_done(self, refs: list[Reference], failures: list[str]):
        self.progress.stop()
        for ref in refs:
            self.uid_seq += 1
            ref.uid = f"r{self.uid_seq}"
            self.refs.append(ref)
        self.refs, removed = dedupe(self.refs)
        self._rebuild_list()
        self._refresh_preview()
        msg = f"识别导入 {len(refs)} 条"
        if removed:
            msg += f"（自动去掉 {removed} 条重复）"
        if failures:
            msg += f"，{len(failures)} 条未识别"
        self._status(msg)
        if failures:
            QMessageBox.information(
                self, "未识别内容",
                "以下内容未能识别，可检查 DOI / 题目是否完整，或改用 NLM 引文：\n\n"
                + "\n".join(f[:120] for f in failures[:10]))

    def _edit_selected(self):
        ref = self._selected_ref()
        if not ref:
            self._status("请先在左侧选中一篇文献，或双击该条目直接校对")
            return
        dlg = EditDialog(ref, self)
        if dlg.exec() == QDialog.Accepted:
            r = dlg.apply()
            r.confidence = "high"
            self._rebuild_list()
            self._refresh_preview()
            self._status("已更新该条文献信息")

    def _remove_selected(self):
        row = self.list.currentRow()
        if row < 0:
            self._status("请先在左侧选中要删除的文献")
            return
        self.list.takeItem(row)
        self.refs.pop(row)
        self._rebuild_list()
        self._refresh_preview()
        self._status("已删除 1 篇")

    def _clear_all(self):
        if not self.refs:
            return
        if QMessageBox.question(self, "清空", f"确定清空全部 {len(self.refs)} 篇文献吗？") \
                == QMessageBox.Yes:
            self.refs.clear()
            self.list.clear()
            self._update_count()
            self._refresh_preview()
            self._status("已清空")

    # ------------------------------------------------------------ 预览
    def _output_options(self) -> OutputOptions:
        return OutputOptions(italic_journal=self.chk_italic.isChecked(),
                             blank_line_between=False,
                             cn_journal_abbr=self.chk_cn_abbr.isChecked())

    def _render_lines(self) -> list[str]:
        if not self.refs:
            return []
        tpl = self.lib.get(self.current_template_id) or {}
        style = AuthorStyle.from_dict(tpl.get("author_style"))
        ordered = sort_refs(self.refs, self.combo_sort.currentData() or "input")
        lines = render_list(ordered, self._current_template(), style,
                            self._output_options(), authors_n=3,
                            numbered=self.chk_number.isChecked())
        return lines

    def _on_italic_toggle(self):
        self._refresh_preview()
        # 标签 chip 的斜体也同步刷新
        self.flow.viewport().update()

    def _refresh_preview(self):
        lines = self._render_lines()
        if not lines:
            self.preview.clear()
            self.lbl_ready.setText("0 条")
            self.btn_copy_plain.setEnabled(False)
            self.btn_copy_rich.setEnabled(False)
            self.btn_export.setEnabled(False)
            return
        self.btn_copy_plain.setEnabled(True)
        self.btn_copy_rich.setEnabled(True)
        self.btn_export.setEnabled(True)
        tpl = self.lib.get(self.current_template_id) or {}
        if not self.chk_italic.isChecked() or tpl.get("options", {}).get("italic_journal") is False:
            pass
        html = to_html(lines).replace('style="margin:0"', 'style="margin:0 0 5px 0"')
        c = PALETTES[self.theme_mode]
        html = html.replace("<body>", f"<body style='color:{c['text']};'>")
        self.preview.setHtml(html)
        self.lbl_ready.setText(f"{len(lines)} 条")

    def copy_plain(self):
        lines = self._render_lines()
        if not lines:
            return
        text = to_plain(lines)
        QApplication.clipboard().setText(text)
        self._status("已复制纯文本，可直接粘贴")

    def copy_rich(self):
        lines = self._render_lines()
        if not lines:
            return
        from PySide6.QtCore import QMimeData
        md = QMimeData()
        md.setText(to_plain(lines))
        md.setHtml(to_html(lines))
        QApplication.clipboard().setMimeData(md)
        self._status("已复制带格式文本，粘到 Word 会保留斜体")

    def _show_export_menu(self):
        menu = QMenu(self)
        acts = [("导出为 Word（.docx）", "docx"),
                ("导出为 TXT", "txt"),
                ("导出为 RTF（Word 可开）", "rtf"),
                ("导出为 HTML", "html")]
        for label, kind in acts:
            a = QAction(label, menu)
            a.triggered.connect(lambda _=False, k=kind: self._export(k))
            menu.addAction(a)
        menu.exec(self.btn_export.mapToGlobal(self.btn_export.rect().bottomLeft()))

    def _export(self, kind: str):
        lines = self._render_lines()
        if not lines:
            QMessageBox.information(self, "没有可导出的内容",
                                    "左侧文献列表还是空的，先拖入 PDF 再导出。")
            return
        name = (self.lib.get(self.current_template_id) or {}).get("name", "references")
        ext = {"txt": "txt", "rtf": "rtf", "html": "html", "docx": "docx"}[kind]
        flt = {"txt": "文本 (*.txt)", "rtf": "RTF (*.rtf)",
               "html": "网页 (*.html)", "docx": "Word 文档 (*.docx)"}[kind]
        path, _ = QFileDialog.getSaveFileName(
            self, "导出参考文献", f"{name} 参考文献.{ext}", flt)
        if not path:
            return
        try:
            if kind == "docx":
                if to_docx is None:
                    QMessageBox.warning(self, "无法导出 Word",
                                        "当前环境缺少 python-docx 组件，"
                                        "请改用 TXT / RTF / HTML 导出。")
                    return
                to_docx(path, lines)
            else:
                content = {"txt": to_plain(lines), "rtf": to_rtf(lines),
                           "html": to_html(lines)}[kind]
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
        except Exception as e:
            QMessageBox.warning(self, "导出失败", f"写入文件时出错：{e}")
            return
        self._status(f"已导出：{os.path.basename(path)}")

    # ------------------------------------------------------------ 其他
    def _status(self, text: str):
        self.status.setText(text)

    def _show_about(self):
        dlg = AboutDialog(self, APP_VERSION, self.theme_mode)
        dlg.exec()

    def _show_help(self):
        QMessageBox.information(
            self, "使用说明",
            "1. 把 PDF 拖进左侧区域，支持一次几十上百篇，也可以拖文件夹。\n"
            "2. 导入时自动识别 DOI 并到 Crossref 取权威元数据；中文期刊走本地解析，可在「校对」里补字段。\n"
            "3. 右上角选目标期刊的引用格式。标签顺序可拖动调整；同一字段只会保留一个，"
            "同义标签互斥（题目/英文题目、期刊全称/缩写、年份/年月日、卷号/卷(期)、"
            "页码/起始页/终止页/文章号），加新的会自动替换旧的。\n"
            "4. 下方实时预览。点「复制带格式」粘到 Word 会保留刊名斜体。\n"
            "5. 「导出」支持 Word（.docx）、TXT、RTF、HTML；docx 已按宋体 + Times New Roman、悬挂缩进排好版。\n"
            "6. 中文期刊或学校格式：选「GB/T 7714-2015」或对应中文刊模板。\n"
            "7. 想批量改格式：改完标签顺序后点「另存为自定义」。")
