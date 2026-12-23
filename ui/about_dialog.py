"""关于窗口：版本、隐私、开发者、许可、第三方组件、检查更新。"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import unquote

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel,
                               QPushButton, QTextBrowser, QVBoxLayout)

from core.paths import resource_path
from core.updater import (can_write_update, install_update, sha256_file,
                          work_dir)

from .theme import PALETTES

DEVELOPER = "舒克"
EMAIL = "shuke4358@gmail.com"
GITHUB = "https://github.com/shuke-bio/Rice-skills"


def _vt(s: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in s.strip().lstrip("vV").split("."))
    except Exception:
        return (0,)


class AboutDialog(QDialog):
    def __init__(self, parent=None, version: str = "1.4", theme_mode: str = "light"):
        super().__init__(parent)
        self.version = version
        self.theme_mode = theme_mode
        self.setWindowTitle("关于 文献引用助手")
        self.setMinimumWidth(560)
        self.setMaximumWidth(720)
        self.resize(620, 820)

        c = PALETTES.get(theme_mode, PALETTES["light"])
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 14)
        root.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(10)
        head.addStretch(1)
        self.lbl_status = QLabel("")
        self.lbl_status.setObjectName("SectionHint")
        head.addWidget(self.lbl_status)
        self.btn_check = QPushButton("检查更新")
        self.btn_check.clicked.connect(self._check_update)
        head.addWidget(self.btn_check)
        root.addLayout(head)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setHtml(self._html(c))
        root.addWidget(self.browser, 1)

        bottom = QHBoxLayout()
        self.btn_open = QPushButton("打开发布页")
        self.btn_open.setVisible(False)
        self.btn_open.clicked.connect(self._open_release)
        bottom.addWidget(self.btn_open)
        bottom.addStretch(1)
        self.btn_third = QPushButton("第三方声明")
        self.btn_third.clicked.connect(self._show_third_party)
        bottom.addWidget(self.btn_third)
        self.btn_close = QPushButton("关闭")
        self.btn_close.setObjectName("Primary")
        self.btn_close.clicked.connect(self.accept)
        bottom.addWidget(self.btn_close)
        root.addLayout(bottom)

        self._nam = QNetworkAccessManager(self)
        self._reply = None
        self._download_reply = None
        self._download_file = None
        self._download_part: Path | None = None
        self._download_target: Path | None = None
        self._release_url = ""
        self._latest = ""
        self._download_url = ""
        self._expected_sha = ""
        self._expected_size = 0
        self._downloaded_zip = ""
        self._mode = "idle"   # idle / downloading / retry / installing / manual

        # 让「检查更新」的按钮颜色跟随主题
        self.setStyleSheet(f"QDialog {{ background: {c['panel']}; }}")

    # ---------------------------------------------------------------- 内容
    def _html(self, c: dict) -> str:
        link = c["primary"]
        muted = c["text_muted"]
        text = c["text"]
        return f"""
<div style="color:{text}; font-size:13px; line-height:165%;">
  <div style="font-size:22px; font-weight:700; margin-top:4px;">文献引用助手</div>
  <div style="color:{muted};">
    版本 v{self.version}　·　Windows 桌面版
  </div>

  <h3 style="margin:14px 0 4px 0;">隐私</h3>
  全部解析在本机完成，PDF 内容不会上传，也不收集任何使用数据。<br>
  唯一的联网动作：导入时向 Crossref 查询 DOI 元数据；点「检查更新」时访问更新地址，发现新版后下载安装包。
  两者都不发送文件内容，只发送 DOI 或版本号。

  <h3 style="margin:14px 0 4px 0;">开发者</h3>
  {DEVELOPER}<br>
  <span style="color:{muted};">© 2026　保留署名权</span><br>
  问题反馈：<a href="mailto:{EMAIL}" style="color:{link};">{EMAIL}</a>

  <h3 style="margin:14px 0 4px 0;">许可</h3>
  本程序为个人学术工具，按「现状」提供，可自由使用、修改、再分发；
  再分发时请保留本说明中的署名与第三方许可声明。

  <h3 style="margin:14px 0 4px 0;">第三方组件</h3>
  <table cellspacing="0" cellpadding="2" style="color:{text};">
    <tr><td>PySide6 / Qt 6</td><td style="padding-left:12px; color:{muted};">LGPLv3</td></tr>
    <tr><td>PyMuPDF（PDF 解析）</td><td style="padding-left:12px; color:{muted};">AGPL-3.0</td></tr>
    <tr><td>python-docx（Word 导出）</td><td style="padding-left:12px; color:{muted};">MIT</td></tr>
    <tr><td>lxml</td><td style="padding-left:12px; color:{muted};">BSD-3-Clause</td></tr>
    <tr><td>PyInstaller（打包）</td><td style="padding-left:12px; color:{muted};">GPLv2 + 例外条款</td></tr>
  </table>
  <div style="color:{muted}; margin-top:4px;">
    注意：PyMuPDF 采用 AGPL-3.0，若要闭源分发本程序需另行取得 Artifex 商业授权。
  </div>

  <h3 style="margin:14px 0 4px 0;">免责声明</h3>
  <span style="color:#C42B2B;">引用格式按各刊公开的 CSL 样式或作者指南实现，仍可能与最新要求有出入，
  投稿前请按目标期刊模板复核一遍。</span><br>
  程序不对因格式差异导致的退稿、返修承担责任。中文刊个别文章首页不印年卷期页，需手动补一次。
