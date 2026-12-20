"""后台导入线程。"""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from core.pipeline import BuildOptions, build_from_text, build_paths


class ImportWorker(QThread):
    progress = Signal(int, int, str)      # done, total, filename
    one_done = Signal(object)             # Reference
    finished_all = Signal(list)           # list[Reference]

    def __init__(self, paths: list[str], options: BuildOptions, workers: int = 4):
        super().__init__()
        self.paths = paths
        self.options = options
        self.workers = workers
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            refs = build_paths(
                self.paths, self.options,
                on_item=lambda r: self.one_done.emit(r),
                on_progress=lambda i, t, f: self.progress.emit(i, t, f),
                should_stop=lambda: self._stop,
                workers=self.workers,
            )
        except Exception:
            refs = []
        self.finished_all.emit(refs)


class TextImportWorker(QThread):
    """粘贴文本导入：整篇参考文献列表切分后并发解析，避免几十上百条时卡住界面。"""
    count_ready = Signal(int)             # 切分出的总条数
    progress = Signal(int, int, str)      # done, total, 当前条目预览
    finished_all = Signal(object, object)  # list[Reference], list[str] 未识别条目

    def __init__(self, text: str, use_network: bool = True, workers: int = 6):
        super().__init__()
        self.text = text
        self.use_network = use_network
        self.workers = workers
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        from core import textparse
        refs, failures = [], []
        try:
            self.count_ready.emit(len(textparse.split_records(self.text)))
            refs, failures = build_from_text(
                self.text, use_network=self.use_network,
                on_progress=lambda i, t, n: self.progress.emit(i, t, n),
                should_stop=lambda: self._stop,
                workers=self.workers,
            )
        except Exception:
            refs, failures = [], []
        self.finished_all.emit(list(refs), list(failures))
