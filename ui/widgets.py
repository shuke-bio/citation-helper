"""通用控件：卡片、拖拽区、作者编辑等。"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (QFrame, QLabel, QVBoxLayout, QHBoxLayout,
                               QFileDialog, QPushButton, QWidget, QSizePolicy)


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, soft: bool = False):
        super().__init__(parent)
        self.setObjectName("CardSoft" if soft else "Card")


class DropZone(QFrame):
    """虚线框拖拽区，也支持点击选择文件。"""
    files_dropped = Signal(list)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(86)
        self._hover = False
        self.setObjectName("DropZone")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(2)
        self.icon = QLabel("＋", self)
        self.icon.setAlignment(Qt.AlignCenter)
        self.icon.setStyleSheet("font-size: 20px; font-weight: 600;")
        self.title = QLabel("拖入 PDF 或 RIS 文件", self)
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet("font-size: 13px; font-weight: 600;")
        self.hint = QLabel("支持批量拖入、拖入文件夹", self)
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setStyleSheet("font-size: 11px;")
        for w in (self.icon, self.title, self.hint):
            lay.addWidget(w)
        self.setLayout(lay)
        self._apply_style()

    def _apply_style(self, mode: str = "light"):
        from .theme import PALETTES
        c = PALETTES.get(mode, PALETTES["light"])
        border = c["primary"] if self._hover else c["border_strong"]
        bg = c["primary_soft"] if self._hover else c["panel_alt"]
        self.setStyleSheet(
            f"#DropZone {{ border: 1.5px dashed {border}; border-radius: 12px;"
            f" background: {bg}; }}"
        )
        self.icon.setStyleSheet(f"font-size: 22px; font-weight: 600; color: {c['primary']};")
        self.title.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {c['text']};")
        self.hint.setStyleSheet(f"font-size: 11px; color: {c['text_faint']};")

    def set_theme(self, mode: str):
        self._apply_style(mode)

    def dragEnterEvent(self, e: QDragEnterEvent):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hover = True
            self._apply_style(self._mode())
            self.update()

    def dragLeaveEvent(self, e):
        self._hover = False
        self._apply_style(self._mode())

    def dropEvent(self, e: QDropEvent):
        self._hover = False
        self._apply_style(self._mode())
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.pick_files()

    def pick_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择文献文件", "",
            "文献文件 (*.pdf *.PDF *.ris *.RIS *.txt *.nbib *.enw);;所有文件 (*.*)")
        if files:
            self.files_dropped.emit(files)

    def _mode(self) -> str:
        w = self.window()
        return getattr(w, "theme_mode", "light")


class PasteZone(QFrame):
    """与 DropZone 同款的粘贴区：点击弹出粘贴框，也支持直接拖入纯文本。"""
    clicked = Signal()
    text_dropped = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(86)
        self._hover = False
        self.setObjectName("DropZone")     # 复用虚线框样式

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(2)
        self.icon = QLabel("＋", self)
        self.icon.setAlignment(Qt.AlignCenter)
        self.title = QLabel("粘贴 DOI / 题目 / NLM 引文", self)
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet("font-size: 13px; font-weight: 600;")
        self.hint = QLabel("点击此框粘贴 · 也可把文字直接拖进来", self)
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setStyleSheet("font-size: 11px;")
        for w in (self.icon, self.title, self.hint):
            lay.addWidget(w)
        self.setLayout(lay)
        self._apply_style()

    def _apply_style(self, mode: str = "light"):
        from .theme import PALETTES
        c = PALETTES.get(mode, PALETTES["light"])
        border = c["primary"] if self._hover else c["border_strong"]
        bg = c["primary_soft"] if self._hover else c["panel_alt"]
        self.setStyleSheet(
            f"#DropZone {{ border: 1.5px dashed {border}; border-radius: 12px;"
            f" background: {bg}; }}"
        )
        self.icon.setStyleSheet(f"font-size: 22px; font-weight: 600; color: {c['primary']};")
        self.title.setStyleSheet(f"font-size: 13px; font-weight: 600; color: {c['text']};")
        self.hint.setStyleSheet(f"font-size: 11px; color: {c['text_faint']};")

    def set_theme(self, mode: str):
        self._apply_style(mode)

    def dragEnterEvent(self, e: QDragEnterEvent):
        md = e.mimeData()
        if md.hasText() and not md.hasUrls():
            e.acceptProposedAction()
            self._hover = True
            self._apply_style(self._mode())
            self.update()

    def dragLeaveEvent(self, e):
        self._hover = False
        self._apply_style(self._mode())

    def dropEvent(self, e: QDropEvent):
        self._hover = False
        self._apply_style(self._mode())
        text = e.mimeData().text()
        if text.strip():
            self.text_dropped.emit(text)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def _mode(self) -> str:
        w = self.window()
        return getattr(w, "theme_mode", "light")


class ElidedLabel(QLabel):
    """过长时自动省略尾部，完整内容放在 tooltip。"""
    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text or ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._refresh()

    def setText(self, text: str):  # noqa: N802
        self._full = text or ""
        self._refresh()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._refresh()

    def _refresh(self):
        fm = self.fontMetrics()
        w = max(10, self.width() - 2)
        QLabel.setText(self, fm.elidedText(self._full, Qt.ElideRight, w))
        self.setToolTip(self._full)


def human_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / 1024 / 1024:.1f} MB"