</div>
"""

    # ---------------------------------------------------------------- 更新
    def _update_url(self) -> str:
        try:
            with open(resource_path(os.path.join("data", "update.json")),
                      encoding="utf-8") as f:
                return (json.load(f) or {}).get("update_url", "").strip()
        except Exception:
            return ""

    def _check_update(self):
        if self._mode == "retry" and self._download_url:
            self._start_download()
            return
        if self._mode == "manual":
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(work_dir())))
            return
        if self._mode in ("downloading", "installing"):
            return
        url = self._update_url()
        if not url:
            self.lbl_status.setText("未配置更新源（data/update.json）")
            return
        self.lbl_status.setText("正在检查…")
        self.btn_check.setText("正在检查…")
        self.btn_check.setEnabled(False)
        sep = "&" if "?" in url else "?"
        req = QNetworkRequest(QUrl(f"{url}{sep}t={int(time.time())}"))
        req.setTransferTimeout(10000)
        req.setAttribute(QNetworkRequest.Attribute.CacheLoadControlAttribute,
                         QNetworkRequest.CacheLoadControl.AlwaysNetwork)
        req.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader,
                      f"RefAssist/{self.version}")
        self._reply = self._nam.get(req)
        self._reply.finished.connect(self._on_update)

    def _on_update(self):
        self.btn_check.setEnabled(True)
        self.btn_check.setText("检查更新")
        r = self._reply
        if r is None:
            return
        if r.error() != QNetworkReply.NetworkError.NoError:
            self.lbl_status.setText("检查失败：网络不可用")
            return
        try:
            data = json.loads(bytes(r.readAll()).decode("utf-8"))
        except Exception:
            self.lbl_status.setText("检查失败：更新信息格式不对")
            return
        latest = str(data.get("version", "")).strip()
        url = str(data.get("url", "")).strip()
        if latest and _vt(latest) > _vt(self.version):
            self._latest = latest
            self._release_url = url
            self._download_url = str(data.get("download_url") or data.get("zip_url") or "").strip()
            self._expected_sha = str(data.get("sha256", "")).strip().lower()
            try:
                self._expected_size = int(data.get("size") or 0)
            except (TypeError, ValueError):
                self._expected_size = 0
            self.btn_open.setVisible(bool(url or self._download_url))
            notes = str(data.get("notes", "")).strip()
            if notes:
                self.lbl_status.setToolTip(notes)
            if self._download_url:
                self.lbl_status.setText(f"发现新版本 v{latest}，开始下载…")
                self._start_download()
            else:
                self.lbl_status.setText(f"发现新版本 v{latest}，请点「打开发布页」下载")
        else:
            self.lbl_status.setText(f"已是最新版本 v{self.version}")

    # ------------------------------------------------------------ 自动下载与安装
    def _start_download(self):
        if not self._download_url:
            return
        wd = work_dir()
        name = unquote(os.path.basename(QUrl(self._download_url).path()))
        if not name.lower().endswith(".zip"):
            name = f"citation-helper_v{self._latest}_win64.zip"
        self._download_target = wd / name
        self._download_part = wd / (name + ".part")
        try:
            for p in (self._download_part, self._download_target):
                if p and p.exists():
                    p.unlink()
            self._download_file = open(self._download_part, "wb")
        except OSError as e:
            self._fail_download(f"下载失败：无法写入临时目录（{e}）")
            return
        self._mode = "downloading"
        self.btn_check.setText("下载中…")
        self.btn_check.setEnabled(False)
        self.lbl_status.setText(f"正在下载 v{self._latest}… 0%")
        req = QNetworkRequest(QUrl(self._download_url))
        req.setTransferTimeout(60000)
        req.setAttribute(QNetworkRequest.Attribute.CacheLoadControlAttribute,
                         QNetworkRequest.CacheLoadControl.AlwaysNetwork)
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                         QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        req.setMaximumRedirectsAllowed(10)
        req.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader,
                      f"RefAssist/{self.version}")
        self._download_reply = self._nam.get(req)
        self._download_reply.downloadProgress.connect(self._on_download_progress)
        self._download_reply.readyRead.connect(self._on_download_ready)
        self._download_reply.finished.connect(self._on_download_finished)

    def _on_download_progress(self, received: int, total: int):
        if self._mode != "downloading":
            return
        total = int(total) if total and total > 0 else self._expected_size
        if total and total > 0:
            pct = max(0, min(100, int(int(received) * 100 / total)))
            self.lbl_status.setText(f"正在下载 v{self._latest}… {pct}%")
        else:
            self.lbl_status.setText(f"正在下载 v{self._latest}… {int(received) / 1048576:.1f} MB")

    def _on_download_ready(self):
        if self._download_reply is None or self._download_file is None:
            return
        chunk = bytes(self._download_reply.readAll())
        if chunk:
            self._download_file.write(chunk)

    def _on_download_finished(self):
        reply = self._download_reply
        self._download_reply = None
        if self._download_file is not None:
            try:
                self._download_file.close()
            except OSError:
                pass
            self._download_file = None
        if reply is not None and reply.error() != QNetworkReply.NetworkError.NoError:
            self._fail_download("下载失败：网络中断，请点击「重试下载」")
            return
        try:
            if self._download_part is None or self._download_target is None:
                raise RuntimeError("临时文件路径缺失")
            os.replace(self._download_part, self._download_target)
            size = self._download_target.stat().st_size
            if self._expected_size and size != self._expected_size:
                raise ValueError(f"安装包大小不符（{size} ≠ {self._expected_size}）")
            if self._expected_sha:
                digest = sha256_file(self._download_target)
                if digest != self._expected_sha:
                    raise ValueError("SHA256 校验失败")
        except Exception as e:
            self._fail_download(f"下载校验失败：{e}")
            return
        self._downloaded_zip = str(self._download_target)
        self._mode = "installing"
        self.btn_check.setText("正在安装…")
        self.btn_check.setEnabled(False)
        self.lbl_status.setText(f"下载完成，正在更新到 v{self._latest}…")
        QTimer.singleShot(250, self._install_update)

    def _fail_download(self, message: str):
        if self._download_file is not None:
            try:
                self._download_file.close()
            except OSError:
                pass
            self._download_file = None
        for p in (self._download_part, self._download_target):
            try:
                if p is not None and p.exists():
                    p.unlink()
            except OSError:
                pass
        self._mode = "retry"
        self.btn_check.setText("重试下载")
        self.btn_check.setEnabled(True)
        self.lbl_status.setText(message)

    def _install_update(self):
        if not getattr(sys, "frozen", False):
            self._mode = "manual"
            self.btn_check.setText("打开下载文件夹")
            self.btn_check.setEnabled(True)
            self.lbl_status.setText("安装包已下载；源码模式请手动解压")
            return
        exe = Path(sys.executable).resolve()
        if not can_write_update(exe.parent):
            self._mode = "idle"
            self.btn_check.setText("重新检查")
            self.btn_check.setEnabled(True)
            self.lbl_status.setText("程序目录无写入权限，请手动下载覆盖")
            target = self._release_url or self._download_url
            if target:
                QDesktopServices.openUrl(QUrl(target))
            return
        try:
            install_update(self._downloaded_zip, exe)
        except Exception as e:
            self._mode = "idle"
            self.btn_check.setText("重新检查")
            self.btn_check.setEnabled(True)
            self.lbl_status.setText(f"更新准备失败：{e}")
            if self._release_url:
                self.btn_open.setVisible(True)
            return
        self.lbl_status.setText(f"即将重启并更新到 v{self._latest}…")
        QTimer.singleShot(400, self._quit_for_update)

    def _quit_for_update(self):
        app = QApplication.instance()
        self.accept()
        if app is not None:
            QTimer.singleShot(0, app.quit)

    def _open_release(self):
        target = self._release_url or self._download_url
        if target:
            QDesktopServices.openUrl(QUrl(target))

    def _show_third_party(self):
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(
            self, "第三方声明",
            "PySide6 / Qt 6 —— LGPLv3\n"
            "PyMuPDF —— AGPL-3.0（闭源分发需 Artifex 商业授权）\n"
            "python-docx —— MIT\n"
            "lxml —— BSD-3-Clause\n"
            "PyInstaller —— GPLv2 + 例外条款\n\n"
            "完整许可文本见各项目官方仓库。")
