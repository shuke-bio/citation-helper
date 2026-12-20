"""界面主题：浅色 / 深色 QSS。

要点：
1. 样式表必须设在 QApplication 级别，否则 QDialog / QMessageBox 不继承，
   在系统深色模式下会变成黑底黑字。
2. QDialog 系列显式给背景色，避免落到系统 palette。
"""
from __future__ import annotations

PALETTES = {
    "light": {
        "bg": "#F2F4F9",
        "panel": "#FFFFFF",
        "panel_alt": "#F8FAFD",
        "panel_soft": "#EDF1F8",
        "border": "#E5E9F2",
        "border_strong": "#D3DBE9",
        "text": "#141821",
        "text_muted": "#5D6B82",
        "text_faint": "#94A0B4",
        "primary": "#2E5BFF",
        "primary_hover": "#1F49E8",
        "primary_press": "#1838C4",
        "primary_soft": "#EBF0FF",
        "success": "#0E7C4A",
        "success_soft": "#E7F7EE",
        "warning": "#A15C00",
        "warning_soft": "#FFF4E5",
        "danger": "#C42B2B",
        "danger_soft": "#FDECEC",
        "shadow": "#1B2A4A",
        "shadow_alpha": 18,
        "hero_from": "#FFFFFF",
        "hero_to": "#F3F6FF",
    },
    "dark": {
        "bg": "#0C1017",
        "panel": "#151B25",
        "panel_alt": "#1A2230",
        "panel_soft": "#1F2837",
        "border": "#252E3D",
        "border_strong": "#354055",
        "text": "#E9EDF5",
        "text_muted": "#9BA6B8",
        "text_faint": "#6C7686",
        "primary": "#6E97FF",
        "primary_hover": "#8AACFF",
        "primary_press": "#4C7BE8",
        "primary_soft": "#1A2846",
        "success": "#3DD68C",
        "success_soft": "#12271D",
        "warning": "#F0B429",
        "warning_soft": "#2A2110",
        "danger": "#FF6B6B",
        "danger_soft": "#2A1414",
        "shadow": "#000000",
        "shadow_alpha": 90,
        "hero_from": "#161C26",
        "hero_to": "#131822",
    },
}


# 标签分组色（delegate 使用）：(背景, 文字, 描边)
GROUP_TINTS = {
    "light": {
        "题录": ("#EEF3FF", "#1D4ED8", "#D6E3FF"),
        "作者": ("#F4EFFF", "#6D28D9", "#E4D9FF"),
        "标识": ("#E9F7F1", "#0F766E", "#CFEDE2"),
        "标点": ("#F1F4F9", "#475467", "#E2E7F0"),
        "结构": ("#FFF4E8", "#B45309", "#FFDFBE"),
    },
    "dark": {
        "题录": ("#1B2744", "#A8C4FF", "#2C3D66"),
        "作者": ("#241B3C", "#C9B4FF", "#3B2E5C"),
        "标识": ("#12312A", "#7FD8C0", "#1F4F45"),
        "标点": ("#1E2330", "#AEB6C6", "#2A3140"),
        "结构": ("#33240F", "#F0BC7A", "#4A3517"),
    },
}


