"""快速检索交互：唤出浮层、防抖查询与打开书籍。"""

from pathlib import Path

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QMessageBox

from novelmanager.models.shelf_model import PaletteEntry
from novelmanager.services import library_search
from novelmanager.views.main_window import MainWindow

# 停止输入后才过滤，既保证手感即时，也避免长串输入时反复计算。
_QUERY_DELAY_MS = 120


class PaletteController(QObject):
    def __init__(self, window: MainWindow, open_book, parent=None) -> None:
        super().__init__(parent)
        self.window = window
        self.palette = window.command_palette
        self._open_book = open_book
        self._entries: list[PaletteEntry] = []
        self._query_timer = QTimer(self)
        self._query_timer.setSingleShot(True)
        self._query_timer.setInterval(_QUERY_DELAY_MS)
        self._query_timer.timeout.connect(self._apply_query)

        window.command_palette_requested.connect(self.show_palette)
        self.palette.query_changed.connect(self._on_query_changed)
        self.palette.entry_activated.connect(self._activate)

    def show_palette(self) -> None:
        """每次唤出重新读一遍数据库，新入库或刚改过标签的书立即可搜。"""
        self._query_timer.stop()
        self._entries = library_search.load_entries()
        self.palette.open_palette()
        self.palette.set_results(library_search.query_entries(self._entries, ""))

    def _on_query_changed(self, _text: str) -> None:
        self._query_timer.start()

    def _apply_query(self) -> None:
        text = self.palette.input.text()
        self.palette.set_results(library_search.query_entries(self._entries, text))

    def _activate(self, path: Path) -> None:
        self._query_timer.stop()
        if not path.exists():
            # 数据库只记录位置，文件可能已被移走或删除，明确告知而不是静默失败。
            QMessageBox.warning(
                self.window, "无法打开", f"文件已不存在：\n{path}"
            )
            return
        self._open_book(path)