def build_qss(mode: str = "light", check_icon: str = "") -> str:
    c = PALETTES.get(mode, PALETTES["light"])
    ci = check_icon.replace("\\", "/")
    check_img = f"image: url({ci});" if ci else ""
    return f"""
* {{
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
    font-size: 14px;
    outline: none;
}}
QWidget {{
    color: {c['text']};
    background: transparent;
}}
QMainWindow, #Root {{
    background: {c['bg']};
}}

/* ---------- 对话框：必须显式上色 ---------- */
QDialog, QMessageBox, QInputDialog, QFileDialog, QErrorMessage {{
    background: {c['panel']};
    color: {c['text']};
}}
QMessageBox QLabel, QInputDialog QLabel {{
    color: {c['text']};
    background: transparent;
}}
QDialogButtonBox QPushButton {{
    min-width: 78px;
}}

/* ---------- 文字层级 ---------- */
#AppTitle {{
    font-size: 23px;
    font-weight: 800;
    color: {c['text']};
}}
#AppSubtitle {{
    font-size: 13px;
    color: {c['text_muted']};
}}
#SectionTitle {{
    font-size: 15px;
    font-weight: 600;
    color: {c['text']};
}}
#SubTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {c['text_muted']};
}}
#SectionHint {{
    font-size: 13px;
    color: {c['text_muted']};
}}
#NoteText {{
    font-size: 14px;
    color: {c['text_muted']};
}}

/* ---------- 容器 ---------- */
#Hero {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 {c['hero_from']}, stop:1 {c['hero_to']});
    border: 1px solid {c['border']};
    border-radius: 16px;
}}
#Card {{
    background: {c['panel']};
    border: 1px solid {c['border']};
    border-radius: 16px;
}}
#CardSoft {{
    background: {c['panel_alt']};
    border: 1px solid {c['border']};
    border-radius: 14px;
}}
#Divider {{
    background: {c['border']};
    max-height: 1px;
    min-height: 1px;
}}
#Pill {{
    background: {c['primary_soft']};
    color: {c['primary']};
    border-radius: 9px;
    padding: 2px 10px;
    font-size: 12px;
    font-weight: 600;
}}
#PillMuted {{
    background: {c['panel_soft']};
    color: {c['text_muted']};
    border-radius: 9px;
    padding: 2px 10px;
    font-size: 12px;
}}
#LogoImg {{
    background: transparent;
    border: none;
}}
#LogoMark {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 {c['primary']}, stop:1 {c['primary_hover']});
    color: #FFFFFF;
    border-radius: 11px;
    font-size: 27px;
    font-weight: 700;
    min-width: 38px;
    max-width: 38px;
    min-height: 38px;
    max-height: 38px;
}}

#HeroActions {{
    background: {c['panel_alt']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}
#StatusText {{
    font-size: 12px;
    color: {c['text_faint']};
    padding-left: 2px;
}}

/* ---------- 按钮 ---------- */
QPushButton {{
    background: {c['panel_alt']};
    border: 1px solid {c['border_strong']};
    border-radius: 10px;
    padding: 7px 16px;
    color: {c['text']};
    font-weight: 500;
}}
QPushButton:hover {{
    background: {c['panel_soft']};
    border-color: {c['primary']};
    color: {c['primary']};
}}
QPushButton:pressed {{
    background: {c['border']};
}}
QPushButton:disabled {{
    color: {c['text_faint']};
    border-color: {c['border']};
    background: {c['panel_alt']};
}}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 {c['primary']}, stop:1 {c['primary_hover']});
    border: 1px solid {c['primary']};
    color: #FFFFFF;
    font-weight: 600;
    padding: 8px 20px;
}}
QPushButton#Primary:hover {{
    background: {c['primary_hover']};
    border-color: {c['primary_hover']};
}}
QPushButton#Primary:pressed {{
    background: {c['primary_press']};
}}
QPushButton#Primary:disabled {{
    background: {c['border']};
    border-color: {c['border']};
    color: {c['text_faint']};
}}
QPushButton#Ghost {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    color: {c['text_muted']};
    padding: 6px 11px;
}}
QPushButton#Ghost:hover {{
    background: {c['primary_soft']};
    color: {c['primary']};
}}
QPushButton#IconBtn {{
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 3px 8px;
    color: {c['text_muted']};
    font-size: 14px;
}}
QPushButton#IconBtn:hover {{
    background: {c['primary_soft']};
    color: {c['primary']};
}}
QPushButton#ChipBtn {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 15px;
    padding: 5px 14px;
    font-size: 13px;
    color: {c['text_muted']};
}}
QPushButton#ChipBtn:hover {{
    border-color: {c['primary']};
    color: {c['primary']};
    background: {c['primary_soft']};
}}

/* ---------- 输入 ---------- */
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 10px;
    padding: 6px 10px;
    selection-background-color: {c['primary']};
    selection-color: #FFFFFF;
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{
    border-color: {c['border_strong']};
}}
QTextEdit#Preview {{
    background: {c['panel_alt']};
    border: 1px solid {c['border']};
    border-radius: 14px;
    padding: 8px;
    font-size: 14px;
    line-height: 165%;
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border-color: {c['primary']};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 9px;
    padding: 5px;
    selection-background-color: {c['primary_soft']};
    selection-color: {c['primary']};
    outline: none;
}}
QCheckBox {{
    spacing: 6px;
    color: {c['text']};
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid {c['border_strong']};
    background: {c['panel']};
}}
QCheckBox::indicator:hover {{
    border-color: {c['primary']};
}}
QCheckBox::indicator:checked {{
    background: {c['primary']};
    border: 1px solid {c['primary']};
    {check_img}
}}

/* ---------- 列表 ---------- */
QListWidget {{
    background: transparent;
    border: none;
    padding: 2px;
}}
QListWidget::item {{
    background: {c['panel_alt']};
    border: 1px solid {c['border']};
    border-radius: 12px;
    margin: 4px 2px;
    padding: 10px 12px;
    color: {c['text']};
}}
QListWidget::item:hover {{
    border-color: {c['primary']};
    background: {c['panel']};
}}
QListWidget::item:selected {{
    background: {c['primary_soft']};
    border-color: {c['primary']};
    color: {c['text']};
}}
QListWidget#TagLib {{
    background: {c['panel_alt']};
    border: 1px solid {c['border']};
    border-radius: 12px;
    padding: 4px;
}}
QListWidget#TagLib::item {{
    background: {c['panel']};
    border: 1px solid {c['border']};
    border-radius: 7px;
    margin: 2px;
    padding: 4px 9px;
    font-size: 13px;
}}
QListWidget#TagLib::item:hover {{
    border-color: {c['primary']};
    background: {c['primary_soft']};
    color: {c['primary']};
}}
QListWidget#TagFlow {{
    background: {c['panel_alt']};
    border: 1px solid {c['border']};
    border-radius: 14px;
    padding: 6px;
}}
QListWidget#TagFlow::item {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 10px;
    margin: 3px;
    padding: 6px 12px;
    font-size: 13px;
}}
QListWidget#TagFlow::item:hover {{
    border-color: {c['primary']};
    color: {c['primary']};
}}
QListWidget#TagFlow::item:selected {{
    background: {c['primary']};
    border-color: {c['primary']};
    color: #FFFFFF;
}}

/* ---------- 表格 ---------- */
QTableWidget {{
    background: {c['panel']};
    border: 1px solid {c['border']};
    border-radius: 12px;
    gridline-color: {c['border']};
    selection-background-color: {c['primary_soft']};
    selection-color: {c['text']};
    alternate-background-color: {c['panel_alt']};
}}
QHeaderView::section {{
    background: {c['panel_alt']};
    border: none;
    border-bottom: 1px solid {c['border']};
    padding: 7px 9px;
    color: {c['text_muted']};
    font-weight: 600;
}}
QTableWidget::item {{
    padding: 5px 7px;
    border: none;
}}

/* ---------- 滚动条 ---------- */
QScrollBar:vertical {{
    background: transparent;
    width: 9px;
    margin: 3px 2px 3px 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['border_strong']};
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['text_faint']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 9px;
    margin: 2px 3px 2px 3px;
}}
QScrollBar::handle:horizontal {{
    background: {c['border_strong']};
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

QSplitter::handle {{
    background: transparent;
    width: 10px;
}}
QTabWidget::pane {{
    border: 1px solid {c['border']};
    border-radius: 12px;
    background: {c['panel']};
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    border: none;
    padding: 8px 16px;
    color: {c['text_muted']};
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{
    color: {c['primary']};
    border-bottom: 2px solid {c['primary']};
    font-weight: 600;
}}
QTabBar::tab:hover {{
    color: {c['text']};
}}
QProgressBar {{
    background: {c['panel_soft']};
    border: none;
    border-radius: 4px;
    height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 {c['primary']}, stop:1 {c['primary_hover']});
    border-radius: 4px;
}}
QToolTip {{
    background: {c['panel']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: 7px;
    padding: 6px 9px;
}}
QMenu {{
    background: {c['panel']};
    border: 1px solid {c['border_strong']};
    border-radius: 10px;
    padding: 5px;
}}
QMenu::item {{
    padding: 7px 20px;
    border-radius: 7px;
}}
QMenu::item:selected {{
    background: {c['primary_soft']};
    color: {c['primary']};
}}
QMenu::separator {{
    height: 1px;
    background: {c['border']};
    margin: 4px 8px;
}}
QRadioButton {{
    spacing: 6px;
}}
"""
